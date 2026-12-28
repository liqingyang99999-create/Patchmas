"""Compare six pinned public release identities and their PyPI Python requirements.

The application runs this comparison locally. Only the separate --live command
makes a request, and it reads release metadata only. No packages are installed.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request, ProxyHandler, build_opener

from .archive import check_entry
from .github import NoRedirect, SourceError
from .policy import PYTHONS

PIN = "a2816c9af67ebaba1d07a104764a6484d20b0fde213aca7b0f3e6874555aa613"
DATA = Path(__file__).with_name("data") / "labels.json"
CATALOG = {
    "encode/httpx": ("httpx", ("0.29.0", "0.28.1")),
    "pallets/flask": ("flask", ("3.1.3", "3.1.2")),
    "pallets/click": ("click", ("8.5.1", "8.5.0")),
}
IDS = tuple(repo + "@" + ver for repo, (_, versions) in CATALOG.items() for ver in versions)


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def pinned(repo, tag):
    ensure(repo in CATALOG and tag in CATALOG[repo][1], "Unregistered release")
    return CATALOG[repo][0]


def api_url(repo, tag):
    return "https://pypi.org/pypi/" + pinned(repo, tag) + "/" + tag + "/json"


def number(version):
    if not isinstance(version, str) or not re.fullmatch(r"3\.(?:0|[1-9][0-9]?)", version):
        return None
    return int(version[2:])


def prose_minimum(text, name):
    """Extract only one unqualified 'requires Python 3.x+.' sentence."""
    if not isinstance(text, str):
        return None
    hits = re.findall(r"(?im)^" + re.escape(name) + r" requires Python (3\.\d{1,2})\+\.?\s*$", text)
    return hits[0] if len(hits) == 1 and number(hits[0]) is not None else None


def expected_file(package, tag, kind, filename):
    if not isinstance(filename, str) or len(filename) > 170:
        return False
    prefix = package + "-" + tag
    if kind == "sdist":
        return filename.lower() in (prefix + ".tar.gz", prefix + ".zip")
    return kind == "bdist_wheel" and re.fullmatch(re.escape(prefix) +
             r"-(?:[0-9][a-z0-9_.]*-)?[a-z0-9_.]+-[a-z0-9_.]+-[a-z0-9_.]+\.whl", filename.lower()) is not None


def normalize_document(repo, tag, response):
    name = pinned(repo, tag)
    info = response["info"]
    ensure(info["name"].lower() == name and info["version"] == tag, "Release identity mismatch")
    files = []
    for artifact in response["urls"]:
        filename = artifact["filename"]
        ensure(expected_file(name, tag, artifact["packagetype"], filename),
               "Unexpected distribution filename")
        files.append({"name": filename, "kind": artifact["packagetype"],
                      "requires": artifact.get("requires_python"), "yanked": artifact.get("yanked")})
    ensure(len(set(f["name"] for f in files)) == len(files), "Repeated filename")
    return {"package": name, "version": tag, "requires": info.get("requires_python"),
            "yanked": info.get("yanked"), "description_minimum": prose_minimum(info.get("description"), name),
            "files": sorted(files, key=lambda v: v["name"])}


def fetch(repo, tag):
    url = api_url(repo, tag)
    req = Request(url, headers={"User-Agent": "Patchmas/1.0 (Python release metadata check)",
                                "Accept-Encoding": "identity", "Accept": "application/json"})
    public = build_opener(ProxyHandler({}), NoRedirect())
    with public.open(req, timeout=18) as r:
        raw = r.read(2_000_000)
        ensure(r.status == 200 and len(raw) < 2_000_000 and r.headers.get_content_type() == "application/json",
               "Invalid metadata response")
        capture = dict(url=url, read_utc=now(), server_date=r.headers.get("Date"),
                       sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    return {"capture": capture, "metadata": normalize_document(repo, tag, json.loads(raw))}


def floor(meta):
    """Deliberately narrow. Complex constraints, missing files and any yank need human review."""
    if (not isinstance(meta, dict) or not isinstance(meta.get("package"), str)
            or not isinstance(meta.get("version"), str)):
        return None
    files = meta.get("files")
    if not isinstance(files, list) or not files or meta.get("yanked") is not False:
        return None
    spec = meta.get("requires")
    if not isinstance(spec, str) or not spec.startswith(">=") or number(spec[2:]) is None:
        return None
    seen = set()
    for f in files:
        if not isinstance(f, dict) or f.get("yanked") is not False or f.get("requires") != spec:
            return None
        if (not expected_file(meta["package"], meta["version"], f.get("kind"), f.get("name"))
                or f["name"] in seen):
            return None
        seen.add(f["name"])
    return spec[2:]


def evaluate(meta, runtime):
    ensure(runtime in PYTHONS, "Choose a supported comparison version")
    minimum = floor(meta)
    prose = meta.get("description_minimum") if isinstance(meta, dict) else None
    return {"state": "hold" if not minimum else "below" if number(runtime) < number(minimum) else "meets",
            "floor": minimum,
            "disagreement": bool(minimum and prose and number(prose) is not None and prose != minimum)}


def verify(data):
    rows = data["rows"]
    ensure(tuple(r["repo"] + "@" + r["tag"] for r in rows) == IDS, "Missing or repeated label")
    for row in rows:
        repo, tag = row["repo"], row["tag"]
        pkg = pinned(repo, tag)
        meta = row["metadata"]
        ensure(pkg == meta["package"] and meta["version"] == tag and row["name"].lower() == pkg,
               "Version identity mismatch")
        ensure(row["url"] == "https://github.com/" + repo + "/releases/tag/" + tag
               and row["capture"]["url"] == api_url(repo, tag), "Source mismatch")
        ensure(type(row["rid"]) is int and row["rid"] > 0 and row["replay"], "Incomplete release identity")
        ensure(all(re.fullmatch("[0-9a-f]{64}", x) for x in [row["digest"], *row["replay"], row["capture"]["sha256"]]),
               "Bad source fingerprint")
        ensure(floor(meta) is not None, "Unresolved distribution metadata")
        ensure(all(f["name"].lower().startswith(pkg + "-" + tag) for f in meta["files"]), "Unexpected filename")
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ensure(hashlib.sha256(canonical).hexdigest() == PIN, "The pinned source record changed")
    return rows


@lru_cache(maxsize=1)
def catalog():
    data = json.loads(DATA.read_bytes())
    verify(data)
    return data


def match_receipt(archive, release, mode):
    if mode not in ("public", "sprite", "demo") or release.get("unavailable") is not False:
        return False
    if type(release.get("rid")) is not int:
        return False
    if release.get("key") != archive["repo"]+"@"+archive["tag"]:
        return False
    if any(archive[k] != release.get(k) for k in ["repo", "tag", "rid", "url", "published"]):
        return False
    # Exported receipts contain only a declared digest. When we also have
    # the local note, verify the bytes we analyzed before using that digest.
    if "body" in release:
        try:
            check_entry(release)
        except (SourceError, KeyError, TypeError, ValueError):
            return False
    approved = archive["replay"] if mode == "demo" else [archive["digest"]]
    return release.get("digest") in approved


def compare(receipt, snapshot=None):
    data = catalog() if snapshot is None else snapshot
    rows = {r["repo"]+"@"+r["tag"]: r for r in verify(data)}
    ensure(isinstance(receipt, dict) and isinstance(receipt.get("prefs"), dict), "Bad report structure")
    mode, items = receipt.get("mode"), receipt.get("items")
    runtime = receipt.get("prefs", {}).get("runtime")
    ensure(runtime in PYTHONS and mode in ("public", "demo", "sprite"), "Unrecognized report")
    ensure(isinstance(items, list) and 0 < len(items) <= 36, "Bad receipt length")
    ensure(all(isinstance(i, dict) and isinstance(i.get("key"), str) for i in items), "Bad receipt item")
    counts = Counter(i["key"] for i in items)
    results = []
    for entry in items:
        key = entry["key"]
        row = rows.get(key)
        if row is None or counts[key] != 1 or not match_receipt(row, entry, mode):
            # Do not copy or display arbitrary receipt text in the result.
            results.append({"state": "hold", "index": -1, "key": None})
            continue
        results.append({"key": key, "index": IDS.index(key), **evaluate(row["metadata"], runtime)})
    return {"mode": mode, "runtime": runtime, "items": results,
            "below": sum(r["state"] == "below" for r in results),
            "held": sum(r["state"] == "hold" for r in results),
            "contrasts": sum(bool(r.get("disagreement")) for r in results)}


def summary(doc):
    try:
        return compare(doc)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def decode_receipt(raw: bytes) -> dict:
    """Decode one local UTF-8 receipt before any preview override or output."""
    ensure(isinstance(raw, bytes) and 0 < len(raw) <= 1_500_000, "Unexpected file size")

    def distinct(pairs):
        obj = {}
        for name, value in pairs:
            ensure(name not in obj, "Repeated JSON field")
            obj[name] = value
        return obj

    def invalid_number(_value):
        raise ValueError("Invalid JSON numeric constant")

    receipt = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct, parse_constant=invalid_number)
    ensure(isinstance(receipt, dict) and isinstance(receipt.get("prefs"), dict), "Bad report structure")
    ensure(receipt["prefs"].get("runtime") in PYTHONS, "Missing or invalid original runtime")
    return receipt


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--receipt", type=Path, help="Check a local Patchmas JSON export without sending it anywhere")
    parser.add_argument("--runtime", choices=PYTHONS, help="Preview a different Python minor line")
    parser.add_argument("--live", action="store_true", help="Fetch the six public PyPI JSON records only")
    args = parser.parse_args()
    data = catalog()
    if args.live:
        if args.receipt is not None:
            parser.error("Do not combine live access with a local receipt.")
        changes = 0
        for row in data["rows"]:
            response = fetch(row["repo"], row["tag"])
            same = response["metadata"] == row["metadata"]
            changes += int(not same)
            print(row["name"], row["tag"], "metadata matches" if same else "changed, recheck required")
        if changes:
            raise SystemExit(2)
    if args.receipt:
        ensure(args.receipt.is_file() and args.receipt.stat().st_size <= 1_500_000, "Unexpected file size")
        with args.receipt.open('rb') as f:
            request = decode_receipt(f.read(1_500_001))
        if args.runtime:
            request["prefs"]["runtime"] = args.runtime
        print(json.dumps(compare(request), indent=2))
    else:
        runtime = args.runtime or "3.9"
        print("Release snapshot. Python", runtime, "· metadata only. No install was attempted.")
        for record in data["rows"]:
            entry = evaluate(record["metadata"], runtime)
            print(record["name"], record["tag"], entry["state"], entry["floor"],
                  "· description differs" if entry["disagreement"] else "")
        print("Meeting a declared floor does not prove compatibility.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise SystemExit("Stopped. Recheck the local receipt, the source identity or the public response.")

