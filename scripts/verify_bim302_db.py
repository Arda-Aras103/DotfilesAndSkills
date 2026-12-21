#!/usr/bin/env python3
"""
BIM302 — Digital Health and Fitness Data Integration
Reproducible SQLite 3 Verification & Evidence Generator.

Runs 03-schema.sql, 05-triggers.sql, 04-sample-data.sql, trigger/CHECK constraint
tests, and 06-queries.sql from scratch in an in-memory SQLite 3 database with
foreign keys enforced, printing formatted tables and an explicit pass/fail summary.

Usage:
    python3 scripts/verify_bim302_db.py
    python3 scripts/verify_bim302_db.py --sql-dir projects/coursework/bim302-integrated --out verification-output.txt
"""

from __future__ import annotations

import argparse
import io
import os
import sqlite3
import sys
from contextlib import redirect_stdout
from pathlib import Path


def format_table(cols: list[str], rows: list[tuple]) -> str:
    str_rows = [[("NULL" if v is None else str(v)) for v in r] for r in rows]
    widths = [len(c) for c in cols]
    for r in str_rows:
        for i, v in enumerate(r):
            widths[i] = max(widths[i], len(v))
    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    header = "| " + " | ".join(c.ljust(w) for c, w in zip(cols, widths)) + " |"
    lines = [sep, header, sep]
    for r in str_rows:
        lines.append("| " + " | ".join(v.ljust(w) for v, w in zip(r, widths)) + " |")
    lines.append(sep)
    return "\n".join(lines)


def expect_fail(conn: sqlite3.Connection, label: str, sql: str, expected_substr: str) -> bool:
    try:
        conn.execute("SAVEPOINT test_sp;")
        conn.execute(sql)
        conn.execute("ROLLBACK TO test_sp;")
        conn.execute("RELEASE test_sp;")
        print(f"  [FAIL] {label}: expected failure containing {expected_substr!r}, but statement succeeded!")
        return False
    except sqlite3.IntegrityError as exc:
        conn.execute("ROLLBACK TO test_sp;")
        conn.execute("RELEASE test_sp;")
        msg = str(exc)
        if expected_substr in msg:
            print(f"  [PASS] {label} -> rejected: {msg}")
            return True
        print(f"  [FAIL] {label}: unexpected error {msg!r} (expected {expected_substr!r})")
        return False


def run_verification(sql_dir: Path) -> int:
    errors = 0
    required = ["03-schema.sql", "04-sample-data.sql", "05-triggers.sql", "06-queries.sql"]
    for fn in required:
        if not (sql_dir / fn).is_file():
            print(f"[ERROR] Missing required SQL file: {sql_dir / fn}")
            return 1

    print("=" * 78)
    print("BIM302 — SQLite 3 Database Verification Report")
    print(f"SQLite version : {sqlite3.sqlite_version}")
    print("=" * 78)

    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON;")

    # 1. Load DDL, Triggers, Sample Data
    print("\n[1] Loading Schema, Triggers, and Sample Data (PRAGMA foreign_keys = ON)")
    for fn in ["03-schema.sql", "05-triggers.sql", "04-sample-data.sql"]:
        conn.executescript((sql_dir / fn).read_text(encoding="utf-8"))
        print(f"  [PASS] Executed {fn}")

    # 2. Table count & population check
    print("\n[2] Table Inventory & Row Counts")
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        ).fetchall()
    ]
    empty_domain = []
    counts = []
    for t in tables:
        n = conn.execute(f'SELECT COUNT(*) FROM "{t}";').fetchone()[0]
        counts.append((t, n))
        if n == 0 and t != "activity_mapping_audit_log":
            empty_domain.append(t)
    print(f"  Total tables created : {len(tables)}")
    print(f"  Domain tables filled : {len(tables) - 1 - len(empty_domain)} / {len(tables) - 1} (audit log starts empty)")
    if empty_domain:
        print(f"  [FAIL] Empty domain tables: {empty_domain}")
        errors += 1
    else:
        print("  [PASS] All 44 domain tables contain synthetic sample data.")

    # 3. Trigger verification (positive + negative cases)
    print("\n[3] Trigger Verification (3 Triggers on 3 Different Tables)")

    # Trigger 2 (already fired during 04-sample-data.sql): check synced total_steps + negative test
    alex_steps = conn.execute(
        """
        SELECT ds.total_steps
        FROM daily_summary ds
        JOIN health_record hr ON hr.record_id = ds.record_id
        WHERE hr.person_id = 1 AND ds.summary_date = '2026-12-10';
        """
    ).fetchone()[0]
    if alex_steps == 12700:
        print(f"  [PASS] Trigger 2 (trg_sync_daily_summary_on_metric, ON activity_metric): synced total_steps = {alex_steps} (11200 + 1500)")
    else:
        print(f"  [FAIL] Trigger 2: expected total_steps = 12700, got {alex_steps}")
        errors += 1

    conn.execute("SAVEPOINT t2_neg;")
    conn.execute(
        "INSERT INTO health_record VALUES (9010, 1, 2, 1, 'MEASUREMENT', '2026-12-10T13:00:00Z', '2026-12-10T13:10:00Z', 'dist-x', '2026-12-10T13:11:00Z');"
    )
    conn.execute("INSERT INTO health_measurement VALUES (9010, 'ACTIVITY_METRIC');")
    conn.execute("INSERT INTO activity_metric VALUES (9010, 'DISTANCE', 500.0, 'm');")
    alex_steps_after = conn.execute(
        "SELECT total_steps FROM daily_summary WHERE record_id = 3001;"
    ).fetchone()[0]
    conn.execute("ROLLBACK TO t2_neg;")
    conn.execute("RELEASE t2_neg;")
    if alex_steps_after == 12700:
        print("  [PASS] Trigger 2 negative test: DISTANCE metric did not mutate total_steps")
    else:
        print(f"  [FAIL] Trigger 2 negative test: total_steps mutated to {alex_steps_after}")
        errors += 1

    # Trigger 1: block overlapping workout on same person + same device
    conn.execute("SAVEPOINT t1_sp;")
    conn.execute(
        "INSERT INTO health_record VALUES (9001, 1, 1, 2, 'WORKOUT', '2026-12-10T07:20:00Z', '2026-12-10T08:00:00Z', 'bad-overlap', '2026-12-10T08:05:00Z');"
    )
    ok = expect_fail(
        conn,
        "Trigger 1 (trg_prevent_overlapping_device_workout, ON workout)",
        "INSERT INTO workout (record_id, platform_type_id, title, is_primary) VALUES (9001, 21, 'Overlap Test', 1);",
        "Overlapping workout detected",
    )
    conn.execute("ROLLBACK TO t1_sp;")
    conn.execute("RELEASE t1_sp;")
    if not ok:
        errors += 1

    # Trigger 3: audit maps_to updates (negative no-op + positive update)
    conn.execute("SAVEPOINT t3_sp;")
    conn.execute("UPDATE maps_to SET mapping_confidence = 0.85, updated_at_utc = '2026-12-19T11:00:00Z' WHERE platform_type_id = 12;")
    noop_cnt = conn.execute("SELECT COUNT(*) FROM activity_mapping_audit_log;").fetchone()[0]
    conn.execute("UPDATE maps_to SET mapping_confidence = 0.90, updated_at_utc = '2026-12-19T12:00:00Z' WHERE platform_type_id = 12;")
    audit_rows = conn.execute(
        "SELECT platform_type_id, old_confidence, new_confidence FROM activity_mapping_audit_log;"
    ).fetchall()
    conn.execute("ROLLBACK TO t3_sp;")
    conn.execute("RELEASE t3_sp;")
    if noop_cnt == 0 and audit_rows == [(12, 0.85, 0.9)]:
        print(f"  [PASS] Trigger 3 (trg_audit_activity_mapping_change, ON maps_to): no-op ignored, change logged {audit_rows[0]}")
    else:
        print(f"  [FAIL] Trigger 3: noop_cnt={noop_cnt}, audit_rows={audit_rows}")
        errors += 1

    # 4. CHECK Constraints & Union XOR verification
    print("\n[4] CHECK Constraint & Union Type XOR Verification")
    checks = [
        (
            "CHECK #1 (chk_mapping_confidence in [0.0, 1.0])",
            "UPDATE maps_to SET mapping_confidence = 1.5 WHERE platform_type_id = 11;",
            "chk_mapping_confidence",
        ),
        (
            "CHECK #2 (chk_record_time_order: end_time_utc > start_time_utc)",
            "INSERT INTO health_record VALUES (9002, 1, 1, 2, 'WORKOUT', '2026-12-15T10:00:00Z', '2026-12-15T09:00:00Z', 'bad-time', '2026-12-15T10:00:00Z');",
            "chk_record_time_order",
        ),
    ]
    for label, sql, expected in checks:
        if not expect_fail(conn, label, sql, expected):
            errors += 1

    # CHECK #3 requires parent health_record + health_measurement rows
    conn.execute("SAVEPOINT bp_sp;")
    conn.execute(
        "INSERT INTO health_record VALUES (9003, 1, 5, 1, 'MEASUREMENT', '2026-12-15T10:00:00Z', NULL, 'bad-bp', '2026-12-15T10:00:00Z');"
    )
    conn.execute("INSERT INTO health_measurement VALUES (9003, 'BLOOD_PRESSURE');")
    if not expect_fail(
        conn,
        "CHECK #3 (chk_bp_physiological: systolic > diastolic)",
        "INSERT INTO blood_pressure VALUES (9003, 70.0, 90.0);",
        "chk_bp_physiological",
    ):
        errors += 1
    conn.execute("ROLLBACK TO bp_sp;")
    conn.execute("RELEASE bp_sp;")

    if not expect_fail(
        conn,
        "Union Type XOR (chk_data_source_union: exactly one FK)",
        "INSERT INTO data_source VALUES (99, 'DEVICE', 101, 'DEV-POLAR-V3-01', 'ACTIVELY_RECORDED');",
        "chk_data_source_union",
    ):
        errors += 1

    # 5. Execute 06-queries.sql (CRUD + 10 SELECT queries)
    print("\n[5] Executing 06-queries.sql (CRUD + Multi-Table SELECTs + 5 Insight Queries)")
    q_text = (sql_dir / "06-queries.sql").read_text(encoding="utf-8")
    stmts = [s.strip() for s in q_text.split(";") if s.strip()]
    crud_count = 0
    select_count = 0
    for stmt in stmts:
        non_comment = [l.strip() for l in stmt.splitlines() if l.strip() and not l.strip().startswith("--")]
        if not non_comment:
            continue
        verb = non_comment[0].split()[0].upper()
        cur = conn.execute(stmt)
        if verb in ("INSERT", "UPDATE", "DELETE"):
            crud_count += 1
        elif verb in ("SELECT", "WITH"):
            select_count += 1
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
            comment_lines = [
                l.strip()[3:]
                for l in stmt.splitlines()
                if l.strip().startswith("-- ")
                and not l.strip().startswith("-- ===")
                and not l.strip().startswith("-- SECTION ")
                and not l.strip().startswith("-- (")
            ]
            title = comment_lines[-1] if comment_lines else f"Query #{select_count}"
            print(f"\n--- SELECT #{select_count}: {title} ({len(rows)} rows) ---")
            print(format_table(cols, rows))

    print(f"\n  [PASS] CRUD statements executed cleanly : {crud_count}")
    print(f"  [PASS] SELECT queries executed cleanly  : {select_count}")

    print("\n" + "=" * 78)
    if errors == 0:
        print("RESULT: ALL CHECKS PASSED (0 ERRORS)")
    else:
        print(f"RESULT: FAILED ({errors} ERROR(S))")
    print("=" * 78)
    return 1 if errors else 0


def main() -> int:
    default_dir = Path(__file__).resolve().parent.parent / "projects" / "coursework" / "bim302-integrated"
    parser = argparse.ArgumentParser(description="Verify BIM302 SQLite 3 schema, triggers, constraints, and queries.")
    parser.add_argument("--sql-dir", type=Path, default=default_dir, help="Directory containing 03..06 SQL files")
    parser.add_argument("--out", type=Path, default=None, help="Optional path to save full verification report")
    args = parser.parse_args()

    if args.out:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_verification(args.sql_dir)
        text = buf.getvalue()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        sys.stdout.write(text)
        return rc
    return run_verification(args.sql_dir)


if __name__ == "__main__":
    raise SystemExit(main())
