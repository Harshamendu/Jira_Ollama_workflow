"""
tools/jira_tools.py — writes back to Jira. Comment-only: the agent tells
the human what it did and links the PR, it never transitions the ticket
or reassigns it. Keep humans in control of workflow state.
"""
from __future__ import annotations

from dataclasses import dataclass

import requests


@dataclass
class JiraClient:
    base_url: str
    email: str
    api_token: str

    def _auth(self) -> tuple[str, str]:
        return (self.email, self.api_token)

    def add_comment(self, issue_key: str, comment_text: str) -> None:
        url = f"{self.base_url}/rest/api/3/issue/{issue_key}/comment"
        body = {
            "body": {
                "type": "doc",
                "version": 1,
                "content": [
                    {
                        "type": "paragraph",
                        "content": [{"type": "text", "text": comment_text}],
                    }
                ],
            }
        }
        resp = requests.post(url, auth=self._auth(), json=body, timeout=15)
        resp.raise_for_status()
