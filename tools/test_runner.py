"""
tools/test_runner.py — detect language and run the appropriate test suite
inside the local workspace. Never calls git push or any network operation.

Standalone test:
    python -m tools.test_runner /path/to/repo main
"""
from __future__ import annotations

import subprocess
import sys
from collections import Counter
from pathlib import Path

# Extension → canonical language name
_EXT_MAP: dict[str, str] = {
    ".py":   "python",
    ".ts":   "typescript",
    ".tsx":  "typescript",
    ".js":   "javascript",
    ".jsx":  "javascript",
    ".go":   "go",
    ".java": "java",
    ".rb":   "ruby",
    ".rs":   "rust",
    ".cs":   "csharp",
    ".kt":   "kotlin",
    ".swift":"swift",
}

# Language → default test command. test_path is appended if provided.
_TEST_CMD: dict[str, list[str]] = {
    "python":     ["python", "-m", "pytest", "-v", "--tb=short"],
    "typescript": ["npm", "test", "--"],
    "javascript": ["npm", "test", "--"],
    "go":         ["go", "test", "-v", "./..."],
    "java":       ["mvn", "-q", "test"],
    "ruby":       ["bundle", "exec", "rspec"],
    "rust":       ["cargo", "test"],
    "csharp":     ["dotnet", "test"],
    "kotlin":     ["./gradlew", "test"],
    "swift":      ["swift", "test"],
}

# Fallback: look for config files that pin the language unambiguously
_CONFIG_LANG: list[tuple[str, str]] = [
    ("pom.xml",        "java"),
    ("build.gradle",   "java"),
    ("Cargo.toml",     "rust"),
    ("go.mod",         "go"),
    ("Gemfile",        "ruby"),
    ("*.csproj",       "csharp"),
    ("Package.swift",  "swift"),
]


def detect_language(workspace: Path) -> str:
    """Return the dominant language by file extension count.
    Config-file heuristics break ties when the count is close."""
    counts: Counter = Counter()
    for f in workspace.rglob("*"):
        if f.is_file() and not _is_hidden(f):
            lang = _EXT_MAP.get(f.suffix.lower())
            if lang:
                counts[lang] += 1

    # Config-file tie-breaker / override
    for pattern, lang in _CONFIG_LANG:
        if pattern.startswith("*"):
            if any(workspace.rglob(pattern)):
                counts[lang] += 100  # strong signal
        elif (workspace / pattern).exists():
            counts[lang] += 100

    return counts.most_common(1)[0][0] if counts else "unknown"


def run_tests(workspace: Path, branch: str, test_path: str = "") -> dict:
    """Checkout `branch`, detect language, execute tests, return result dict."""
    _git(workspace, "checkout", branch)

    lang = detect_language(workspace)
    base_cmd = _TEST_CMD.get(lang)

    if base_cmd is None:
        return {
            "passed": False,
            "language": lang,
            "output": f"No test runner configured for language '{lang}'.",
            "returncode": -1,
        }

    cmd = base_cmd + ([test_path] if test_path else [])

    try:
        proc = subprocess.run(
            cmd,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=180,
        )
        return {
            "passed": proc.returncode == 0,
            "language": lang,
            "output": (proc.stdout + "\n" + proc.stderr).strip(),
            "returncode": proc.returncode,
        }
    except subprocess.TimeoutExpired:
        return {
            "passed": False,
            "language": lang,
            "output": "Test run timed out after 180 s.",
            "returncode": -1,
        }
    except FileNotFoundError as exc:
        return {
            "passed": False,
            "language": lang,
            "output": f"Test runner not found: {exc}. Is it installed and on PATH?",
            "returncode": -1,
        }


def _is_hidden(path: Path) -> bool:
    return any(part.startswith(".") for part in path.parts)


def _git(workspace: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=workspace, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: python -m tools.test_runner <workspace> <branch> [test_path]", file=sys.stderr)
        sys.exit(1)
    ws = Path(sys.argv[1])
    br = sys.argv[2]
    tp = sys.argv[3] if len(sys.argv) > 3 else ""
    import json
    print(json.dumps(run_tests(ws, br, tp), indent=2))
