"""A bounded offline archive for checking the exact inputs to a past decision."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from contextlib import closing

from .github import normalize, SourceError

KEEP = 36
FIELDS = ("repo","tag","rid","published","url","digest","body")


def key(row):
    return tuple(row[k] for k in ("repo","tag","rid","published","digest"))


def retain(doc, when):
    """Keep current and recent versions for selected public projects only."""
    known = {}
    for entry in doc.get("archive", []):
        if entry["repo"] in doc["prefs"]["repos"]:
            known[key(entry)] = entry
    for row in doc["items"]:
        if row.get("unavailable"):
            continue
        current = {k: row[k] for k in FIELDS}
        previous = known.pop(key(row), None)
        current["first_seen"] = previous["first_seen"] if previous else when
        current["last_seen"] = when
        known[key(row)] = current
    doc["archive"] = list(known.values())[-KEEP:]


def index(doc):
    return [{k:v for k,v in row.items() if k != "body"} for row in doc.get("archive", [])]


def check_entry(row):
    canonical = normalize(row["repo"], {
        "id": row["rid"], "html_url": row["url"], "tag_name": row["tag"],
        "published_at": row["published"], "body": row["body"],
        "draft": False, "prerelease": False,
    })
    if canonical is None or any(row[k] != canonical[k] for k in FIELDS):
        raise SourceError("A saved snapshot failed its local integrity check.")


def audit(path: Path, mode):
    """Read-only consistency check. Does not contact or authenticate upstream."""
    if not path.is_file() or mode not in ("demo", "public", "sprite"):
        raise SourceError("No saved archive for this mode.")
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            row = db.execute("SELECT payload FROM state WHERE id=1").fetchone()
        doc = json.loads(row[0])
        if doc["mode"] != mode or not doc["archive"] or len(doc["archive"]) > KEEP:
            raise SourceError("No complete archive for this mode.")
        versions = set()
        for observation in doc["archive"]:
            check_entry(observation)
            versions.add(key(observation))
        for item in doc["items"]:
            check_entry(item)
            if not item.get("unavailable") and key(item) not in versions:
                raise SourceError("An active snapshot is missing from the archive.")
        if len(versions) != len(doc["archive"]):
            raise SourceError("The archive contains duplicate identities.")
        return {"mode":mode, "checks":doc["checks"], "verified_snapshots":len(versions),
                "current_notes":len(doc["items"]), "network_calls":0,
                "scope":"Local byte consistency only. This does not prove upstream authenticity."}
    except (ValueError, TypeError, sqlite3.Error, KeyError, IndexError, RecursionError):
        raise SourceError("Local archive could not be verified.") from None
