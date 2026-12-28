"""Foreground release watch. This command never installs a scheduler or opens a port."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import sqlite3
import sys
import time

from .agent import Agent, Stale, identity, label, view
from .archive import audit, key
from .github import PIN, SourceError
from .policy import validate_prefs


class WatchLimit(Exception):
    pass


def expired(signum, frame):
    raise WatchLimit()


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Unknown arguments could include a credential. Do not echo them.
        self.print_usage(sys.stderr)
        self.exit(2, "Check the required approval, count and interval. See --help.\n")


def changes(before, after):
    """Compare committed versions, not the sticky 'reopened' or 'diff' flags."""
    prior = {identity(item): item for item in before["items"]}
    history = {key(row) for row in before["archive"]}
    for item in view(after)["items"]:
        old = prior.get(identity(item))
        if item["unavailable"]:
            if not old or old["unavailable"]:
                continue
            kind = "UNVERIFIED"
        elif old is None:
            if key(item) in history:
                continue  # An unchanged release cycled back into the short window.
            kind = "NEW"
        elif old["unavailable"]:
            kind = "RETURNED"
        elif key(item) == key(old):
            continue
        else:
            kind = "REOPENED" if old["reviewed"] else "CHANGED"
        # Only catalog names, validated numeric tags and our own status vocabulary.
        yield f'{after["last"]["at"]} | {kind} | {label(item)} | {item["reviewStatus"]}'


def watch(agent, checks, interval):
    for n in range(checks):
        if n:
            time.sleep(interval)
        before = agent.read()
        validate_prefs(before["prefs"])
        if before["checks"] or before["items"] or before["archive"]:
            audit(agent.path, "sprite")
        # A concurrent review causes Stale rather than overwriting a decision.
        after = agent.act("scan", before["revision"])
        alerts = list(changes(before, after))
        if alerts:
            print("\n".join(alerts), flush=True)
        print(f'Check {n + 1}/{checks} | {after["last"]["calls"]} reads | '
              f'{len(alerts)} alerts', file=sys.stderr, flush=True)


def main(args=None):
    parser = Parser(prog="python -m patchmas.watch", allow_abbrev=False,
                    description="Run a bounded watch on a private Sprite. Runtime can incur charges.")
    parser.add_argument("--approved-public-read", action="store_true", required=True,
                        help="allow public reads via the pinned GitHub connector")
    parser.add_argument("--checks", type=int, required=True, help="1 to 12, including the first scan")
    parser.add_argument("--interval", type=int, default=60,
                        help="30 to 300 seconds between scans, at most 600 total seconds of sleep")
    parser.add_argument("--state-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / ".patchmas")
    opts = parser.parse_args(args)
    if not (1 <= opts.checks <= 12 and 30 <= opts.interval <= 300
            and (opts.checks - 1) * opts.interval <= 600):
        parser.error("Invalid watch budget.")
    pin = os.getenv("PATCHMAS_CONNECTOR_ID", "")
    if not PIN.fullmatch(pin):
        print("Set the approved connector ID privately inside the Sprite first.", file=sys.stderr)
        return 2
    if not hasattr(signal, "SIGALRM"):
        print("Use the Linux Sprite for this bounded watch.", file=sys.stderr)
        return 2
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        signal.alarm(900)
        watch(Agent(opts.state_dir, "sprite", pin), opts.checks, opts.interval)
        return 0
    except KeyboardInterrupt:
        print("Watch interrupted.", file=sys.stderr)
        return 130
    except WatchLimit:
        print("Watch stopped at the 15-minute limit.", file=sys.stderr)
    except Stale:
        print("The inbox changed during a scan. Refresh and start another watch.", file=sys.stderr)
    except (SourceError, OSError, sqlite3.Error, KeyError, ValueError, TypeError, AttributeError):
        print("Watch stopped. Check the private connector, storage and archive.", file=sys.stderr)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
