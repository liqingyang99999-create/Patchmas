"""Optional PyPI second look for new releases. Never changes the inbox."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from http.client import HTTPException
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from . import archive, labels
from .github import NoRedirect, SourceError
from .policy import validate_prefs

TAG = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}")
LIMIT = 2_000_000


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Ambiguous JSON")
    return obj


def endpoint(repo, tag):
    if repo not in labels.CATALOG or not TAG.fullmatch(tag) or tag in labels.CATALOG[repo][1]:
        raise ValueError("Outside follow-up scope")
    return f"https://pypi.org/pypi/{labels.CATALOG[repo][0]}/{tag}/json"


def plan(directory, mode):
    """Validate the exact local snapshot we plan to use before the first GET."""
    if mode not in ("public", "sprite") or str(directory).startswith(("//", "\\\\")):
        raise ValueError("Local live state required")
    path = directory / (mode + ".sqlite3")
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing local state")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        raw, = db.execute("SELECT payload FROM state WHERE id=1 AND length(payload)<=32000000").fetchone()
    doc = json.loads(raw, object_pairs_hook=unique)
    prefs, items, history = doc["prefs"], doc["items"], doc["archive"]
    validate_prefs(prefs)
    if (doc["mode"] != mode or type(doc["checks"]) is not int or doc["checks"] < 1
            or type(doc["last"]["calls"]) is not int or doc["last"]["calls"] < 2 * len(prefs["repos"])
            or not isinstance(items, list) or not 1 <= len(items) <= archive.KEEP
            or not isinstance(history, list) or not 1 <= len(history) <= archive.KEEP):
        raise ValueError("Incomplete live scan")
    versions = set()
    for row in history:
        archive.check_entry(row)
        versions.add(archive.key(row))
    if len(versions) != len(history):
        raise ValueError("Ambiguous archive")
    candidates, counts, keys, ids = [], Counter(), set(), set()
    for row in items:
        archive.check_entry(row)
        repo, tag = row["repo"], row["tag"]
        if (row["key"] != repo + "@" + tag or row["key"] in keys or row["rid"] in ids
                or repo not in prefs["repos"] or type(row["unavailable"]) is not bool):
            raise ValueError("Ambiguous identity")
        keys.add(row["key"])
        ids.add(row["rid"])
        if row["unavailable"]:
            continue
        counts[repo] += 1
        if archive.key(row) not in versions or counts[repo] > 2:
            raise ValueError("Outside active window")
        if repo in labels.CATALOG and TAG.fullmatch(tag) and tag not in labels.CATALOG[repo][1]:
            candidates.append(row)
    if len(candidates) > 6:
        raise ValueError("Read budget exceeded")
    return prefs["runtime"], candidates


def fetch(repo, tag):
    url = endpoint(repo, tag)
    request = Request(url, method="GET", headers={"Accept": "application/json",
                      "Accept-Encoding": "identity", "User-Agent": "Patchmas/1.0"})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=9) as response:
        if (response.status != 200 or response.geturl() != url
                or response.headers.get_content_type() != "application/json"
                or response.headers.get("Content-Encoding", "identity") != "identity"):
            raise ValueError("Unexpected response")
        raw = response.read(LIMIT + 1)
        lengths = response.headers.get_all("Content-Length")
        if len(raw) > LIMIT or (lengths is not None and lengths != [str(len(raw))]):
            raise ValueError("Invalid response length")
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def assess(repo, tag, runtime, data):
    package = labels.CATALOG[repo][0]
    info, urls = data["info"], data["urls"]
    if (not info["name"].isascii() or info["name"].lower() != package or info["version"] != tag
            or not isinstance(urls, list) or not 1 <= len(urls) <= 16):
        raise ValueError("Unverified release")
    files = [dict(name=f["filename"], kind=f["packagetype"], requires=f["requires_python"],
                  yanked=f["yanked"]) for f in urls]
    if ({f["kind"] for f in files} != {"bdist_wheel", "sdist"}
            or any(not f["name"].isascii() for f in files)
            or len({f["name"].lower() for f in files}) != len(files)):
        raise ValueError("Incomplete file evidence")
    meta = dict(package=package, version=tag, requires=info["requires_python"], files=files,
                yanked=info["yanked"], description_minimum=labels.prose_minimum(info.get("description"), package))
    result = labels.evaluate(meta, runtime)
    if result["state"] == "hold":
        raise ValueError("Unresolved file requirement")
    status = "BELOW" if result["state"] == "below" else "MEETS"
    message = f'{status} | Python {runtime} | file minimum {result["floor"]}'
    if result["disagreement"]:
        message += f' | MANUAL REVIEW | description says {meta["description_minimum"]}+'
    return "\n".join([message] + [f'  {f["name"]}  Requires-Python {f["requires"]}' for f in files])


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid options. See --help.\n")


def main(args=None):
    parser = Parser(prog="python -m patchmas.followup", description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", choices=("public", "sprite"), required=True)
    parser.add_argument("--state-dir", type=Path, default=Path(__file__).resolve().parents[1] / ".patchmas")
    parser.add_argument("--approved-public-read", action="store_true",
                        help="allow up to six direct public PyPI metadata GETs for the listed releases")
    opts = parser.parse_args(args)
    try:
        runtime, candidates = plan(opts.state_dir, opts.source)
    except (SourceError, sqlite3.Error, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print("No verified local live scan. Check the archive and source. No PyPI reads.", file=sys.stderr)
        return 2
    print(f'{opts.source} | Python {runtime} | {len(candidates)} eligible new releases')
    print("File minimum only. Review other constraints before upgrading. Inbox unchanged.")
    if not opts.approved_public_read:
        print("DRY RUN | No requests. Use --approved-public-read to check the listed URLs.")
    failed = False
    for row in candidates:
        repo, tag = row["repo"], row["tag"]
        print(f'\n{row["url"]} | release ID {row["rid"]}')
        print(endpoint(repo, tag))
        if not opts.approved_public_read:
            continue
        try:
            data = fetch(repo, tag)
            checked = labels.now()
            report = assess(repo, tag, runtime, data)
            print("Read UTC", checked)
            print(report)
            continue
        except HTTPError as error:
            error.close()
        except (OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            pass
        print("MANUAL REVIEW | No consistent file evidence. Checked UTC", labels.now())
        failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
