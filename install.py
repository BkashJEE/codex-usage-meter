#!/usr/bin/env python
"""Install and verify Codex Usage Meter in the active Hermes home."""
from __future__ import annotations

import argparse
import hashlib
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
VERSION = "0.2.1"
MIN_CODEX_VERSION = (0, 130, 0)
ROOT = Path(__file__).resolve().parent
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


def _run(command: list[str], home: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if home is not None:
        env["HERMES_HOME"] = str(home)
    return subprocess.run(
        command,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )


def _codex_executable() -> str | None:
    direct = shutil.which("codex") or shutil.which("codex.exe")
    if direct:
        return direct
    if os.name == "nt" and (os.environ.get("APPDATA") or "").strip():
        candidate = (
            Path(os.environ["APPDATA"])
            / "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64"
            / "vendor/x86_64-pc-windows-msvc/bin/codex.exe"
        )
        if candidate.is_file():
            return str(candidate)
    return None


def _parse_version(text: str) -> tuple[int, int, int] | None:
    match = re.search(r"(?<!\d)(\d+)\.(\d+)\.(\d+)(?!\d)", text)
    return tuple(int(part) for part in match.groups()) if match else None


def preflight(home: Path) -> dict[str, str]:
    hermes = shutil.which("hermes")
    if not hermes:
        raise RuntimeError("Hermes CLI was not found on PATH")
    hermes_check = _run([hermes, "--version"], home)
    if hermes_check.returncode != 0:
        raise RuntimeError("Hermes CLI could not be started")

    codex = _codex_executable()
    if not codex:
        raise RuntimeError("Codex CLI was not found; install @openai/codex and run codex login")
    codex_check = _run([codex, "--version"])
    codex_text = f"{codex_check.stdout}\n{codex_check.stderr}".strip()
    codex_version = _parse_version(codex_text)
    if codex_check.returncode != 0 or codex_version is None:
        raise RuntimeError("Codex CLI version could not be verified")
    if codex_version < MIN_CODEX_VERSION:
        minimum = ".".join(str(part) for part in MIN_CODEX_VERSION)
        raise RuntimeError(f"Codex CLI {minimum} or newer is required")
    return {
        "hermes": (hermes_check.stdout or hermes_check.stderr).strip(),
        "codex": codex_text,
    }


def _inventory_status(hermes: str, home: Path) -> str | None:
    result = _run([hermes, "plugins", "list", "--plain", "--no-bundled"], home)
    if result.returncode != 0:
        return None
    return plugin_status(f"{result.stdout}\n{result.stderr}")


def _enable_backend(hermes: str, home: Path) -> dict[str, object]:
    before = _inventory_status(hermes, home)
    if before == "enabled":
        return {"returncode": 0, "status": "enabled", "message": "already enabled"}
    result = _run(
        [hermes, "plugins", "enable", PLUGIN_ID, "--no-allow-tool-override"],
        home,
    )
    after = _inventory_status(hermes, home)
    if after != "enabled":
        raise RuntimeError("Hermes did not confirm that the backend plugin is enabled")
    return {
        "returncode": result.returncode,
        "status": after,
        "message": (result.stdout or result.stderr).strip(),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _installed_files(desktop: Path, backend: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for prefix, root in (("desktop", desktop), ("backend", backend)):
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.name != "install-manifest.json":
                rows.append(
                    {
                        "path": f"{prefix}/{path.relative_to(root).as_posix()}",
                        "bytes": path.stat().st_size,
                        "sha256": _sha256(path),
                    }
                )
    return rows


def _restore(existing: list[Path], desktop: Path, backend: Path, backup: Path | None) -> None:
    for path in (desktop, backend):
        if path.exists():
            shutil.rmtree(path)
    if backup is None:
        return
    for path in existing:
        label = "desktop" if path == desktop else "backend"
        shutil.copytree(backup / label, path)


def install(home: Path, copy_only: bool = False) -> dict[str, object]:
    home = home.resolve()
    dependencies = {} if copy_only else preflight(home)
    hermes = shutil.which("hermes") if not copy_only else None
    desktop = home / "desktop-plugins" / PLUGIN_ID
    backend = home / "plugins" / PLUGIN_ID
    previous_status = _inventory_status(hermes, home) if hermes else None
    existing = [path for path in (desktop, backend) if path.exists()]
    backup = None
    if existing:
        stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
        backup = home / "backups" / PLUGIN_ID / stamp
        backup.mkdir(parents=True, exist_ok=False)
        for path in existing:
            label = "desktop" if path == desktop else "backend"
            shutil.copytree(path, backup / label)

    enabled = None
    try:
        for path in (desktop, backend):
            if path.exists():
                shutil.rmtree(path)
        desktop.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "plugin.js", desktop / "plugin.js")
        shutil.copytree(
            ROOT / "backend",
            backend,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "install-manifest.json"),
        )
        if hermes:
            enabled = _enable_backend(hermes, home)
        backup_relative = backup.relative_to(home).as_posix() if backup else None
        manifest = {
            "plugin": PLUGIN_ID,
            "version": VERSION,
            "dependencies": dependencies,
            "backend": enabled,
            "backup": backup_relative,
            "files": _installed_files(desktop, backend),
        }
        (backend / "install-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )
        return manifest
    except Exception as exc:
        if hermes:
            _run([hermes, "plugins", "disable", PLUGIN_ID], home)
        try:
            _restore(existing, desktop, backend, backup)
            if hermes and previous_status == "enabled":
                _enable_backend(hermes, home)
        except Exception as rollback_exc:
            preserved = backup.relative_to(home).as_posix() if backup else "none"
            raise RuntimeError(
                f"Install failed and rollback failed; preserved backup: {preserved}"
            ) from rollback_exc
        raise RuntimeError("Install failed; previous files were restored") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Codex Usage Meter for Hermes Desktop")
    parser.add_argument("--home", type=Path, default=default_home())
    parser.add_argument(
        "--copy-only",
        action="store_true",
        help="Copy files without checking dependencies or changing plugin enablement (tests only)",
    )
    args = parser.parse_args()
    try:
        result = install(args.home, args.copy_only)
    except Exception as exc:
        print(f"INSTALL BLOCKED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    print("Installed. Restart Hermes Desktop once; the meter then starts automatically.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())