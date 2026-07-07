"""
tools/registry.py — tool schemas handed to the model, and the dispatcher
that executes them. This IS the permission boundary: if a capability
isn't defined here, the agent cannot do it.

Note: there is no push, fetch, or merge tool. The agent's job ends at
calling summarize_branch; a human reviews and merges locally.
"""
from __future__ import annotations

from typing import Any

from tools.local_repo_client import LocalRepoClient

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_file",
        "description": "Read a file's contents from the local repo at a given branch.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "branch": {"type": "string", "default": "main"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "list_directory",
        "description": "List files under a directory path in the local repo.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": ""},
                "branch": {"type": "string", "default": "main"},
            },
        },
    },
    {
        "name": "create_branch",
        "description": "Create a new local branch from a base branch. No remote interaction.",
        "input_schema": {
            "type": "object",
            "properties": {
                "branch_name": {"type": "string"},
                "from_branch": {"type": "string", "default": "main"},
            },
            "required": ["branch_name"],
        },
    },
    {
        "name": "commit_file",
        "description": "Write new content to a file and commit it on the given local branch.",
        "input_schema": {
            "type": "object",
            "properties": {
                "branch": {"type": "string"},
                "path": {"type": "string"},
                "content": {"type": "string"},
                "message": {"type": "string"},
            },
            "required": ["branch", "path", "content", "message"],
        },
    },
    {
        "name": "summarize_branch",
        "description": (
            "Finalize the work: write a human-readable summary of the branch to .tmp/ "
            "so the developer knows what to review. This is the LAST step — call it "
            "once all commits are done. There is no push or merge tool."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "source_branch": {"type": "string"},
                "title": {"type": "string"},
                "description": {"type": "string"},
                "base_branch": {"type": "string", "default": "main"},
            },
            "required": ["source_branch", "title", "description"],
        },
    },
]


class ToolDispatcher:
    def __init__(self, repo_client: LocalRepoClient):
        self.repo = repo_client
        self.last_outcome: dict | None = None

    def dispatch(self, tool_name: str, tool_input: dict) -> Any:
        if tool_name == "get_file":
            result = self.repo.get_file(
                tool_input["path"], tool_input.get("branch", "main")
            )
            return result if result is not None else "(file not found)"

        if tool_name == "list_directory":
            return self.repo.list_directory(
                tool_input.get("path", ""), tool_input.get("branch", "main")
            )

        if tool_name == "create_branch":
            self.repo.create_branch(
                tool_input["branch_name"], tool_input.get("from_branch", "main")
            )
            return f"branch '{tool_input['branch_name']}' created locally"

        if tool_name == "commit_file":
            self.repo.commit_file(
                tool_input["branch"],
                tool_input["path"],
                tool_input["content"],
                tool_input["message"],
            )
            return f"committed {tool_input['path']} to {tool_input['branch']}"

        if tool_name == "summarize_branch":
            result = self.repo.summarize_branch(
                tool_input["source_branch"],
                tool_input["title"],
                tool_input["description"],
                tool_input.get("base_branch", "main"),
            )
            self.last_outcome = result
            return f"summary written to {result['summary_file']}"

        raise ValueError(f"Unknown tool: {tool_name}")
