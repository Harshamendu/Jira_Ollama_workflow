"""
main.py — HTTP endpoint and CLI runner.

Pipeline for each ticket (sequential on the branch, parallelisable across tickets):

  Phase 1 — TDD write   : TDD agent explores repo, writes failing tests, commits them.
  Phase 2 — Code        : Coding agent reads the tests + ticket, implements code to pass them.
  Phase 3 — TDD verify  : TDD agent runs tests, fixes implementation if needed, finalizes.

POST a task payload to /webhook/jira or pass a JSON file on the CLI.
No Jira connection required.

CLI usage:
    python main.py mock_payloads/pay_123.json
"""
from __future__ import annotations

import json
import logging
import re
import sys

from fastapi import BackgroundTasks, FastAPI, Request

from agent_runtime import Agent, build_context_blocks, load_workflow
from config import load_settings
from llm_client import build_llm_client
from tools import dependency_map
from tools.local_repo_client import LocalRepoClient
from tools.parse_ticket import parse_jira_payload
from tools.registry import TOOL_SCHEMAS, ToolDispatcher
from tools.tdd_registry import TDD_TOOL_SCHEMAS, TDDDispatcher

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")

app = FastAPI(title="Local Workflow Agent — Ollama + TDD edition")
settings = load_settings()
llm = build_llm_client(settings.ollama_base_url)

log.info(
    "Ollama base_url=%s  agent=%s  workspace=%s",
    settings.ollama_base_url,
    settings.agent_model,
    settings.local_workspace_path,
)


# --------------------------------------------------------------------------- #
# HTTP endpoints                                                               #
# --------------------------------------------------------------------------- #

@app.post("/webhook/jira")
async def jira_webhook(request: Request, background_tasks: BackgroundTasks):
    """Accept a task payload and run the full pipeline in the background.
    POST the same JSON shape as mock_payloads/pay_123.json."""
    payload = await request.json()
    background_tasks.add_task(process_ticket, payload)
    return {"accepted": True}


@app.get("/health")
def healthz():
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Pipeline                                                                     #
# --------------------------------------------------------------------------- #

def process_ticket(payload: dict) -> None:
    ticket = parse_jira_payload(payload)
    dep_ctx = dependency_map.context_for(ticket.project_key, settings.dependency_map_path)
    context_blocks = build_context_blocks(dep_ctx)

    # Create the shared branch once — both agents work on it.
    branch = _make_branch_name(ticket.issue_key)
    repo = LocalRepoClient(settings.local_workspace_path)
    repo.create_branch(branch, from_branch="main")
    log.info("%s — branch '%s' created", ticket.issue_key, branch)

    try:
        # Phase 1: TDD agent writes failing tests
        _run_tdd_write(ticket, branch, context_blocks)

        # Phase 2: Coding agent implements to pass the tests
        _run_coding(ticket, branch, context_blocks)

        # Phase 3: TDD agent verifies, fixes implementation if needed
        _run_tdd_verify(ticket, branch, context_blocks)

    except Exception:
        log.exception("%s pipeline failed", ticket.issue_key)


def _run_tdd_write(ticket, branch: str, context_blocks: list[dict]) -> None:
    tdd_workflow = load_workflow(settings.workflow_path.parent / "tdd_unit_tests.md")
    dispatcher = TDDDispatcher(LocalRepoClient(settings.local_workspace_path))

    prompt = (
        f"## Phase 1 — Write Tests\n\n"
        f"Ticket {ticket.issue_key}: {ticket.summary}\n\n"
        f"Context:\n{ticket.context}\n\n"
        f"Acceptance criteria:\n{ticket.acceptance_criteria}\n\n"
        f"Testing notes:\n{ticket.testing_notes}\n\n"
        f"Branch (already created): `{branch}`\n\n"
        "Your job now: explore the repo, write unit tests that cover every "
        "acceptance criterion, commit them to the branch, run the tests to "
        "confirm they are RED (failing), then stop. Do NOT write any "
        "implementation code."
    )

    agent = Agent(
        client=llm,
        model=settings.agent_model,
        max_turns=settings.max_agent_turns,
        dispatcher=dispatcher,
        tool_schemas=TDD_TOOL_SCHEMAS,
    )
    result = agent.run(prompt, context_blocks, tdd_workflow)
    log.info(
        "%s TDD-write done: turns=%d in=%d out=%d",
        ticket.issue_key, result.turns_used, result.input_tokens, result.output_tokens,
    )


def _run_coding(ticket, branch: str, context_blocks: list[dict]) -> None:
    coding_workflow = load_workflow(settings.workflow_path)
    dispatcher = ToolDispatcher(LocalRepoClient(settings.local_workspace_path))

    prompt = (
        f"Ticket {ticket.issue_key}: {ticket.summary}\n\n"
        f"Context:\n{ticket.context}\n\n"
        f"Acceptance criteria:\n{ticket.acceptance_criteria}\n\n"
        f"Implementation notes:\n{ticket.implementation_notes}\n\n"
        f"Branch (already created, tests already committed): `{branch}`\n\n"
        "The TDD agent has already written unit tests on this branch. "
        "Your job: read those tests to understand the expected interface, "
        "then implement the production code that makes them pass. "
        "Commit your changes to the same branch, then call summarize_branch."
    )

    agent = Agent(
        client=llm,
        model=settings.agent_model,
        max_turns=settings.max_agent_turns,
        dispatcher=dispatcher,
        tool_schemas=TOOL_SCHEMAS,
    )
    result = agent.run(prompt, context_blocks, coding_workflow)
    log.info(
        "%s coding done: turns=%d in=%d out=%d",
        ticket.issue_key, result.turns_used, result.input_tokens, result.output_tokens,
    )
    if result.outcome:
        log.info("%s coding summary: %s", ticket.issue_key, result.outcome.get("summary_file"))


def _run_tdd_verify(ticket, branch: str, context_blocks: list[dict]) -> None:
    tdd_workflow = load_workflow(settings.workflow_path.parent / "tdd_unit_tests.md")
    dispatcher = TDDDispatcher(LocalRepoClient(settings.local_workspace_path))

    prompt = (
        f"## Phase 2 — Verify and Fix\n\n"
        f"Ticket {ticket.issue_key}: {ticket.summary}\n\n"
        f"Acceptance criteria:\n{ticket.acceptance_criteria}\n\n"
        f"Branch: `{branch}`\n\n"
        "The coding agent has finished implementing. Run the test suite. "
        "If all tests pass, finalize. If any fail, diagnose the failure, "
        "fix the implementation (never the tests), and rerun. "
        "Keep iterating until all tests pass or your turn budget runs out."
    )

    agent = Agent(
        client=llm,
        model=settings.agent_model,
        max_turns=settings.max_agent_turns,
        dispatcher=dispatcher,
        tool_schemas=TDD_TOOL_SCHEMAS,
    )
    result = agent.run(prompt, context_blocks, tdd_workflow)
    log.info(
        "%s TDD-verify done: turns=%d in=%d out=%d",
        ticket.issue_key, result.turns_used, result.input_tokens, result.output_tokens,
    )
    if result.outcome:
        status = "PASSED" if result.outcome.get("all_passed") else "FAILED"
        log.info(
            "%s tests %s — result: %s",
            ticket.issue_key, status, result.outcome.get("result_file"),
        )
    else:
        log.warning("%s TDD-verify produced no finalize_tests call", ticket.issue_key)


# --------------------------------------------------------------------------- #
# Helpers                                                                      #
# --------------------------------------------------------------------------- #

def _make_branch_name(issue_key: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", issue_key.lower()).strip("-")
    return f"agent/{slug}"


# --------------------------------------------------------------------------- #
# CLI entrypoint                                                               #
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python main.py <payload.json>", file=sys.stderr)
        sys.exit(1)

    raw = json.loads(open(sys.argv[1]).read())
    process_ticket(raw)
