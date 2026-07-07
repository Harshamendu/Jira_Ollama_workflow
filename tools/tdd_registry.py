"""
tools/tdd_registry.py — tool schemas and dispatcher for the TDD agent.
Adds run_tests and finalize_tests on top of the standard read/write tools.
No create_branch or summarize_branch — the branch is owned by the
coding pipeline; the TDD agent only reads code, writes test files,
runs tests, and records the final outcome.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from tools.local_repo_client import LocalRepoClient
from tools.test_runner import run_tests as _run_tests

TDD_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_file",
        "description": "Read a file from the local repo on a given branch.",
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
        "description": "List files under a path in the local repo.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": ""},
                "branch": {"type": "string", "default": "main"},
            },
        },
    },
    {
        "name": "commit_file",
        "description": "Write new content to a file and commit it on the given branch.",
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
        "name": "run_tests",
        "description": (
            "Run the test suite on the given branch. Returns pass/fail status, "
            "the detected language, and full test output. Call this to confirm "
            "tests are RED after writing them, and to verify they go GREEN after "
            "the coding agent implements the code."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "branch": {"type": "string"},
                "test_path": {
                    "type": "string",
                    "description": "Optional path to a specific test file or directory.",
                    "default": "",
                },
            },
            "required": ["branch"],
        },
    },
    {
        "name": "finalize_tests",
        "description": (
            "Record the final test outcome and stop. Call this once all tests "
            "pass OR once you have exhausted your fix attempts. This is the "
            "LAST tool call — do not run more tests after finalizing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "branch": {"type": "string"},
                "all_passed": {"type": "boolean"},
                "summary": {
                    "type": "string",
                    "description": "One-paragraph description of what was tested and the outcome.",
                },
            },
            "required": ["branch", "all_passed", "summary"],
        },
    },
]


class TDDDispatcher:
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

        if tool_name == "commit_file":
            self.repo.commit_file(
                tool_input["branch"],
                tool_input["path"],
                tool_input["content"],
                tool_input["message"],
            )
            return f"committed {tool_input['path']} to {tool_input['branch']}"

        if tool_name == "run_tests":
            result = _run_tests(
                workspace=self.repo.workspace,
                branch=tool_input["branch"],
                test_path=tool_input.get("test_path", ""),
            )
            status = "PASSED" if result["passed"] else "FAILED"
            return (
                f"[{status}] language={result['language']} "
                f"exit={result['returncode']}\n\n{result['output']}"
            )

        if tool_name == "finalize_tests":
            slug = tool_input["branch"].replace("/", "_")
            out_file = Path(".tmp") / f"tdd_{slug}.md"
            out_file.parent.mkdir(exist_ok=True)
            status = "PASSED" if tool_input["all_passed"] else "FAILED"
            out_file.write_text(
                f"# TDD Result — {status}\n\n"
                f"**Branch:** `{tool_input['branch']}`\n\n"
                f"{tool_input['summary']}\n"
            )
            self.last_outcome = {
                "branch": tool_input["branch"],
                "all_passed": tool_input["all_passed"],
                "summary": tool_input["summary"],
                "result_file": str(out_file),
            }
            return f"TDD result ({status}) written to {out_file}"

        raise ValueError(f"Unknown TDD tool: {tool_name}")
