#!/usr/bin/env python3
"""Sanitize AWS draw.io diagrams to eliminate container-swallowing & selection bugs.

What it does:
1. Converts all nested parent-child coordinates to exact absolute canvas coordinates
   so nothing moves visually while breaking inverted/trapped container hierarchies.
2. Classifies AWS boundary boxes (AWS Cloud, Region, VPC, Availability Zone,
   Public/Private Subnet, Security Group, Auto Scaling Group) vs services/edges.
3. Enforces `dropTarget=0;pointerEvents=0;collapsible=0;recursiveResize=0;` on all
   boundary boxes, improves dark-mode visibility on AWS Cloud borders, and optionally
   makes subnets transparent (`--transparent-subnets`).
4. Orders boundary boxes cleanly by area (largest in back, smallest in front) and
   puts containers on Layer `1. Containers (Kilitle)` and services/arrows on
   Layer `2. Services & Arrows` (unless `--single-layer` is passed).
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

BOUNDARY_LABEL_RE = re.compile(
    r"\b(aws\s*cloud|region|vpc|availability\s*zone|public\s*subnet|private\s*subnet|"
    r"security\s*group|auto\s*scaling\s*group|on-?prem|corporate\s*data\s*center)\b",
    re.IGNORECASE,
)


def parse_style(style: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for part in style.split(";"):
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            result[k] = v
        else:
            result[part] = ""
    return result


def serialize_style(style_map: dict[str, str]) -> str:
    parts = [f"{k}={v}" if v != "" else k for k, v in style_map.items()]
    return ";".join(parts) + (";" if parts else "")


def is_boundary_cell(cell: ET.Element) -> bool:
    if cell.get("vertex") != "1":
        return False
    style = cell.get("style", "")
    style_map = parse_style(style)
    shape = style_map.get("shape", "")
    if shape.startswith("mxgraph.aws4.group"):
        return True
    if style_map.get("container") == "1":
        return True
    label = re.sub(r"<[^>]+>", " ", cell.get("value", "") or "")
    if BOUNDARY_LABEL_RE.search(label):
        geom = cell.find("mxGeometry")
        if geom is not None:
            w = float(geom.get("width", "0") or 0)
            h = float(geom.get("height", "0") or 0)
            if w >= 140 and h >= 80:
                return True
    return False


def compute_abs_pos(
    cell_id: str,
    cells_by_id: dict[str, ET.Element],
    layer_ids: set[str],
    cache: dict[str, tuple[float, float]],
) -> tuple[float, float]:
    if cell_id in cache:
        return cache[cell_id]
    cell = cells_by_id.get(cell_id)
    if cell is None or cell_id in layer_ids or cell_id == "0":
        return (0.0, 0.0)
    geom = cell.find("mxGeometry")
    x = float(geom.get("x", "0") or 0) if geom is not None and geom.get("relative") != "1" else 0.0
    y = float(geom.get("y", "0") or 0) if geom is not None and geom.get("relative") != "1" else 0.0
    parent_id = cell.get("parent", "")
    if parent_id and parent_id not in layer_ids and parent_id != "0" and parent_id != cell_id:
        px, py = compute_abs_pos(parent_id, cells_by_id, layer_ids, cache)
        x += px
        y += py
    cache[cell_id] = (x, y)
    return (x, y)


def format_num(val: float) -> str:
    return str(int(val)) if val.is_integer() else f"{val:.2f}".rstrip("0").rstrip(".")


def sanitize_diagram(
    xml_path: Path,
    out_path: Path,
    *,
    single_layer: bool = False,
    transparent_subnets: bool = False,
) -> dict[str, int]:
    tree = ET.parse(xml_path)
    root_el = tree.getroot()
    stats = {"boundaries_fixed": 0, "reparented": 0, "services": 0, "edges": 0}

    for model in root_el.findall(".//mxGraphModel"):
        graph_root = model.find("root")
        if graph_root is None:
            continue

        all_cells = list(graph_root.findall("mxCell"))
        cells_by_id = {c.get("id", ""): c for c in all_cells if c.get("id")}
        layer_ids = {c.get("id", "") for c in all_cells if c.get("parent") == "0"}

        abs_cache: dict[str, tuple[float, float]] = {}
        for cid in cells_by_id:
            compute_abs_pos(cid, cells_by_id, layer_ids, abs_cache)

        boundaries: list[tuple[float, ET.Element]] = []
        services: list[ET.Element] = []
        edges: list[ET.Element] = []
        other: list[ET.Element] = []

        for cell in all_cells:
            cid = cell.get("id", "")
            if cid == "0" or cell.get("parent") == "0":
                continue

            if cell.get("edge") == "1":
                stats["edges"] += 1
                edges.append(cell)
                continue

            if cell.get("vertex") == "1":
                geom = cell.find("mxGeometry")
                if geom is not None and geom.get("relative") != "1":
                    ax, ay = abs_cache.get(cid, (0.0, 0.0))
                    geom.set("x", format_num(ax))
                    geom.set("y", format_num(ay))

                if is_boundary_cell(cell):
                    style_map = parse_style(cell.get("style", ""))
                    style_map["container"] = "1"
                    style_map["dropTarget"] = "0"
                    style_map["pointerEvents"] = "0"
                    style_map["collapsible"] = "0"
                    style_map["recursiveResize"] = "0"

                    # Make dark-navy AWS Cloud stroke readable in dark mode too
                    if style_map.get("strokeColor", "").upper() == "#232F3E":
                        style_map["strokeColor"] = "light-dark(#232F3E,#CBD5E1)"
                    if style_map.get("fontColor", "").upper() == "#232F3E":
                        style_map["fontColor"] = "light-dark(#232F3E,#E2E8F0)"

                    if transparent_subnets:
                        label = (cell.get("value", "") or "").lower()
                        if "subnet" in label:
                            style_map["fillColor"] = "none"

                    cell.set("style", serialize_style(style_map))
                    w = float(geom.get("width", "0") or 0) if geom is not None else 0.0
                    h = float(geom.get("height", "0") or 0) if geom is not None else 0.0
                    boundaries.append((w * h, cell))
                    stats["boundaries_fixed"] += 1
                else:
                    services.append(cell)
                    stats["services"] += 1
            else:
                other.append(cell)

        # Sort boundaries: largest area first (back), smallest last (front)
        boundaries.sort(key=lambda item: item[0], reverse=True)

        # Rebuild <root> cleanly
        for child in list(graph_root):
            graph_root.remove(child)

        root_cell = ET.Element("mxCell", {"id": "0"})
        graph_root.append(root_cell)

        if single_layer:
            layer_containers = "1"
            layer_services = "1"
            graph_root.append(ET.Element("mxCell", {"id": "1", "parent": "0"}))
        else:
            layer_containers = "layer_containers"
            layer_services = "layer_services"
            graph_root.append(
                ET.Element("mxCell", {"id": layer_containers, "value": "1. Containers (Kilitle)", "parent": "0"})
            )
            graph_root.append(
                ET.Element("mxCell", {"id": layer_services, "value": "2. Services & Arrows", "parent": "0"})
            )

        for _, cell in boundaries:
            if cell.get("parent") != layer_containers:
                stats["reparented"] += 1
            cell.set("parent", layer_containers)
            graph_root.append(cell)

        for cell in services:
            if cell.get("parent") != layer_services:
                stats["reparented"] += 1
            cell.set("parent", layer_services)
            graph_root.append(cell)

        for cell in edges:
            if cell.get("parent") != layer_services:
                stats["reparented"] += 1
            cell.set("parent", layer_services)
            graph_root.append(cell)

        for cell in other:
            cell.set("parent", layer_services)
            graph_root.append(cell)

    ET.indent(tree, space="  ")
    tree.write(out_path, encoding="utf-8", xml_declaration=False)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Fix AWS draw.io container/parenting bugs.")
    parser.add_argument("input", type=Path, help="Input .drawio file")
    parser.add_argument("-o", "--output", type=Path, help="Output path (default: overwrite input)")
    parser.add_argument("--single-layer", action="store_true", help="Keep all cells on a single layer")
    parser.add_argument(
        "--transparent-subnets",
        action="store_true",
        help="Set fillColor=none on Public/Private subnet boxes for click-through interior",
    )
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"Error: file not found: {args.input}", file=sys.stderr)
        return 1

    out_path = args.output or args.input
    stats = sanitize_diagram(
        args.input,
        out_path,
        single_layer=args.single_layer,
        transparent_subnets=args.transparent_subnets,
    )
    print(
        f"Fixed {out_path}: boundaries={stats['boundaries_fixed']}, "
        f"reparented={stats['reparented']}, services={stats['services']}, edges={stats['edges']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
