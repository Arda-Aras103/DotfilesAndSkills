#!/usr/bin/env python3
"""Minimal localhost HTTP server for Zen Opportunity Hider & uBlock Origin.

Serves /hidden-opportunities.txt and handles Ctrl+Shift+Click /hide-opportunity and
/unhide-opportunity requests from zen-opportunity-hider.user.js on 127.0.0.1:48921.
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading
from urllib.parse import urlparse

SCRIPTS_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = SCRIPTS_DIR.parent.parent
DEFAULT_FILTER_FILE = WORKSPACE_DIR / "configs" / "zen" / "hidden-opportunities.txt"
FILE_LOCK = threading.Lock()


def _load_hide_module():
    spec = importlib.util.spec_from_file_location("hide_opportunity", SCRIPTS_DIR / "hide-opportunity.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HIDE_MOD = _load_hide_module()


def _remove_exact_rules(path: Path, target_rules: list[str]) -> int:
    targets = {r.strip() for r in target_rules if isinstance(r, str) and r.strip()}
    if not targets or not path.exists():
        return 0
    lines = path.read_text(encoding="utf-8").splitlines()
    kept: list[str] = []
    removed = 0
    for line in lines:
        if not line.startswith("!") and line.strip() in targets:
            removed += 1
            if kept and kept[-1].startswith("! [20"):
                kept.pop()
                while kept and kept[-1] == "":
                    kept.pop()
            continue
        kept.append(line)
    if removed:
        text = "\n".join(kept).rstrip()
        path.write_text((text + "\n") if text else "", encoding="utf-8")
    return removed


def make_handler(filter_file: Path):
    class OpportunityHiderHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _send_cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Zen-Hider")

        def _send_json(self, status: HTTPStatus, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors()
            self.end_headers()

        def _serve_filter_file(self, send_body: bool) -> None:
            with FILE_LOCK:
                HIDE_MOD.ensure_filter_file(filter_file)
                body = filter_file.read_bytes()
                mtime = filter_file.stat().st_mtime
            self.send_response(HTTPStatus.OK)
            self._send_cors()
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Last-Modified", self.date_time_string(mtime))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            if send_body:
                self.wfile.write(body)

        def do_HEAD(self) -> None:
            route = urlparse(self.path).path
            if route == "/hidden-opportunities.txt":
                self._serve_filter_file(send_body=False)
                return
            self.send_response(HTTPStatus.NOT_FOUND)
            self._send_cors()
            self.end_headers()

        def do_GET(self) -> None:
            route = urlparse(self.path).path
            if route == "/hidden-opportunities.txt":
                self._serve_filter_file(send_body=True)
                return

            if route == "/health":
                with FILE_LOCK:
                    HIDE_MOD.ensure_filter_file(filter_file)
                    count = sum(
                        1
                        for line in filter_file.read_text(encoding="utf-8").splitlines()
                        if line.strip() and not line.lstrip().startswith("!")
                    )
                self._send_json(HTTPStatus.OK, {"ok": True, "service": "opportunity-hider", "rules": count})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0 or length > 65536:
                raise ValueError("Invalid request body size")
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON object expected")
            return data

        def do_POST(self) -> None:
            if self.headers.get("X-Zen-Hider") != "1":
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "missing X-Zen-Hider header"})
                return

            route = urlparse(self.path).path
            try:
                data = self._read_json_body()
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return

            if route == "/hide-opportunity":
                url = str(data.get("url") or "").strip()
                note = str(data.get("note") or "").strip()
                try:
                    rules = HIDE_MOD.build_rules_from_url(url)
                    with FILE_LOCK:
                        added = HIDE_MOD.append_rules(filter_file, rules, note=note or url)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "added": added, "rules": rules})
                return

            if route == "/unhide-opportunity":
                rules = data.get("rules")
                if not isinstance(rules, list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "rules list required"})
                    return
                with FILE_LOCK:
                    removed = _remove_exact_rules(filter_file, rules)
                self._send_json(HTTPStatus.OK, {"ok": True, "removed": removed})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})

    return OpportunityHiderHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve Zen hidden-opportunities.txt on 127.0.0.1:48921")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=48921)
    parser.add_argument("--file", type=Path, default=DEFAULT_FILTER_FILE)
    args = parser.parse_args()

    HIDE_MOD.ensure_filter_file(args.file)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.file))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
