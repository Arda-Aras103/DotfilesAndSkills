#!/usr/bin/env python3
"""Deterministic local <-> Google Drive sync planner & state tracker for reports and _automation."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

DEFAULT_WORKSPACE = Path("/home/ardaaras/antigravity")
DEFAULT_STATE_REL = Path("configs/state/cloud-sync-state.json")

AUTOMATION_BUNDLE: tuple[tuple[str, str], ...] = (
    ("profile.md", "profile.md"),
    (".agents/skills/career-hub/SKILL.md", "opportunity-scan-SKILL.md"),
    (".agents/skills/career-hub/references/sources.md", "opportunity-scan-sources.md"),
    ("configs/zen/hidden-opportunities.txt", "hidden-opportunities.txt"),
    ("scripts/career/career_board_check.py", "career_board_check.py"),
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_iso_utc(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()


def _load_drive_map(json_path: Path) -> dict[str, dict]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "files" in data:
        items = data["files"]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError(f"Unexpected Drive listing JSON shape in {json_path}")
    by_name: dict[str, dict] = {}
    for item in items:
        name = item.get("name")
        if name and name not in by_name:
            by_name[name] = item
    return by_name


def _load_state(state_path: Path) -> dict:
    if not state_path.is_file():
        return {}
    return json.loads(state_path.read_text(encoding="utf-8"))


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _reports_dir(workspace: Path) -> Path:
    canonical = workspace / "notes" / "30-reports"
    if canonical.is_dir():
        return canonical
    return workspace / "reports"


def _check_obsidian_needs_rsync(workspace: Path) -> bool:
    reports_dir = workspace / "reports"
    obsidian_dir = workspace / "notes" / "30-reports"
    if not reports_dir.is_dir():
        return False
    if not obsidian_dir.is_dir():
        return True

    report_files = {p.name: p for p in reports_dir.iterdir() if p.is_file()}
    obsidian_files = {p.name: p for p in obsidian_dir.iterdir() if p.is_file()}
    if set(report_files) != set(obsidian_files):
        return True
    for name, src in report_files.items():
        dst = obsidian_files[name]
        if src.stat().st_size != dst.stat().st_size or sha256_file(src) != sha256_file(dst):
            return True
    return False


def build_plan(
    workspace: Path,
    state_path: Path,
    kariyer_json: Path,
    auto_json: Path,
) -> dict:
    kariyer_map = _load_drive_map(kariyer_json)
    auto_map = _load_drive_map(auto_json)
    state = _load_state(state_path)

    reports_dir = _reports_dir(workspace)
    career_local = reports_dir / "career.md"
    career_drive = kariyer_map.get("career.md")
    career_drive_mtime = career_drive.get("modifiedTime") if career_drive else None
    career_drive_id = career_drive.get("id") if career_drive else None
    career_local_sha = sha256_file(career_local) if career_local.is_file() else None

    if not career_local.is_file() and career_drive:
        career_action = "pull"
    elif career_local.is_file() and not career_drive:
        career_action = "push"
    elif not career_local.is_file() and not career_drive:
        career_action = "noop"
    elif not state.get("career_sha256") or not state.get("career_drive_mtime"):
        drive_ts = _parse_iso_utc(career_drive_mtime)
        local_ts = career_local.stat().st_mtime
        if drive_ts > local_ts + 2.0:
            career_action = "pull"
        elif local_ts > drive_ts + 2.0:
            career_action = "push"
        else:
            career_action = "noop"
    else:
        drive_changed = career_drive_mtime != state.get("career_drive_mtime")
        local_changed = career_local_sha != state.get("career_sha256")
        if drive_changed and not local_changed:
            career_action = "pull"
        elif local_changed and not drive_changed:
            career_action = "push"
        elif drive_changed and local_changed:
            career_action = "conflict"
        else:
            career_action = "noop"

    state_reports: dict = state.get("reports", {})
    push_reports: list[dict] = []
    if reports_dir.is_dir():
        for path in sorted(reports_dir.glob("*.md")):
            if path.name == "career.md":
                continue
            local_sha = sha256_file(path)
            drive_entry = kariyer_map.get(path.name)
            prev_sha = (state_reports.get(path.name) or {}).get("sha256")
            if drive_entry is None or local_sha != prev_sha:
                push_reports.append(
                    {
                        "name": path.name,
                        "local_path": str(path),
                        "file_id": drive_entry.get("id") if drive_entry else None,
                        "reason": "missing_in_drive" if drive_entry is None else "local_changed",
                    }
                )

    state_auto: dict = state.get("automation", {})
    push_automation: list[dict] = []
    for rel_src, drive_name in AUTOMATION_BUNDLE:
        src_path = workspace / rel_src
        if not src_path.is_file():
            continue
        local_sha = sha256_file(src_path)
        drive_entry = auto_map.get(drive_name)
        prev_sha = (state_auto.get(drive_name) or {}).get("sha256")
        if drive_entry is None or local_sha != prev_sha:
            push_automation.append(
                {
                    "drive_name": drive_name,
                    "local_path": str(src_path),
                    "file_id": drive_entry.get("id") if drive_entry else None,
                    "reason": "missing_in_drive" if drive_entry is None else "local_changed",
                }
            )

    needs_obsidian_rsync = _check_obsidian_needs_rsync(workspace) or (career_action == "pull")
    has_work = bool(
        career_action != "noop"
        or push_reports
        or push_automation
        or needs_obsidian_rsync
    )

    return {
        "has_work": has_work,
        "career_action": career_action,
        "career_file_id": career_drive_id,
        "career_drive_mtime": career_drive_mtime,
        "career_local_sha256": career_local_sha,
        "push_reports": push_reports,
        "push_automation": push_automation,
        "needs_obsidian_rsync": needs_obsidian_rsync,
    }


def apply_pulled_career(workspace: Path, downloaded_path: Path) -> dict:
    if not downloaded_path.is_file():
        raise FileNotFoundError(f"Downloaded career file not found: {downloaded_path}")
    raw_bytes = downloaded_path.read_bytes()
    if not raw_bytes.strip():
        raise ValueError("Downloaded career.md is empty")
    text = raw_bytes.decode("utf-8")
    if not any(line.startswith("# ") for line in text.splitlines()):
        raise ValueError("Downloaded career.md is missing a top-level '# ' heading")

    scripts_dir = Path(__file__).resolve().parent.parent / "career"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    import career_board_check

    reports_dir = _reports_dir(workspace)
    apps_path = reports_dir / "applications.md"
    hidden_path = workspace / "configs" / "zen" / "hidden-opportunities.txt"
    report = career_board_check.run_check(
        downloaded_path,
        apps_path,
        hidden_path,
        today=date.today(),
    )
    blocking_issues = [
        issue
        for issue in report.get("schema_issues", [])
        if issue.get("issue") in {"shared_privacy_leak", "forbidden_verdict_mark"}
    ]
    if blocking_issues:
        raise ValueError(f"Downloaded career.md failed safety check: {blocking_issues}")

    target = reports_dir / "career.md"
    _atomic_write_bytes(target, raw_bytes)
    return {
        "updated": str(target),
        "sha256": sha256_file(target),
        "counts": report.get("counts", {}),
    }


def check_conflict(workspace: Path, downloaded_path: Path) -> dict:
    """Compare downloaded Drive career.md against local reports/career.md by SHA-256."""
    if not downloaded_path.is_file():
        raise FileNotFoundError(f"Downloaded career file not found: {downloaded_path}")
    local_path = _reports_dir(workspace) / "career.md"
    local_sha = sha256_file(local_path) if local_path.is_file() else None
    drive_sha = sha256_file(downloaded_path)
    return {
        "identical": local_sha == drive_sha,
        "local_sha256": local_sha,
        "drive_sha256": drive_sha,
    }


def stage_automation(workspace: Path, out_dir: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    staged: list[dict] = []
    for rel_src, drive_name in AUTOMATION_BUNDLE:
        src = workspace / rel_src
        if not src.is_file():
            raise FileNotFoundError(f"Missing automation support file: {src}")
        dst = out_dir / drive_name
        shutil.copy2(src, dst)
        staged.append({"drive_name": drive_name, "staged_path": str(dst)})
    return staged


def record_state(
    workspace: Path,
    state_path: Path,
    kariyer_json: Path,
    auto_json: Path,
) -> dict:
    kariyer_map = _load_drive_map(kariyer_json)
    auto_map = _load_drive_map(auto_json)

    reports_dir = _reports_dir(workspace)
    career_local = reports_dir / "career.md"
    career_drive = kariyer_map.get("career.md") or {}

    reports_state: dict[str, dict] = {}
    if reports_dir.is_dir():
        for path in sorted(reports_dir.glob("*.md")):
            if path.name == "career.md":
                continue
            drive_entry = kariyer_map.get(path.name) or {}
            reports_state[path.name] = {
                "sha256": sha256_file(path),
                "file_id": drive_entry.get("id"),
                "drive_mtime": drive_entry.get("modifiedTime"),
            }

    auto_state: dict[str, dict] = {}
    for rel_src, drive_name in AUTOMATION_BUNDLE:
        src_path = workspace / rel_src
        if not src_path.is_file():
            continue
        drive_entry = auto_map.get(drive_name) or {}
        auto_state[drive_name] = {
            "sha256": sha256_file(src_path),
            "file_id": drive_entry.get("id"),
            "drive_mtime": drive_entry.get("modifiedTime"),
        }

    state = {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "career_sha256": sha256_file(career_local) if career_local.is_file() else None,
        "career_file_id": career_drive.get("id"),
        "career_drive_mtime": career_drive.get("modifiedTime"),
        "reports": reports_state,
        "automation": auto_state,
    }
    encoded = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _atomic_write_bytes(state_path, encoded)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic local <-> Google Drive sync helper.")
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE, help="Workspace root directory")
    parser.add_argument("--state", type=Path, default=None, help="Sync state JSON path")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Compute sync plan from Drive listings and local files")
    p_plan.add_argument("--kariyer-json", type=Path, required=True)
    p_plan.add_argument("--auto-json", type=Path, required=True)

    p_apply = sub.add_parser("apply-pulled-career", help="Validate and atomically apply downloaded career.md")
    p_apply.add_argument("--downloaded", type=Path, required=True)

    p_conflict = sub.add_parser("check-conflict", help="Compare downloaded career.md against local copy by SHA-256")
    p_conflict.add_argument("--downloaded", type=Path, required=True)

    p_stage = sub.add_parser("stage-automation", help="Stage _automation files with clean Drive basenames")
    p_stage.add_argument("--out-dir", type=Path, required=True)

    p_rec = sub.add_parser("record", help="Record current synced baseline to state JSON")
    p_rec.add_argument("--kariyer-json", type=Path, required=True)
    p_rec.add_argument("--auto-json", type=Path, required=True)

    args = parser.parse_args(argv)
    workspace: Path = args.workspace.resolve()
    state_path: Path = (args.state or (workspace / DEFAULT_STATE_REL)).resolve()

    if args.cmd == "plan":
        result = build_plan(workspace, state_path, args.kariyer_json, args.auto_json)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "apply-pulled-career":
        result = apply_pulled_career(workspace, args.downloaded)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "check-conflict":
        result = check_conflict(workspace, args.downloaded)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "stage-automation":
        staged = stage_automation(workspace, args.out_dir)
        print(json.dumps({"staged": staged}, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "record":
        state = record_state(workspace, state_path, args.kariyer_json, args.auto_json)
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
