"""
tools/local_repo_client.py — all repo operations run against a local git
checkout. Never calls git push, git fetch, or git pull. The agent reads
files, creates branches, and commits changes entirely within the local
working tree. "Summarize branch" writes a markdown file to .tmp/ as a
human-readable record of what the agent did.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


class LocalRepoClient:
    def __init__(self, workspace_path: str):
        self.workspace = Path(workspace_path).expanduser().resolve()
        if not self.workspace.is_dir():
            raise ValueError(f"LOCAL_WORKSPACE_PATH does not exist: {self.workspace}")

    # ------------------------------------------------------------------ #
    # Read                                                                 #
    # ------------------------------------------------------------------ #

    def get_file(self, path: str, branch: str = "main") -> str | None:
        self._git("checkout", branch)
        full = self.workspace / path
        return full.read_text() if full.exists() else None

    def list_directory(self, path: str = "", branch: str = "main") -> list[str]:
        self._git("checkout", branch)
        target = self.workspace / path if path else self.workspace
        if not target.is_dir():
            return []
        return sorted(str(p.relative_to(self.workspace)) for p in target.iterdir())

    # ------------------------------------------------------------------ #
    # Write                                                                #
    # ------------------------------------------------------------------ #

    def create_branch(self, branch_name: str, from_branch: str = "main") -> None:
        self._git("checkout", from_branch)
        self._git("checkout", "-b", branch_name)

    def commit_file(self, branch: str, path: str, content: str, message: str) -> None:
        self._git("checkout", branch)
        full = self.workspace / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content)
        self._git("add", path)
        self._git("commit", "-m", message)

    def summarize_branch(
        self,
        source_branch: str,
        title: str,
        description: str,
        base_branch: str = "main",
    ) -> dict:
        """Write a local markdown summary of the branch. No push, no remote."""
        slug = source_branch.replace("/", "_")
        summary_file = Path(".tmp") / f"branch_{slug}.md"
        summary_file.parent.mkdir(exist_ok=True)
        summary_file.write_text(
            f"# {title}\n\n"
            f"**Branch:** `{source_branch}` (base: `{base_branch}`)\n\n"
            f"{description}\n"
        )
        return {
            "branch": source_branch,
            "summary_file": str(summary_file),
            "title": title,
        }

    # ------------------------------------------------------------------ #
    # Internal                                                             #
    # ------------------------------------------------------------------ #

    def _git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=self.workspace,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
