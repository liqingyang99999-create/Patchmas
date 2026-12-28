"""Loopback-only service. No source mode changes by HTTP, no account login."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import threading
import time
import webbrowser

from . import labels
from .archive import audit
from .agent import Agent, Stale, brief, view
from .github import SourceError

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/run": ("run.html", "text/html"), "/run.json": ("run.json", "application/json"),
    "/run.js": ("run.js", "text/javascript"), "/run.css": ("run.css", "text/css"),
    "/labels": ("labels.html", "text/html"), "/labels.js": ("labels.js", "text/javascript"),
    "/labels.css": ("labels.css", "text/css"),
    "/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
    "/main.js": ("main.js", "text/javascript"), "/knit.js": ("knit.js", "text/javascript"),
    "/icons.js": ("icons.js", "text/javascript"), "/mark.svg": ("mark.svg", "image/svg+xml"),
    "/DMSans.ttf": ("DMSans.ttf", "font/ttf"), "/Fraunces.ttf": ("Fraunces.ttf", "font/ttf"),
}
LABELS = {"demo": "Offline replay (simulated timing, public excerpts)",
          "public": "Anonymous public GitHub API (no Sprite)",
          "sprite": "Sprites 2 GitHub connector"}


class Handler(BaseHTTPRequestHandler):
    server_version = "Patchmas/1"

    def log_message(self, *args):
        pass  # Avoid persisting client input, data, paths or headers.

    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def respond(self, status, data, kind="application/json", filename=None):
        self.send_response(status)
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_header("Content-Type", kind + ("" if kind.startswith("font/") else "; charset=utf-8"))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'; connect-src 'self'; "
                         "img-src 'self' blob: data:; style-src 'self'; script-src 'self'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return (self.headers.get("Host") in self.server.hosts and
                self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))

    def state(self, doc):
        self.respond(200, {**view(doc), "packageIndex": labels.summary(doc), "guard": self.server.guard})

    def do_GET(self):
        if not self.local():
            return self.respond(403, {"error": "Open Patchmas from its loopback address."})
        if self.path in ASSETS:
            file, kind = ASSETS[self.path]
            return self.respond(200, (STATIC / file).read_bytes(), kind)
        if self.path == "/api/state":
            return self.state(self.server.agent.read())
        if self.path == "/api/labels":
            selection = labels.summary(self.server.agent.read())
            if not selection:
                return self.respond(503, {"error": "Cannot match the local copy. Check the release archive."})
            return self.respond(200, {"catalog": labels.catalog(), "selection": selection})
        if self.path == "/api/brief":
            text = brief(self.server.agent.read()).encode("utf-8-sig")
            return self.respond(200, text, "text/plain", "patchmas-review.txt")
        if self.path == "/api/receipt":
            report = view(self.server.agent.read())
            report.pop("options")
            return self.respond(200, report, filename="patchmas-receipt.json")
        self.respond(404, {"error": "Unknown path."})

    def discard_small_body(self):
        # Avoid a TCP reset on Windows when rejecting a small POST with unread bytes.
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if 0 < length <= 8192 and not self.headers.get("Transfer-Encoding"):
                self.rfile.read(length)
        except (OSError, ValueError):
            pass

    def do_POST(self):
        if not (self.local() and self.path == "/api/action" and
                self.headers.get("Origin") == "http://" + self.headers["Host"] and
                self.headers.get("Content-Type") == "application/json" and
                self.headers.get("X-Patchmas") == self.server.guard and
                not self.headers.get("Transfer-Encoding")):
            self.discard_small_body()
            return self.respond(403, {"error": "Open a fresh local Patchmas tab."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                self.discard_small_body()
                raise ValueError()
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict) or not isinstance(request.get("action"), str):
                raise ValueError()
        except (ValueError, RecursionError):
            return self.respond(400, {"error": "Invalid action."})
        if not self.server.write_lock.acquire(blocking=False):
            return self.respond(409, {"error": "Another operation is still running."})
        try:
            action = request["action"]
            data = request.get("data")
            if self.server.agent.mode != "demo" and (
                action == "scan" or (action == "settings" and isinstance(data, dict) and
                                      data.get("repos") != self.server.agent.read()["prefs"]["repos"])):
                if time.monotonic() < self.server.next_scan:
                    raise SourceError("Wait 30 seconds between checks to protect your API allowance.")
                self.server.next_scan = time.monotonic() + 30
            doc = self.server.agent.act(action, request.get("revision"), data)
            self.state(doc)
        except Stale as error:
            self.respond(409, {"error": str(error)})
        except SourceError as error:
            self.respond(422, {"error": str(error)})
        except (OSError, sqlite3.Error):
            self.respond(503, {"error": "Local storage unavailable. Check access and disk space."})
        finally:
            self.server.write_lock.release()


def server(agent, port=0):
    instance = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    actual = instance.server_address[1]
    instance.hosts = {f"127.0.0.1:{actual}", f"localhost:{actual}"}
    instance.agent = agent
    instance.guard = secrets.token_urlsafe(28)
    instance.write_lock = threading.Lock()
    instance.next_scan = 0
    return instance


def main(args=None):
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Patchmas, a personal release watcher")
    parser.add_argument("--source", choices=LABELS, default="demo")
    parser.add_argument("--port", type=int, default=8539, help="local port, 0 chooses a free port")
    parser.add_argument("--open", action="store_true", help="open the loopback page")
    parser.add_argument("--audit", action="store_true", help="verify the local archive without network access")
    parser.add_argument("--once", action="store_true", help="check once and print a local plain-text brief")
    parser.add_argument("--approved-public-read", action="store_true",
                        help="required for live reads. Use only a dedicated and approved public-only connection.")
    # Local-only production state is colocated with the checkout and ignored by Git.
    parser.add_argument("--state-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / ".patchmas")
    options = parser.parse_args(args)
    if not 0 <= options.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    if options.audit:
        if options.open or options.once or options.approved_public_read:
            parser.error("The audit is offline. Specify only a source and state directory.")
        try:
            report = audit(options.state_dir / (options.source + ".sqlite3"), options.source)
            print(json.dumps(report, indent=2))
            return 0
        except SourceError as error:
            print("Stopped. " + str(error), file=sys.stderr)
            return 2
    if options.source != "demo" and not options.approved_public_read:
        parser.error("Live modes require explicit --approved-public-read.")
    if options.source == "demo" and options.approved_public_read:
        parser.error("The replay is offline. Remove --approved-public-read.")
    if options.once and options.open:
        parser.error("Pick a one-shot scan or a local interactive session.")
    try:
        app = Agent(options.state_dir, options.source,
                    os.getenv("PATCHMAS_CONNECTOR_ID", "") if options.source == "sprite" else "")
        # A live session must pass a fresh scan. No cached success can mask a missing connector.
        if options.source != "demo" or options.once:
            doc = app.act("scan", app.read()["revision"])
        if options.once:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            print(brief(doc))
            return 0
        with server(app, options.port) as http:
            address = f"http://127.0.0.1:{http.server_address[1]}/"
            print("Patchmas | " + LABELS[options.source], flush=True)
            print(address + "  |  Ctrl+C to stop", flush=True)
            if options.open:
                webbrowser.open(address)
            http.serve_forever()
    except SourceError as e:
        print("Stopped. " + str(e), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error):
        print("Local storage or port unavailable. Try --port 0 and a writable checkout.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0
