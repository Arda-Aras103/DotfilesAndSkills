#!/usr/bin/env python3
"""YouTube RSS digest fetcher & on-demand transcript helper.

Zero external Python dependencies (uses stdlib only; optional `yt-dlp` for --transcript).
Config SSOT: configs/yt-digest/channels.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = WORKSPACE_ROOT / "configs" / "yt-digest" / "channels.json"

ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class VideoEntry:
    channel: str
    category: str
    title: str
    url: str
    video_id: str
    published: dt.datetime
    is_short: bool
    description: str


def load_config(path: Path) -> dict:
    if not path.exists():
        return {"channels": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_config(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def parse_rss_xml(xml_bytes: bytes, channel_name: str, category: str) -> list[VideoEntry]:
    root = ET.fromstring(xml_bytes)
    entries: list[VideoEntry] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        title_el = entry.find("atom:title", ATOM_NS)
        link_el = entry.find("atom:link", ATOM_NS)
        vid_el = entry.find("yt:videoId", ATOM_NS)
        pub_el = entry.find("atom:published", ATOM_NS)
        desc_el = entry.find("media:group/media:description", ATOM_NS)

        if title_el is None or pub_el is None or vid_el is None:
            continue

        title = (title_el.text or "").strip()
        video_id = (vid_el.text or "").strip()
        url = (
            link_el.attrib.get("href", "")
            if link_el is not None
            else f"https://www.youtube.com/watch?v={video_id}"
        )
        is_short = "/shorts/" in url
        pub_raw = (pub_el.text or "").strip().replace("Z", "+00:00")
        published = dt.datetime.fromisoformat(pub_raw)
        if published.tzinfo is None:
            published = published.replace(tzinfo=dt.timezone.utc)
        desc = (desc_el.text or "").strip() if desc_el is not None else ""
        first_line = next((ln.strip() for ln in desc.splitlines() if ln.strip()), "")

        entries.append(
            VideoEntry(
                channel=channel_name,
                category=category,
                title=title,
                url=url,
                video_id=video_id,
                published=published,
                is_short=is_short,
                description=first_line[:160],
            )
        )
    return entries


def fetch_channel_feed(channel: dict, timeout: int = 15) -> tuple[list[VideoEntry], str | None]:
    cid = channel["channel_id"]
    name = channel["name"]
    category = channel.get("category", "digest")
    feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    req = urllib.request.Request(feed_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_bytes = resp.read()
        return parse_rss_xml(xml_bytes, name, category), None
    except (urllib.error.URLError, TimeoutError, ET.ParseError) as exc:
        return [], f"{name} ({cid}): {exc}"


def resolve_channel(url_or_handle: str) -> tuple[str, str, str]:
    target = url_or_handle.strip()
    if target.startswith("@"):
        url = f"https://www.youtube.com/{target}"
    elif target.startswith("http://") or target.startswith("https://"):
        url = target
    else:
        url = f"https://www.youtube.com/@{target}"

    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        page = resp.read().decode("utf-8", errors="ignore")

    cid_match = (
        re.search(r"feeds/videos\.xml\?channel_id=(UC[A-Za-z0-9_-]{22})", page)
        or re.search(r'"externalId":"(UC[A-Za-z0-9_-]{22})"', page)
        or re.search(r'"browseId":"(UC[A-Za-z0-9_-]{22})"', page)
    )
    if not cid_match:
        raise RuntimeError(f"Could not resolve channel_id from {url}")
    cid = cid_match.group(1)

    title_match = re.search(r"<title>(.*?)</title>", page, re.DOTALL)
    name = html.unescape(title_match.group(1)).replace(" - YouTube", "").strip() if title_match else target
    handle_match = re.search(r"/@([^/?#]+)", urllib.parse.unquote(url))
    handle = f"@{handle_match.group(1)}" if handle_match else ""
    return name, handle, cid


def clean_vtt(vtt_text: str) -> str:
    lines: list[str] = []
    seen_recent: list[str] = []
    for raw in vtt_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        if "-->" in line or line.isdigit():
            continue
        # Strip inline VTT tags like <00:00:01.000><c>
        line = re.sub(r"<[^>]+>", "", line)
        line = html.unescape(line).strip()
        if not line:
            continue
        # Deduplicate rolling caption overlaps
        if line in seen_recent:
            continue
        lines.append(line)
        seen_recent.append(line)
        if len(seen_recent) > 4:
            seen_recent.pop(0)
    return "\n".join(lines)


def fetch_transcript(video_ref: str, langs: str = "en,tr") -> str:
    yt_dlp = shutil.which("yt-dlp")
    if not yt_dlp:
        raise RuntimeError("yt-dlp not found in PATH.")

    url = (
        video_ref
        if video_ref.startswith(("http://", "https://"))
        else f"https://www.youtube.com/watch?v={video_ref}"
    )
    with tempfile.TemporaryDirectory(prefix="yt-digest-") as tmp:
        out_tmpl = str(Path(tmp) / "%(id)s.%(ext)s")
        cmd = [
            yt_dlp,
            "--skip-download",
            "--write-sub",
            "--write-auto-sub",
            "--sub-langs",
            langs,
            "--sub-format",
            "vtt",
            "--no-warnings",
            "-o",
            out_tmpl,
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        vtts = sorted(Path(tmp).glob("*.vtt"))
        if not vtts:
            err = proc.stderr.strip() or proc.stdout.strip() or "No subtitles available."
            raise RuntimeError(f"Transcript fetch failed: {err}")
        # Prefer non-auto or first matching language file
        chosen = vtts[0]
        return clean_vtt(chosen.read_text(encoding="utf-8", errors="ignore"))


def format_digest(
    videos: list[VideoEntry],
    days: int,
    errors: list[str],
    group_by_channel: bool = False,
) -> str:
    now_local = dt.datetime.now().astimezone()
    header = [
        f"# YouTube RSS Digest (Son {days} gün)",
        f"_Oluşturuldu: {now_local.strftime('%Y-%m-%d %H:%M %Z')} | Toplam: {len(videos)} video_",
        "",
    ]

    if not videos:
        header.append("_Bu aralıkta yeni video bulunamadı._")
    elif group_by_channel:
        by_ch: dict[str, list[VideoEntry]] = {}
        for v in videos:
            by_ch.setdefault(v.channel, []).append(v)
        for ch, items in by_ch.items():
            header.append(f"## {ch} ({len(items)})")
            for v in items:
                date_str = v.published.astimezone().strftime("%Y-%m-%d")
                short_tag = " `[Short]`" if v.is_short else ""
                header.append(f"- `{date_str}` [{v.title}]({v.url}){short_tag}")
            header.append("")
    else:
        for v in videos:
            date_str = v.published.astimezone().strftime("%Y-%m-%d")
            short_tag = " `[Short]`" if v.is_short else ""
            header.append(
                f"- `{date_str}` **{v.channel}** (`{v.category}`): [{v.title}]({v.url}){short_tag}"
            )
        header.append("")

    if errors:
        header.append("## Uyarılar (Feed Hatası)")
        for err in errors:
            header.append(f"- {err}")
        header.append("")

    return "\n".join(header).rstrip() + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="YouTube RSS digest & transcript helper.")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Channels JSON path")
    p.add_argument("--days", type=int, default=7, help="Lookback window in days (default: 7)")
    p.add_argument("--category", choices=["digest", "visual", "edu"], help="Filter by category")
    p.add_argument("--no-shorts", action="store_true", help="Exclude YouTube Shorts (/shorts/)")
    p.add_argument("--group-by-channel", action="store_true", help="Group output by channel")
    p.add_argument("-o", "--output", type=Path, help="Write Markdown digest to file")
    p.add_argument("--list", action="store_true", help="List configured channels")
    p.add_argument("--add", metavar="URL_OR_HANDLE", help="Resolve & add a YouTube channel")
    p.add_argument("--add-category", default="digest", choices=["digest", "visual", "edu"])
    p.add_argument("--remove", metavar="NAME_OR_HANDLE", help="Remove a channel from config")
    p.add_argument("--transcript", metavar="URL_OR_ID", help="Fetch clean plain-text transcript via yt-dlp")
    p.add_argument("--langs", default="en,tr", help="Subtitle languages for --transcript (default: en,tr)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.transcript:
        try:
            print(fetch_transcript(args.transcript, langs=args.langs))
            return 0
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    cfg = load_config(args.config)
    channels: list[dict] = cfg.get("channels", [])

    if args.add:
        try:
            name, handle, cid = resolve_channel(args.add)
        except Exception as exc:
            print(f"Error resolving channel: {exc}", file=sys.stderr)
            return 1
        if any(c["channel_id"] == cid for c in channels):
            print(f"Already in config: {name} ({cid})")
            return 0
        channels.append(
            {
                "name": name,
                "handle": handle,
                "channel_id": cid,
                "category": args.add_category,
                "enabled": True,
            }
        )
        cfg["channels"] = channels
        save_config(args.config, cfg)
        print(f"Added: {name} ({handle or cid}) [{args.add_category}]")
        return 0

    if args.remove:
        needle = args.remove.strip().lower()
        before = len(channels)
        channels = [
            c
            for c in channels
            if needle not in (c["name"].lower(), c.get("handle", "").lower(), c["channel_id"].lower())
        ]
        if len(channels) == before:
            print(f"Not found: {args.remove}", file=sys.stderr)
            return 1
        cfg["channels"] = channels
        save_config(args.config, cfg)
        print(f"Removed: {args.remove}")
        return 0

    if args.list:
        for c in channels:
            status = "on" if c.get("enabled", True) else "off"
            print(f"[{status:3}] ({c.get('category', 'digest'):6}) {c['name']} {c.get('handle', '')} -> {c['channel_id']}")
        return 0

    active = [
        c
        for c in channels
        if c.get("enabled", True) and (not args.category or c.get("category") == args.category)
    ]

    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=args.days)
    all_videos: list[VideoEntry] = []
    errors: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for entries, err in ex.map(fetch_channel_feed, active):
            if err:
                errors.append(err)
            all_videos.extend(entries)

    filtered = [
        v
        for v in all_videos
        if v.published >= cutoff and (not args.no_shorts or not v.is_short)
    ]
    filtered.sort(key=lambda v: v.published, reverse=True)

    md = format_digest(filtered, days=args.days, errors=errors, group_by_channel=args.group_by_channel)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(md, encoding="utf-8")
        print(f"Wrote {len(filtered)} videos to {args.output}")
    else:
        print(md, end="")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
