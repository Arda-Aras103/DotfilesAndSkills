#!/usr/bin/env python3
"""Export local Steam library (including Steam Family games) from binary VDF cache to CSV."""

import argparse
import csv
import datetime
import os
import re
import struct
import sys
from pathlib import Path


def find_steam_root() -> Path:
    candidates = [
        Path.home() / ".local/share/Steam",
        Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
    ]
    for c in candidates:
        if (c / "appcache/appinfo.vdf").is_file():
            return c
    raise FileNotFoundError("Steam appcache/appinfo.vdf not found in standard RPM or Flatpak paths.")


def read_vdf(buf: bytes, offset: int, strings: list[str]) -> tuple[dict, int]:
    d = {}
    while True:
        t = buf[offset]
        offset += 1
        if t == 8:
            break
        key = strings[struct.unpack_from("<I", buf, offset)[0]]
        offset += 4
        if t == 0:
            val, offset = read_vdf(buf, offset, strings)
        elif t == 1:
            end = buf.index(b"\x00", offset)
            val = buf[offset:end].decode("utf-8", errors="replace")
            offset = end + 1
        elif t == 2:
            val = struct.unpack_from("<I", buf, offset)[0]
            offset += 4
        elif t == 3:
            val = struct.unpack_from("<f", buf, offset)[0]
            offset += 4
        elif t == 7:
            val = struct.unpack_from("<Q", buf, offset)[0]
            offset += 8
        else:
            raise ValueError(f"Unsupported binary VDF type {t} at {offset}")
        d[key] = val
    return d, offset


def load_playtime(steam_root: Path) -> dict[int, int]:
    playtime: dict[int, int] = {}
    userdata = steam_root / "userdata"
    if not userdata.is_dir():
        return playtime
    for user_dir in userdata.iterdir():
        lcfg = user_dir / "config/localconfig.vdf"
        if not lcfg.is_file():
            continue
        txt = lcfg.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'"(\d+)"\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}', txt):
            aid = int(m.group(1))
            pm = re.search(r'"Playtime"\s+"(\d+)"', m.group(2))
            if pm:
                mins = int(pm.group(1))
                if mins > playtime.get(aid, 0):
                    playtime[aid] = mins
    return playtime


def load_installed(steam_root: Path) -> set[int]:
    installed: set[int] = set()
    steamapps_dirs = [steam_root / "steamapps"]
    libfolders = steam_root / "steamapps/libraryfolders.vdf"
    if libfolders.is_file():
        txt = libfolders.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
            d = Path(m.group(1)) / "steamapps"
            if d.is_dir() and d not in steamapps_dirs:
                steamapps_dirs.append(d)
    for d in steamapps_dirs:
        if d.is_dir():
            for p in d.glob("appmanifest_*.acf"):
                m = re.match(r"appmanifest_(\d+)\.acf", p.name)
                if m:
                    installed.add(int(m.group(1)))
    return installed


def parse_library(steam_root: Path, include_non_libcache: bool = False) -> list[dict]:
    appinfo_path = steam_root / "appcache/appinfo.vdf"
    libcache_dir = steam_root / "appcache/librarycache"
    libcache_ids = {int(p.name) for p in libcache_dir.iterdir() if p.name.isdigit()} if libcache_dir.is_dir() else set()
    playtime = load_playtime(steam_root)
    installed = load_installed(steam_root)

    data = appinfo_path.read_bytes()
    magic, _universe, str_offset = struct.unpack_from("<IIq", data, 0)
    if magic != 0x07564429:
        raise ValueError(f"Unexpected appinfo.vdf magic: {hex(magic)} (expected 0x07564429)")

    str_count = struct.unpack_from("<I", data, str_offset)[0]
    pos = str_offset + 4
    strings: list[str] = []
    for _ in range(str_count):
        end = data.index(b"\x00", pos)
        strings.append(data[pos:end].decode("utf-8", errors="replace"))
        pos = end + 1

    games: list[dict] = []
    pos = 16
    while pos < str_offset:
        appid = struct.unpack_from("<I", data, pos)[0]
        if appid == 0:
            break
        size = struct.unpack_from("<I", data, pos + 4)[0]
        try:
            parsed, _ = read_vdf(data, pos + 68, strings)
            common = parsed.get("appinfo", {}).get("common", {})
            if common.get("type", "").lower() == "game" and (include_non_libcache or appid in libcache_ids):
                rel_ts = common.get("steam_release_date")
                year = datetime.datetime.fromtimestamp(rel_ts, datetime.timezone.utc).year if isinstance(rel_ts, int) and rel_ts > 0 else None
                mc = common.get("metacritic_score")
                rp = common.get("review_percentage")
                cats = common.get("category", {})
                games.append({
                    "appid": appid,
                    "name": common.get("name", ""),
                    "year": year,
                    "metacritic": int(mc) if mc else None,
                    "review_pct": int(rp) if rp else None,
                    "playtime_hours": round(playtime.get(appid, 0) / 60, 1),
                    "installed": appid in installed,
                    "singleplayer": "category_2" in cats,
                    "multiplayer": "category_1" in cats,
                })
        except Exception:
            pass
        pos += 8 + size

    games.sort(key=lambda x: (-(x["metacritic"] or 0), -(x["review_pct"] or 0), x["name"].lower()))
    return games


def main() -> int:
    ap = argparse.ArgumentParser(description="Export local Steam library (including Steam Family) to CSV.")
    ap.add_argument("--out", type=Path, help="Output CSV path (UTF-8 BOM).")
    ap.add_argument("--summary", action="store_true", help="Print played, installed, and top unplayed summary.")
    ap.add_argument("--all-appinfo", action="store_true", help="Include appinfo.vdf games missing from librarycache.")
    args = ap.parse_args()

    steam_root = find_steam_root()
    games = parse_library(steam_root, include_non_libcache=args.all_appinfo)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["AppID", "Title", "Year", "Metacritic", "SteamReviewPct", "PlaytimeHours", "Installed", "Singleplayer", "Multiplayer"])
            for g in games:
                w.writerow([
                    g["appid"], g["name"], g["year"] or "", g["metacritic"] or "",
                    g["review_pct"] or "", g["playtime_hours"],
                    "Yes" if g["installed"] else "No",
                    "Yes" if g["singleplayer"] else "No",
                    "Yes" if g["multiplayer"] else "No",
                ])
        print(f"Exported {len(games)} games to {args.out}")
    elif not args.summary:
        print(f"Found {len(games)} games in {steam_root}")

    if args.summary:
        print(f"Total: {len(games)} | Installed: {sum(g['installed'] for g in games)} | Played: {sum(g['playtime_hours'] > 0 for g in games)}")
        print("\nTop 10 Most Played:")
        for g in sorted(games, key=lambda x: -x["playtime_hours"])[:10]:
            if g["playtime_hours"] > 0:
                print(f"  {g['playtime_hours']:5.1f}h | MC:{str(g['metacritic']):>4} | {g['name']}")
        print("\nTop 15 Unplayed Singleplayer (MC >= 85):")
        unplayed = [g for g in games if g["singleplayer"] and g["playtime_hours"] < 2.0 and (g["metacritic"] or 0) >= 85]
        for g in unplayed[:15]:
            print(f"  MC:{g['metacritic']} | Rev:{str(g['review_pct']):>3}% | {g['year']} | {g['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
