#!/usr/bin/env python3
"""Plasma 6 D-Bus KRunner plugin for Vesper (`v`), Obsidian Inbox (`n`), and English Vocab (`en`)."""
from __future__ import annotations

import datetime as dt
import re
import subprocess
from pathlib import Path

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

BUS_NAME = "dev.ardaaras.AntigravityRunner"
OBJ_PATH = "/AntigravityRunner"
IFACE = "org.kde.krunner1"

WORKSPACE = Path("/home/ardaaras/antigravity")
INBOX = WORKSPACE / "notes/00-inbox.md"
VOCAB = WORKSPACE / "notes/40-english/vocabulary.md"
VESPER_BIN = Path.home() / ".local/bin/vesper"


def notify(title: str, body: str, icon: str = "dialog-information") -> None:
    subprocess.Popen(
        ["notify-send", "-a", "Antigravity Runner", "-i", icon, "-t", "3000", title, body],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def search_vocab(term: str) -> list[tuple[str, str]]:
    if not VOCAB.is_file() or not term:
        return []
    low = term.lower()
    hits: list[tuple[str, str]] = []
    for line in VOCAB.read_text(encoding="utf-8", errors="ignore").splitlines():
        if low in line.lower() and (line.startswith("|") or line.startswith("-") or line.startswith("**")):
            clean = re.sub(r"\s+", " ", line.strip().strip("|")).strip()
            if clean:
                hits.append((clean[:90], clean))
            if len(hits) >= 5:
                break
    return hits


class AntigravityRunner(dbus.service.Object):
    def __init__(self) -> None:
        bus_name = dbus.service.BusName(BUS_NAME, dbus.SessionBus())
        super().__init__(bus_name, OBJ_PATH)

    @dbus.service.method(IFACE, out_signature="a(sss)")
    def Actions(self):
        return []

    @dbus.service.method(IFACE, in_signature="s", out_signature="a(sssida{sv})")
    def Match(self, query: str):
        q = query.strip()
        matches = []

        if q == "v" or q.startswith("v "):
            arg = q[1:].strip().lower()
            cmds = [
                ("vesper:play-pause", "Vesper: Play / Pause", "media-playback-start", "Toggle playback"),
                ("vesper:next", "Vesper: Next Track", "media-skip-forward", "Skip to next song"),
                ("vesper:prev", "Vesper: Previous Track", "media-skip-backward", "Previous song"),
                ("vesper:like", "Vesper: Like Current Track", "emblem-favorite", "Like & vault current song"),
                ("vesper:show", "Vesper: Show / Focus Window", "multimedia-player", "Bring Vesper to front"),
            ]
            for cid, text, icon, sub in cmds:
                if not arg or arg in cid or arg in text.lower():
                    matches.append((cid, text, icon, 100, 0.95, {"subtext": sub}))

        elif q.startswith("n ") and len(q) > 2:
            note = q[2:].strip()
            matches.append((
                f"inbox:{note}",
                f"Inbox'a ekle: {note}",
                "document-edit",
                100,
                1.0,
                {"subtext": "notes/00-inbox.md"},
            ))

        elif q.startswith("en ") and len(q) > 3:
            term = q[3:].strip()
            hits = search_vocab(term)
            for idx, (short, full) in enumerate(hits):
                matches.append((
                    f"vocab-copy:{full}",
                    short,
                    "accessories-dictionary",
                    100,
                    0.95 - idx * 0.02,
                    {"subtext": "vocabulary.md (panoya kopyala)"},
                ))
            matches.append((
                f"vocab-inbox:{term}",
                f"Kelimeyi Inbox'a ekle: {term}",
                "list-add",
                100,
                0.8 if hits else 0.98,
                {"subtext": "notes/00-inbox.md -> #english"},
            ))

        return matches

    @dbus.service.method(IFACE, in_signature="ss")
    def Run(self, data: str, action_id: str) -> None:
        if data.startswith("vesper:"):
            sub = data.split(":", 1)[1]
            if sub == "show":
                subprocess.Popen([str(VESPER_BIN)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen([str(VESPER_BIN), sub], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif data.startswith("inbox:"):
            note = data.split(":", 1)[1]
            stamp = dt.date.today().isoformat()
            INBOX.parent.mkdir(parents=True, exist_ok=True)
            with INBOX.open("a", encoding="utf-8") as fh:
                fh.write(f"- [ ] {stamp}: {note}\n")
            notify("Obsidian Inbox", f"Eklendi: {note}", "document-edit")
        elif data.startswith("vocab-copy:"):
            val = data.split(":", 1)[1]
            subprocess.Popen(["wl-copy", val], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            notify("Vocabulary", f"Kopyalandı: {val[:60]}", "accessories-dictionary")
        elif data.startswith("vocab-inbox:"):
            term = data.split(":", 1)[1]
            stamp = dt.date.today().isoformat()
            with INBOX.open("a", encoding="utf-8") as fh:
                fh.write(f"- [ ] {stamp}: #english kelime ekle -> `{term}`\n")
            notify("English Vocab", f"Inbox'a eklendi: {term}", "list-add")


if __name__ == "__main__":
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    AntigravityRunner()
    GLib.MainLoop().run()
