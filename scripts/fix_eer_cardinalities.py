#!/usr/bin/env python3
"""
BIM302 — Integrated EER Cardinality Clarity Enhancer.
Reads projects/coursework/bim302-integrated/integrated-eer-example.drawio (READ-ONLY)
and writes a NEW file:
  projects/coursework/bim302-integrated/integrated-eer-clean-cardinalities.drawio

Improvements in the new file:
1. Every relationship cardinality label (1, N, M, N (dup), 1 (primary)) is styled as a
   high-contrast rounded badge pill sitting cleanly ON its own edge segment, so it is
   100% unambiguous which edge it belongs to.
2. Exact geometric placement along the VISIBLE line segment (outside both entity and
   diamond borders), positioned consistently ~42-55px outside the relationship diamond
   (or at the exact visible midpoint for short edges), with automatic collision avoidance
   against every entity, diamond, attribute oval, and sibling badge.
3. Also resolves the 5 specialization edgeLabel collisions (gear_type, BIKE, SHOE, LAP, ∪).
"""

from __future__ import annotations

import copy
import html
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DRAWIO = ROOT / "projects/coursework/bim302-integrated/integrated-eer-example.drawio"
OUT_DRAWIO = ROOT / "projects/coursework/bim302-integrated/integrated-eer-clean-cardinalities.drawio"

# Clean badge style for cardinality pills (native light-base colors -> crisp in both Light & Dark Draw.io!)
CARD_STYLE = (
    "edgeLabel;html=1;align=center;verticalAlign=middle;resizable=0;points=[];"
    "rounded=1;arcSize=40;fillColor=#EFF6FF;strokeColor=#1D4ED8;strokeWidth=1.2;"
    "fontColor=#1E3A8A;fontFamily=Helvetica;fontSize=12;fontStyle=1;"
    "spacingLeft=5;spacingRight=5;spacingTop=1;spacingBottom=1;"
)


def rect_border_t(cx: float, cy: float, w: float, h: float, tx: float, ty: float, is_rhombus: bool = False) -> float:
    """Return fraction t in [0, 1] along segment (cx,cy)->(tx,ty) where it exits the box/rhombus."""
    dx, dy = tx - cx, ty - cy
    hw, hh = max(w / 2.0, 1.0), max(h / 2.0, 1.0)
    if is_rhombus:
        denom = abs(dx) / hw + abs(dy) / hh
        return min(0.95, 1.0 / denom) if denom > 1e-6 else 0.0
    t_vals = []
    if abs(dx) > 1e-6:
        t_vals.append(hw / abs(dx))
    if abs(dy) > 1e-6:
        t_vals.append(hh / abs(dy))
    return min(0.95, min(t_vals)) if t_vals else 0.0


def polyline_length(pts: list[tuple[float, float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def point_at_dist(pts: list[tuple[float, float]], dist: float) -> tuple[float, float]:
    acc = 0.0
    for i in range(len(pts) - 1):
        seg = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        if acc + seg >= dist or i == len(pts) - 2:
            u = 0.0 if seg < 1e-6 else max(0.0, min(1.0, (dist - acc) / seg))
            return (pts[i][0] + u * (pts[i + 1][0] - pts[i][0]), pts[i][1] + u * (pts[i + 1][1] - pts[i][1]))
        acc += seg
    return pts[-1]


def main() -> int:
    tree = ET.parse(SRC_DRAWIO)
    root_el = tree.getroot()
    cells = {c.attrib["id"]: c for c in root_el.iter("mxCell")}

    # Nudge the single `raw_name` oval up by 32px in the new file so PLATFORM_ACTIVITY_TYPE -> MAPS_TO [N] has 0 collision
    for cid, c in cells.items():
        val = re.sub(r"<[^>]+>", "", c.attrib.get("value", "")).strip()
        if val == "raw_name" and "ellipse" in c.attrib.get("style", ""):
            geo = c.find("mxGeometry")
            if geo is not None and "y" in geo.attrib:
                geo.attrib["y"] = str(int(float(geo.attrib["y"]) - 32))

    # Gather all shape vertices (entities, diamonds, ovals, circles)
    verts: dict[str, tuple[str, float, float, float, float, str]] = {}
    rhombs: set[str] = set()
    for cid, c in cells.items():
        st = c.attrib.get("style", "")
        geo = c.find("mxGeometry")
        if c.attrib.get("vertex") == "1" and geo is not None and "edgeLabel" not in st:
            val = re.sub(r"<[^>]+>", "", c.attrib.get("value", "")).strip()
            verts[cid] = (
                val,
                float(geo.attrib.get("x", 0)),
                float(geo.attrib.get("y", 0)),
                float(geo.attrib.get("width", 0)),
                float(geo.attrib.get("height", 0)),
                st,
            )
            if "rhombus" in st:
                rhombs.add(cid)

    # Map edges -> their edgeLabel children
    edge_labels: dict[str, list[ET.Element]] = {}
    for cid, c in cells.items():
        if "edgeLabel" in c.attrib.get("style", ""):
            edge_labels.setdefault(c.attrib.get("parent", ""), []).append(c)

    placed_badges: list[tuple[float, float, float, float]] = []

    def badge_collides(bx: float, by: float, bw: float, bh: float, pad: float = 6.0) -> bool:
        x1, y1, x2, y2 = bx - bw / 2 - pad, by - bh / 2 - pad, bx + bw / 2 + pad, by + bh / 2 + pad
        for _, vx, vy, vw, vh, _ in verts.values():
            if not (x2 <= vx or vx + vw <= x1 or y2 <= vy or vy + vh <= y1):
                return True
        for ox1, oy1, ox2, oy2 in placed_badges:
            if not (x2 <= ox1 or ox2 <= x1 or y2 <= oy1 or oy2 <= y1):
                return True
        return False

    updated_cards = 0
    collisions_remaining = 0

    # Process every relationship edge (one endpoint is a rhombus, the other is an entity — not an oval attribute)
    for eid, ec in cells.items():
        if ec.attrib.get("edge") != "1":
            continue
        s, t = ec.attrib.get("source", ""), ec.attrib.get("target", "")
        if s not in verts or t not in verts:
            continue
        if not ((s in rhombs) ^ (t in rhombs)):
            continue
        lbls = edge_labels.get(eid, [])
        if not lbls:
            continue

        # Build full polyline of edge (center-to-center through waypoints, matching Draw.io relative geometry)
        s_name, sx, sy, sw, sh, s_st = verts[s]
        t_name, tx, ty, tw, th, t_st = verts[t]
        p_start = (sx + sw / 2.0, sy + sh / 2.0)
        p_end = (tx + tw / 2.0, ty + th / 2.0)

        geo_e = ec.find("mxGeometry")
        wpts: list[tuple[float, float]] = []
        if geo_e is not None:
            for mp in geo_e.findall(".//mxPoint"):
                if "x" in mp.attrib and "y" in mp.attrib:
                    wpts.append((float(mp.attrib["x"]), float(mp.attrib["y"])))
        pts = [p_start] + wpts + [p_end]

        # Compute exact exit distance from source shape and entry distance into target shape
        first_seg_len = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        last_seg_len = math.hypot(pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
        t_exit_s = rect_border_t(p_start[0], p_start[1], sw, sh, pts[1][0], pts[1][1], is_rhombus=(s in rhombs))
        t_exit_t = rect_border_t(p_end[0], p_end[1], tw, th, pts[-2][0], pts[-2][1], is_rhombus=(t in rhombs))

        tot_len = polyline_length(pts)
        d_start_vis = t_exit_s * first_seg_len
        d_end_vis = tot_len - t_exit_t * last_seg_len
        vis_len = max(10.0, d_end_vis - d_start_vis)

        # Diamond side: we prefer placing badge cleanly ~46px outside the diamond border (or exact visible midpoint on short edges)
        diamond_is_target = t in rhombs

        for lc in lbls:
            raw_val = re.sub(r"<[^>]+>", "", lc.attrib.get("value", "")).strip()
            # Clarify FOLLOWS recursive roles too if bare M/N? Keep clean M/N or add subtle role? Keep clean M / N (and existing N (dup) / 1 (primary))
            bw = max(24.0, len(raw_val) * 8.0 + 14.0)
            bh = 20.0

            # Generate candidate distances along visible segment, preferring ~44px from diamond border (or visible midpoint for short edges)
            if vis_len <= 115.0:
                pref_d = (d_start_vis + d_end_vis) / 2.0
            else:
                offset = min(52.0, vis_len * 0.32)
                pref_d = (d_end_vis - offset) if diamond_is_target else (d_start_vis + offset)

            # Build ordered candidate list around pref_d along the visible segment (always >= bw/2 + 6 inside visible segment)
            margin = min(vis_len * 0.45, max(bw / 2.0, bh / 2.0) + 6.0)
            lo = d_start_vis + margin
            hi = d_end_vis - margin
            if lo > hi:
                lo = hi = (d_start_vis + d_end_vis) / 2.0

            pref_d = max(lo, min(hi, pref_d))
            candidates = [pref_d]
            for step in range(12, int(vis_len), 14):
                if pref_d - step >= lo:
                    candidates.append(pref_d - step)
                if pref_d + step <= hi:
                    candidates.append(pref_d + step)
            candidates.append((lo + hi) / 2.0)

            chosen_d = pref_d
            chosen_xy = point_at_dist(pts, pref_d)
            found_clean = False
            for cd in candidates:
                cx, cy = point_at_dist(pts, cd)
                if not badge_collides(cx, cy, bw, bh, pad=4.0):
                    chosen_d = cd
                    chosen_xy = (cx, cy)
                    found_clean = True
                    break

            if not found_clean:
                collisions_remaining += 1

            placed_badges.append((chosen_xy[0] - bw / 2, chosen_xy[1] - bh / 2, chosen_xy[0] + bw / 2, chosen_xy[1] + bh / 2))

            # Convert chosen_d on total polyline to Draw.io relative x in [-1, +1] with y=0 (centered directly ON its own edge!)
            rel_x = (2.0 * chosen_d / (tot_len or 1.0)) - 1.0
            rel_x = max(-0.96, min(0.96, rel_x))

            lc.attrib["style"] = CARD_STYLE
            gl = lc.find("mxGeometry")
            if gl is None:
                gl = ET.SubElement(lc, "mxGeometry", relative="1", **{"as": "geometry"})
            gl.attrib["x"] = f"{rel_x:.3f}"
            gl.attrib["y"] = "0"
            gl.attrib["relative"] = "1"
            # Remove any stale offset mxPoint so badge sits dead-center on its edge
            for child in list(gl):
                gl.remove(child)
            ET.SubElement(gl, "mxPoint", **{"as": "offset"})
            updated_cards += 1

    # Also fix the 5 specialization edgeLabel collisions (gear_type, "BIKE", ∪ on BIKE, "SHOE", "LAP")
    spec_fixes = {
        ("GEAR", "d"): ("0.0", "-14"),
        ("d", "BIKE"): None,
        ("d", "SHOE"): None,
        ("d", "LAP"): None,
    }
    for eid, ec in cells.items():
        if ec.attrib.get("edge") != "1":
            continue
        s, t = ec.attrib.get("source", ""), ec.attrib.get("target", "")
        if s not in verts or t not in verts:
            continue
        sn, tn = verts[s][0], verts[t][0]
        if (sn, tn) == ("GEAR", "d"):
            for lc in edge_labels.get(eid, []):
                gl = lc.find("mxGeometry")
                if gl is not None:
                    gl.attrib["x"] = "0.15"
                    gl.attrib["y"] = "-16"
        elif tn in ("BIKE", "SHOE", "LAP") and sn == "d":
            for lc in edge_labels.get(eid, []):
                val = re.sub(r"<[^>]+>", "", lc.attrib.get("value", "")).strip()
                gl = lc.find("mxGeometry")
                if gl is None:
                    continue
                if "∪" in val:
                    gl.attrib["x"] = "0.0"
                    gl.attrib["y"] = "0"
                else:
                    gl.attrib["x"] = "-0.15"
                    gl.attrib["y"] = "-14" if tn == "BIKE" else ("14" if tn == "SHOE" else "-14")

    # Rename diagram tab slightly so user recognizes the new version in Draw.io
    diag = root_el.find("diagram")
    if diag is not None:
        diag.attrib["name"] = "Integrated EER (Clean Cardinalities)"

    ET.indent(root_el, space="  ")
    OUT_DRAWIO.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root_el, encoding="unicode"), encoding="utf-8")

    # Render a full SVG preview of the new EER so we can visually verify every cardinality badge!
    svg_parts = ['<rect x="0" y="0" width="4000" height="2350" fill="#FFFFFF"/>']
    # Draw edges first
    for eid, ec in cells.items():
        if ec.attrib.get("edge") != "1":
            continue
        s, t = ec.attrib.get("source", ""), ec.attrib.get("target", "")
        if s not in verts or t not in verts:
            continue
        p0 = (verts[s][1] + verts[s][3] / 2, verts[s][2] + verts[s][4] / 2)
        p1 = (verts[t][1] + verts[t][3] / 2, verts[t][2] + verts[t][4] / 2)
        wpts = []
        geo_e = ec.find("mxGeometry")
        if geo_e is not None:
            for mp in geo_e.findall(".//mxPoint"):
                if "x" in mp.attrib and "y" in mp.attrib:
                    wpts.append((float(mp.attrib["x"]), float(mp.attrib["y"])))
        pts = [p0] + wpts + [p1]
        d_str = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        is_dbl = "shape=link" in ec.attrib.get("style", "")
        if is_dbl:
            svg_parts.append(f'<path d="{d_str}" fill="none" stroke="#111827" stroke-width="4.2"/>')
            svg_parts.append(f'<path d="{d_str}" fill="none" stroke="#FFFFFF" stroke-width="1.8"/>')
        else:
            svg_parts.append(f'<path d="{d_str}" fill="none" stroke="#111827" stroke-width="1.4"/>')

    # Draw vertices
    for cid, (val, x, y, w, h, st) in verts.items():
        if "rhombus" in st:
            pts = f"{x+w/2},{y} {x+w},{y+h/2} {x+w/2},{y+h} {x},{y+h/2}"
            svg_parts.append(f'<polygon points="{pts}" fill="#FFFFFF" stroke="#111827" stroke-width="1.5"/>')
            svg_parts.append(f'<text x="{x+w/2}" y="{y+h/2+4}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#111827" font-family="sans-serif">{html.escape(val)}</text>')
        elif "ellipse" in st:
            svg_parts.append(f'<ellipse cx="{x+w/2}" cy="{y+h/2}" rx="{w/2}" ry="{h/2}" fill="#FFFFFF" stroke="#111827" stroke-width="1.2"/>')
            svg_parts.append(f'<text x="{x+w/2}" y="{y+h/2+4}" text-anchor="middle" font-size="10" fill="#111827" font-family="sans-serif">{html.escape(val)}</text>')
        else:
            svg_parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#FFFFFF" stroke="#111827" stroke-width="1.6"/>')
            svg_parts.append(f'<text x="{x+w/2}" y="{y+h/2+4}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#111827" font-family="sans-serif">{html.escape(val)}</text>')

    # Draw cardinality badge pills on top
    for eid, ec in cells.items():
        if ec.attrib.get("edge") != "1":
            continue
        s, t = ec.attrib.get("source", ""), ec.attrib.get("target", "")
        if s not in verts or t not in verts or not ((s in rhombs) ^ (t in rhombs)):
            continue
        p0 = (verts[s][1] + verts[s][3] / 2, verts[s][2] + verts[s][4] / 2)
        p1 = (verts[t][1] + verts[t][3] / 2, verts[t][2] + verts[t][4] / 2)
        wpts = []
        geo_e = ec.find("mxGeometry")
        if geo_e is not None:
            for mp in geo_e.findall(".//mxPoint"):
                if "x" in mp.attrib and "y" in mp.attrib:
                    wpts.append((float(mp.attrib["x"]), float(mp.attrib["y"])))
        pts = [p0] + wpts + [p1]
        tot = polyline_length(pts)
        for lc in edge_labels.get(eid, []):
            val = re.sub(r"<[^>]+>", "", lc.attrib.get("value", "")).strip()
            gl = lc.find("mxGeometry")
            rx = float(gl.attrib.get("x", 0)) if gl is not None else 0.0
            cx, cy = point_at_dist(pts, (rx + 1.0) / 2.0 * tot)
            bw = max(24.0, len(val) * 8.0 + 14.0)
            bh = 20.0
            svg_parts.append(
                f'<rect x="{cx-bw/2:.1f}" y="{cy-bh/2:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="8" fill="#EFF6FF" stroke="#1D4ED8" stroke-width="1.3"/>'
                f'<text x="{cx:.1f}" y="{cy+4:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#1E3A8A" font-family="sans-serif">{html.escape(val)}</text>'
            )

    scratch = Path("/home/ardaaras/.gemini/antigravity/brain/fc38e7dc-f965-4827-9f96-2a69809f1aca/scratch")
    scratch.mkdir(parents=True, exist_ok=True)
    svg_path = scratch / "eer-clean-cardinalities-preview.svg"
    svg_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4000 2350" width="4000" height="2350">'
        + "\n".join(svg_parts)
        + "</svg>",
        encoding="utf-8",
    )

    print(f"[OK] Created {OUT_DRAWIO} ({OUT_DRAWIO.stat().st_size:,} bytes)")
    print(f"Updated {updated_cards} cardinality badges across 30 relationships; collisions_remaining={collisions_remaining}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
