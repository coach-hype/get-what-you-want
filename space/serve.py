#!/usr/bin/env python3
"""What this is: your space page on your own computer.
Why it exists: any assistant, or none, can show the page and file typed answers at once.
How to use it: python3 space/serve.py   then open the address it prints.
Next step: run it.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import sync

PAGE = Path(__file__).resolve().parent / "page"
ART = Path(__file__).resolve().parents[1] / "visual" / "art"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/theme.css": ("theme.css", "text/css")}


def handler(fr, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            # Pictures may be kept, so a redraw does not flash; answers never are.
            self.send_header("Cache-Control", "max-age=86400" if kind.startswith("image/") else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def json(self, code: int, value) -> None:
            self.reply(code, json.dumps(value, ensure_ascii=False).encode(), "application/json")

        def local(self) -> bool:
            """Refuse requests that name another host or come from another site."""
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or origin[len("http://"):] in hosts)

        def do_GET(self) -> None:
            if not self.local():
                self.json(403, {"error": "local use only"})
            elif self.path == "/data.json":
                self.json(200, sync.build(fr))
            elif self.path in FILES:
                name, kind = FILES[self.path]
                self.reply(200, (PAGE / name).read_bytes(), kind)
            elif self.path in {f"/art/{p.name}" for p in ART.glob("*.webp")}:
                self.reply(200, (ART / self.path[len("/art/"):]).read_bytes(), "image/webp")
            else:
                self.json(404, {"error": "not found"})

        def do_POST(self) -> None:
            if not self.local() or self.headers.get("Content-Type") != "application/json" or self.path != "/answer":
                return self.json(403, {"error": "refused"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 100_000:
                    raise ValueError("answer too large or empty")
                body = json.loads(self.rfile.read(size))
                entry = sync.add(fr, body["date"], body["key"], body["text"], body.get("slot"), body.get("id"))
                sync.file_inbox(fr)
                saved = sync.read_json(sync.space_dir(fr) / "inbox.json", [])
                self.json(200, next(e for e in saved if e["id"] == entry["id"]))
            except (ValueError, KeyError, TypeError) as err:
                self.json(400, {"error": str(err)})

        def log_message(self, *args) -> None:
            pass

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--answers-dir")
    args = ap.parse_args()
    fr = sync.runner(args.answers_dir)
    server = HTTPServer(("127.0.0.1", args.port), handler(fr, args.port))
    print(f"Your space: http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
