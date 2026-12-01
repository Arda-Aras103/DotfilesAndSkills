#!/usr/bin/env python3
"""Deterministic Smart Catch-Up dispatcher for local Antigravity scheduled automations."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

DEFAULT_JOBS = (
    "weekly-reports-sync",
    "weekly-ultrareport-diff-sync",
    "monthly-term-window-sweep",
)

DEFAULT_GEMINI_DIR = Path.home() / ".gemini"
DEFAULT_STATE_PATH = Path("/home/ardaaras/antigravity/workspace/configs/catchup-state.json")
DEFAULT_TZ = "Europe/Istanbul"


def _atomic_write_text(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _parse_cron_field(expr: str, min_val: int, max_val: int, is_dow: bool = False) -> tuple[set[int], bool]:
    expr = expr.strip()
    if expr == "*":
        vals = set(range(min_val, max_val + 1))
        if is_dow:
            vals = {0 if v == 7 else v for v in vals}
        return vals, True

    values: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"Empty cron field segment in '{expr}'")
        if "/" in part:
            base, step_str = part.split("/", 1)
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"Invalid cron step '{step_str}' in '{expr}'")
        else:
            base = part
            step = 1

        if base == "*":
            start, end = min_val, max_val
        elif "-" in base:
            s_str, e_str = base.split("-", 1)
            start, end = int(s_str), int(e_str)
        else:
            start = int(base)
            end = max_val if "/" in part else start

        if start < min_val or end > max_val or start > end:
            raise ValueError(f"Cron value out of range [{min_val}..{max_val}] in '{expr}'")

        for val in range(start, end + 1, step):
            values.add(0 if (is_dow and val == 7) else val)

    return values, False


def parse_cron_expr(cron_expr: str) -> tuple[ZoneInfo, set[int], set[int], set[int], bool, set[int], set[int], bool]:
    tokens = cron_expr.strip().split()
    tz_name = DEFAULT_TZ
    if tokens and (tokens[0].startswith("CRON_TZ=") or tokens[0].startswith("TZ=")):
        tz_name = tokens[0].split("=", 1)[1]
        tokens = tokens[1:]
    if len(tokens) != 5:
        raise ValueError(f"Expected 5 cron fields in '{cron_expr}'")

    tz = ZoneInfo(tz_name)
    mins, _ = _parse_cron_field(tokens[0], 0, 59)
    hours, _ = _parse_cron_field(tokens[1], 0, 23)
    doms, dom_star = _parse_cron_field(tokens[2], 1, 31)
    months, _ = _parse_cron_field(tokens[3], 1, 12)
    dows, dow_star = _parse_cron_field(tokens[4], 0, 7, is_dow=True)
    return tz, mins, hours, doms, dom_star, months, dows, dow_star


def last_scheduled_slot(cron_expr: str, now: datetime) -> datetime:
    tz, mins, hours, doms, dom_star, months, dows, dow_star = parse_cron_expr(cron_expr)
    now_tz = (now.replace(tzinfo=tz) if now.tzinfo is None else now.astimezone(tz)).replace(
        second=0, microsecond=0
    )

    sorted_hours = sorted(hours, reverse=True)
    sorted_mins = sorted(mins, reverse=True)

    for day_offset in range(0, 400):
        day_dt = now_tz - timedelta(days=day_offset)
        if day_dt.month not in months:
            continue

        cron_dow = (day_dt.weekday() + 1) % 7
        dom_match = day_dt.day in doms
        dow_match = cron_dow in dows

        if not dom_star and not dow_star:
            day_ok = dom_match or dow_match
        else:
            day_ok = dom_match and dow_match
        if not day_ok:
            continue

        for h in sorted_hours:
            if day_offset == 0 and h > now_tz.hour:
                continue
            for m in sorted_mins:
                candidate = day_dt.replace(hour=h, minute=m, second=0, microsecond=0)
                if candidate <= now_tz:
                    return candidate

    raise ValueError(f"No matching cron slot found within 400 days for '{cron_expr}'")


def _load_json(path: Path, default: dict | None = None) -> dict:
    if not path.is_file():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def _extract_sidecar_meta(sidecar: dict, job_id: str) -> tuple[str, str, str, str]:
    args = sidecar.get("args") or []
    if not args:
        raise ValueError(f"Sidecar '{job_id}' missing args")
    cron_expr = args[0]
    display_name = sidecar.get("display_name") or job_id

    model = "pro"
    prompt = ""
    if "--" in args:
        sep_idx = args.index("--")
        flags = args[1:sep_idx]
        if sep_idx + 1 < len(args):
            prompt = args[sep_idx + 1]
    else:
        flags = args[1:-1]
        if len(args) > 1:
            prompt = args[-1]

    for flag in flags:
        if flag.startswith("--model="):
            model = flag.split("=", 1)[1].strip() or "pro"

    if not prompt:
        raise ValueError(f"Sidecar '{job_id}' missing prompt after '--'")
    return display_name, cron_expr, model, prompt


def _latest_native_event(events_dir: Path, tz: ZoneInfo) -> datetime | None:
    if not events_dir.is_dir():
        return None
    latest_ts: float | None = None
    for p in events_dir.glob("*.json"):
        if p.is_file():
            mtime = p.stat().st_mtime
            if latest_ts is None or mtime > latest_ts:
                latest_ts = mtime
    if latest_ts is None:
        return None
    return datetime.fromtimestamp(latest_ts, tz=tz)


def _conversation_service_call(
    method: str,
    payload: dict,
    ls_address: str,
    csrf_token: str,
    timeout: int = 15,
) -> dict:
    url = f"http://{ls_address}/product.v1.ConversationService/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf_token,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def _is_conversation_running(conversation_id: str, ls_address: str | None, csrf_token: str | None) -> bool:
    if not conversation_id or not ls_address or not csrf_token:
        return False
    try:
        resp = _conversation_service_call(
            "GetConversation",
            {"conversationId": conversation_id},
            ls_address,
            csrf_token,
            timeout=5,
        )
        conv = resp.get("conversation") or resp
        state = conv.get("state") or {}
        return state.get("runState") == "RUN_STATE_RUNNING"
    except Exception:
        return False


def _create_conversation(
    project_id: str,
    model: str,
    title: str,
    job_id: str,
    prompt: str,
    ls_address: str,
    csrf_token: str,
) -> str:
    payload = {
        "projectId": project_id,
        "model": model,
        "title": title,
        "tags": ["catchup-automation", job_id],
        "prompt": [{"text": prompt}],
    }
    try:
        resp = _conversation_service_call("CreateConversation", payload, ls_address, csrf_token)
    except urllib.error.HTTPError as exc:
        if exc.code == 400 and model != "pro":
            payload["model"] = "pro"
            resp = _conversation_service_call("CreateConversation", payload, ls_address, csrf_token)
        else:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"CreateConversation HTTP {exc.code}: {body}") from exc

    conv = resp.get("conversation") or {}
    conv_id = conv.get("id")
    if not conv_id:
        raise RuntimeError(f"CreateConversation returned no conversation.id: {resp}")
    return conv_id


def evaluate_jobs(
    jobs: list[str],
    gemini_dir: Path,
    state_path: Path,
    now: datetime,
    grace_minutes: int = 5,
    ls_address: str | None = None,
    csrf_token: str | None = None,
) -> list[dict]:
    config = _load_json(gemini_dir / "config" / "config.json")
    sidecars_cfg = config.get("sidecars") or {}
    state = _load_json(state_path, default={"schema_version": 1, "jobs": {}})
    jobs_state = state.get("jobs") or {}

    results: list[dict] = []
    for job_id in jobs:
        cfg_entry = sidecars_cfg.get(job_id) or {}
        enabled = bool(cfg_entry.get("enabled"))
        project_id = cfg_entry.get("projectId") or ""
        sidecar_file = gemini_dir / "config" / "sidecars" / job_id / "sidecar.json"

        if not enabled or not project_id or not sidecar_file.is_file():
            results.append(
                {
                    "job_id": job_id,
                    "display_name": job_id,
                    "status": "skipped_disabled",
                    "enabled": enabled,
                    "project_id": project_id,
                }
            )
            continue

        sidecar = _load_json(sidecar_file)
        display_name, cron_expr, model, prompt = _extract_sidecar_meta(sidecar, job_id)
        slot = last_scheduled_slot(cron_expr, now)
        tz = slot.tzinfo
        now_tz = now.replace(tzinfo=tz) if now.tzinfo is None else now.astimezone(tz)

        events_dir = gemini_dir / "antigravity" / "sidecar_data" / job_id / "events"
        last_native = _latest_native_event(events_dir, tz)
        job_state = jobs_state.get(job_id) or {}
        not_before_raw = job_state.get("not_before")
        recorded_slot_raw = job_state.get("last_slot")
        last_conv_id = job_state.get("last_conversation_id")

        not_before = datetime.fromisoformat(not_before_raw).astimezone(tz) if not_before_raw else None
        recorded_slot = datetime.fromisoformat(recorded_slot_raw).astimezone(tz) if recorded_slot_raw else None

        if (now_tz - slot) < timedelta(minutes=grace_minutes):
            status = "waiting_native_grace"
        elif last_native is not None and last_native >= slot:
            status = "already_ran_natively"
        elif not_before is not None and slot < not_before:
            status = "before_baseline"
        elif recorded_slot is not None and recorded_slot >= slot:
            status = "already_caught_up"
        elif _is_conversation_running(last_conv_id or "", ls_address, csrf_token):
            status = "currently_running"
        else:
            status = "due"

        results.append(
            {
                "job_id": job_id,
                "display_name": display_name,
                "status": status,
                "project_id": project_id,
                "model": model,
                "prompt": prompt,
                "last_slot": slot.isoformat(),
                "last_native_run": last_native.isoformat() if last_native else None,
                "last_catchup_slot": recorded_slot.isoformat() if recorded_slot else None,
                "not_before": not_before.isoformat() if not_before else None,
                "last_conversation_id": last_conv_id,
            }
        )
    return results


def _update_job_state(state_path: Path, job_id: str, updates: dict) -> dict:
    state = _load_json(state_path, default={"schema_version": 1, "jobs": {}})
    if "schema_version" not in state:
        state["schema_version"] = 1
    jobs_map = state.setdefault("jobs", {})
    entry = jobs_map.setdefault(job_id, {})
    entry.update(updates)
    _atomic_write_text(state_path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    return state


def run_dispatch(
    jobs: list[str],
    gemini_dir: Path,
    state_path: Path,
    now: datetime,
    grace_minutes: int = 5,
    dry_run: bool = False,
    ls_address: str | None = None,
    csrf_token: str | None = None,
) -> list[dict]:
    evaluated = evaluate_jobs(
        jobs,
        gemini_dir,
        state_path,
        now=now,
        grace_minutes=grace_minutes,
        ls_address=ls_address,
        csrf_token=csrf_token,
    )

    due_items = [item for item in evaluated if item["status"] == "due"]
    if due_items and not dry_run:
        if not ls_address or not csrf_token:
            raise RuntimeError(
                "ANTIGRAVITY_LS_ADDRESS and ANTIGRAVITY_CSRF_TOKEN must be set to dispatch missed automations."
            )

    for item in evaluated:
        if item["status"] != "due" or dry_run:
            item.pop("prompt", None)
            continue

        slot_dt = datetime.fromisoformat(item["last_slot"])
        title = f"[Catch-Up] {item['display_name']} ({slot_dt.strftime('%Y-%m-%d %H:%M')})"
        conv_id = _create_conversation(
            project_id=item["project_id"],
            model=item["model"],
            title=title,
            job_id=item["job_id"],
            prompt=item["prompt"],
            ls_address=ls_address,
            csrf_token=csrf_token,
        )
        _update_job_state(
            state_path,
            item["job_id"],
            {
                "last_slot": item["last_slot"],
                "last_dispatched_at": now.isoformat(),
                "last_conversation_id": conv_id,
            },
        )
        item["status"] = "dispatched"
        item["dispatched_conversation_id"] = conv_id
        item.pop("prompt", None)

    return evaluated


def _parse_now(now_str: str | None) -> datetime:
    if not now_str:
        return datetime.now(ZoneInfo(DEFAULT_TZ))
    dt = datetime.fromisoformat(now_str)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo(DEFAULT_TZ))
    return dt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smart Catch-Up dispatcher for local Antigravity automations.")
    parser.add_argument("--gemini-dir", type=Path, default=DEFAULT_GEMINI_DIR, help="Path to ~/.gemini")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH, help="Path to catchup-state.json")
    parser.add_argument("--jobs", nargs="+", default=list(DEFAULT_JOBS), help="Sidecar IDs to monitor")
    parser.add_argument("--grace-minutes", type=int, default=5, help="Native scheduler grace window in minutes")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="Inspect scheduled slots and completion status")
    p_status.add_argument("--now", default=None, help="Override current ISO timestamp")
    p_status.add_argument("--json", action="store_true", help="Emit JSON output")

    p_disp = sub.add_parser("dispatch", help="Check and dispatch any due missed automations")
    p_disp.add_argument("--now", default=None, help="Override current ISO timestamp")
    p_disp.add_argument("--dry-run", action="store_true", help="Do not create conversations or update state")
    p_disp.add_argument("--json", action="store_true", help="Emit JSON output")

    p_seed = sub.add_parser("seed-baseline", help="Set not_before baseline for a job")
    p_seed.add_argument("--job", required=True)
    p_seed.add_argument("--not-before", required=True, help="ISO timestamp")

    p_ack = sub.add_parser("ack", help="Acknowledge a slot in catchup-state.json without running")
    p_ack.add_argument("--job", required=True)
    p_ack.add_argument("--slot", required=True, help="ISO timestamp of slot")

    args = parser.parse_args(argv)
    ls_address = os.environ.get("ANTIGRAVITY_LS_ADDRESS")
    csrf_token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN")

    if args.cmd == "seed-baseline":
        dt = _parse_now(args.not_before)
        state = _update_job_state(args.state, args.job, {"not_before": dt.isoformat()})
        print(json.dumps(state["jobs"][args.job], ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "ack":
        dt = _parse_now(args.slot)
        state = _update_job_state(args.state, args.job, {"last_slot": dt.isoformat()})
        print(json.dumps(state["jobs"][args.job], ensure_ascii=False, indent=2))
        return 0

    now = _parse_now(args.now)

    if args.cmd == "status":
        rows = evaluate_jobs(
            args.jobs,
            args.gemini_dir,
            args.state,
            now=now,
            grace_minutes=args.grace_minutes,
            ls_address=ls_address,
            csrf_token=csrf_token,
        )
        for r in rows:
            r.pop("prompt", None)
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for r in rows:
                print(
                    f"- {r['job_id']}: {r['status']} | last_slot={r.get('last_slot')} | "
                    f"native={r.get('last_native_run')} | catchup={r.get('last_catchup_slot')}"
                )
        return 0

    if args.cmd == "dispatch":
        rows = run_dispatch(
            args.jobs,
            args.gemini_dir,
            args.state,
            now=now,
            grace_minutes=args.grace_minutes,
            dry_run=args.dry_run,
            ls_address=ls_address,
            csrf_token=csrf_token,
        )
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            dispatched = [r for r in rows if r["status"] in {"dispatched", "due"}]
            if not dispatched:
                print("Kaçırılan otomasyon yok.")
            else:
                for r in rows:
                    extra = f" -> conv={r['dispatched_conversation_id']}" if "dispatched_conversation_id" in r else ""
                    print(f"- {r['job_id']}: {r['status']} (slot={r.get('last_slot')}){extra}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
