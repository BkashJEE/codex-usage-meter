"""Read-only Codex rate-limit bridge for the Hermes Desktop plugin."""
from __future__ import annotations

import hmac
import json
import os
import queue
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

try:
    from hermes_constants import get_hermes_home
except ImportError:  # pragma: no cover - source-tree tests
    def get_hermes_home() -> Path:
        configured = (os.environ.get("HERMES_HOME") or "").strip()
        return Path(configured) if configured else Path.home() / ".hermes"


def _host_session_token() -> str:
    host_module = sys.modules.get("hermes_cli.web_server")
    token = getattr(host_module, "_SESSION_TOKEN", None) if host_module else None
    return str(token or os.environ.get("HERMES_DASHBOARD_SESSION_TOKEN") or "")


def _request_bearer(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    scheme, separator, token = authorization.partition(" ")
    return token.strip() if separator and scheme.lower() == "bearer" else ""


def _require_plugin_auth(request: Request) -> None:
    app_state = getattr(getattr(request, "app", None), "state", None)
    if getattr(app_state, "auth_required", False):
        request_state = getattr(request, "state", None)
        if getattr(request_state, "session", None) is not None or getattr(request_state, "token_authenticated", False):
            return
        raise HTTPException(status_code=401, detail="Unauthorized")
    expected = _host_session_token()
    supplied = (request.headers.get("x-hermes-session-token", ""), _request_bearer(request))
    if expected and any(
        token and hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8"))
        for token in supplied
    ):
        return
    raise HTTPException(status_code=401, detail="Unauthorized")


router = APIRouter(dependencies=[Depends(_require_plugin_auth)])
_CACHE_SECONDS = 45
_RPC_TIMEOUT_SECONDS = 20
_MAX_LINE_CHARS = 2_000_000
_CACHE_LOCK = threading.RLock()
_CACHE: tuple[float, dict[str, Any]] | None = None


def _codex_executable() -> Path:
    explicit = (os.environ.get("CODEX_EXECUTABLE") or "").strip()
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.name == "nt":
        appdata = (os.environ.get("APPDATA") or "").strip()
        if appdata:
            candidates.append(
                Path(appdata)
                / "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64"
                / "vendor/x86_64-pc-windows-msvc/bin/codex.exe"
            )
        path_exe = shutil.which("codex.exe")
        if path_exe:
            candidates.append(Path(path_exe))
    else:
        path_exe = shutil.which("codex")
        if path_exe:
            candidates.append(Path(path_exe))
    for candidate in candidates:
        try:
            resolved = candidate.expanduser().resolve()
        except OSError:
            continue
        if resolved.is_file() and (os.name != "nt" or resolved.suffix.lower() == ".exe"):
            return resolved
    raise RuntimeError("Official Codex CLI executable was not found")


def _send(process: subprocess.Popen[str], message: dict[str, Any]) -> None:
    if process.stdin is None:
        raise RuntimeError("Codex app-server input is unavailable")
    process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
    process.stdin.flush()


def _rpc_rate_limits() -> dict[str, Any]:
    executable = _codex_executable()
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    process = subprocess.Popen(
        [str(executable), "app-server", "--stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=creationflags,
    )
    output: queue.Queue[str] = queue.Queue()

    def read_stdout() -> None:
        if process.stdout is None:
            return
        for line in process.stdout:
            output.put(line)

    threading.Thread(target=read_stdout, daemon=True).start()
    deadline = time.monotonic() + _RPC_TIMEOUT_SECONDS
    try:
        _send(
            process,
            {
                "method": "initialize",
                "id": 1,
                "params": {
                    "clientInfo": {"name": "hermes-codex-usage", "title": "Hermes Codex Usage", "version": "0.1.0"},
                    "capabilities": {"experimentalApi": True, "requestAttestation": False},
                },
            },
        )
        requested = False
        codex_home: str | None = None
        rate_result: dict[str, Any] | None = None
        usage_result: dict[str, Any] | None = None
        usage_finished = False
        while time.monotonic() < deadline:
            try:
                line = output.get(timeout=min(0.5, max(0.01, deadline - time.monotonic())))
            except queue.Empty:
                if process.poll() is not None:
                    raise RuntimeError("Codex app-server exited before returning limits")
                continue
            if len(line) > _MAX_LINE_CHARS:
                raise RuntimeError("Codex app-server response exceeded the safety limit")
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == 1:
                if "error" in message:
                    raise RuntimeError("Codex app-server initialization failed")
                initialized = message.get("result")
                if isinstance(initialized, dict) and isinstance(initialized.get("codexHome"), str):
                    codex_home = initialized["codexHome"]
                _send(process, {"method": "initialized"})
                _send(process, {"method": "account/rateLimits/read", "id": 2})
                _send(process, {"method": "account/usage/read", "id": 3})
                requested = True
            elif message.get("id") == 2:
                if "error" in message:
                    raise RuntimeError("Codex did not return rate limits")
                result = message.get("result")
                if not isinstance(result, dict):
                    raise RuntimeError("Codex returned an invalid rate-limit payload")
                rate_result = result
            elif message.get("id") == 3:
                usage_finished = True
                result = message.get("result")
                usage_result = result if isinstance(result, dict) else None
            if rate_result is not None and usage_finished:
                return {**rate_result, "_accountUsage": usage_result, "_codexHome": codex_home}
        if rate_result is not None:
            return {**rate_result, "_accountUsage": usage_result, "_codexHome": codex_home}
        raise RuntimeError(f"Timed out waiting for Codex rate limits (request sent: {requested})")
    finally:
        if process.stdin is not None:
            try:
                process.stdin.close()
            except OSError:
                pass
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()


def _window_label(duration_minutes: int | None) -> str:
    if duration_minutes == 300:
        return "5-hour limit"
    if duration_minutes == 10080:
        return "Weekly limit"
    if isinstance(duration_minutes, int) and duration_minutes > 0:
        if duration_minutes % 1440 == 0:
            return f"{duration_minutes // 1440}-day limit"
        if duration_minutes % 60 == 0:
            return f"{duration_minutes // 60}-hour limit"
    return "Usage limit"


def _normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    snapshot = payload.get("rateLimits")
    if not isinstance(snapshot, dict):
        buckets = payload.get("rateLimitsByLimitId")
        snapshot = buckets.get("codex") if isinstance(buckets, dict) else None
    if not isinstance(snapshot, dict):
        raise RuntimeError("Codex rate-limit snapshot is unavailable")
    windows: list[dict[str, Any]] = []
    for position, key in enumerate(("primary", "secondary")):
        window = snapshot.get(key)
        if not isinstance(window, dict):
            continue
        used = window.get("usedPercent")
        if not isinstance(used, (int, float)):
            continue
        used = max(0.0, min(100.0, float(used)))
        duration = window.get("windowDurationMins")
        duration = int(duration) if isinstance(duration, (int, float)) else None
        resets_at = window.get("resetsAt")
        resets_at = int(resets_at) if isinstance(resets_at, (int, float)) else None
        windows.append(
            {
                "key": f"{key}-{position}",
                "label": _window_label(duration),
                "usedPercent": used,
                "remainingPercent": 100.0 - used,
                "windowDurationMins": duration,
                "resetsAt": resets_at,
            }
        )
    if not windows:
        raise RuntimeError("Codex returned no active rate-limit windows")
    return {
        "status": "ok",
        "source": "codex-app-server",
        "fetchedAt": int(time.time() * 1000),
        "planType": snapshot.get("planType"),
        "rateLimitReachedType": snapshot.get("rateLimitReachedType"),
        "windows": windows,
    }


def _source_label(source: str | None) -> str:
    if source == "vscode":
        return "Codex app / IDE"
    if source == "cli":
        return "Codex CLI"
    if source == "exec":
        return "Codex automation"
    if source == "appServer":
        return "Codex app-server"
    try:
        decoded = json.loads(source or "")
    except (json.JSONDecodeError, TypeError):
        decoded = None
    if isinstance(decoded, dict) and "subagent" in decoded:
        return "Codex subagents"
    return "Other local Codex"


def _latest_codex_state_db(codex_home: Path) -> Path | None:
    candidates: list[tuple[int, Path]] = []
    for path in codex_home.glob("state_*.sqlite"):
        try:
            version = int(path.stem.split("_", 1)[1])
        except (IndexError, ValueError):
            continue
        if path.is_file():
            candidates.append((version, path))
    return max(candidates, default=(0, None), key=lambda item: item[0])[1]


def _read_codex_sources(codex_home: Path) -> list[dict[str, Any]]:
    database = _latest_codex_state_db(codex_home)
    if database is None:
        return []
    connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True, timeout=2)
    try:
        rows = connection.execute(
            "SELECT source, COUNT(*), COALESCE(SUM(tokens_used), 0) "
            "FROM threads WHERE model_provider = 'openai' GROUP BY source"
        ).fetchall()
    finally:
        connection.close()
    grouped: dict[str, dict[str, Any]] = {}
    for source, thread_count, tokens in rows:
        label = _source_label(source)
        row = grouped.setdefault(label, {"label": label, "threads": 0, "tokens": 0})
        row["threads"] += max(0, int(thread_count or 0))
        row["tokens"] += max(0, int(tokens or 0))
    return list(grouped.values())


def _root_hermes_home() -> Path:
    home = Path(get_hermes_home()).resolve()
    return home.parent.parent if home.parent.name.lower() == "profiles" else home


def _read_hermes_codex_usage() -> dict[str, Any] | None:
    database = _root_hermes_home() / "state.db"
    if not database.is_file():
        return None
    connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True, timeout=2)
    try:
        row = connection.execute(
            "SELECT COUNT(*), COALESCE(SUM(input_tokens + output_tokens + cache_read_tokens + cache_write_tokens), 0) "
            "FROM sessions WHERE billing_provider = 'openai-codex'"
        ).fetchone()
    finally:
        connection.close()
    sessions, tokens = row or (0, 0)
    return {"label": "Hermes Agent", "threads": max(0, int(sessions or 0)), "tokens": max(0, int(tokens or 0))}


def _usage_attribution(payload: dict[str, Any]) -> dict[str, Any] | None:
    usage = payload.get("_accountUsage")
    codex_home = payload.get("_codexHome")
    if not isinstance(usage, dict) or not isinstance(codex_home, str):
        return None
    summary = usage.get("summary") if isinstance(usage.get("summary"), dict) else {}
    lifetime = summary.get("lifetimeTokens")
    lifetime = max(0, int(lifetime)) if isinstance(lifetime, (int, float)) else None
    buckets = usage.get("dailyUsageBuckets")
    valid_buckets = [item for item in buckets or [] if isinstance(item, dict)]
    latest = valid_buckets[-1] if valid_buckets else None
    try:
        sources = _read_codex_sources(Path(codex_home))
    except (OSError, sqlite3.Error):
        sources = []
    try:
        hermes = _read_hermes_codex_usage()
    except (OSError, sqlite3.Error):
        hermes = None
    if hermes and hermes["tokens"] > 0:
        sources.append(hermes)
    local_total = sum(row["tokens"] for row in sources)
    for row in sources:
        row["sharePercent"] = round((row["tokens"] / local_total * 100), 1) if local_total else 0.0
    sources.sort(key=lambda row: row["tokens"], reverse=True)
    unexplained = max(0, lifetime - local_total) if lifetime is not None else None
    coverage = min(100.0, local_total / lifetime * 100) if lifetime else None
    today = None
    if latest and isinstance(latest.get("startDate"), str) and isinstance(latest.get("tokens"), (int, float)):
        today = {"date": latest["startDate"], "tokens": max(0, int(latest["tokens"]))}
    return {
        "basis": "Local recorded history · all time",
        "authoritative": False,
        "accountToday": today,
        "accountLifetimeTokens": lifetime,
        "localRecordedTokens": local_total,
        "coveragePercent": round(coverage, 1) if coverage is not None else None,
        "unattributedTokens": unexplained,
        "sources": sources[:6],
    }


def _safe_error_message(exc: Exception) -> str:
    """Return actionable UI copy without exposing local paths or process details."""
    message = str(exc)
    safe_messages = (
        "Official Codex CLI executable was not found",
        "Codex app-server input is unavailable",
        "Codex app-server exited before returning limits",
        "Codex app-server response exceeded the safety limit",
        "Codex app-server initialization failed",
        "Codex did not return rate limits",
        "Codex returned an invalid rate-limit payload",
        "Codex rate-limit snapshot is unavailable",
        "Codex returned no active rate-limit windows",
        "Timed out waiting for Codex rate limits",
    )
    for safe in safe_messages:
        if message.startswith(safe):
            return safe
    return "Codex usage is temporarily unavailable. Check Codex CLI login and retry."


def _current_usage() -> dict[str, Any]:
    global _CACHE
    with _CACHE_LOCK:
        now = time.monotonic()
        if _CACHE is not None and now - _CACHE[0] < _CACHE_SECONDS:
            return _CACHE[1]
        payload = _rpc_rate_limits()
        normalized = _normalize_payload(payload)
        normalized["attribution"] = _usage_attribution(payload)
        _CACHE = (now, normalized)
        return normalized


@router.get("/usage")
def usage() -> dict[str, Any]:
    try:
        return _current_usage()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=_safe_error_message(exc)) from None
