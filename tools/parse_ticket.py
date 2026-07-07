"""
tools/parse_ticket.py — deterministic tool: turns the raw Jira trigger
payload into a structured, section-parsed ticket. No AI calls, no
orchestration decisions — just text parsing, which is why it's a tool
and not something the agent reasons through itself.

Runnable standalone for testing:
    python -m tools.parse_ticket mock_payloads/pay_123.json
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass

# Sections we expect in the Jira description, in whatever order Jira gives
# them. Matched case-insensitively against a line that's basically just
# the header (optionally bold/markdown-ish, optionally followed by ':').
_SECTION_ALIASES = {
    "context": "context",
    "background": "context",
    "acceptance criteria": "acceptance_criteria",
    "ac": "acceptance_criteria",
    "implementation notes": "implementation_notes",
    "implementation": "implementation_notes",
    "testing notes": "testing_notes",
    "testing": "testing_notes",
    "test plan": "testing_notes",
}

_HEADER_RE = re.compile(
    r"^\s*[*_#>-]*\s*({})\s*[:\-]?\s*[*_]*\s*$".format(
        "|".join(re.escape(k) for k in _SECTION_ALIASES)
    ),
    re.IGNORECASE,
)


@dataclass
class ParsedTicket:
    issue_key: str
    project_key: str
    issue_type: str
    labels: list[str]
    summary: str
    context: str
    acceptance_criteria: str
    implementation_notes: str
    testing_notes: str
    raw_description: str

    def is_ai_eligible(self) -> bool:
        """Gate: only act on tickets explicitly opted in. Cheapest tokens
        are the ones never spent — filter here before any model call."""
        return "ai-eligible" in [l.lower() for l in self.labels]


def parse_description(description: str) -> dict[str, str]:
    """Split a Jira description into named sections. Falls back to putting
    everything in 'context' if no headers are found, so the agent still
    gets the raw text rather than nothing."""
    sections: dict[str, list[str]] = {v: [] for v in set(_SECTION_ALIASES.values())}
    current = "context"
    found_any_header = False

    for line in description.splitlines():
        match = _HEADER_RE.match(line)
        if match:
            current = _SECTION_ALIASES[match.group(1).lower()]
            found_any_header = True
            continue
        sections[current].append(line)

    if not found_any_header:
        sections["context"] = description.splitlines()

    return {k: "\n".join(v).strip() for k, v in sections.items()}


def parse_jira_payload(payload: dict) -> ParsedTicket:
    """
    Expects a Jira automation webhook body shaped roughly like:
    {
      "issue": {
        "key": "PAY-123",
        "fields": {
          "project": {"key": "PAY"},
          "issuetype": {"name": "Story"},
          "labels": ["ai-eligible"],
          "summary": "...",
          "description": "Context:\\n...\\nAcceptance Criteria:\\n..."
        }
      }
    }
    Adjust the field paths here if your automation sends a different shape —
    this function is the single seam that knows Jira's payload structure.
    """
    issue = payload["issue"]
    fields = issue["fields"]
    description = fields.get("description") or ""
    sections = parse_description(description)

    return ParsedTicket(
        issue_key=issue["key"],
        project_key=fields["project"]["key"],
        issue_type=fields.get("issuetype", {}).get("name", "Unknown"),
        labels=fields.get("labels", []),
        summary=fields.get("summary", ""),
        context=sections["context"],
        acceptance_criteria=sections["acceptance_criteria"],
        implementation_notes=sections["implementation_notes"],
        testing_notes=sections["testing_notes"],
        raw_description=description,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -m tools.parse_ticket <payload.json>", file=sys.stderr)
        sys.exit(1)
    payload = json.loads(open(sys.argv[1]).read())
    ticket = parse_jira_payload(payload)
    print(json.dumps(ticket.__dict__, indent=2))
