"""
llm_client.py — Ollama LLM client using the OpenAI-compatible endpoint.

Returns normalized LLMResponse objects so that agent_runtime.py and
triage.py contain zero provider-specific logic.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


# --------------------------------------------------------------------------- #
# Normalized response types                                                    #
# --------------------------------------------------------------------------- #

@dataclass
class TextBlock:
    text: str
    type: str = "text"


@dataclass
class ToolUseBlock:
    id: str
    name: str
    input: dict
    type: str = "tool_use"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0


@dataclass
class LLMResponse:
    content: list  # list[TextBlock | ToolUseBlock]
    stop_reason: str  # "tool_use" | "end_turn"
    usage: Usage = field(default_factory=Usage)


# --------------------------------------------------------------------------- #
# Message format helpers                                                       #
# --------------------------------------------------------------------------- #

def _to_openai_messages(system_blocks: list[dict], messages: list[dict]) -> list[dict]:
    """Convert Anthropic-style system blocks + conversation history to
    OpenAI message format that Ollama accepts."""
    result: list[dict] = []

    system_text = "\n\n".join(
        b["text"] for b in system_blocks
        if b.get("type") == "text" and b.get("text")
    )
    if system_text:
        result.append({"role": "system", "content": system_text})

    for msg in messages:
        role = msg["role"]
        content = msg["content"]

        if role == "user":
            if isinstance(content, str):
                result.append({"role": "user", "content": content})
            elif isinstance(content, list):
                tool_results = [
                    c for c in content
                    if isinstance(c, dict) and c.get("type") == "tool_result"
                ]
                if tool_results:
                    for tr in tool_results:
                        result.append({
                            "role": "tool",
                            "tool_call_id": tr["tool_use_id"],
                            "content": tr.get("content", ""),
                        })
                else:
                    texts = " ".join(
                        c.get("text", "") for c in content if isinstance(c, dict)
                    )
                    result.append({"role": "user", "content": texts})

        elif role == "assistant":
            if isinstance(content, list):
                text_parts, tool_calls = [], []
                for block in content:
                    if isinstance(block, TextBlock):
                        text_parts.append(block.text)
                    elif isinstance(block, ToolUseBlock):
                        tool_calls.append({
                            "id": block.id,
                            "type": "function",
                            "function": {
                                "name": block.name,
                                "arguments": json.dumps(block.input),
                            },
                        })
                oai_msg: dict[str, Any] = {"role": "assistant"}
                if text_parts:
                    oai_msg["content"] = "\n".join(text_parts)
                if tool_calls:
                    oai_msg["tool_calls"] = tool_calls
                result.append(oai_msg)
            else:
                result.append({"role": "assistant", "content": str(content)})

    return result


def _anthropic_tool_to_openai(tool: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": tool.get("input_schema", {"type": "object", "properties": {}}),
        },
    }


# --------------------------------------------------------------------------- #
# Ollama client                                                                #
# --------------------------------------------------------------------------- #

class OllamaLLMClient:
    def __init__(self, base_url: str):
        from openai import OpenAI
        self._client = OpenAI(
            base_url=f"{base_url.rstrip('/')}/v1",
            api_key="ollama",  # Ollama ignores the key; the OpenAI client requires one
        )

    def create(
        self,
        *,
        model: str,
        max_tokens: int,
        system: list[dict] | None = None,
        tools: list[dict] | None = None,
        messages: list[dict],
    ) -> LLMResponse:
        oai_messages = _to_openai_messages(system or [], messages)
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": oai_messages,
        }
        if tools:
            kwargs["tools"] = [_anthropic_tool_to_openai(t) for t in tools]

        response = self._client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        msg = choice.message

        content: list[TextBlock | ToolUseBlock] = []
        if msg.content:
            content.append(TextBlock(text=msg.content))
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                args = {}
            content.append(ToolUseBlock(
                id=tc.id, name=tc.function.name, input=args
            ))

        return LLMResponse(
            content=content,
            stop_reason="tool_use" if msg.tool_calls else "end_turn",
            usage=Usage(
                input_tokens=response.usage.prompt_tokens if response.usage else 0,
                output_tokens=response.usage.completion_tokens if response.usage else 0,
            ),
        )


def build_llm_client(base_url: str) -> OllamaLLMClient:
    return OllamaLLMClient(base_url=base_url)
