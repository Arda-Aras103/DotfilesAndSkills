#!/usr/bin/env python3
"""Reusable CLI for safe, deterministic .drawio XML inspection and editing.

Eliminates brittle multi-line `python3 -c` one-liners for common diagram tasks:
- `inspect`: list cells (id, kind, parent, geometry, plain label, key styles)
- `set-style`: update or remove `key=value` pairs on matching cells
- `update-cell`: update label, geometry (x/y/width/height/dx/dy), or parent
- `recover-dtmp`: safely recover draw.io's `.$<name>.dtmp` autosave with backup
- `export`: export PNG/SVG/PDF via `/opt/drawio/drawio` with timeout
- `fix-aws`: run AWS container/layer sanitization (`drawio-fix-aws.py`)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

_HTML_TAG_RE = re.compile(r"<[^>]+>")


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


def plain_label(raw: str | None) -> str:
    if not raw:
        return ""
    return " ".join(_HTML_TAG_RE.sub(" ", raw).split())


def format_num(val: float) -> str:
    return str(int(val)) if val.is_integer() else f"{val:.2f}".rstrip("0").rstrip(".")


def _iter_cells(root: ET.Element) -> list[ET.Element]:
    return list(root.findall(".//mxGraphModel/root/mxCell"))


def _match_cells(
    cells: list[ET.Element],
    *,
    ids: list[str] | None = None,
    match_re: str | None = None,
    kind: str = "all",
) -> list[ET.Element]:
    id_set = set(ids or [])
    pattern = re.compile(match_re, re.IGNORECASE) if match_re else None
    matched: list[ET.Element] = []
    for cell in cells:
        cid = cell.get("id", "")
        if cid in {"0", "1"} and not id_set:
            continue
        is_vertex = cell.get("vertex") == "1"
        is_edge = cell.get("edge") == "1"
        if kind == "vertex" and not is_vertex:
            continue
        if kind == "edge" and not is_edge:
            continue
        if id_set and cid not in id_set:
            continue
        if pattern is not None:
            haystack = f"{cid} {plain_label(cell.get('value'))} {cell.get('style', '')}"
            if not pattern.search(haystack):
                continue
        matched.append(cell)
    return matched


def _cell_summary(cell: ET.Element) -> dict[str, Any]:
    geom = cell.find("mxGeometry")
    style_map = parse_style(cell.get("style", ""))
    kind = "vertex" if cell.get("vertex") == "1" else ("edge" if cell.get("edge") == "1" else "layer")
    summary: dict[str, Any] = {
        "id": cell.get("id", ""),
        "kind": kind,
        "parent": cell.get("parent", ""),
        "label": plain_label(cell.get("value")),
    }
    if geom is not None:
        for attr in ("x", "y", "width", "height"):
            if geom.get(attr) is not None:
                summary[attr] = geom.get(attr)
    if cell.get("source"):
        summary["source"] = cell.get("source")
    if cell.get("target"):
        summary["target"] = cell.get("target")
    style_highlights = {
        k: style_map[k]
        for k in ("shape", "fillColor", "strokeColor", "fontColor", "container")
        if k in style_map
    }
    if style_highlights:
        summary["style"] = style_highlights
    return summary


def cmd_inspect(args: argparse.Namespace) -> int:
    tree = ET.parse(args.input)
    cells = _match_cells(
        _iter_cells(tree.getroot()),
        ids=args.id,
        match_re=args.match,
        kind=args.kind,
    )
    rows = [_cell_summary(c) for c in cells]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        geom = ""
        if "x" in row or "width" in row:
            geom = f" ({row.get('x', 0)},{row.get('y', 0)} {row.get('width', 0)}x{row.get('height', 0)})"
        elif "source" in row or "target" in row:
            geom = f" [{row.get('source', '?')}->{row.get('target', '?')}]"
        label = f' "{row["label"]}"' if row["label"] else ""
        print(f"{row['id']:20s} {row['kind']:6s} parent={row['parent']}{geom}{label}")
    print(f"Total matched: {len(rows)}")
    return 0


def cmd_set_style(args: argparse.Namespace) -> int:
    if not args.id and not args.match:
        print("Error: specify at least one --id or --match selector.", file=sys.stderr)
        return 2
    tree = ET.parse(args.input)
    cells = _match_cells(_iter_cells(tree.getroot()), ids=args.id, match_re=args.match, kind=args.kind)
    updates: list[tuple[str, str]] = []
    for item in args.set or []:
        if "=" in item:
            k, v = item.split("=", 1)
            updates.append((k.strip(), v.strip()))
        else:
            updates.append((item.strip(), ""))
    unsets = set(args.unset or [])

    changed = 0
    for cell in cells:
        smap = parse_style(cell.get("style", ""))
        before = serialize_style(smap)
        for k in unsets:
            smap.pop(k, None)
        for k, v in updates:
            smap[k] = v
        after = serialize_style(smap)
        if after != before:
            cell.set("style", after)
            changed += 1

    out_path = args.output or args.input
    if args.dry_run:
        print(f"[dry-run] matched={len(cells)} changed={changed} target={out_path}")
        return 0
    ET.indent(tree, space="  ")
    tree.write(out_path, encoding="utf-8", xml_declaration=False)
    print(f"Updated styles in {out_path}: matched={len(cells)}, changed={changed}")
    return 0


def cmd_update_cell(args: argparse.Namespace) -> int:
    if not args.id and not args.match:
        print("Error: specify at least one --id or --match selector.", file=sys.stderr)
        return 2
    tree = ET.parse(args.input)
    cells = _match_cells(_iter_cells(tree.getroot()), ids=args.id, match_re=args.match)

    changed = 0
    for cell in cells:
        did_change = False
        if args.value is not None and cell.get("value") != args.value:
            cell.set("value", args.value)
            did_change = True
        if args.parent is not None and cell.get("parent") != args.parent:
            cell.set("parent", args.parent)
            did_change = True
        geom = cell.find("mxGeometry")
        if geom is not None:
            for attr, val in (("x", args.x), ("y", args.y), ("width", args.width), ("height", args.height)):
                if val is not None:
                    geom.set(attr, format_num(val))
                    did_change = True
            if args.dx is not None:
                cur = float(geom.get("x", "0") or 0)
                geom.set("x", format_num(cur + args.dx))
                did_change = True
            if args.dy is not None:
                cur = float(geom.get("y", "0") or 0)
                geom.set("y", format_num(cur + args.dy))
                did_change = True
        if did_change:
            changed += 1

    out_path = args.output or args.input
    if args.dry_run:
        print(f"[dry-run] matched={len(cells)} changed={changed} target={out_path}")
        return 0
    ET.indent(tree, space="  ")
    tree.write(out_path, encoding="utf-8", xml_declaration=False)
    print(f"Updated cells in {out_path}: matched={len(cells)}, changed={changed}")
    return 0


def cmd_recover_dtmp(args: argparse.Namespace) -> int:
    target = args.input.resolve()
    dtmp = target.with_name(f".${target.name}.dtmp")
    if not dtmp.is_file():
        print(f"No .dtmp autosave found at {dtmp}", file=sys.stderr)
        return 1
    # Validate XML before touching target
    ET.parse(dtmp)
    backup = target.with_name(f"{target.name}.bak")
    if args.dry_run:
        print(f"[dry-run] backup {target} -> {backup}, replace from {dtmp}")
        return 0
    if target.is_file():
        shutil.copy2(target, backup)
    shutil.copy2(dtmp, target)
    dtmp.unlink(missing_ok=True)
    print(f"Recovered {target} from {dtmp.name} (backup: {backup.name})")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    drawio_bin = shutil.which("drawio") or ("/opt/drawio/drawio" if Path("/opt/drawio/drawio").is_file() else None)
    if not drawio_bin:
        print("Error: drawio binary not found (/opt/drawio/drawio or PATH).", file=sys.stderr)
        return 1
    out_path = args.output or args.input.with_suffix(f".{args.format}")
    cmd = [
        drawio_bin,
        "--export",
        "--format",
        args.format,
        "--scale",
        str(args.scale),
        "--output",
        str(out_path),
    ]
    if args.transparent:
        cmd.append("--transparent")
    cmd.append(str(args.input))
    if args.dry_run:
        print(f"[dry-run] {' '.join(cmd)}")
        return 0
    res = subprocess.run(cmd, text=True, capture_output=True, timeout=args.timeout, check=False)
    if res.returncode != 0:
        print(res.stderr.strip() or res.stdout.strip() or f"drawio exited {res.returncode}", file=sys.stderr)
        return res.returncode
    print(f"Exported {out_path}")
    return 0


def cmd_fix_aws(args: argparse.Namespace) -> int:
    helper = Path(__file__).resolve().with_name("drawio-fix-aws.py")
    spec = importlib.util.spec_from_file_location("drawio_fix_aws", helper)
    if spec is None or spec.loader is None:
        print(f"Error: cannot load {helper}", file=sys.stderr)
        return 1
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out_path = args.output or args.input
    stats = mod.sanitize_diagram(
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic .drawio XML CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="List matching cells with geometry and labels.")
    p_ins.add_argument("input", type=Path)
    p_ins.add_argument("--id", action="append", default=[])
    p_ins.add_argument("--match", default=None)
    p_ins.add_argument("--kind", choices=("all", "vertex", "edge"), default="all")
    p_ins.add_argument("--json", action="store_true")
    p_ins.set_defaults(func=cmd_inspect)

    p_sty = sub.add_parser("set-style", help="Set or unset draw.io style keys on matching cells.")
    p_sty.add_argument("input", type=Path)
    p_sty.add_argument("--id", action="append", default=[])
    p_sty.add_argument("--match", default=None)
    p_sty.add_argument("--kind", choices=("all", "vertex", "edge"), default="all")
    p_sty.add_argument("--set", action="append", default=[], help="KEY=VALUE (repeatable)")
    p_sty.add_argument("--unset", action="append", default=[], help="KEY to remove (repeatable)")
    p_sty.add_argument("-o", "--output", type=Path, default=None)
    p_sty.add_argument("--dry-run", action="store_true")
    p_sty.set_defaults(func=cmd_set_style)

    p_upd = sub.add_parser("update-cell", help="Update label, geometry, or parent on matching cells.")
    p_upd.add_argument("input", type=Path)
    p_upd.add_argument("--id", action="append", default=[])
    p_upd.add_argument("--match", default=None)
    p_upd.add_argument("--value", default=None)
    p_upd.add_argument("--parent", default=None)
    p_upd.add_argument("--x", type=float, default=None)
    p_upd.add_argument("--y", type=float, default=None)
    p_upd.add_argument("--width", type=float, default=None)
    p_upd.add_argument("--height", type=float, default=None)
    p_upd.add_argument("--dx", type=float, default=None)
    p_upd.add_argument("--dy", type=float, default=None)
    p_upd.add_argument("-o", "--output", type=Path, default=None)
    p_upd.add_argument("--dry-run", action="store_true")
    p_upd.set_defaults(func=cmd_update_cell)

    p_rec = sub.add_parser("recover-dtmp", help="Recover .$file.drawio.dtmp safely with .bak backup.")
    p_rec.add_argument("input", type=Path)
    p_rec.add_argument("--dry-run", action="store_true")
    p_rec.set_defaults(func=cmd_recover_dtmp)

    p_exp = sub.add_parser("export", help="Export diagram via draw.io CLI with timeout.")
    p_exp.add_argument("input", type=Path)
    p_exp.add_argument("--format", choices=("png", "svg", "pdf"), default="png")
    p_exp.add_argument("-o", "--output", type=Path, default=None)
    p_exp.add_argument("--scale", type=float, default=2.0)
    p_exp.add_argument("--transparent", action="store_true")
    p_exp.add_argument("--timeout", type=int, default=30)
    p_exp.add_argument("--dry-run", action="store_true")
    p_exp.set_defaults(func=cmd_export)

    p_aws = sub.add_parser("fix-aws", help="Run AWS container/layer sanitization.")
    p_aws.add_argument("input", type=Path)
    p_aws.add_argument("-o", "--output", type=Path, default=None)
    p_aws.add_argument("--single-layer", action="store_true")
    p_aws.add_argument("--transparent-subnets", action="store_true")
    p_aws.set_defaults(func=cmd_fix_aws)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "recover-dtmp" and not args.input.is_file():
        print(f"Error: file not found: {args.input}", file=sys.stderr)
        return 1
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
