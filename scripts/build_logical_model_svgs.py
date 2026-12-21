#!/usr/bin/env python3
"""
BIM302 — Elmasri–Navathe Step-by-Step Logical Model SVG Diagram Generator.
Every FK arrow targets the exact referenced PK column(s) (never a non-PK column),
every relation displays its complete non-derived column set matching 03-schema.sql,
and orthogonal routes are laid out for zero box overlaps and zero arrow crossings.
"""

from __future__ import annotations

import html
from dataclasses import dataclass


# Unified BIM302 Palette
NAVY = "#1E3A8A"
BLUE = "#1D4ED8"
PK_BG = "#DBEAFE"
PKFK_BG = "#E0E7FF"
FK_BG = "#FEF3C7"
FK_TEXT = "#92400E"
ARROW = "#1E40AF"
ARROW_DASH = "#475569"
TEXT = "#0F172A"
MUTED = "#475569"


@dataclass
class Col:
    name: str
    pk: bool = False
    fk: bool = False
    warn: bool = False
    width: int = 0

    def __post_init__(self) -> None:
        if self.width == 0:
            self.width = max(54, int(len(self.name) * 6.0) + 14)


@dataclass
class RelBox:
    id: str
    name: str
    cols: list[Col]
    x: int
    y: int
    muted: bool = False
    title_below: bool = False
    dashed_border: bool = False
    title_y_override: int | None = None
    h_title: int = 19
    h_row: int = 23

    @property
    def total_w(self) -> int:
        return sum(c.width for c in self.cols)

    @property
    def total_h(self) -> int:
        return self.h_title + self.h_row

    def col_x_center(self, col_name: str) -> float:
        cx = self.x
        for c in self.cols:
            if c.name == col_name:
                return cx + c.width / 2
            cx += c.width
        return self.x + self.total_w / 2

    def cols_span_center(self, col_names: list[str]) -> float:
        xs = []
        cx = self.x
        for c in self.cols:
            if c.name in col_names:
                xs.append((cx, cx + c.width))
            cx += c.width
        if not xs:
            return self.x + self.total_w / 2
        return (min(a for a, _ in xs) + max(b for _, b in xs)) / 2

    def top_y(self) -> float:
        return self.y if self.title_below else (self.y + self.h_title)

    def bot_y(self) -> float:
        return (self.y + self.h_row) if self.title_below else (self.y + self.total_h)


class SvgCanvas:
    def __init__(self, width: int, height: int) -> None:
        self.w = width
        self.h = height
        self.boxes: dict[str, RelBox] = {}
        self.elements: list[str] = []

    def add_box(self, box: RelBox) -> RelBox:
        self.boxes[box.id] = box
        return box

    def add_raw(self, svg_frag: str) -> None:
        self.elements.append(svg_frag)

    def draw_box(self, b: RelBox) -> str:
        parts = []
        title_color = "#B91C1C" if b.dashed_border else (MUTED if b.muted else NAVY)
        if b.title_y_override is not None:
            title_y = b.title_y_override
        else:
            title_y = (b.y + b.h_row + 13) if b.title_below else (b.y + 13)
        parts.append(
            f'<text x="{b.x}" y="{title_y}" font-size="9.8" font-weight="700" '
            f'fill="{title_color}" font-family="ui-sans-serif, system-ui, sans-serif">{html.escape(b.name)}</text>'
        )

        cy = b.y if b.title_below else (b.y + b.h_title)
        cx = b.x
        stroke = "#DC2626" if b.dashed_border else ("#CBD5E1" if b.muted else NAVY)
        dash = ' stroke-dasharray="4,2.5"' if b.dashed_border else ""
        for c in b.cols:
            if c.warn:
                fill = "#FEE2E2"
            elif b.muted:
                fill = "#F8FAFC"
            elif c.pk and c.fk:
                fill = PKFK_BG
            elif c.pk:
                fill = PK_BG
            elif c.fk:
                fill = FK_BG
            else:
                fill = "#FFFFFF"
            parts.append(
                f'<rect x="{cx}" y="{cy}" width="{c.width}" height="{b.h_row}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="{"1" if b.muted else "1.1"}"{dash}/>'
            )
            txt_fill = "#991B1B" if c.warn else (MUTED if b.muted else (FK_TEXT if (c.fk and not c.pk) else TEXT))
            deco = ' text-decoration="underline"' if c.pk else ""
            weight = "700" if (c.pk or c.warn) else ("600" if c.fk else "400")
            parts.append(
                f'<text x="{cx + c.width/2:.1f}" y="{cy + 14.8}" text-anchor="middle" '
                f'font-size="8.2" font-weight="{weight}" fill="{txt_fill}"{deco} '
                f'font-family="ui-monospace, JetBrains Mono, DejaVu Sans Mono, monospace">{html.escape(c.name)}</text>'
            )
            cx += c.width
        return "\n".join(parts)

    def fd_arc(
        self,
        box: RelBox,
        src_cols: list[str],
        dst_cols: list[str],
        above: bool = True,
        y_rail: float = 0.0,
        color: str = ARROW,
        dashed: bool = False,
        label: str = "",
    ) -> None:
        sx = box.cols_span_center(src_cols)
        dx = box.cols_span_center(dst_cols)
        y_edge = box.top_y() if above else box.bot_y()
        marker = "url(#arr-red)" if color == "#DC2626" else ("url(#arr-green)" if color == "#15803D" else "url(#arr-blue)")
        dash = ' stroke-dasharray="4,2.5"' if dashed else ""
        # Draw source stems for each src_col if multiple
        if len(src_cols) > 1:
            xs = [box.col_x_center(cn) for cn in src_cols]
            x_min, x_max = min(xs), max(xs)
            y_join = (y_edge - 6) if above else (y_edge + 6)
            for x in xs:
                self.elements.append(f'<line x1="{x:.1f}" y1="{y_edge:.1f}" x2="{x:.1f}" y2="{y_join:.1f}" stroke="{color}" stroke-width="1.15"{dash}/>')
            self.elements.append(f'<line x1="{x_min:.1f}" y1="{y_join:.1f}" x2="{x_max:.1f}" y2="{y_join:.1f}" stroke="{color}" stroke-width="1.15"{dash}/>')
            start_y = y_join
        else:
            start_y = y_edge

        # Draw main trunk to destination rail
        if len(dst_cols) == 1:
            d = f"M {sx:.1f} {start_y:.1f} L {sx:.1f} {y_rail:.1f} L {dx:.1f} {y_rail:.1f} L {dx:.1f} {y_edge + (-1 if above else 1):.1f}"
            self.elements.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.15"{dash} marker-end="{marker}"/>')
        else:
            dxs = [box.col_x_center(cn) for cn in dst_cols]
            rx1 = min(min(dxs), sx)
            rx2 = max(max(dxs), sx)
            self.elements.append(f'<line x1="{sx:.1f}" y1="{start_y:.1f}" x2="{sx:.1f}" y2="{y_rail:.1f}" stroke="{color}" stroke-width="1.15"{dash}/>')
            self.elements.append(f'<line x1="{rx1:.1f}" y1="{y_rail:.1f}" x2="{rx2:.1f}" y2="{y_rail:.1f}" stroke="{color}" stroke-width="1.15"{dash}/>')
            for dxi in dxs:
                self.elements.append(
                    f'<line x1="{dxi:.1f}" y1="{y_rail:.1f}" x2="{dxi:.1f}" y2="{y_edge + (-1 if above else 1):.1f}" '
                    f'stroke="{color}" stroke-width="1.15"{dash} marker-end="{marker}"/>'
                )
        if label:
            lx = (sx + dx) / 2
            ly = (y_rail - 4) if above else (y_rail + 10.5)
            self.elements.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="7.6" font-weight="700" '
                f'fill="{color}" font-family="ui-sans-serif, system-ui, sans-serif">{html.escape(label)}</text>'
            )

    def decomp_arrow(self, x1: float, x2: float, y: float, label: str) -> None:
        self.elements.append(
            f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" stroke="{NAVY}" stroke-width="2" marker-end="url(#arr-blue)"/>'
            f'<text x="{(x1+x2)/2:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="8.2" font-weight="700" '
            f'fill="{NAVY}" font-family="ui-sans-serif, system-ui, sans-serif">{html.escape(label)}</text>'
        )

    def arrow_orth(
        self,
        pts: list[tuple[float, float]],
        color: str = ARROW,
        dashed: bool = False,
        label: str = "",
        label_pos: tuple[float, float] | None = None,
    ) -> None:
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        dash = ' stroke-dasharray="4,3"' if dashed else ""
        marker = "url(#arr-muted)" if dashed else "url(#arr-blue)"
        self.elements.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.25"{dash} marker-end="{marker}"/>'
        )
        if label and label_pos:
            lx, ly = label_pos
            lw = len(label) * 5.0 + 8
            self.elements.append(
                f'<rect x="{lx - lw/2:.1f}" y="{ly - 8.5:.1f}" width="{lw:.1f}" height="12" rx="2.5" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="0.7"/>'
                f'<text x="{lx:.1f}" y="{ly + 0.5:.1f}" text-anchor="middle" font-size="7.3" font-weight="600" '
                f'fill="{NAVY}" font-family="ui-sans-serif, system-ui, sans-serif">{html.escape(label)}</text>'
            )

    def render(self) -> str:
        box_svgs = "\n".join(self.draw_box(b) for b in self.boxes.values())
        extra = "\n".join(self.elements)
        return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="100%" style="display:block; background:#FFFFFF; border:1px solid #CBD5E1; border-radius:6px;">
  <defs>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="{ARROW}"/>
    </marker>
    <marker id="arr-muted" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="{ARROW_DASH}"/>
    </marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#DC2626"/>
    </marker>
    <marker id="arr-green" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#15803D"/>
    </marker>
  </defs>
  {box_svgs}
  {extra}
</svg>'''


def legend_svg() -> str:
    return (
        '<div style="display:flex; flex-wrap:wrap; gap:12px; align-items:center; font-size:8pt; color:#334155; '
        'margin:4px 0 8px 0; padding:5px 10px; background:#F8FAFC; border:1px solid #E2E8F0; border-radius:5px;">'
        '<span><strong style="color:#0F172A;">Legend:</strong></span>'
        '<span><span style="display:inline-block;padding:1px 5px;background:#DBEAFE;border:1px solid #1E3A8A;text-decoration:underline;font-family:monospace;font-weight:700;">pk_col</span> Primary Key</span>'
        '<span><span style="display:inline-block;padding:1px 5px;background:#FEF3C7;border:1px solid #1E3A8A;color:#92400E;font-family:monospace;font-weight:600;">fk_col</span> Foreign Key</span>'
        '<span><span style="display:inline-block;padding:1px 5px;background:#E0E7FF;border:1px solid #1E3A8A;text-decoration:underline;font-family:monospace;font-weight:700;">pk_fk</span> Shared PK + FK</span>'
        '<span><span style="display:inline-block;padding:1px 5px;background:#F8FAFC;border:1px solid #CBD5E1;color:#475569;font-family:monospace;">ctx</span> Context table</span>'
        '<span style="color:#1E40AF;font-weight:600;">&#8594; FK &#8594; Referenced PK Column</span>'
        "</div>"
    )


# ---------------------------------------------------------------------------
# STEP 1: Regular (Strong) Entities (13 Tables — Complete Non-FK Scalar Columns)
# ---------------------------------------------------------------------------
def svg_step1() -> str:
    c = SvgCanvas(960, 405)
    rows = [
        [
            RelBox("person", "person", [Col("person_id", pk=True), Col("first_name"), Col("last_name"), Col("birthdate"), Col("sex")], 16, 12),
            RelBox("platform", "platform", [Col("platform_id", pk=True), Col("platform_name"), Col("default_priority")], 530, 12),
        ],
        [
            RelBox("platform_account", "platform_account", [Col("account_id", pk=True), Col("external_user_id"), Col("privacy_level"), Col("created_at_utc")], 16, 68),
            RelBox("device", "device", [Col("device_id", pk=True), Col("manufacturer"), Col("model"), Col("display_name"), Col("device_type")], 460, 68),
        ],
        [
            RelBox("gear", "gear", [Col("gear_id", pk=True), Col("name"), Col("brand_name"), Col("model_name"), Col("gear_type")], 16, 124),
            RelBox("canonical_activity_type", "canonical_activity_type", [Col("canonical_type_id", pk=True), Col("canonical_name"), Col("sport_category")], 480, 124),
        ],
        [
            RelBox("platform_activity_type", "platform_activity_type", [Col("platform_type_id", pk=True), Col("raw_code"), Col("raw_name")], 16, 180),
            RelBox("planned_workout", "planned_workout", [Col("plan_id", pk=True), Col("title"), Col("start_date"), Col("duration_sec"), Col("has_explicit_time")], 365, 180),
        ],
        [
            RelBox("health_record", "health_record", [Col("record_id", pk=True), Col("record_category"), Col("start_time_utc"), Col("end_time_utc"), Col("client_record_id"), Col("last_modified_time_utc")], 16, 236),
        ],
        [
            RelBox("segment", "segment", [Col("segment_id", pk=True), Col("name"), Col("distance_m"), Col("average_grade_pct"), Col("polyline")], 16, 292),
            RelBox("route", "route", [Col("route_id", pk=True), Col("name"), Col("distance_m"), Col("polyline")], 515, 292),
        ],
        [
            RelBox("club", "club", [Col("club_id", pk=True), Col("name"), Col("city"), Col("country"), Col("is_private")], 16, 348),
            RelBox("comment", "comment", [Col("comment_id", pk=True), Col("body_text"), Col("created_at_utc")], 515, 348),
        ],
    ]
    for grp in rows:
        for b in grp:
            c.add_box(b)
    return c.render()


# ---------------------------------------------------------------------------
# STEP 2: Weak & Nested Weak Entities (9 Tables — Exact PK Column Targeting)
# ---------------------------------------------------------------------------
def svg_step2() -> str:
    c = SvgCanvas(960, 520)

    # Group 1: workout -> 4 direct weak children + nested time_series_sample below time_series
    w = c.add_box(RelBox("workout", "workout", [Col("record_id", pk=True)], 16, 12, muted=True))
    wi = c.add_box(RelBox("workout_interval", "workout_interval", [Col("record_id", pk=True, fk=True), Col("start_time_utc", pk=True), Col("end_time_utc"), Col("distance_m"), Col("interval_type")], 150, 12))
    gps = c.add_box(RelBox("gps_route_point", "gps_route_point", [Col("record_id", pk=True, fk=True), Col("point_time_utc", pk=True), Col("latitude"), Col("longitude"), Col("altitude_m"), Col("horizontal_accuracy_m"), Col("vertical_accuracy_m")], 150, 68))
    wz = c.add_box(RelBox("workout_zone", "workout_zone", [Col("record_id", pk=True, fk=True), Col("zone_type", pk=True), Col("zone_index", pk=True), Col("lower_limit"), Col("upper_limit"), Col("time_in_zone_sec")], 150, 124))
    ts = c.add_box(RelBox("time_series", "time_series", [Col("record_id", pk=True, fk=True), Col("series_type", pk=True), Col("unit"), Col("sampling_rate_sec")], 150, 180))
    # Place time_series_sample DIRECTLY BELOW time_series so FK points straight up to (record_id, series_type)!
    tss = c.add_box(RelBox("time_series_sample", "time_series_sample", [Col("record_id", pk=True, fk=True), Col("series_type", pk=True, fk=True), Col("sample_time_utc", pk=True), Col("value")], 190, 256, title_below=True))

    wx = w.col_x_center("record_id")
    # workout has 1 column (record_id), so hitting right edge of workout hits record_id cleanly
    c.arrow_orth([(wi.x, wi.y + wi.h_title + 11.5), (w.x + w.total_w + 1, w.y + w.h_title + 11.5)])
    for child in (gps, wz, ts):
        cy = child.y + child.h_title + 11.5
        c.arrow_orth([(child.x, cy), (wx, cy), (wx, w.bot_y() + 1)])

    # Nested weak arrow: time_series_sample.(record_id, series_type) -> time_series.(record_id, series_type)
    tss_fk_x = tss.cols_span_center(["record_id", "series_type"])
    ts_pk_x = ts.cols_span_center(["record_id", "series_type"])
    c.arrow_orth([(tss_fk_x, tss.top_y()), (tss_fk_x, 238), (ts_pk_x, 238), (ts_pk_x, ts.bot_y() + 1)])

    # Divider
    c.add_raw('<line x1="16" y1="306" x2="944" y2="306" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Group 2: sleep_session -> sleep_stage & vital_measurement -> waveform_sample
    ss = c.add_box(RelBox("sleep_session", "sleep_session", [Col("record_id", pk=True)], 16, 318, muted=True))
    st = c.add_box(RelBox("sleep_stage", "sleep_stage", [Col("record_id", pk=True, fk=True), Col("start_time_utc", pk=True), Col("end_time_utc"), Col("stage_type")], 150, 318))
    c.arrow_orth([(st.x, st.y + st.h_title + 11.5), (ss.x + ss.total_w + 1, ss.y + ss.h_title + 11.5)])

    vm = c.add_box(RelBox("vital_measurement", "vital_measurement", [Col("record_id", pk=True)], 545, 318, muted=True))
    wf = c.add_box(RelBox("waveform_sample", "waveform_sample", [Col("record_id", pk=True, fk=True), Col("time_delta_ms", pk=True), Col("value")], 680, 318))
    c.arrow_orth([(wf.x, wf.y + wf.h_title + 11.5), (vm.x + vm.total_w + 1, vm.y + vm.h_title + 11.5)])

    # Divider
    c.add_raw('<line x1="16" y1="374" x2="944" y2="374" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Group 3: planned_workout -> planned_block -> planned_step (directly below so FK hits (plan_id, block_order)!)
    pw = c.add_box(RelBox("planned_workout", "planned_workout", [Col("plan_id", pk=True)], 16, 386, muted=True))
    pb = c.add_box(RelBox("planned_block", "planned_block", [Col("plan_id", pk=True, fk=True), Col("block_order", pk=True), Col("repetitions"), Col("description")], 150, 386))
    ps = c.add_box(RelBox("planned_step", "planned_step", [Col("plan_id", pk=True, fk=True), Col("block_order", pk=True, fk=True), Col("step_order", pk=True), Col("exercise_category"), Col("completion_goal")], 190, 464, title_below=True))

    c.arrow_orth([(pb.x, pb.y + pb.h_title + 11.5), (pw.x + pw.total_w + 1, pw.y + pw.h_title + 11.5)])
    ps_fk_x = ps.cols_span_center(["plan_id", "block_order"])
    pb_pk_x = pb.cols_span_center(["plan_id", "block_order"])
    c.arrow_orth([(ps_fk_x, ps.top_y()), (ps_fk_x, 444), (pb_pk_x, 444), (pb_pk_x, pb.bot_y() + 1)])

    return c.render()


# ---------------------------------------------------------------------------
# STEP 3: Binary 1:1 Relationship (FULFILLS — Complete Columns)
# ---------------------------------------------------------------------------
def svg_step3() -> str:
    c = SvgCanvas(960, 114)
    w = c.add_box(RelBox("workout", "workout", [Col("record_id", pk=True, fk=True), Col("title"), Col("distance_m"), Col("planned_workout_id", fk=True)], 16, 20))
    pw = c.add_box(RelBox("planned_workout", "planned_workout", [Col("plan_id", pk=True), Col("title"), Col("start_date"), Col("duration_sec"), Col("has_explicit_time")], 515, 20, muted=True))

    fx = w.col_x_center("planned_workout_id")
    tx = pw.col_x_center("plan_id")
    c.arrow_orth([(fx, w.bot_y()), (fx, 90), (tx, 90), (tx, pw.bot_y() + 1)])
    return c.render()


# ---------------------------------------------------------------------------
# STEP 4: Binary 1:N Relationships (All 14 FK Arrows — ZERO Crossings!)
# ---------------------------------------------------------------------------
def svg_step4() -> str:
    c = SvgCanvas(960, 520)

    # Band 1: HAS_ACCOUNT, HOSTS, DEFINES (Targets placed cleanly above FKs — 0 crossings!)
    p1 = c.add_box(RelBox("p1", "person", [Col("person_id", pk=True)], 95, 10, muted=True))
    pl1 = c.add_box(RelBox("pl1", "platform", [Col("platform_id", pk=True)], 460, 10, muted=True))

    pa = c.add_box(RelBox("pa", "platform_account", [Col("account_id", pk=True), Col("person_id", fk=True), Col("platform_id", fk=True), Col("external_user_id")], 16, 92, title_below=True))
    pat = c.add_box(RelBox("pat", "platform_activity_type", [Col("platform_type_id", pk=True), Col("platform_id", fk=True), Col("raw_code")], 575, 92, title_below=True))

    c.arrow_orth([(pa.col_x_center("person_id"), pa.top_y()), (pa.col_x_center("person_id"), 72), (p1.col_x_center("person_id"), 72), (p1.col_x_center("person_id"), p1.bot_y() + 1)])
    c.arrow_orth([(pa.col_x_center("platform_id"), pa.top_y()), (pa.col_x_center("platform_id"), 72), (pl1.col_x_center("platform_id") - 10, 72), (pl1.col_x_center("platform_id") - 10, pl1.bot_y() + 1)])
    c.arrow_orth([(pat.col_x_center("platform_id"), pat.top_y()), (pat.col_x_center("platform_id"), 72), (pl1.col_x_center("platform_id") + 10, 72), (pl1.col_x_center("platform_id") + 10, pl1.bot_y() + 1)])

    # Band 2: HAS_RECORD, PRODUCED_BY, INGESTED_FROM (3 straight vertical arrows — 0 crossings!)
    c.add_raw('<line x1="16" y1="142" x2="944" y2="142" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')
    hr = c.add_box(RelBox("hr", "health_record", [Col("record_id", pk=True), Col("person_id", fk=True, width=115), Col("source_id", fk=True, width=115), Col("platform_id", fk=True, width=115), Col("record_category")], 16, 228, title_below=True))
    p2 = c.add_box(RelBox("p2", "person", [Col("person_id", pk=True)], 105, 152, muted=True))
    ds = c.add_box(RelBox("ds", "data_source", [Col("source_id", pk=True)], 222, 152, muted=True))
    pl2 = c.add_box(RelBox("pl2", "platform", [Col("platform_id", pk=True)], 338, 152, muted=True))

    # Also put OWNS (gear.person_id -> person) right next to Band 2 cleanly with a REAL arrow!
    p_own = c.add_box(RelBox("p_own", "person", [Col("person_id", pk=True)], 705, 152, muted=True))
    g_own = c.add_box(RelBox("g_own", "gear", [Col("gear_id", pk=True), Col("person_id", fk=True), Col("name")], 635, 228, title_below=True))

    c.arrow_orth([(hr.col_x_center("person_id"), hr.top_y()), (hr.col_x_center("person_id"), p2.bot_y() + 1)])
    c.arrow_orth([(hr.col_x_center("source_id"), hr.top_y()), (hr.col_x_center("source_id"), ds.bot_y() + 1)])
    c.arrow_orth([(hr.col_x_center("platform_id"), hr.top_y()), (hr.col_x_center("platform_id"), pl2.bot_y() + 1)])
    c.arrow_orth([(g_own.col_x_center("person_id"), g_own.top_y()), (g_own.col_x_center("person_id"), p_own.bot_y() + 1)])

    # Band 3: CLASSIFIED_AS, USES_GEAR, PERFORMED_ON (Targets directly above FKs — 0 crossings!)
    c.add_raw('<line x1="16" y1="280" x2="944" y2="280" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')
    w = c.add_box(RelBox("w", "workout", [Col("record_id", pk=True, fk=True), Col("platform_type_id", fk=True, width=130), Col("gear_id", fk=True, width=110)], 16, 366, title_below=True))
    pat2 = c.add_box(RelBox("pat2", "platform_activity_type", [Col("platform_type_id", pk=True)], 92, 290, muted=True))
    g2 = c.add_box(RelBox("g2", "gear", [Col("gear_id", pk=True)], 240, 290, muted=True))

    # segment_effort with FULL composite PK (record_id, start_time_utc)!
    se = c.add_box(RelBox("se", "segment_effort", [Col("record_id", pk=True, fk=True), Col("start_time_utc", pk=True, fk=True), Col("segment_id", fk=True, width=110)], 545, 366, title_below=True))
    seg = c.add_box(RelBox("seg", "segment", [Col("segment_id", pk=True)], 740, 290, muted=True))

    c.arrow_orth([(w.col_x_center("platform_type_id"), w.top_y()), (w.col_x_center("platform_type_id"), pat2.bot_y() + 1)])
    c.arrow_orth([(w.col_x_center("gear_id"), w.top_y()), (w.col_x_center("gear_id"), g2.bot_y() + 1)])
    c.arrow_orth([(se.col_x_center("segment_id"), se.top_y()), (se.col_x_center("segment_id"), seg.bot_y() + 1)])

    # Band 4: PLANS, CREATES, LEAVES, ON_WORKOUT (Targets cleanly above — 0 crossings!)
    c.add_raw('<line x1="16" y1="416" x2="944" y2="416" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')
    pa2 = c.add_box(RelBox("pa2", "platform_account", [Col("account_id", pk=True, width=110)], 395, 426, muted=True))
    w2 = c.add_box(RelBox("w2", "workout", [Col("record_id", pk=True)], 780, 426, muted=True))

    c.h = 548
    pw = c.add_box(RelBox("pw", "planned_workout", [Col("plan_id", pk=True), Col("account_id", fk=True)], 16, 496, title_below=True))
    rt = c.add_box(RelBox("rt", "route", [Col("route_id", pk=True), Col("creator_account_id", fk=True)], 195, 496, title_below=True))
    cm = c.add_box(RelBox("cm", "comment", [Col("comment_id", pk=True), Col("account_id", fk=True), Col("workout_id", fk=True)], 595, 496, title_below=True))

    c.arrow_orth([(pw.col_x_center("account_id"), pw.top_y()), (pw.col_x_center("account_id"), 456), (pa2.x - 1, 456)])
    c.arrow_orth([(rt.col_x_center("creator_account_id"), rt.top_y()), (rt.col_x_center("creator_account_id"), 480), (pa2.col_x_center("account_id") - 15, 480), (pa2.col_x_center("account_id") - 15, pa2.bot_y() + 1)])
    c.arrow_orth([(cm.col_x_center("account_id"), cm.top_y()), (cm.col_x_center("account_id"), 480), (pa2.col_x_center("account_id") + 15, 480), (pa2.col_x_center("account_id") + 15, pa2.bot_y() + 1)])
    c.arrow_orth([(cm.col_x_center("workout_id"), cm.top_y()), (cm.col_x_center("workout_id"), w2.bot_y() + 1)])

    return c.render()


# ---------------------------------------------------------------------------
# STEP 5: Binary M:N & Relationship-Attribute Associative Tables (6 Tables)
# ---------------------------------------------------------------------------
def svg_step5() -> str:
    c = SvgCanvas(960, 352)

    # Part A: True Binary M:N Relationships (4 tables)
    rt = c.add_box(RelBox("rt", "route", [Col("route_id", pk=True)], 16, 14, muted=True))
    rs = c.add_box(RelBox("rs", "traverses", [Col("route_id", pk=True, fk=True), Col("segment_id", pk=True, fk=True)], 135, 14))
    seg = c.add_box(RelBox("seg", "segment", [Col("segment_id", pk=True)], 355, 14, muted=True))
    c.arrow_orth([(rs.x, rs.y + rs.h_title + 11.5), (rt.x + rt.total_w + 1, rt.y + rt.h_title + 11.5)])
    c.arrow_orth([(rs.x + rs.total_w, rs.y + rs.h_title + 11.5), (seg.x - 1, seg.y + seg.h_title + 11.5)])

    pa1 = c.add_box(RelBox("pa1", "platform_account", [Col("account_id", pk=True)], 500, 14, muted=True))
    wk = c.add_box(RelBox("wk", "gives_kudo", [Col("account_id", pk=True, fk=True), Col("workout_id", pk=True, fk=True)], 635, 14))
    w2 = c.add_box(RelBox("w2", "workout", [Col("record_id", pk=True)], 860, 14, muted=True))
    c.arrow_orth([(wk.x, wk.y + wk.h_title + 11.5), (pa1.x + pa1.total_w + 1, pa1.y + pa1.h_title + 11.5)])
    c.arrow_orth([(wk.x + wk.total_w, wk.y + wk.h_title + 11.5), (w2.x - 1, w2.y + w2.h_title + 11.5)])

    cl = c.add_box(RelBox("cl", "club", [Col("club_id", pk=True)], 16, 94, muted=True))
    cm = c.add_box(RelBox("cm", "member_of", [Col("club_id", pk=True, fk=True), Col("account_id", pk=True, fk=True), Col("role"), Col("membership_status")], 115, 94))
    pa2 = c.add_box(RelBox("pa2", "platform_account", [Col("account_id", pk=True)], 490, 94, muted=True))
    af = c.add_box(RelBox("af", "follows", [Col("follower_account_id", pk=True, fk=True), Col("followed_account_id", pk=True, fk=True)], 625, 94))

    c.arrow_orth([(cm.x, cm.y + cm.h_title + 11.5), (cl.x + cl.total_w + 1, cl.y + cl.h_title + 11.5)])
    c.arrow_orth([(cm.col_x_center("account_id"), cm.bot_y()), (cm.col_x_center("account_id"), 156), (pa2.col_x_center("account_id") - 10, 156), (pa2.col_x_center("account_id") - 10, pa2.bot_y() + 1)])
    c.arrow_orth([(af.x, af.y + af.h_title + 11.5), (pa2.x + pa2.total_w + 1, pa2.y + pa2.h_title + 11.5)])
    c.arrow_orth([(af.col_x_center("followed_account_id"), af.bot_y()), (af.col_x_center("followed_account_id"), 156), (pa2.col_x_center("account_id") + 10, 156), (pa2.col_x_center("account_id") + 10, pa2.bot_y() + 1)])

    # Divider
    c.add_raw('<line x1="16" y1="176" x2="944" y2="176" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    pat = c.add_box(RelBox("pat", "platform_activity_type", [Col("platform_type_id", pk=True)], 16, 188, muted=True))
    atm = c.add_box(RelBox("atm", "maps_to", [Col("platform_type_id", pk=True, fk=True), Col("canonical_type_id", fk=True), Col("mapping_confidence"), Col("updated_at_utc")], 210, 188))
    cat = c.add_box(RelBox("cat", "canonical_activity_type", [Col("canonical_type_id", pk=True)], 740, 188, muted=True))
    c.arrow_orth([(atm.x, atm.y + atm.h_title + 11.5), (pat.x + pat.total_w + 1, pat.y + pat.h_title + 11.5)])
    c.arrow_orth([(atm.col_x_center("canonical_type_id"), atm.bot_y()), (atm.col_x_center("canonical_type_id"), 248), (cat.col_x_center("canonical_type_id"), 248), (cat.col_x_center("canonical_type_id"), cat.bot_y() + 1)])

    w = c.add_box(RelBox("w", "workout", [Col("record_id", pk=True)], 16, 268, muted=True))
    wd = c.add_box(RelBox("wd", "duplicate_of", [Col("duplicate_workout_id", pk=True, fk=True), Col("primary_workout_id", fk=True), Col("match_confidence"), Col("resolution_rule")], 210, 268))
    c.arrow_orth([(wd.x, wd.y + wd.h_title + 11.5), (w.x + w.total_w + 1, w.y + w.h_title + 11.5)])
    c.arrow_orth([(wd.col_x_center("primary_workout_id"), wd.bot_y()), (wd.col_x_center("primary_workout_id"), 330), (w.col_x_center("record_id"), 330), (w.col_x_center("record_id"), w.bot_y() + 1)])

    return c.render()


# ---------------------------------------------------------------------------
# STEP 6: Multivalued Attributes (2 1NF Tables — Exact PK Targeting!)
# ---------------------------------------------------------------------------
def svg_step6() -> str:
    c = SvgCanvas(960, 175)

    # Left pair: planned_step (top) <- planned_step_performance_goal (bottom) — straight vertical arrow to composite PK!
    ps = c.add_box(RelBox("ps", "planned_step", [Col("plan_id", pk=True), Col("block_order", pk=True), Col("step_order", pk=True)], 16, 14, muted=True))
    pg = c.add_box(RelBox("pg", "planned_step_performance_goal", [Col("plan_id", pk=True, fk=True), Col("block_order", pk=True, fk=True), Col("step_order", pk=True, fk=True), Col("goal_spec", pk=True)], 16, 114, title_below=True))
    pk_x = ps.cols_span_center(["plan_id", "block_order", "step_order"])
    c.arrow_orth([(pk_x, pg.top_y()), (pk_x, ps.bot_y() + 1)])

    # Right pair: club (top) <- club_activity_type (bottom) — straight vertical arrow directly to club.club_id (NOT club.name!)
    cl = c.add_box(RelBox("cl", "club", [Col("club_id", pk=True), Col("name"), Col("city"), Col("country"), Col("is_private")], 515, 14, muted=True))
    ca = c.add_box(RelBox("ca", "club_activity_type", [Col("club_id", pk=True, fk=True), Col("activity_type", pk=True)], 515, 114, title_below=True))
    cx = cl.col_x_center("club_id")
    c.arrow_orth([(cx, ca.top_y()), (cx, cl.bot_y() + 1)])

    return c.render()


# ---------------------------------------------------------------------------
# STEP 7: N-ary Relationships (Degree >= 3) -> 0 Tables
# ---------------------------------------------------------------------------
def svg_step7() -> str:
    c = SvgCanvas(960, 62)
    c.add_raw(
        '<rect x="16" y="10" width="928" height="42" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-dasharray="5,4"/>'
        '<text x="480" y="28" text-anchor="middle" font-size="10" font-weight="700" fill="#1E3A8A" font-family="ui-sans-serif, system-ui, sans-serif">'
        'Step 7 — N-ary Relationships (Degree &ge; 3): 0 Relations Produced</text>'
        '<text x="480" y="43" text-anchor="middle" font-size="8.6" fill="#475569" font-family="ui-sans-serif, system-ui, sans-serif">'
        'All conceptual relationships in the integrated EER diagram are binary (degree 2) or recursive; therefore Step 7 creates no additional tables.</text>'
    )
    return c.render()


# ---------------------------------------------------------------------------
# STEP 8: Specialization / Generalization — Option 8A (Complete Columns + Exact PK Arrows!)
# ---------------------------------------------------------------------------
def svg_step8() -> str:
    c = SvgCanvas(960, 720)

    # Hierarchy 1: health_record (top) <- workout, sleep_session, daily_summary, health_measurement (ALL BELOW so arrows hit record_id!)
    hr = c.add_box(RelBox("hr", "health_record", [Col("record_id", pk=True), Col("record_category")], 16, 12, muted=True))

    # workout with ALL 11 non-FK subclass columns (compact widths so all fit cleanly!)
    w = c.add_box(RelBox("w", "workout", [
        Col("record_id", pk=True, fk=True, width=68),
        Col("title", width=44),
        Col("notes", width=44),
        Col("distance_m", width=68),
        Col("calories_kcal", width=80),
        Col("elevation_gain_m", width=96),
        Col("rpe", width=36),
        Col("cardio_load", width=72),
        Col("muscle_load", width=72),
        Col("perceived_load", width=86),
        Col("is_primary", width=66),
    ], 115, 72))

    # ride_workout (partial subclass of workout) directly below workout.record_id
    rw = c.add_box(RelBox("rw", "ride_workout", [Col("record_id", pk=True, fk=True), Col("kilojoules"), Col("average_watts"), Col("device_watts")], 215, 132))

    # sleep_session with ALL 6 columns
    ss = c.add_box(RelBox("ss", "sleep_session", [
        Col("record_id", pk=True, fk=True, width=70),
        Col("sleep_score", width=76),
        Col("sleep_charge", width=80),
        Col("sleep_cycles", width=80),
        Col("short_interruption_sec", width=130),
        Col("long_interruption_sec", width=126),
    ], 115, 190))

    # daily_summary with ALL 11 columns
    ds = c.add_box(RelBox("ds", "daily_summary", [
        Col("record_id", pk=True, fk=True, width=64),
        Col("summary_date", width=76),
        Col("total_steps", width=68),
        Col("total_calories_kcal", width=106),
        Col("active_calories_kcal", width=110),
        Col("daily_activity_score", width=110),
        Col("nightly_recharge_status", width=122),
        Col("ans_charge", width=64),
        Col("cardio_load", width=68),
        Col("strain", width=46),
        Col("tolerance", width=56),
    ], 58, 248))

    # health_measurement (2nd-level superclass)
    hm = c.add_box(RelBox("hm", "health_measurement", [Col("record_id", pk=True, fk=True), Col("measurement_group")], 115, 308))

    # Clean vertical spine from health_record.record_id bottom -> workout, sleep_session, daily_summary, health_measurement!
    hx = hr.col_x_center("record_id")
    for sub in (w, ss, ds, hm):
        sy = sub.y + sub.h_title + 11.5
        c.arrow_orth([(sub.x, sy), (hx, sy), (hx, hr.bot_y() + 1)])

    # ride_workout -> workout.record_id bottom
    wx = w.col_x_center("record_id")
    c.arrow_orth([(rw.x, rw.y + rw.h_title + 11.5), (wx, rw.y + rw.h_title + 11.5), (wx, w.bot_y() + 1)])

    # Hierarchy 2: ALL 4 health_measurement subclasses BELOW health_measurement so arrows hit health_measurement.record_id bottom!
    bm = c.add_box(RelBox("bm", "body_measurement", [Col("record_id", pk=True, fk=True), Col("body_metric_type"), Col("value"), Col("unit"), Col("measurement_source")], 245, 366))
    vm = c.add_box(RelBox("vm", "vital_measurement", [Col("record_id", pk=True, fk=True), Col("vital_type"), Col("value"), Col("unit")], 245, 420))
    bp = c.add_box(RelBox("bp", "blood_pressure", [Col("record_id", pk=True, fk=True), Col("systolic_mmhg"), Col("diastolic_mmhg")], 245, 474))
    am = c.add_box(RelBox("am", "activity_metric", [Col("record_id", pk=True, fk=True), Col("activity_metric_type"), Col("value"), Col("unit")], 245, 528))

    hmx = hm.col_x_center("record_id")
    for sub in (bm, vm, bp, am):
        sy = sub.y + sub.h_title + 11.5
        c.arrow_orth([(sub.x, sy), (hmx, sy), (hmx, hm.bot_y() + 1)])

    # Divider for Hierarchies 4 & 5 at bottom
    c.add_raw('<line x1="16" y1="582" x2="944" y2="582" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Hierarchy 4 (bottom-left): gear -> bike, shoe (arrows hit gear.gear_id bottom!)
    g = c.add_box(RelBox("g", "gear", [Col("gear_id", pk=True), Col("gear_type")], 16, 590, muted=True))
    bk = c.add_box(RelBox("bk", "bike", [Col("gear_id", pk=True, fk=True), Col("frame_type")], 16, 668, title_below=True))
    sh = c.add_box(RelBox("sh", "shoe", [Col("gear_id", pk=True, fk=True)], 195, 668, title_below=True))
    gx = g.col_x_center("gear_id")
    c.arrow_orth([(bk.col_x_center("gear_id"), bk.top_y()), (gx, g.bot_y() + 1)])
    c.arrow_orth([(sh.col_x_center("gear_id"), sh.top_y()), (sh.col_x_center("gear_id"), 650), (gx + 10, 650), (gx + 10, g.bot_y() + 1)])

    # Hierarchy 5 (bottom-right): workout_interval (top) -> lap & segment_effort (below, hitting composite PK!)
    wi = c.add_box(RelBox("wi", "workout_interval", [Col("record_id", pk=True), Col("start_time_utc", pk=True), Col("interval_type")], 320, 590, muted=True))
    wl = c.add_box(RelBox("wl", "lap", [Col("record_id", pk=True, fk=True, width=66), Col("start_time_utc", pk=True, fk=True, width=92), Col("lap_name", width=62), Col("max_speed_ms", width=82)], 320, 668, title_below=True))
    se = c.add_box(RelBox("se", "segment_effort", [Col("record_id", pk=True, fk=True, width=66), Col("start_time_utc", pk=True, fk=True, width=92), Col("avg_hr_bpm", width=72), Col("max_hr_bpm", width=72)], 642, 668, title_below=True))
    wi_pk_x = wi.cols_span_center(["record_id", "start_time_utc"])
    wl_fk_x = wl.cols_span_center(["record_id", "start_time_utc"])
    se_fk_x = se.cols_span_center(["record_id", "start_time_utc"])
    c.arrow_orth([(wl_fk_x, wl.top_y()), (wi_pk_x, wi.bot_y() + 1)])
    c.arrow_orth([(se_fk_x, se.top_y()), (se_fk_x, 648), (wi_pk_x + 12, 648), (wi_pk_x + 12, wi.bot_y() + 1)])

    return c.render()


# ---------------------------------------------------------------------------
# STEP 9: Category / Union Type U (DATA_SOURCE)
# ---------------------------------------------------------------------------
def svg_step9() -> str:
    c = SvgCanvas(960, 224)

    pa = c.add_box(RelBox("pa", "platform_account", [Col("account_id", pk=True), Col("platform_id"), Col("external_user_id")], 16, 14, muted=True))
    dev = c.add_box(RelBox("dev", "device", [Col("device_id", pk=True), Col("manufacturer"), Col("model"), Col("device_type")], 520, 14, muted=True))

    ds = c.add_box(RelBox("ds", "data_source", [Col("source_id", pk=True), Col("source_type"), Col("account_id", fk=True), Col("device_id", fk=True), Col("recording_method")], 165, 92))
    hr = c.add_box(RelBox("hr", "health_record", [Col("record_id", pk=True), Col("person_id", fk=True), Col("source_id", fk=True), Col("platform_id", fk=True)], 16, 174, muted=True, title_below=True))

    ax = ds.col_x_center("account_id")
    pax = pa.col_x_center("account_id")
    c.arrow_orth([(ax, ds.top_y()), (ax, 76), (pax, 76), (pax, pa.bot_y() + 1)])

    dx = ds.col_x_center("device_id")
    devx = dev.col_x_center("device_id")
    c.arrow_orth([(dx, ds.top_y()), (dx, 76), (devx, 76), (devx, dev.bot_y() + 1)])

    hrsx = hr.col_x_center("source_id")
    dssx = ds.col_x_center("source_id")
    c.arrow_orth([(hrsx, hr.top_y()), (hrsx, 154), (dssx, 154), (dssx, ds.bot_y() + 1)])

    return c.render()


# ---------------------------------------------------------------------------
# NORMALIZATION DIAGRAMS: 1NF, 2NF, 3NF, BCNF
# ---------------------------------------------------------------------------
def svg_nf1() -> str:
    c = SvgCanvas(960, 290)

    # Row 1: Repeating Array (datapoints[]) -> time_series + time_series_sample
    raw = c.add_box(RelBox("raw", "exercise_sample_raw (UNF)", [
        Col("record_id", pk=True, width=68),
        Col("series_type", pk=True, width=78),
        Col("unit", width=48),
        Col("sampling_rate_sec", width=112),
        Col("datapoints[]", warn=True, width=88),
    ], 16, 28, dashed_border=True))
    c.decomp_arrow(418, 462, 58, "1NF")

    ts = c.add_box(RelBox("ts", "time_series", [
        Col("record_id", pk=True, width=68),
        Col("series_type", pk=True, width=78),
        Col("unit", width=48),
        Col("sampling_rate_sec", width=112),
    ], 474, 10))
    tss = c.add_box(RelBox("tss", "time_series_sample", [
        Col("record_id", pk=True, fk=True, width=68),
        Col("series_type", pk=True, fk=True, width=78),
        Col("sample_time_utc", pk=True, width=102),
        Col("value", width=54),
    ], 474, 86, title_below=True))
    pk_x = ts.cols_span_center(["record_id", "series_type"])
    c.arrow_orth([(pk_x, tss.top_y()), (pk_x, ts.bot_y() + 1)])

    c.add_raw('<line x1="16" y1="138" x2="944" y2="138" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Row 2: Composite + Multivalued -> club + club_activity_type
    club_u = c.add_box(RelBox("club_u", "club_raw (UNF)", [
        Col("club_id", pk=True, width=58),
        Col("name", width=52),
        Col("location(city,country)", warn=True, width=148),
        Col("activity_types{}", warn=True, width=114),
    ], 16, 174, dashed_border=True))
    c.decomp_arrow(418, 462, 204, "1NF")

    cl = c.add_box(RelBox("cl", "club", [
        Col("club_id", pk=True, width=58),
        Col("name", width=52),
        Col("city", width=52),
        Col("country", width=58),
        Col("is_private", width=74),
    ], 474, 152))
    ca = c.add_box(RelBox("ca", "club_activity_type", [
        Col("club_id", pk=True, fk=True, width=58),
        Col("activity_type", pk=True, width=92),
    ], 474, 228, title_below=True))
    cx = cl.col_x_center("club_id")
    c.arrow_orth([(cx, ca.top_y()), (cx, cl.bot_y() + 1)])

    return c.render()


def svg_nf2() -> str:
    c = SvgCanvas(960, 344)

    # Row 1: Partial FD on time_series_sample -> time_series + time_series_sample
    t1 = c.add_box(RelBox("t1", "time_series_1nf (1NF)", [
        Col("record_id", pk=True, width=66),
        Col("series_type", pk=True, width=76),
        Col("sample_time_utc", pk=True, width=100),
        Col("unit", warn=True, width=46),
        Col("sampling_rate_sec", warn=True, width=110),
        Col("value", width=50),
    ], 16, 60, dashed_border=True, title_below=True, title_y_override=18))
    c.fd_arc(t1, ["record_id", "series_type", "sample_time_utc"], ["value"], above=True, y_rail=38, color=ARROW, label="FD1 (Full)")
    c.fd_arc(t1, ["record_id", "series_type"], ["unit", "sampling_rate_sec"], above=False, y_rail=118, color="#DC2626", dashed=True, label="FD2 (Partial Dependency)")
    c.decomp_arrow(474, 514, 72, "2NF")

    ts = c.add_box(RelBox("ts", "time_series", [
        Col("record_id", pk=True, width=66),
        Col("series_type", pk=True, width=76),
        Col("unit", width=48),
        Col("sampling_rate_sec", width=112),
    ], 526, 16))
    tss = c.add_box(RelBox("tss", "time_series_sample", [
        Col("record_id", pk=True, fk=True, width=66),
        Col("series_type", pk=True, fk=True, width=76),
        Col("sample_time_utc", pk=True, width=102),
        Col("value", width=54),
    ], 526, 94, title_below=True))
    pk_x = ts.cols_span_center(["record_id", "series_type"])
    c.arrow_orth([(pk_x, tss.top_y()), (pk_x, ts.bot_y() + 1)])

    c.add_raw('<line x1="16" y1="156" x2="944" y2="156" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Row 2: Partial FD on planned_step -> planned_block + planned_step
    p1 = c.add_box(RelBox("p1", "planned_step_1nf (1NF)", [
        Col("plan_id", pk=True, width=54),
        Col("block_order", pk=True, width=74),
        Col("step_order", pk=True, width=70),
        Col("repetitions", warn=True, width=70),
        Col("description", warn=True, width=74),
        Col("exercise_category", width=106),
    ], 16, 224, dashed_border=True, title_below=True, title_y_override=180))
    c.fd_arc(p1, ["plan_id", "block_order", "step_order"], ["exercise_category"], above=True, y_rail=202, color=ARROW, label="FD1 (Full)")
    c.fd_arc(p1, ["plan_id", "block_order"], ["repetitions", "description"], above=False, y_rail=282, color="#DC2626", dashed=True, label="FD2 (Partial Dependency)")
    c.decomp_arrow(474, 514, 236, "2NF")

    pb = c.add_box(RelBox("pb", "planned_block", [
        Col("plan_id", pk=True, width=54),
        Col("block_order", pk=True, width=74),
        Col("repetitions", width=72),
        Col("description", width=76),
    ], 526, 174))
    ps = c.add_box(RelBox("ps", "planned_step", [
        Col("plan_id", pk=True, fk=True, width=54),
        Col("block_order", pk=True, fk=True, width=74),
        Col("step_order", pk=True, width=70),
        Col("exercise_category", width=108),
        Col("completion_goal", width=98),
    ], 526, 252, title_below=True))
    pb_x = pb.cols_span_center(["plan_id", "block_order"])
    c.arrow_orth([(pb_x, ps.top_y()), (pb_x, pb.bot_y() + 1)])

    return c.render()


def svg_nf3() -> str:
    c = SvgCanvas(960, 356)

    # Row 1: Taxonomy Transitive Chain -> platform_activity_type + maps_to + canonical_activity_type
    w2 = c.add_box(RelBox("w2", "workout_2nf (2NF)", [
        Col("record_id", pk=True, width=64),
        Col("platform_type_id", width=102),
        Col("canonical_type_id", warn=True, width=106),
        Col("canonical_name", warn=True, width=94),
        Col("sport_category", warn=True, width=92),
    ], 16, 62, dashed_border=True, title_below=True, title_y_override=18))
    c.fd_arc(w2, ["record_id"], ["platform_type_id"], above=True, y_rail=40, color=ARROW, label="FD1")
    # Draw separated non-overlapping transitive chain below workout_2nf
    p_x = w2.col_x_center("platform_type_id")
    c_x = w2.col_x_center("canonical_type_id")
    cn_x = w2.col_x_center("canonical_name")
    sc_x = w2.col_x_center("sport_category")
    by = w2.bot_y()
    c.elements.append(
        f'<path d="M {p_x:.1f} {by:.1f} L {p_x:.1f} 112 L {c_x - 12:.1f} 112 L {c_x - 12:.1f} {by + 1:.1f}" '
        f'fill="none" stroke="#DC2626" stroke-width="1.15" stroke-dasharray="4,2.5" marker-end="url(#arr-red)"/>'
        f'<path d="M {c_x + 12:.1f} {by:.1f} L {c_x + 12:.1f} 124 L {sc_x:.1f} 124" '
        f'fill="none" stroke="#DC2626" stroke-width="1.15" stroke-dasharray="4,2.5"/>'
        f'<line x1="{cn_x:.1f}" y1="124" x2="{cn_x:.1f}" y2="{by + 1:.1f}" stroke="#DC2626" stroke-width="1.15" stroke-dasharray="4,2.5" marker-end="url(#arr-red)"/>'
        f'<line x1="{sc_x:.1f}" y1="124" x2="{sc_x:.1f}" y2="{by + 1:.1f}" stroke="#DC2626" stroke-width="1.15" stroke-dasharray="4,2.5" marker-end="url(#arr-red)"/>'
        f'<text x="{(p_x + sc_x)/2:.1f}" y="137" text-anchor="middle" font-size="7.6" font-weight="700" fill="#DC2626" font-family="ui-sans-serif, system-ui, sans-serif">Transitive FD</text>'
    )
    c.decomp_arrow(482, 520, 74, "3NF")

    pat = c.add_box(RelBox("pat", "platform_activity_type", [
        Col("platform_type_id", pk=True, width=102),
        Col("raw_code", width=62),
    ], 532, 16))
    cat = c.add_box(RelBox("cat", "canonical_activity_type", [
        Col("canonical_type_id", pk=True, width=106),
        Col("canonical_name", width=94),
    ], 742, 16))
    mt = c.add_box(RelBox("mt", "maps_to", [
        Col("platform_type_id", pk=True, fk=True, width=102),
        Col("canonical_type_id", fk=True, width=106),
        Col("mapping_confidence", width=114),
    ], 532, 100, title_below=True))
    c.arrow_orth([(mt.col_x_center("platform_type_id"), mt.top_y()), (pat.col_x_center("platform_type_id"), pat.bot_y() + 1)])
    c.arrow_orth([(mt.col_x_center("canonical_type_id"), mt.top_y()), (mt.col_x_center("canonical_type_id"), 78), (cat.col_x_center("canonical_type_id"), 78), (cat.col_x_center("canonical_type_id"), cat.bot_y() + 1)])

    c.add_raw('<line x1="16" y1="164" x2="944" y2="164" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Row 2: Person Identity Transitive Chain -> health_record + person
    hr2 = c.add_box(RelBox("hr2", "health_record_2nf (2NF)", [
        Col("record_id", pk=True, width=66),
        Col("person_id", width=70),
        Col("first_name", warn=True, width=74),
        Col("last_name", warn=True, width=70),
        Col("birthdate", warn=True, width=68),
        Col("sex", warn=True, width=44),
    ], 16, 232, dashed_border=True, title_below=True, title_y_override=186))
    c.fd_arc(hr2, ["record_id"], ["person_id"], above=True, y_rail=210, color=ARROW, label="FD1")
    c.fd_arc(hr2, ["person_id"], ["first_name", "last_name", "birthdate", "sex"], above=False, y_rail=292, color="#DC2626", dashed=True, label="Transitive FD")
    c.decomp_arrow(482, 520, 244, "3NF")

    per = c.add_box(RelBox("per", "person", [
        Col("person_id", pk=True, width=70),
        Col("first_name", width=74),
        Col("last_name", width=70),
        Col("birthdate", width=68),
        Col("sex", width=44),
    ], 532, 180))
    hr = c.add_box(RelBox("hr", "health_record", [
        Col("record_id", pk=True, width=66),
        Col("person_id", fk=True, width=70),
        Col("source_id", fk=True, width=66),
        Col("platform_id", fk=True, width=74),
        Col("record_category", width=96),
    ], 532, 264, title_below=True))
    c.arrow_orth([(hr.col_x_center("person_id"), hr.top_y()), (hr.col_x_center("person_id"), 244), (per.col_x_center("person_id"), 244), (per.col_x_center("person_id"), per.bot_y() + 1)])

    return c.render()


def svg_bcnf() -> str:
    c = SvgCanvas(960, 286)

    # Top-left: platform_account (2 candidate keys: account_id & (platform_id, external_user_id))
    pa = c.add_box(RelBox("pa", "platform_account", [
        Col("account_id", pk=True, width=72),
        Col("platform_id", fk=True, width=76),
        Col("external_user_id", width=106),
        Col("privacy_level", width=86),
        Col("created_at_utc", width=92),
    ], 16, 62, title_below=True, title_y_override=18))
    c.fd_arc(pa, ["account_id"], ["platform_id", "external_user_id", "privacy_level", "created_at_utc"], above=True, y_rail=40, color="#15803D", label="CK1 (Superkey)")
    c.fd_arc(pa, ["platform_id", "external_user_id"], ["account_id", "privacy_level", "created_at_utc"], above=False, y_rail=118, color="#15803D", label="CK2 UNIQUE (Superkey)")

    # Top-right: platform_activity_type (2 candidate keys: platform_type_id & (platform_id, raw_code))
    pat = c.add_box(RelBox("pat", "platform_activity_type", [
        Col("platform_type_id", pk=True, width=102),
        Col("platform_id", fk=True, width=76),
        Col("raw_code", width=66),
        Col("raw_name", width=68),
    ], 540, 62, title_below=True, title_y_override=18))
    c.fd_arc(pat, ["platform_type_id"], ["platform_id", "raw_code", "raw_name"], above=True, y_rail=40, color="#15803D", label="CK1 (Superkey)")
    c.fd_arc(pat, ["platform_id", "raw_code"], ["platform_type_id", "raw_name"], above=False, y_rail=118, color="#15803D", label="CK2 UNIQUE (Superkey)")

    c.add_raw('<line x1="16" y1="146" x2="944" y2="146" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="5,4"/>')

    # Bottom-center: canonical_activity_type (2 candidate keys: canonical_type_id & canonical_name)
    cat = c.add_box(RelBox("cat", "canonical_activity_type", [
        Col("canonical_type_id", pk=True, width=108),
        Col("canonical_name", width=96),
        Col("sport_category", width=92),
    ], 330, 206, title_below=True, title_y_override=164))
    c.fd_arc(cat, ["canonical_type_id"], ["canonical_name", "sport_category"], above=True, y_rail=186, color="#15803D", label="CK1 (Superkey)")
    c.fd_arc(cat, ["canonical_name"], ["canonical_type_id", "sport_category"], above=False, y_rail=262, color="#15803D", label="CK2 UNIQUE (Superkey)")

    return c.render()


def generate_all_svgs() -> dict[str, str]:
    return {
        "legend": legend_svg(),
        "step1": svg_step1(),
        "step2": svg_step2(),
        "step3": svg_step3(),
        "step4": svg_step4(),
        "step5": svg_step5(),
        "step6": svg_step6(),
        "step7": svg_step7(),
        "step8": svg_step8(),
        "step9": svg_step9(),
        "nf1": svg_nf1(),
        "nf2": svg_nf2(),
        "nf3": svg_nf3(),
        "bcnf": svg_bcnf(),
    }


if __name__ == "__main__":
    svgs = generate_all_svgs()
    print(f"Generated {len(svgs)} SVG fragments:", list(svgs.keys()))
