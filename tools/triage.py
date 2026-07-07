"""
tools/triage.py — ask a cheap local model whether a ticket is concrete
enough to act on before the agent model runs. Keeps expensive turns from
being wasted on vague or out-of-scope tickets.

Standalone test:
    python -m tools.triage mock_payloads/pay_123.json
"""
from __future__ import annotations

import json
import sys
from typing import Any


def triage_ticket(
    client: Any,  # OllamaLLMClient
    model: str,
    summary: str,
    context: str,
    acceptance_criteria: str,
) -> dict:
    prompt = (
        "Decide if this Jira ticket describes a concrete, scoped code "
        "change a coding agent could attempt. Reply with ONLY compact "
        'JSON: {"actionable": true|false, "reason": "<one sentence>"}.\n\n'
        f"Summary: {summary}\n"
        f"Context: {context}\n"
        f"Acceptance criteria: {acceptance_criteria}\n"
    )
    response = client.create(
        model=model,
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(b.text for b in response.content if b.type == "text")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"actionable": False, "reason": f"triage response unparseable: {text!r}"}


if __name__ == "__main__":
    import os

    if len(sys.argv) != 2:
        print("usage: python -m tools.triage <payload.json>", file=sys.stderr)
        sys.exit(1)

    from llm_client import build_llm_client
    from tools.parse_ticket import parse_jira_payload

    payload = json.loads(open(sys.argv[1]).read())
    ticket = parse_jira_payload(payload)

    client = build_llm_client(os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"))
    model = os.environ.get("TRIAGE_MODEL", "llama3.2")
    result = triage_ticket(client, model, ticket.summary, ticket.context, ticket.acceptance_criteria)
    print(json.dumps(result, indent=2))
