#!/usr/bin/env python
"""Install and verify Codex Usage Meter in one selected Hermes home."""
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
RELEASE_MANIFEST = ROOT / "release-manifest.json"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
PLAIN_ROW_RE = re.compile(
    r"^(not enabled|enabled|disabled)\s+\S+\s+\S+\s+(\S+)\s*$",
    re.IGNORECASE,
)
SAFE_ENV_KEYS = {
    "APPDATA",
    "COMSPEC",
    "HOME",
    "HOMEDRIVE",
    "HOMEPATH",
    "LOCALAPPDATA",
    "PATH",
    "PATHEXT",
    "SYSTEMDRIVE",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "USERPROFILE",
    "WINDIR",
}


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


def _subprocess_env(home: Path | None = None) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key.upper() in SAFE_ENV_KEYS}
    if home is not None:
        env["HERMES_HOME"] = str(home)
    return env


def _run(command: list[str], home: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        env=_subprocess_env(home),
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )


def _codex_executable() -> str | None:
    direct = shutil.which("codex") or shutil.which("codex.exe")
    if direct:
        return str(Path(direct).resolve())
    if os.name == "nt" and (os.environ.get("APPDATA") or "").strip():
        candidate = (
            Path(os.environ["APPDATA"])
            / "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64"
            / "vendor/x86_64-pc-windows-msvc/bin/codex.exe"
        )
        if candidate.is_file():
            return str(candidate.resolve())
    return None


def _parse_version(text: str) -> tuple[int, int, int] | None:
    match = re.search(r"(?<!\d)(\d+)\.(\d+)\.(\d+)(?!\d)", text)
    return tuple(int(part) for part in match.groups()) if match else None


def _version_text(version: tuple[int, int, int]) -> str:
    return ".".join(str(part) for part in version)


def preflight(home: Path) -> dict[str, str]:
    hermes = shutil.which("hermes")
    if not hermes:
        raise RuntimeError("Hermes CLI was not found on PATH")
    hermes = str(Path(hermes).resolve())
    hermes_check = _run([hermes, "--version"], home)
    hermes_version = _parse_version(f"{hermes_check.stdout}\n{hermes_check.stderr}")
    if hermes_check.returncode != 0 or hermes_version is None:
        raise RuntimeError("Hermes CLI version could not be verified")

    codex = _codex_executable()
    if not codex:
        raise RuntimeError("Codex CLI was not found; install @openai/codex and run codex login")
    codex_check = _run([codex, "--version"])
    codex_version = _parse_version(f"{codex_check.stdout}\n{codex_check.stderr}")
    if codex_check.returncode != 0 or codex_version is None:
        raise RuntimeError("Codex CLI version could not be verified")
    if codex_version < MIN_CODEX_VERSION:
        raise RuntimeError(f"Codex CLI {_version_text(MIN_CODEX_VERSION)} or newer is required")
    return {"hermes": _version_text(hermes_version), "codex": _version_text(codex_version)}


def _inventory_status(hermes: str, home: Path) -> str | None:
    result = _run([hermes, "plugins", "list", "--plain", "--no-bundled"], home)
    if result.returncode != 0:
        return None
    return plugin_status(f"{result.stdout}\n{result.stderr}")


def _enable_backend(hermes: str, home: Path) -> dict[str, object]:
    before = _inventory_status(hermes, home)
    if before == "enabled":
        return {"status": "enabled", "changed": False}
    _run([hermes, "plugins", "enable", PLUGIN_ID, "--no-allow-tool-override"], home)
    after = _inventory_status(hermes, home)
    if after != "enabled":
        raise RuntimeError("Hermes did not confirm that the backend plugin is enabled")
    return {"status": "enabled", "changed": True}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_release_package() -> dict[str, object]:
    try:
        manifest = json.loads(RELEASE_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Release manifest is missing or invalid") from exc
    if manifest.get("schema") != 1 or manifest.get("plugin") != PLUGIN_ID or manifest.get("version") != VERSION:
        raise RuntimeError("Release manifest identity or version does not match the installer")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise RuntimeError("Release manifest contains no files")
    for row in files:
        if not isinstance(row, dict):
            raise RuntimeError("Release manifest contains an invalid file entry")
        relative = Path(str(row.get("path", "")))
        if relative.is_absolute() or not relative.parts or ".." in relative.parts:
            raise RuntimeError("Release manifest contains an unsafe path")
        source = ROOT / relative
        if not source.is_file() or _sha256(source) != row.get("sha256"):
            raise RuntimeError(f"Release integrity check failed for {relative.as_posix()}")
    return manifest


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(os.path.abspath(left)) == os.path.normcase(os.path.abspath(right))


def _reject_linked_container(path: Path, label: str) -> None:
    if path.exists() and (path.is_symlink() or not _same_path(path.resolve(), path)):
        raise RuntimeError(f"Refusing to use a linked {label} directory")


def _validate_home(home: Path) -> tuple[Path, Path, Path]:
    home = home.expanduser().resolve()
    if _same_path(home, Path(home.anchor)) or len(home.parts) < 2:
        raise RuntimeError("Refusing to use a filesystem root as HERMES_HOME")
    if home.exists() and not home.is_dir():
        raise RuntimeError("Selected HERMES_HOME is not a directory")
    _reject_linked_container(home / "desktop-plugins", "desktop-plugins")
    _reject_linked_container(home / "plugins", "plugins")
    _reject_linked_container(home / "backups", "backups")
    _reject_linked_container(home / ".codex-usage-meter-staging", "staging")
    desktop = home / "desktop-plugins" / PLUGIN_ID
    backend = home / "plugins" / PLUGIN_ID
    for target in (desktop, backend):
        if target.name != PLUGIN_ID or target.parent.parent != home:
            raise RuntimeError("Installer target escaped the selected Hermes home")
        if target.is_symlink() or (target.exists() and not _same_path(target.resolve(), target)):
            raise RuntimeError("Refusing to replace a linked plugin directory")
    return home, desktop, backend


def _installed_files(desktop: Path, backend: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for prefix, root in (("desktop", desktop), ("backend", backend)):
        if not root.exists():
            continue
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


def _source_files() -> list[dict[str, object]]:
    rows = [
        {"path": "desktop/plugin.js", "bytes": (ROOT / "plugin.js").stat().st_size, "sha256": _sha256(ROOT / "plugin.js")}
    ]
    for path in sorted((ROOT / "backend").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            rows.append(
                {
                    "path": f"backend/{path.relative_to(ROOT / 'backend').as_posix()}",
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
            )
    return rows


def _read_installed_version(backend: Path) -> tuple[int, int, int] | None:
    manifest_path = backend / "install-manifest.json"
    try:
        value = json.loads(manifest_path.read_text(encoding="utf-8")).get("version", "")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None
    return _parse_version(str(value))


def _remove_tree(path: Path) -> None:
    if not path.exists():
        return
    if path.is_symlink() or not _same_path(path.resolve(), path):
        raise RuntimeError("Refusing to remove a linked plugin directory")
    shutil.rmtree(path)


def _restore(existing: list[Path], desktop: Path, backend: Path, backup: Path | None) -> None:
    for target in (desktop, backend):
        _remove_tree(target)
    if backup is None:
        return
    for target in existing:
        label = "desktop" if target == desktop else "backend"
        stored = backup / label
        if stored.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stored, target)


def _write_install_manifest(
    backend: Path,
    dependencies: dict[str, str],
    enabled: dict[str, object] | None,
    backup: Path | None,
    home: Path,
    operation: str,
) -> dict[str, object]:
    manifest = {
        "plugin": PLUGIN_ID,
        "version": VERSION,
        "operation": operation,
        "dependencies": dependencies,
        "backend": enabled,
        "backup": backup.relative_to(home).as_posix() if backup else None,
        "files": _installed_files(home / "desktop-plugins" / PLUGIN_ID, backend),
    }
    (backend / "install-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def install(
    home: Path,
    copy_only: bool = False,
    allow_downgrade: bool = False,
) -> dict[str, object]:
    verify_release_package()
    home, desktop, backend = _validate_home(home)
    dependencies = {} if copy_only else preflight(home)
    hermes = str(Path(shutil.which("hermes")).resolve()) if not copy_only else None
    previous_status = _inventory_status(hermes, home) if hermes else None
    installed_version = _read_installed_version(backend)
    if installed_version and installed_version > _parse_version(VERSION) and not allow_downgrade:
        raise RuntimeError("A newer version is installed; use --allow-downgrade only for an intentional rollback")

    expected = _source_files()
    if _installed_files(desktop, backend) == expected:
        enabled = _enable_backend(hermes, home) if hermes else None
        return _write_install_manifest(backend, dependencies, enabled, None, home, "noop")

    stage = home / ".codex-usage-meter-staging" / uuid.uuid4().hex
    stage_desktop = stage / "desktop"
    stage_backend = stage / "backend"
    _reject_linked_container(stage.parent, "staging")
    stage_desktop.mkdir(parents=True, exist_ok=False)
    committed = False
    existing = [path for path in (desktop, backend) if path.exists()]
    backup: Path | None = None
    enabled = None
    try:
        shutil.copy2(ROOT / "plugin.js", stage_desktop / "plugin.js")
        shutil.copytree(
            ROOT / "backend",
            stage_backend,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "install-manifest.json"),
        )
        if _installed_files(stage_desktop, stage_backend) != expected:
            raise RuntimeError("Staged files failed integrity verification")

        if existing:
            stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
            backup = home / "backups" / PLUGIN_ID / stamp
            backup.mkdir(parents=True, exist_ok=False)
        desktop.parent.mkdir(parents=True, exist_ok=True)
        backend.parent.mkdir(parents=True, exist_ok=True)
        committed = True
        for target in existing:
            label = "desktop" if target == desktop else "backend"
            os.replace(target, backup / label)
        os.replace(stage_desktop, desktop)
        os.replace(stage_backend, backend)
        enabled = _enable_backend(hermes, home) if hermes else None
        return _write_install_manifest(backend, dependencies, enabled, backup, home, "install")
    except Exception as exc:
        if not committed:
            raise RuntimeError("Install failed before replacement; current install is unchanged") from exc
        if hermes:
            _run([hermes, "plugins", "disable", PLUGIN_ID], home)
        try:
            _restore(existing, desktop, backend, backup)
            if hermes and previous_status == "enabled":
                _enable_backend(hermes, home)
        except Exception as rollback_exc:
            preserved = backup.relative_to(home).as_posix() if backup else "none"
            raise RuntimeError(f"Install failed and rollback failed; preserved backup: {preserved}") from rollback_exc
        raise RuntimeError("Install failed; previous files were restored") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        if stage.parent.exists() and not any(stage.parent.iterdir()):
            stage.parent.rmdir()


def main() -> int:
    parser = argparse.ArgumentParser(description="Install Codex Usage Meter for Hermes Desktop")
    parser.add_argument("--home", type=Path, default=default_home())
    parser.add_argument(
        "--copy-only",
        action="store_true",
        help="Copy files without checking dependencies or changing plugin enablement (recovery/tests only)",
    )
    parser.add_argument(
        "--allow-downgrade",
        action="store_true",
        help="Allow replacing a newer installed release with this older version",
    )
    args = parser.parse_args()
    try:
        result = install(args.home, args.copy_only, args.allow_downgrade)
    except Exception as exc:
        print(f"INSTALL BLOCKED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if result["operation"] == "noop":
        print("Already current. Hermes plugin state was verified.")
    else:
        print("Installed. Restart Hermes Desktop once; the meter then starts automatically.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())