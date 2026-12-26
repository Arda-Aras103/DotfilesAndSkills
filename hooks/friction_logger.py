#!/usr/bin/env python3
"""Antigravity zero-token friction telemetry hook (PostToolUse & Stop).

Appends redacted tool failures and abnormal Stop terminations to
`logs/agent-friction.jsonl` with automatic line-cap rotation, while strictly
emitting `{}` and never blocking agent execution.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import datetime as dt
    from pathlib import Path
    from typing import Any

from hook_common import (
    ALL_FILE_TOOLS,
    emit_json,
    extract_command_line,
    extract_file_path,
    read_hook_payload,
)

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_LOG_PATH = os.path.join(WORKSPACE_ROOT, "logs", "agent-friction.jsonl")
MAX_LOG_LINES = 2000
TRIM_KEEP_LINES = 1000
ABNORMAL_STOP_REASONS = frozenset(
    {
        "ERROR",
        "MAX_INVOCATIONS",
        "MAX_FORCED_INVOCATIONS",
        "MAX_TOKEN_BUDGET_EXCEEDED",
    }
)

_SECRET_SUBS: tuple[tuple[Any, str], ...] | None = None


def _get_secret_subs() -> tuple[tuple[Any, str], ...]:
    global _SECRET_SUBS
    if _SECRET_SUBS is None:
        import re

        _SECRET_SUBS = (
            (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.S), "[REDACTED_KEY]"),
            (re.compile(r"\bAIza[0-9A-Za-z_-]{8,}\b"), "AIza***"),
            (re.compile(r"\bsk-(?:ant-|proj-|or-|live-|test-)?[0-9A-Za-z_-]{8,}\b"), "sk-***"),
            (re.compile(r"\bgh[pousr]_[0-9A-Za-z]{8,}\b"), "gh***"),
            (re.compile(r"\bAKIA[0-9A-Z]{8,}\b"), "AKIA***"),
            (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 ***"),
            (re.compile(r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|API_KEY|PASSWD|AUTH)[A-Z0-9_]*)\s*=\s*(['\"]?)[^\s'\"&;]+\2"), r"\1=***"),
        )
    return _SECRET_SUBS


def redact_text(raw: str, max_len: int = 240) -> str:
    """Mask common credential patterns and bound length for safe local logging."""
    cleaned = " ".join(str(raw).split())
    for pattern, repl in _get_secret_subs():
        cleaned = pattern.sub(repl, cleaned)
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def _summarize_target(tool_name: str, args: dict[str, Any]) -> str:
    """Return a compact, content-free target identifier for a tool call."""
    if tool_name == "run_command":
        return redact_text(extract_command_line(args), max_len=160)
    if tool_name in ALL_FILE_TOOLS:
        return redact_text(extract_file_path(args), max_len=160)
    if not args:
        return ""
    keys = sorted(str(k) for k in args.keys())
    return "keys:" + ",".join(keys[:8])


def build_friction_record(
    payload: dict[str, Any],
    now: dt.datetime | None = None,
) -> dict[str, Any] | None:
    """Build a JSONL friction record if the hook payload represents friction, else None."""
    event = str(payload.get("hookEventName") or "")
    if not event:
        if "toolCall" in payload:
            event = "PostToolUse"
        elif "terminationReason" in payload:
            event = "Stop"

    conv_id = str(payload.get("conversationId") or "")[:64]

    if event == "PostToolUse":
        err = str(payload.get("error") or "").strip()
        if not err:
            return None
        import datetime as dt

        ts = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
        tool_name = str(tool_call.get("name") or "unknown")
        args = tool_call.get("args") if isinstance(tool_call.get("args"), dict) else {}
        return {
            "ts": ts,
            "event": "PostToolUse",
            "conversationId": conv_id,
            "tool": tool_name,
            "target": _summarize_target(tool_name, args),
            "error": redact_text(err, max_len=240),
            "cwd": redact_text(str(payload.get("cwd") or ""), max_len=160),
        }

    if event == "Stop":
        reason = str(payload.get("terminationReason") or "")
        err = str(payload.get("error") or "").strip()
        if reason not in ABNORMAL_STOP_REASONS and not err:
            return None
        import datetime as dt

        ts = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "ts": ts,
            "event": "Stop",
            "conversationId": conv_id,
            "terminationReason": reason,
            "error": redact_text(err, max_len=240),
            "executionNum": int(payload.get("executionNum") or 0),
        }

    return None


def _rotate_if_needed(log_path: Path, max_lines: int = MAX_LOG_LINES, keep_lines: int = TRIM_KEEP_LINES) -> None:
    """Trim oldest entries atomically when log_path exceeds max_lines."""
    import threading

    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    if len(lines) <= max_lines:
        return
    kept = "\n".join(lines[-keep_lines:]) + "\n"
    tmp = log_path.with_name(f".{log_path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(kept, encoding="utf-8")
        os.replace(tmp, log_path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def record_friction_payload(
    payload: dict[str, Any],
    log_path: str | Path = DEFAULT_LOG_PATH,
    now: dt.datetime | None = None,
    max_lines: int = MAX_LOG_LINES,
    keep_lines: int = TRIM_KEEP_LINES,
) -> dict[str, Any] | None:
    """Persist a friction record if applicable and return it (or None)."""
    record = build_friction_record(payload, now=now)
    if record is None:
        return None
    from pathlib import Path

    target_path = Path(log_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with target_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    _rotate_if_needed(target_path, max_lines=max_lines, keep_lines=keep_lines)
    return record


def main() -> int:
    """Read stdin hook JSON, log friction silently, and always emit `{}`."""
    payload, exc = read_hook_payload()
    if exc is None:
        try:
            record_friction_payload(payload)
        except Exception:
            pass
    emit_json({})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
