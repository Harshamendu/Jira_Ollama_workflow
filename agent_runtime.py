"""
agent_runtime.py — Layer 2 (Agent) of WAT. The agent reads the workflow
SOP as its instructions, then loops calling whatever tools the model
chooses until the job is done or the turn budget runs out.

No task-specific logic lives here — sequencing is in workflows/*.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from llm_client import LLMResponse

AGENT_PREAMBLE = """\
You are an autonomous coding agent operating inside the WAT framework \
(Workflows, Agents, Tools). Below is the workflow SOP for this task — \
follow it step by step. You have access only to the tools listed in the \
workflow; if a capability isn't offered as a tool, you cannot do it. \
You work exclusively on a LOCAL git repository — you never push to or \
fetch from any remote.
"""


@dataclass
class AgentResult:
    final_text: str
    outcome: dict | None  # whatever the dispatcher tracked (branch summary or test result)
    input_tokens: int = 0
    output_tokens: int = 0
    turns_used: int = 0


@dataclass
class Agent:
    client: Any          # OllamaLLMClient
    model: str
    max_turns: int
    dispatcher: Any      # ToolDispatcher or TDDDispatcher — must expose .last_outcome and .dispatch()
    tool_schemas: list[dict] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)

    def run(
        self,
        task_prompt: str,
        context_blocks: list[dict],
        workflow_text: str,
    ) -> AgentResult:
        system = [
            {"type": "text", "text": AGENT_PREAMBLE},
            {"type": "text", "text": workflow_text},
            *context_blocks,
        ]

        self.messages.append({"role": "user", "content": task_prompt})
        result = AgentResult(final_text="", outcome=None)

        for turn in range(1, self.max_turns + 1):
            result.turns_used = turn

            response: LLMResponse = self.client.create(
                model=self.model,
                max_tokens=4096,
                system=system,
                tools=self.tool_schemas,
                messages=self.messages,
            )

            result.input_tokens += response.usage.input_tokens
            result.output_tokens += response.usage.output_tokens

            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason != "tool_use":
                result.final_text = _extract_text(response.content)
                result.outcome = getattr(self.dispatcher, "last_outcome", None)
                return result

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                try:
                    output = self.dispatcher.dispatch(block.name, block.input)
                    content, is_error = str(output), False
                except Exception as exc:
                    content, is_error = f"Tool error: {exc}", True

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": content,
                    "is_error": is_error,
                })

            self.messages.append({"role": "user", "content": tool_results})

        result.final_text = "(stopped: max turns reached)"
        result.outcome = getattr(self.dispatcher, "last_outcome", None)
        return result


def _extract_text(content_blocks) -> str:
    return "\n".join(b.text for b in content_blocks if getattr(b, "type", "") == "text")


def load_workflow(path: Path) -> str:
    return path.read_text()


def build_context_blocks(dependency_context: dict) -> list[dict]:
    if not dependency_context:
        return []
    dep_text = (
        f"Dependency context for project {dependency_context.get('project')}:\n"
        f"- repo: {dependency_context.get('repo')}\n"
        f"- language: {dependency_context.get('language')}\n"
        f"- owner team: {dependency_context.get('owner_team')}\n"
        f"- depends on: {', '.join(dependency_context.get('depends_on', [])) or 'none'}\n"
        f"- consumed by: {', '.join(dependency_context.get('consumed_by', [])) or 'none'}\n"
    )
    return [{"type": "text", "text": dep_text}]
