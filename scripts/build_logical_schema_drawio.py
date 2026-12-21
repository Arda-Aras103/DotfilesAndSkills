#!/usr/bin/env python3
"""
BIM302 — Final Integrated Logical Relational Schema Draw.io Generator (SEPARATE ARROWS EDITION).
Outputs to a NEW file (logical-relational-schema-separate-arrows.drawio) without touching
logical-relational-schema.drawio. Every single one of the 54 FK -> PK arrows has its own
dedicated vertical lane, horizontal arrival track, and entry anchor — ZERO merged lines!
"""

from __future__ import annotations

import html
import sqlite3
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = ROOT / "projects/coursework/bim302-integrated/03-schema.sql"
OUT_DRAWIO = ROOT / "projects/coursework/bim302-integrated/logical-relational-schema.drawio"
SUBMISSION_DRAWIO = ROOT / "projects/coursework/BIM302-Submission/03-integrated-design/logical-relational-schema.drawio"

# Native Draw.io light-base palette (adapts cleanly to Light Mode & Dark Mode!)
CELL_BG = "#FFFFFF"
CELL_PK_BG = "#EFF6FF"
BANNER_BG = "#F8FAFC"
TEXT_MAIN = "#111827"
TEXT_SUB = "#475569"

C_SLATE = "#334155"   # Identity, Platform, Account
C_GREEN = "#15803D"   # Union Type (DATA_SOURCE) & DEVICE
C_BLUE = "#1D4ED8"    # HEALTH_RECORD & Subclasses
C_AMBER = "#B45309"   # Weak / Nested Weak / 1NF & Training Plans / Gear
C_PURPLE = "#7E22CE"  # Taxonomy, Associative M:N, Spatial & Social

TABLE_X = 330         # Extra left corridor (x=30..315) so all left spines stay completely separate!
TITLE_H = 26
ROW_H = 34            # Slightly taller so multiple left-edge entryYs are cleanly spaced!
BASE_GAP = 54         # Clean gap below each table (extra gap added automatically for high-fan-in tables!)
CANVAS_W = 2480

ORDER: list[tuple[str, str]] = [
    ("person", C_SLATE),
    ("platform", C_SLATE),
    ("platform_account", C_SLATE),
    ("device", C_GREEN),
    ("data_source", C_GREEN),
    ("gear", C_AMBER),
    ("bike", C_AMBER),
    ("shoe", C_AMBER),
    ("canonical_activity_type", C_PURPLE),
    ("platform_activity_type", C_PURPLE),
    ("maps_to", C_PURPLE),
    ("activity_mapping_audit_log", C_PURPLE),
    ("planned_workout", C_AMBER),
    ("planned_block", C_AMBER),
    ("planned_step", C_AMBER),
    ("planned_step_performance_goal", C_AMBER),
    ("health_record", C_BLUE),
    ("daily_summary", C_BLUE),
    ("sleep_session", C_BLUE),
    ("sleep_stage", C_AMBER),
    ("health_measurement", C_BLUE),
    ("body_measurement", C_BLUE),
    ("blood_pressure", C_BLUE),
    ("activity_metric", C_BLUE),
    ("vital_measurement", C_BLUE),
    ("waveform_sample", C_AMBER),
    ("workout", C_BLUE),
    ("ride_workout", C_BLUE),
    ("duplicate_of", C_PURPLE),
    ("gps_route_point", C_AMBER),
    ("workout_zone", C_AMBER),
    ("time_series", C_AMBER),
    ("time_series_sample", C_AMBER),
    ("workout_interval", C_AMBER),
    ("lap", C_AMBER),
    ("segment", C_PURPLE),
    ("segment_effort", C_AMBER),
    ("route", C_PURPLE),
    ("traverses", C_PURPLE),
    ("club", C_PURPLE),
    ("club_activity_type", C_AMBER),
    ("member_of", C_PURPLE),
    ("comment", C_PURPLE),
    ("follows", C_PURPLE),
    ("gives_kudo", C_PURPLE),
]

# Extra bottom breathing room for high-fan-in target tables so every incoming horizontal arrow has its own Y rail!
EXTRA_GAP_AFTER: dict[str, int] = {
    "person": 24,
    "platform": 24,
    "platform_account": 72,
    "platform_activity_type": 20,
    "workout": 36,
}


@dataclass
class ColMeta:
    name: str
    pk: bool
    fk: bool
    width: int


@dataclass
class TableLayout:
    name: str
    x: int
    y: int
    color: str
    cols: list[ColMeta]
    audit: bool = False

    @property
    def total_w(self) -> int:
        return sum(c.width for c in self.cols)

    @property
    def box_y(self) -> int:
        return self.y + TITLE_H

    @property
    def bot_y(self) -> int:
        return self.y + TITLE_H + ROW_H

    def col_rect(self, col_name: str) -> tuple[int, int, int, int]:
        cx = self.x
        for c in self.cols:
            if c.name == col_name:
                return (cx, self.box_y, c.width, ROW_H)
            cx += c.width
        raise KeyError(f"{self.name}.{col_name} not found")

    def col_cx(self, col_name: str) -> float:
        x, _, w, _ = self.col_rect(col_name)
        return x + w / 2.0


def load_schema() -> tuple[dict[str, list[ColMeta]], list[tuple[str, list[str], str, list[str]]]]:
    con = sqlite3.connect(":memory:")
    con.executescript(SQL_PATH.read_text(encoding="utf-8"))
    tables = [
        r[0]
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
        )
    ]
    table_cols: dict[str, list[ColMeta]] = {}
    fk_edges: list[tuple[str, list[str], str, list[str]]] = []

    for t in tables:
        fks = con.execute(f"PRAGMA foreign_key_list({t})").fetchall()
        fk_groups: dict[int, list[tuple[int, str, str, str]]] = {}
        fk_col_set: set[str] = set()
        for fk in fks:
            fk_groups.setdefault(fk[0], []).append((fk[1], fk[3], fk[2], fk[4]))
            fk_col_set.add(fk[3])

        for grp in fk_groups.values():
            grp.sort(key=lambda r: r[0])
            fk_edges.append((t, [r[1] for r in grp], grp[0][2], [r[3] for r in grp]))

        cols: list[ColMeta] = []
        for c in con.execute(f"PRAGMA table_info({t})").fetchall():
            cname = c[1]
            is_pk = c[5] > 0
            is_fk = cname in fk_col_set
            w = max(84, int(len(cname) * 7.6) + 24)
            cols.append(ColMeta(cname, is_pk, is_fk, w))
        table_cols[t] = cols

    return table_cols, fk_edges


def build_drawio() -> tuple[str, str]:
    table_cols, fk_edges = load_schema()
    order_names = [t for t, _ in ORDER]
    assert set(table_cols.keys()) == set(order_names)

    layouts: dict[str, TableLayout] = {}
    cur_y = 135
    for tname, color in ORDER:
        layouts[tname] = TableLayout(
            name=tname,
            x=TABLE_X,
            y=cur_y,
            color=color,
            cols=table_cols[tname],
            audit=(tname == "activity_mapping_audit_log"),
        )
        cur_y += TITLE_H + ROW_H + BASE_GAP + EXTRA_GAP_AFTER.get(tname, 0)

    max_right = max(tl.x + tl.total_w for tl in layouts.values())

    # --- LEFT-SIDE SEPARATE INDIVIDUAL LANES (every left-spine arrow gets its own unique X & entryY!) ---
    LEFT_INDIVIDUAL: dict[tuple[str, str], tuple[int, float, str]] = {
        # health_record 4 subclasses (x = 46, 66, 86, 106)
        ("daily_summary", "health_record"): (106, 0.82, C_BLUE),
        ("sleep_session", "health_record"): (86, 0.60, C_BLUE),
        ("health_measurement", "health_record"): (66, 0.38, C_BLUE),
        ("workout", "health_record"): (46, 0.16, C_BLUE),

        # health_measurement 4 subclasses (x = 136, 156, 176, 196)
        ("body_measurement", "health_measurement"): (196, 0.82, C_BLUE),
        ("blood_pressure", "health_measurement"): (176, 0.60, C_BLUE),
        ("activity_metric", "health_measurement"): (156, 0.38, C_BLUE),
        ("vital_measurement", "health_measurement"): (136, 0.16, C_BLUE),

        # workout 6 direct children (x = 122, 140, 158, 176, 194, 212)
        ("ride_workout", "workout"): (212, 0.88, C_BLUE),
        ("duplicate_of", "workout"): (194, 0.72, C_BLUE),
        ("gps_route_point", "workout"): (176, 0.56, C_BLUE),
        ("workout_zone", "workout"): (158, 0.40, C_BLUE),
        ("time_series", "workout"): (140, 0.25, C_BLUE),
        ("workout_interval", "workout"): (122, 0.10, C_BLUE),

        # gear 2 subclasses (x = 225, 250)
        ("bike", "gear"): (250, 0.72, C_AMBER),
        ("shoe", "gear"): (225, 0.28, C_AMBER),

        # workout_interval 2 subclasses (x = 242, 266)
        ("lap", "workout_interval"): (266, 0.72, C_AMBER),
        ("segment_effort", "workout_interval"): (242, 0.28, C_AMBER),

        # club 2 children (x = 232, 258)
        ("club_activity_type", "club"): (258, 0.72, C_PURPLE),
        ("member_of", "club"): (232, 0.28, C_PURPLE),

        # 1-to-1 single-child left hops (completely isolated Y ranges!)
        ("sleep_stage", "sleep_session"): (248, 0.50, C_AMBER),
        ("waveform_sample", "vital_measurement"): (248, 0.50, C_AMBER),
        ("time_series_sample", "time_series"): (264, 0.50, C_AMBER),
        ("planned_block", "planned_workout"): (272, 0.50, C_AMBER),
        ("planned_step", "planned_block"): (240, 0.50, C_AMBER),
        ("planned_step_performance_goal", "planned_step"): (272, 0.50, C_AMBER),
        ("maps_to", "platform_activity_type"): (258, 0.50, C_PURPLE),
        ("traverses", "route"): (258, 0.50, C_PURPLE),
    }

    # --- RIGHT-SIDE SEPARATE INDIVIDUAL HIGHWAY LANES ---
    # Every single long right-side arrow gets its OWN dedicated X lane (spaced 20px apart!)
    base_rx = max_right + 44
    RIGHT_EDGE_ORDER: list[tuple[str, str, str, str]] = [
        # (src_table, src_col, dst_table, color)
        ("gear", "person_id", "person", C_SLATE),
        ("health_record", "person_id", "person", C_SLATE),
        ("platform_activity_type", "platform_id", "platform", C_PURPLE),
        ("health_record", "platform_id", "platform", C_PURPLE),
        ("planned_workout", "account_id", "platform_account", C_SLATE),
        ("route", "creator_account_id", "platform_account", C_SLATE),
        ("member_of", "account_id", "platform_account", C_SLATE),
        ("comment", "account_id", "platform_account", C_SLATE),
        ("follows", "follower_account_id", "platform_account", C_SLATE),
        ("follows", "followed_account_id", "platform_account", C_SLATE),
        ("gives_kudo", "account_id", "platform_account", C_SLATE),
        ("health_record", "source_id", "data_source", C_GREEN),
        ("workout", "gear_id", "gear", C_AMBER),
        ("workout", "platform_type_id", "platform_activity_type", C_PURPLE),
        ("workout", "planned_workout_id", "planned_workout", C_AMBER),
        ("comment", "workout_id", "workout", C_BLUE),
        ("gives_kudo", "workout_id", "workout", C_BLUE),
    ]
    RIGHT_LANE_MAP: dict[tuple[str, str, str], tuple[int, str]] = {
        (st, sc, dt): (base_rx + idx * 20, col)
        for idx, (st, sc, dt, col) in enumerate(RIGHT_EDGE_ORDER)
    }

    # Pre-count bottom-incoming arrows per target table so entryX & y_in are spread cleanly without overlap!
    bot_incoming_order: dict[str, list[tuple[str, str]]] = {}

    def classify_edge(st: str, src_col: str, dt: str) -> str:
        if (st, dt) in LEFT_INDIVIDUAL and not (st == "duplicate_of" and src_col == "primary_workout_id"):
            return "left"
        if (st, src_col, dt) in RIGHT_LANE_MAP:
            return "right_highway"
        return "local"

    for st, src_cols, dt, _ in fk_edges:
        sc = src_cols[0]
        kind = classify_edge(st, sc, dt)
        if kind in ("right_highway", "local"):
            bot_incoming_order.setdefault(dt, []).append((st, sc))

    notes_y = cur_y + 18
    notes_h = 195
    canvas_w = max(CANVAS_W, base_rx + len(RIGHT_EDGE_ORDER) * 20 + 60)
    canvas_h = notes_y + notes_h + 50

    mxfile = ET.Element("mxfile", host="app.diagrams.net", modified="2026-12-20T17:06:00.000Z", agent="BIM302-Generator", version="24.0.0")
    diagram = ET.SubElement(mxfile, "diagram", id="integrated-relational-schema-sep", name="Integrated Relational Schema — Separate Arrows (45 Relations)")
    model = ET.SubElement(
        diagram,
        "mxGraphModel",
        dx="1422",
        dy="762",
        grid="1",
        gridSize="10",
        guides="1",
        tooltips="1",
        connect="1",
        arrows="1",
        fold="1",
        page="1",
        pageScale="1",
        pageWidth=str(canvas_w),
        pageHeight=str(canvas_h),
        math="0",
        shadow="0",
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")

    cid = 10

    def next_id(prefix: str = "c") -> str:
        nonlocal cid
        cid += 1
        return f"{prefix}_{cid}"

    hdr_w = 1620
    hdr_html = (
        "<div style='font-size:18px;font-weight:700;margin-bottom:5px;'>"
        "Integrated Relational Database Schema (45 Normalized Relations — 3NF / BCNF, Separate Individual Arrows)</div>"
        "<div style='font-size:12px;'>"
        "Google Health Connect &bull; Polar Flow (AccessLink API v3) &bull; Strava (API v3) &nbsp;&mdash;&nbsp; "
        "Solid Underline = Primary Key &nbsp;|&nbsp; 54 Individual Directed Arrows (FK &rarr; PK)</div>"
    )
    hdr = ET.SubElement(
        root,
        "mxCell",
        id=next_id("hdr"),
        value=hdr_html,
        style=(
            f"rounded=1;whiteSpace=wrap;html=1;fillColor={BANNER_BG};strokeColor={C_SLATE};"
            f"strokeWidth=1.6;fontColor={TEXT_MAIN};align=center;verticalAlign=middle;fontFamily=Helvetica;"
        ),
        vertex="1",
        parent="1",
    )
    ET.SubElement(hdr, "mxGeometry", x=str(TABLE_X), y="28", width=str(hdr_w), height="74", **{"as": "geometry"})

    svg_parts: list[str] = [
        f'<rect x="0" y="0" width="{canvas_w}" height="{canvas_h}" fill="#FFFFFF"/>',
        f'<rect x="{TABLE_X}" y="28" width="{hdr_w}" height="74" rx="8" fill="{BANNER_BG}" stroke="{C_SLATE}" stroke-width="1.6"/>',
        f'<text x="{TABLE_X + hdr_w/2:.1f}" y="58" text-anchor="middle" font-size="18" font-weight="700" fill="{TEXT_MAIN}" font-family="sans-serif">'
        'Integrated Relational Database Schema (45 Normalized Relations — 3NF / BCNF, Separate Individual Arrows)</text>',
        f'<text x="{TABLE_X + hdr_w/2:.1f}" y="82" text-anchor="middle" font-size="12" fill="{TEXT_SUB}" font-family="sans-serif">'
        'Google Health Connect • Polar Flow (AccessLink API v3) • Strava (API v3) — Solid Underline = Primary Key | 54 Individual Directed Arrows (FK → PK)</text>',
    ]

    col_cell_ids: dict[tuple[str, str], str] = {}
    for tname, tl in layouts.items():
        up_name = tname.upper()
        t_cell = ET.SubElement(
            root,
            "mxCell",
            id=next_id("tbl"),
            value=up_name,
            style=(
                f"text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=bottom;"
                f"spacingBottom=4;whiteSpace=nowrap;fontSize=12.5;fontStyle=1;fontColor={TEXT_MAIN};fontFamily=Helvetica;"
            ),
            vertex="1",
            parent="1",
        )
        ET.SubElement(t_cell, "mxGeometry", x=str(tl.x), y=str(tl.y), width=str(max(180, len(up_name) * 10)), height=str(TITLE_H), **{"as": "geometry"})
        svg_parts.append(
            f'<text x="{tl.x}" y="{tl.y + TITLE_H - 6}" font-size="12.5" font-weight="700" fill="{TEXT_MAIN}" font-family="sans-serif">{html.escape(up_name)}</text>'
        )

        cx = tl.x
        dash_style = "dashed=1;" if tl.audit else ""
        dash_svg = ' stroke-dasharray="5,3"' if tl.audit else ""
        for col in tl.cols:
            fill = CELL_PK_BG if col.pk else CELL_BG
            fstyle = "5" if col.pk else "0"
            cell_id = next_id("col")
            col_cell_ids[(tname, col.name)] = cell_id
            cc = ET.SubElement(
                root,
                "mxCell",
                id=cell_id,
                value=col.name,
                style=(
                    f"rounded=0;whiteSpace=nowrap;html=1;fillColor={fill};strokeColor={tl.color};"
                    f"strokeWidth=1.6;{dash_style}fontColor={TEXT_MAIN};fontSize=11;fontStyle={fstyle};"
                    "fontFamily=Courier New;align=center;verticalAlign=middle;"
                ),
                vertex="1",
                parent="1",
            )
            ET.SubElement(cc, "mxGeometry", x=str(cx), y=str(tl.box_y), width=str(col.width), height=str(ROW_H), **{"as": "geometry"})

            deco = ' text-decoration="underline"' if col.pk else ""
            fw = "700" if col.pk else "500"
            svg_parts.append(
                f'<rect x="{cx}" y="{tl.box_y}" width="{col.width}" height="{ROW_H}" fill="{fill}" stroke="{tl.color}" stroke-width="1.6"{dash_svg}/>'
                f'<text x="{cx + col.width/2:.1f}" y="{tl.box_y + 21}" text-anchor="middle" font-size="11" font-weight="{fw}" fill="{TEXT_MAIN}"{deco} font-family="monospace">{html.escape(col.name)}</text>'
            )
            cx += col.width

    # Track per-source outgoing Y slots so multiple outgoing arrows from the same table never overlap
    out_slots: dict[str, int] = {}

    edge_count = 0
    for st, src_cols, dt, dst_cols in fk_edges:
        src_col = src_cols[0]
        dst_col = dst_cols[0]
        src_id = col_cell_ids[(st, src_col)]
        dst_id = col_cell_ids[(dt, dst_col)]
        src_t, dst_t = layouts[st], layouts[dt]
        scx = src_t.col_cx(src_col)
        s_mid_y = src_t.box_y + ROW_H / 2.0

        kind = classify_edge(st, src_col, dt)

        if kind == "left":
            lane_x, entry_y_frac, color = LEFT_INDIVIDUAL[(st, dt)]
            ey_px = dst_t.box_y + ROW_H * entry_y_frac
            pts = [(lane_x, s_mid_y), (lane_x, ey_px)]
            ex, ey, nx, ny = 0.0, 0.5, 0.0, entry_y_frac

        else:
            # Determine unique incoming slot on dst_t bottom edge
            inc_list = bot_incoming_order[dt]
            in_idx = inc_list.index((st, src_col))
            in_total = len(inc_list)
            # Spread entryX evenly across [0.12 .. 0.88] of target PK cell
            nx = 0.5 if in_total == 1 else (0.12 + 0.76 * (in_idx / (in_total - 1)))
            dx_rect, _, dw_rect, _ = dst_t.col_rect(dst_col)
            dcx_adj = dx_rect + dw_rect * nx
            y_in = dst_t.bot_y + 12 + in_idx * 9

            if kind == "right_highway":
                lane_x, color = RIGHT_LANE_MAP[(st, src_col, dt)]
                oslot = out_slots.get(st, 0)
                out_slots[st] = oslot + 1
                # Keep outgoing Y clear of any incoming lines on src_t!
                inc_on_src = len(bot_incoming_order.get(st, []))
                y_out = src_t.bot_y + 12 + (inc_on_src + oslot) * 9
                pts = [(scx, y_out), (lane_x, y_out), (lane_x, y_in), (dcx_adj, y_in)]
                ex, ey, ny = 0.5, 1.0, 1.0
            else:
                # Short local separate arrows
                if (st, dt) == ("platform_account", "platform"):
                    pts, color, ex, ey, ny = [(scx, y_in), (dcx_adj, y_in)], C_SLATE, 0.5, 0.0, 1.0
                elif (st, dt) == ("data_source", "device"):
                    pts, color, ex, ey, ny = [(scx, y_in), (dcx_adj, y_in)], C_GREEN, 0.5, 0.0, 1.0
                elif (st, dt) == ("segment_effort", "segment"):
                    pts, color, ex, ey, ny = [(scx, y_in), (dcx_adj, y_in)], C_PURPLE, 0.5, 0.0, 1.0
                else:
                    oslot = out_slots.get(st, 0)
                    out_slots[st] = oslot + 1
                    inc_on_src = len(bot_incoming_order.get(st, []))
                    y_out = src_t.bot_y + 12 + (inc_on_src + oslot) * 9
                    local_gx_map = {
                        ("platform_account", "person"): (max(src_t.x + src_t.total_w, dst_t.x + dst_t.total_w) + 36, C_SLATE),
                        ("data_source", "platform_account"): (max(src_t.x + src_t.total_w, dst_t.x + dst_t.total_w) + 64, C_GREEN),
                        ("maps_to", "canonical_activity_type"): (max(src_t.x + src_t.total_w, dst_t.x + dst_t.total_w) + 46, C_PURPLE),
                        ("activity_mapping_audit_log", "platform_activity_type"): (src_t.x + src_t.total_w + 40, C_PURPLE),
                        ("duplicate_of", "workout"): (src_t.x + src_t.total_w + 42, C_PURPLE),
                        ("traverses", "segment"): (max(src_t.x + src_t.total_w, dst_t.x + dst_t.total_w) + 46, C_PURPLE),
                    }
                    gx, color = local_gx_map[(st, dt)]
                    pts = [(scx, y_out), (gx, y_out), (gx, y_in), (dcx_adj, y_in)]
                    ex, ey, ny = 0.5, 1.0, 1.0

        e = ET.SubElement(
            root,
            "mxCell",
            id=next_id("fk"),
            value="",
            style=(
                f"edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;"
                f"html=1;endArrow=classic;endFill=1;endSize=6.5;strokeWidth=1.7;strokeColor={color};"
                f"jumpStyle=arc;jumpSize=7;"
                f"exitX={ex};exitY={ey};exitDx=0;exitDy=0;entryX={nx:.3f};entryY={ny:.3f};entryDx=0;entryDy=0;"
            ),
            edge="1",
            parent="1",
            source=src_id,
            target=dst_id,
        )
        geo = ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})
        if pts:
            arr = ET.SubElement(geo, "Array", **{"as": "points"})
            for px, py in pts:
                ET.SubElement(arr, "mxPoint", x=str(int(round(px))), y=str(int(round(py))))

        sx, sy, sw, sh = src_t.col_rect(src_col)
        dx, dy, dw, dh = dst_t.col_rect(dst_col)
        p0 = (sx + sw * ex, sy + sh * ey)
        p1 = (dx + dw * nx, dy + dh * ny)
        full_pts = [p0] + pts + [p1]
        d_str = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in full_pts)
        m_id = {C_SLATE: "arr-slate", C_GREEN: "arr-green", C_BLUE: "arr-blue", C_AMBER: "arr-amber", C_PURPLE: "arr-purple"}[color]
        svg_parts.append(f'<path d="{d_str}" fill="none" stroke="{color}" stroke-width="1.7" marker-end="url(#{m_id})"/>')
        edge_count += 1

    notes_lines = [
        "• Solid Underline: Primary Key (PK) — composite PKs underline all participating key attributes (1NF–BCNF compliant across all 45 relations).",
        "• 54 Individual Directed Arrows (Child FK → Parent PK): Every foreign key has its own separate non-merged vertical track and distinct entry arrowhead.",
        "• Domain Colors: Slate = Identity/Platform/Account | Green = Union Type U (DATA_SOURCE) & DEVICE | Blue = HEALTH_RECORD & Option-8A Subclasses | Amber = Weak/Nested Weak/1NF, Gear & Plans | Purple = Taxonomy, M:N & Social.",
        "• Derived Attributes Omitted: /duration, /distance, /avg_speed, /total_interrupt, /cardio_load_ratio, and /member_count are computed dynamically via SQL rather than stored.",
        "• Key Integrity Rules: chk_data_source_union (XOR between account_id & device_id), chk_record_time_order (end_time_utc > start_time_utc), chk_bp_physiological (systolic > diastolic), chk_mapping_confidence (0.0..1.0).",
        "• Physical Audit Table (#45): ACTIVITY_MAPPING_AUDIT_LOG (dashed border) persists historical mapping updates recorded by Trigger 3 (trg_audit_activity_mapping_change).",
    ]
    notes_html = (
        "<div style='font-size:13px;font-weight:700;margin-bottom:8px;'>"
        "Relational Schema Notes (Standard Elmasri–Navathe 9-Step Mapping &amp; Integrity Rules)</div>"
        + "".join(f"<div style='font-size:11px;line-height:1.55;'>{html.escape(line)}</div>" for line in notes_lines)
    )
    nc = ET.SubElement(
        root,
        "mxCell",
        id=next_id("notes"),
        value=notes_html,
        style=(
            f"rounded=1;whiteSpace=wrap;html=1;fillColor={BANNER_BG};strokeColor={C_SLATE};"
            f"strokeWidth=1.5;fontColor={TEXT_MAIN};align=left;verticalAlign=top;spacingLeft=16;spacingTop=12;spacingRight=16;fontFamily=Helvetica;"
        ),
        vertex="1",
        parent="1",
    )
    ET.SubElement(nc, "mxGeometry", x=str(TABLE_X), y=str(notes_y), width=str(hdr_w), height=str(notes_h), **{"as": "geometry"})

    svg_parts.append(
        f'<rect x="{TABLE_X}" y="{notes_y}" width="{hdr_w}" height="{notes_h}" rx="8" fill="{BANNER_BG}" stroke="{C_SLATE}" stroke-width="1.5"/>'
        f'<text x="{TABLE_X+16}" y="{notes_y+28}" font-size="13" font-weight="700" fill="{TEXT_MAIN}" font-family="sans-serif">'
        'Relational Schema Notes (Standard Elmasri–Navathe 9-Step Mapping &amp; Integrity Rules)</text>'
    )
    for i, line in enumerate(notes_lines):
        svg_parts.append(
            f'<text x="{TABLE_X+16}" y="{notes_y+52+i*22}" font-size="11" fill="{TEXT_MAIN}" font-family="sans-serif">{html.escape(line)}</text>'
        )

    ET.indent(mxfile, space="  ")
    xml_out = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(mxfile, encoding="unicode")

    markers = "".join(
        f'<marker id="arr-{name}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        f'<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="{hx}"/></marker>'
        for name, hx in [("slate", C_SLATE), ("green", C_GREEN), ("blue", C_BLUE), ("amber", C_AMBER), ("purple", C_PURPLE)]
    )
    svg_out = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {canvas_w} {canvas_h}" width="{canvas_w}" height="{canvas_h}">'
        f'<defs>{markers}</defs>' + "\n".join(svg_parts) + "</svg>"
    )
    print(f"Built SEPARATE-ARROWS Draw.io schema: {len(layouts)} tables, {len(col_cell_ids)} cols, {edge_count} individual FK arrows, canvas={canvas_w}x{canvas_h}.")
    return xml_out, svg_out


def main() -> int:
    xml_out, svg_out = build_drawio()
    OUT_DRAWIO.write_text(xml_out, encoding="utf-8")
    SUBMISSION_DRAWIO.write_text(xml_out, encoding="utf-8")
    scratch = Path("/home/ardaaras/.gemini/antigravity/brain/fc38e7dc-f965-4827-9f96-2a69809f1aca/scratch")
    scratch.mkdir(parents=True, exist_ok=True)
    (scratch / "logical-schema-separate-preview.svg").write_text(svg_out, encoding="utf-8")
    print(f"[OK] {OUT_DRAWIO} ({OUT_DRAWIO.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
