#!/usr/bin/env python
"""Fail when a release tree contains private or generated local artifacts."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules", "dist"}
BLOCKED_SUFFIXES = {
    ".sqlite", ".sqlite3", ".db", ".log", ".bak", ".tmp", ".zip",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".avi",
}
BLOCKED_NAMES = {"install-manifest.json", ".env", ".env.local", "auth.json"}
TEXT_SUFFIXES = {
    "", ".py", ".js", ".json", ".yaml", ".yml", ".md", ".txt", ".toml",
    ".sh", ".ps1", ".cmd", ".gitignore",
}
PATTERNS = {
    "Windows user path": re.compile(r"(?i)[A-Z]:[\\/]+Users[\\/]+[^<>\\/\s]+[\\/]"),
    "macOS user path": re.compile(r"/Users/[^<>/\s]+/"),
    "Linux user path": re.compile(r"/home/[^<>/\s]+/"),
    "Hermes attachment path": re.compile(r"(?i)hermes[\\/]+attachments[\\/]"),
    "temporary visual fixture": re.compile("TEMP" + "_VISUAL_QA_FORCE_OPEN"),
    "private key": re.compile("BEGIN " + r"(?:RSA |EC |OPENSSH )?PRIVATE KEY"),
    "GitHub token": re.compile(r"\bgh[opsu]_[A-Za-z0-9]{30,}\b"),
    "OpenAI secret": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "literal credential assignment": re.compile(
        r"(?i)(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)"
        r"\s*[:=]\s*['\"][A-Za-z0-9_./+=-]{16,}['\"]"
    ),
}


def files() -> list[Path]:
    return [
        path
        for path in ROOT.rglob("*")
        if path.is_file() and not any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts)
    ]


def audit() -> list[str]:
    problems: list[str] = []
    for path in files():
        relative = path.relative_to(ROOT).as_posix()
        if path.name in BLOCKED_NAMES or path.suffix.lower() in BLOCKED_SUFFIXES:
            problems.append(f"blocked artifact: {relative}")
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            problems.append(f"unreviewed file type: {relative}")
            continue
        if relative == "scripts/privacy_audit.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(f"non-text content: {relative}")
            continue
        for label, pattern in PATTERNS.items():
            if pattern.search(text):
                problems.append(f"{label}: {relative}")
    return sorted(set(problems))


def main() -> int:
    problems = audit()
    if problems:
        print("PRIVACY AUDIT FAILED")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print(f"PRIVACY AUDIT PASSED ({len(files())} files inspected)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
