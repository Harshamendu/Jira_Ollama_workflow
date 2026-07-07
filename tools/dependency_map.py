"""
tools/dependency_map.py — deterministic tool: loads the project
dependency map and returns a narrow, one-hop slice for a given project.
Never returns the whole graph — that's the deliberate anti-context-rot
boundary discussed for the multi-repo/monorepo question.

Runnable standalone for testing:
    python -m tools.dependency_map PAY
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_MAP_PATH = Path(__file__).parent / "data_dependency_map.json"


def load_map(path: Path = DEFAULT_MAP_PATH) -> dict[str, Any]:
    return json.loads(path.read_text())


def context_for(project_key: str, path: Path = DEFAULT_MAP_PATH) -> dict[str, Any]:
    data = load_map(path)
    entry = data.get(project_key)
    if entry is None:
        return {}
    return {
        "project": project_key,
        "repo": entry.get("repo"),
        "language": entry.get("language"),
        "owner_team": entry.get("owner_team"),
        "depends_on": entry.get("depends_on", []),
        "consumed_by": entry.get("consumed_by", []),
    }


def repo_for(project_key: str, path: Path = DEFAULT_MAP_PATH) -> str | None:
    data = load_map(path)
    entry = data.get(project_key)
    return entry.get("repo") if entry else None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -m tools.dependency_map <PROJECT_KEY>", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(context_for(sys.argv[1]), indent=2))
