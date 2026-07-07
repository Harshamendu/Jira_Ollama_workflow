"""
config.py — reads .env into a frozen Settings object. Ollama + local git
only. No Jira credentials, no Bitbucket tokens.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    agent_model: str
    max_agent_turns: int
    dependency_map_path: Path
    workflow_path: Path
    local_workspace_path: str


def load_settings() -> Settings:
    workspace = os.environ.get("LOCAL_WORKSPACE_PATH", "")
    if not workspace:
        raise RuntimeError(
            "LOCAL_WORKSPACE_PATH must be set — point it at the local git repo "
            "the agent should read and write."
        )

    return Settings(
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
        agent_model=os.environ.get("AGENT_MODEL", "llama3.2"),
        max_agent_turns=int(os.environ.get("MAX_AGENT_TURNS", "12")),
        dependency_map_path=Path(
            os.environ.get("DEPENDENCY_MAP_PATH", "tools/data_dependency_map.json")
        ),
        workflow_path=Path(
            os.environ.get("WORKFLOW_PATH", "workflows/jira_ticket_to_local_branch.md")
        ),
        local_workspace_path=workspace,
    )
