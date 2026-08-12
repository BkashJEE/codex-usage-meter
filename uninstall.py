#!/usr/bin/env python
"""Safely uninstall Codex Usage Meter from the active Hermes home."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

PLUGIN_ID = "codex-usage-meter"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
PLAIN_ROW_RE = re.compile(
    r"^(not enabled|enabled|disabled)\s+\S+\s+\S+\s+(\S+)\s*$",
    re.IGNORECASE,
)


def default_home() -> Path:
    explicit = (os.environ.get("HERMES_HOME") or "").strip()
    if explicit:
        return Path(explicit)
    if os.name == "nt" and (os.environ.get("LOCALAPPDATA") or "").strip():
        return Path(os.environ["LOCALAPPDATA"]) / "hermes"
    return Path.home() / ".hermes"


def plugin_status(listing: str) -> str | None:
    for raw_line in listing.splitlines():
        row = PLAIN_ROW_RE.fullmatch(ANSI_RE.sub("", raw_line).strip())
        if row and row.group(2).lower() == PLUGIN_ID:
            return row.group(1).lower()
    return None


def _run(command: list[str], home: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["HERMES_HOME"] = str(home)
    return subprocess.run(
        command,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )


def disable(home: Path, backend_exists: bool = True) -> dict[str, object]:
    hermes = shutil.which("hermes")
    if not hermes:
        raise RuntimeError("Hermes CLI was not found; installed code was left untouched")
    result = _run([hermes, "plugins", "disable", PLUGIN_ID], home)
    check = _run([hermes, "plugins", "list", "--plain", "--no-bundled"], home)
    status = plugin_status(f"{check.stdout}\n{check.stderr}") if check.returncode == 0 else None
    if status not in {"disabled", "not enabled"} and (backend_exists or status is not None):
        raise RuntimeError("Hermes did not confirm backend disablement; installed code was left untouched")
    return {
        "returncode": result.returncode,
        "status": status or "not installed",
        "message": (result.stdout or result.stderr).strip(),
    }


def uninstall(home: Path, copy_only: bool = False, purge: bool = False) -> dict[str, object]:
    home = home.resolve()
    desktop = home / "desktop-plugins" / PLUGIN_ID
    backend = home / "plugins" / PLUGIN_ID
    disabled = None if copy_only else disable(home, backend_exists=backend.exists())
    existing = [path for path in (desktop, backend) if path.exists()]
    backup = None
    if existing and not purge:
        stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        backup = home / "backups" / PLUGIN_ID / f"uninstall-{stamp}"
        backup.mkdir(parents=True, exist_ok=False)
        for path in existing:
            label = "desktop" if path == desktop else "backend"
            shutil.copytree(path, backup / label)
    try:
        for path in existing:
            shutil.rmtree(path)
    except Exception as exc:
        if purge or backup is None:
            raise
        try:
            for path in existing:
                label = "desktop" if path == desktop else "backend"
                if path.exists():
                    shutil.rmtree(path)
                shutil.copytree(backup / label, path)
        except Exception as rollback_exc:
            preserved = backup.relative_to(home).as_posix()
            raise RuntimeError(
                f"Uninstall failed and rollback failed; preserved backup: {preserved}"
            ) from rollback_exc
        raise RuntimeError("Uninstall failed; installed files were restored") from exc
    return {
        "plugin": PLUGIN_ID,
        "backend": disabled,
        "removed": len(existing),
        "purged": purge,
        "backup": backup.relative_to(home).as_posix() if backup else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Uninstall Codex Usage Meter")
    parser.add_argument("--home", type=Path, default=default_home())
    parser.add_argument("--copy-only", action="store_true", help="Skip Hermes enable-state changes (tests only)")
    parser.add_argument("--purge", action="store_true", help="Delete without creating a safety backup")
    args = parser.parse_args()
    try:
        result = uninstall(args.home, args.copy_only, args.purge)
    except Exception as exc:
        print(f"UNINSTALL BLOCKED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    print("Uninstalled. Restart Hermes Desktop once if it was open.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
