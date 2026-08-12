#!/usr/bin/env python
"""Build or verify the deterministic public release manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release-manifest.json"
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist"}
SKIP_FILES = {"release-manifest.json"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def public_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if not path.is_file() or any(part in SKIP_DIRS for part in relative.parts):
            continue
        if path.name in SKIP_FILES or path.suffix in {".pyc", ".pyo"}:
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(ROOT).as_posix())


def build() -> dict[str, object]:
    version = json.loads((ROOT / "backend" / "dashboard" / "manifest.json").read_text(encoding="utf-8"))["version"]
    return {
        "schema": 1,
        "plugin": "codex-usage-meter",
        "version": version,
        "compatibility": {
            "hermes_tested": ["0.20.0"],
            "codex_minimum": "0.130.0",
            "codex_tested": ["0.147.0"],
        },
        "codex_protocol_features": [
            "initialize",
            "account/rateLimits/read",
            "account/usage/read",
        ],
        "files": [
            {
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
            for path in public_files()
        ],
    }


def serialized() -> str:
    return json.dumps(build(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = serialized()
    if args.write:
        with OUTPUT.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(expected)
        print(f"WROTE {OUTPUT.name}")
        return 0
    if args.check:
        try:
            current = OUTPUT.read_text(encoding="utf-8")
        except OSError:
            current = ""
        if current != expected:
            print("RELEASE MANIFEST IS STALE", file=sys.stderr)
            return 1
        print(f"RELEASE MANIFEST VERIFIED ({len(build()['files'])} files)")
        return 0
    parser.error("choose --write or --check")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
