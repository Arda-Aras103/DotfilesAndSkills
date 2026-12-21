#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "ytmusicapi",
# ]
# ///

from __future__ import annotations

import argparse
import configparser
import csv
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from ytmusicapi import YTMusic
from ytmusicapi.helpers import get_authorization, initialize_headers, sapisid_from_cookie

DEFAULT_DIR = Path.home() / "Downloads"
DEFAULT_CSV = DEFAULT_DIR / "ohnepixel_1998_2025_playlist.csv"
DEFAULT_AUTH = DEFAULT_DIR / "browser.json"
DEFAULT_NOT_FOUND = DEFAULT_DIR / "not_found.txt"

PROFILE_ROOTS = [
    Path.home() / ".var/app/app.zen_browser.zen/.zen",
    Path.home() / ".zen",
    Path.home() / ".mozilla/firefox",
]

PLAYLIST_TITLE = "ohnePixel 1998-2025 Best Songs"
PLAYLIST_DESCRIPTION = "280 songs from 1998 to 2025."
PRIVACY_STATUS = "PRIVATE"
BATCH_SIZE = 50

UNWANTED_TAGS = (
    "remix",
    "live",
    "cover",
    "karaoke",
    "sped up",
    "slowed",
    "nightcore",
    "8d",
    "instrumental",
    "tribute",
    "acoustic",
    "mashup",
    "parody",
    "ringtone",
    "lullaby",
    "8-bit",
    "piano version",
)

ARTIST_COLUMNS = ("artist", "artist name(s)", "artist name", "artists", "performer")
TITLE_COLUMNS = ("title", "track name", "track_title", "track title", "song", "name", "track")


@dataclass
class MatchResult:
    index: int
    target_artist: str
    target_title: str
    video_id: str | None
    matched_artist: str = ""
    matched_title: str = ""
    score: float = 0.0
    flags: tuple[str, ...] = ()
    error: str | None = None


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    # Remove common official/remaster suffixes in brackets
    text = re.sub(
        r"[\(\[](official[^)\]]*|remaster[^)\]]*|explicit|clean|audio|video|hd|4k|lyrics?|hd remaster[^)\]]*)[\)\]]",
        " ",
        text,
    )
    text = re.sub(r"\b(feat\.?|ft\.?|featuring)\b", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def primary_artist(artist: str) -> str:
    parts = re.split(r"\b(?:feat\.?|ft\.?|featuring)\b|[,;&/]|(?:\s+x\s+)", artist, maxsplit=1, flags=re.I)
    return normalize_text(parts[0])


def detect_unwanted_tags(candidate_title: str, target_title: str, target_artist: str) -> list[str]:
    cand_low = candidate_title.lower()
    target_low = f"{target_title} {target_artist}".lower()
    found: list[str] = []
    for tag in UNWANTED_TAGS:
        pattern = rf"\b{re.escape(tag)}\b"
        if re.search(pattern, cand_low) and not re.search(pattern, target_low):
            found.append(tag)
    return found


def score_candidate(
    target_artist: str,
    target_title: str,
    cand_artist: str,
    cand_title: str,
    is_song: bool = True,
) -> tuple[float, list[str]]:
    norm_t_title = normalize_text(target_title)
    norm_c_title = normalize_text(cand_title)
    norm_t_artist = normalize_text(target_artist)
    norm_c_artist = normalize_text(cand_artist)
    prim_t_artist = primary_artist(target_artist)
    prim_c_artist = primary_artist(cand_artist)

    title_sim = SequenceMatcher(None, norm_t_title, norm_c_title).ratio()
    if norm_t_title and norm_t_title in norm_c_title:
        title_sim = max(title_sim, 0.90)

    artist_sim = max(
        SequenceMatcher(None, norm_t_artist, norm_c_artist).ratio(),
        SequenceMatcher(None, prim_t_artist, prim_c_artist).ratio(),
        1.0 if (prim_t_artist and prim_t_artist in norm_c_artist) else 0.0,
    )

    score = 0.55 * title_sim + 0.45 * artist_sim
    if is_song:
        score += 0.04

    flags = detect_unwanted_tags(cand_title, target_title, target_artist)
    if flags:
        score -= 0.25 * len(flags)

    return max(0.0, min(1.0, score)), flags


def load_tracks(input_path: Path) -> list[tuple[str, str]]:
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if input_path.suffix.lower() == ".txt":
        tracks: list[tuple[str, str]] = []
        for raw in input_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"\s+[-–—]\s+", line, maxsplit=1)
            if len(parts) == 2:
                tracks.append((parts[0].strip(), parts[1].strip()))
        return tracks

    with input_path.open(mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header row: {input_path}")

        col_map = {col.strip().lower(): col for col in reader.fieldnames}
        artist_col = next((col_map[c] for c in ARTIST_COLUMNS if c in col_map), None)
        title_col = next((col_map[c] for c in TITLE_COLUMNS if c in col_map), None)

        if not artist_col or not title_col:
            raise ValueError(
                f"Could not detect Artist/Title columns in {input_path}. "
                f"Found headers: {reader.fieldnames}"
            )

        tracks = []
        for row in reader:
            artist = (row.get(artist_col) or "").replace(";", ", ").strip()
            title = (row.get(title_col) or "").strip()
            if artist and title:
                tracks.append((artist, title))
        return tracks


def find_browser_cookies_db(explicit_profile: Path | None = None) -> Path:
    if explicit_profile is not None:
        db = explicit_profile / "cookies.sqlite" if explicit_profile.is_dir() else explicit_profile
        if db.is_file():
            return db
        raise FileNotFoundError(f"cookies.sqlite not found at: {db}")

    candidates: list[Path] = []
    for root in PROFILE_ROOTS:
        profiles_ini = root / "profiles.ini"
        if not profiles_ini.is_file():
            continue
        cfg = configparser.RawConfigParser()
        cfg.read(profiles_ini, encoding="utf-8")

        install_defaults: list[Path] = []
        flagged_defaults: list[Path] = []
        others: list[Path] = []

        for section in cfg.sections():
            if section.startswith("Install") and cfg.has_option(section, "Default"):
                p = root / cfg.get(section, "Default")
                if (p / "cookies.sqlite").is_file():
                    install_defaults.append(p / "cookies.sqlite")
            elif section.startswith("Profile") and cfg.has_option(section, "Path"):
                rel = cfg.getboolean(section, "IsRelative", fallback=True)
                raw_path = cfg.get(section, "Path")
                p = (root / raw_path) if rel else Path(raw_path)
                db = p / "cookies.sqlite"
                if db.is_file():
                    if cfg.get(section, "Default", fallback="0") == "1":
                        flagged_defaults.append(db)
                    else:
                        others.append(db)

        candidates.extend(install_defaults + flagged_defaults + others)

    if not candidates:
        raise FileNotFoundError("No Zen/Firefox cookies.sqlite found.")
    return candidates[0]


def build_auth_from_browser(profile: Path | None = None, authuser: str = "0") -> dict[str, str]:
    db_path = find_browser_cookies_db(profile)

    with tempfile.TemporaryDirectory(prefix="ytm-cookies-") as tmpdir:
        tmp_db = Path(tmpdir) / "cookies.sqlite"
        shutil.copy2(db_path, tmp_db)
        for suffix in ("-wal", "-shm"):
            wal = Path(f"{db_path}{suffix}")
            if wal.is_file():
                shutil.copy2(wal, Path(f"{tmp_db}{suffix}"))

        conn = sqlite3.connect(f"file:{tmp_db}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                """
                SELECT name, value
                FROM moz_cookies
                WHERE host IN ('.youtube.com', 'music.youtube.com', 'youtube.com')
                  AND (expiry = 0 OR expiry > ?)
                ORDER BY CASE host
                    WHEN '.youtube.com' THEN 1
                    WHEN 'youtube.com' THEN 2
                    ELSE 3
                END
                """,
                (int(time.time()),),
            ).fetchall()
        finally:
            conn.close()

    cookies = dict(rows)
    if "__Secure-3PAPISID" not in cookies:
        raise RuntimeError(
            "YouTube Music session cookie (__Secure-3PAPISID) not found in Zen/Firefox. "
            "Make sure you are signed in to https://music.youtube.com in Zen Browser."
        )

    cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())
    sapisid = sapisid_from_cookie(cookie_header)
    auth_header = get_authorization(f"{sapisid} https://music.youtube.com")

    headers = dict(initialize_headers())
    headers.update(
        {
            "authorization": auth_header,
            "cookie": cookie_header,
            "x-goog-authuser": authuser,
            "x-origin": "https://music.youtube.com",
        }
    )
    return headers


def extract_artists(item: dict) -> str:
    artists = item.get("artists") or []
    return ", ".join(a.get("name", "") for a in artists if a.get("name"))


def search_track_scored(
    ytmusic: YTMusic,
    index: int,
    artist: str,
    title: str,
    retries: int = 3,
) -> MatchResult:
    query = f"{artist} {title}"
    last_error: Exception | None = None

    for attempt in range(retries):
        try:
            best: MatchResult | None = None
            for search_filter in ("songs", "videos"):
                results = ytmusic.search(query, filter=search_filter, limit=5) or []
                for item in results:
                    vid = item.get("videoId")
                    if not vid:
                        continue
                    c_artist = extract_artists(item)
                    c_title = item.get("title", "")
                    sc, flags = score_candidate(
                        artist, title, c_artist, c_title, is_song=(search_filter == "songs")
                    )
                    cand = MatchResult(
                        index=index,
                        target_artist=artist,
                        target_title=title,
                        video_id=vid,
                        matched_artist=c_artist,
                        matched_title=c_title,
                        score=sc,
                        flags=tuple(flags),
                    )
                    if best is None or cand.score > best.score:
                        best = cand

                # Skip videos fallback if we already have a strong song match
                if best is not None and best.score >= 0.72 and not best.flags:
                    break

            if best is not None:
                return best
            return MatchResult(index=index, target_artist=artist, target_title=title, video_id=None)

        except Exception as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(1.0 * (2**attempt))

    return MatchResult(
        index=index,
        target_artist=artist,
        target_title=title,
        video_id=None,
        error=str(last_error),
    )


def audit_playlist(ytmusic: YTMusic, playlist_id: str, tracks: list[tuple[str, str]]) -> None:
    pl = ytmusic.get_playlist(playlist_id, limit=None)
    pl_tracks = pl.get("tracks") or []
    print(f"Auditing playlist '{pl.get('title')}' ({playlist_id}): {len(pl_tracks)} tracks vs {len(tracks)} input tracks.\n")

    flagged: list[str] = []
    seen_vids: set[str] = set()
    duplicates: list[str] = []

    for idx, item in enumerate(pl_tracks):
        vid = item.get("videoId") or ""
        if vid and vid in seen_vids:
            duplicates.append(f"#{idx + 1}: {extract_artists(item)} - {item.get('title', '')} ({vid})")
        seen_vids.add(vid)

    for idx, (t_artist, t_title) in enumerate(tracks, start=1):
        best_sc = -1.0
        best_item = None
        best_flags: list[str] = []
        for item in pl_tracks:
            c_artist = extract_artists(item)
            c_title = item.get("title", "")
            sc, flags = score_candidate(t_artist, t_title, c_artist, c_title, is_song=True)
            if sc > best_sc:
                best_sc = sc
                best_item = item
                best_flags = flags
        if best_item is None or best_flags or best_sc < 0.72:
            c_artist = extract_artists(best_item) if best_item else "NONE"
            c_title = best_item.get("title", "") if best_item else "NONE"
            vid = best_item.get("videoId") if best_item else None
            flag_str = f" flags={best_flags}" if best_flags else ""
            flagged.append(
                f"[{idx:03d}] score={best_sc:.2f}{flag_str}\n"
                f"      CSV: {t_artist} - {t_title}\n"
                f"      YTM: {c_artist} - {c_title} (videoId={vid})"
            )

    if duplicates:
        print(f"Duplicates found ({len(duplicates)}):")
        for d in duplicates:
            print(f"  - {d}")
        print()

    if flagged:
        print(f"Suspicious / low-confidence matches ({len(flagged)}):")
        for entry in flagged:
            print(entry)
    else:
        print("All tracks look clean (no suspicious mismatches or unwanted remix/live/cover tags).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import CSV/TXT tracklists into YouTube Music via ytmusicapi."
    )
    parser.add_argument("--csv", "--input", dest="input_file", type=Path, default=DEFAULT_CSV, help="Path to CSV or TXT tracklist")
    parser.add_argument("--auth", type=Path, default=DEFAULT_AUTH, help="Path to browser.json")
    parser.add_argument(
        "--from-zen",
        action="store_true",
        help="Read YouTube Music session directly from Zen/Firefox cookies in memory (no browser.json)",
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=None,
        help="Optional explicit Zen/Firefox profile directory or cookies.sqlite path",
    )
    parser.add_argument("--authuser", default="0", help="Google account index (default: 0)")
    parser.add_argument(
        "--brand-id",
        default=None,
        help="YouTube Brand Account pageId (e.g. dedicated YouTube Music channel)",
    )
    parser.add_argument("--title", default=PLAYLIST_TITLE, help="Playlist title (when creating a new playlist)")
    parser.add_argument("--description", default=PLAYLIST_DESCRIPTION, help="Playlist description")
    parser.add_argument(
        "--privacy",
        default=PRIVACY_STATUS,
        choices=["PRIVATE", "UNLISTED", "PUBLIC"],
        help="Playlist privacy status",
    )
    parser.add_argument(
        "--playlist-id",
        default=None,
        help="Append only missing tracks to an existing YouTube Music playlist ID instead of creating a new one",
    )
    parser.add_argument(
        "--audit-playlist",
        default=None,
        help="Audit an existing playlist ID against the input tracklist for mismatches/remixes/duplicates",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Parallel search workers (default: 4, max recommended: 6)",
    )
    parser.add_argument(
        "--not-found", type=Path, default=DEFAULT_NOT_FOUND, help="Path to write unmatched tracks"
    )
    parser.add_argument(
        "--check-auth",
        action="store_true",
        help="Only verify YouTube Music authentication",
    )
    args = parser.parse_args()

    if args.from_zen:
        auth_source: str | dict[str, str] = build_auth_from_browser(args.profile, args.authuser)
    else:
        if not args.auth.is_file():
            print(f"Auth file not found: {args.auth}", file=sys.stderr)
            print(
                "Use --from-zen or generate browser.json with: "
                "cd ~/Downloads && uvx --from ytmusicapi ytmusicapi browser",
                file=sys.stderr,
            )
            sys.exit(1)
        auth_source = str(args.auth)

    ytmusic = YTMusic(auth_source, user=args.brand_id)

    if args.check_auth:
        info = ytmusic.get_account_info()
        print(f"Authenticated as: {info.get('accountName', 'Unknown')} ({info.get('channelHandle', '')})")
        return

    tracks = load_tracks(args.input_file)
    print(f"Loaded {len(tracks)} tracks from {args.input_file}.")

    if args.audit_playlist:
        audit_playlist(ytmusic, args.audit_playlist, tracks)
        return

    existing_vids: set[str] = set()
    existing_keys: set[tuple[str, str]] = set()
    if args.playlist_id:
        playlist_id = args.playlist_id
        pl = ytmusic.get_playlist(playlist_id, limit=None)
        for item in pl.get("tracks") or []:
            if item.get("videoId"):
                existing_vids.add(item["videoId"])
            existing_keys.add((primary_artist(extract_artists(item)), normalize_text(item.get("title", ""))))
        print(f"Updating existing playlist '{pl.get('title')}' ({len(existing_vids)} existing tracks).")
    else:
        playlist_id = ytmusic.create_playlist(
            title=args.title,
            description=args.description,
            privacy_status=args.privacy,
        )
        print(f"Created playlist: https://music.youtube.com/playlist?list={playlist_id}")

    # Filter out tracks already present by normalized (primary_artist, title)
    to_search: list[tuple[int, str, str]] = []
    skipped_existing = 0
    for idx, (artist, title) in enumerate(tracks, start=1):
        if (primary_artist(artist), normalize_text(title)) in existing_keys:
            skipped_existing += 1
            continue
        to_search.append((idx, artist, title))

    if skipped_existing:
        print(f"Skipped {skipped_existing} tracks already present in playlist.")

    tls = threading.local()

    def worker(item: tuple[int, str, str]) -> MatchResult:
        idx, artist, title = item
        if not hasattr(tls, "yt"):
            tls.yt = YTMusic(auth_source, user=args.brand_id)
        return search_track_scored(tls.yt, idx, artist, title)

    results: list[MatchResult] = []
    workers = max(1, min(args.workers, 6))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker, item) for item in to_search]
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            if res.video_id:
                warn = f" [LOW={res.score:.2f} {list(res.flags)}]" if (res.score < 0.72 or res.flags) else ""
                print(
                    f"[{res.index}/{len(tracks)}] {res.target_artist} - {res.target_title} "
                    f"-> {res.matched_artist} - {res.matched_title}{warn}",
                    flush=True,
                )
            elif res.error:
                print(f"[{res.index}/{len(tracks)}] ERROR: {res.target_artist} - {res.target_title}: {res.error}", flush=True)
            else:
                print(f"[{res.index}/{len(tracks)}] NOT FOUND: {res.target_artist} - {res.target_title}", flush=True)

    # Restore original tracklist order before adding to playlist
    results.sort(key=lambda r: r.index)

    video_ids: list[str] = []
    seen_ids = set(existing_vids)
    not_found: list[str] = []
    low_confidence: list[MatchResult] = []

    for res in results:
        if res.video_id:
            if res.video_id not in seen_ids:
                seen_ids.add(res.video_id)
                video_ids.append(res.video_id)
            if res.score < 0.72 or res.flags:
                low_confidence.append(res)
        else:
            suffix = f" (Error: {res.error})" if res.error else ""
            not_found.append(f"{res.target_artist} - {res.target_title}{suffix}")

    if video_ids:
        print(f"\nAdding {len(video_ids)} new tracks to playlist...", flush=True)
        for i in range(0, len(video_ids), BATCH_SIZE):
            batch = video_ids[i : i + BATCH_SIZE]
            ytmusic.add_playlist_items(playlist_id, batch, duplicates=False)
            print(f"Added batch {i // BATCH_SIZE + 1} ({len(batch)} tracks)", flush=True)
            time.sleep(0.5)
    else:
        print("\nNo new tracks to add.")

    if low_confidence:
        print(f"\nLow-confidence / flagged matches ({len(low_confidence)}):")
        for res in low_confidence:
            print(
                f"  [{res.index}] score={res.score:.2f} flags={list(res.flags)} | "
                f"{res.target_artist} - {res.target_title} -> {res.matched_artist} - {res.matched_title}"
            )

    if not_found:
        args.not_found.write_text("\n".join(not_found) + "\n", encoding="utf-8")
        print(f"\nDone! {len(not_found)} tracks could not be matched (saved to {args.not_found}).")
    else:
        print(f"\nDone! {len(video_ids)} tracks added successfully.")


if __name__ == "__main__":
    main()
