"""Observe, triage, persist, and re-open decisions when the evidence changes."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from . import labels
from .archive import index, retain
from .github import GitHub, Poll, REPOS, SourceError, normalize
from .policy import DEFAULT_PREFS, PYTHONS, TOPICS, analyze, counterfactual, delta, validate_prefs


class Stale(SourceError):
    """State changed between the user's read and write."""


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def replay(revealed=False) -> Poll:
    data = json.loads(Path(__file__).with_name("data").joinpath("excerpts.json").read_text(encoding="utf8"))
    if revealed:
        data["notes"][0]["body"] = data["reveal"] + "\n" + data["notes"][0]["body"]
    return Poll([normalize(note["repo"], note) for note in data["notes"]], [], 0)


def initial(mode):
    return dict(mode=mode, prefs=deepcopy(DEFAULT_PREFS), items=[], events=[], last=None,
                checks=0, revealed=False, revision=0, archive=[])


def identity(r):
    return r["repo"] + "@" + r["tag"]


def label(r):
    return REPOS[r["repo"]] + " " + r["tag"]


def record(doc, kind, message, item=None):
    row = dict(at=stamp(), kind=kind, text=message)
    if item:
        # Keep enough context to distinguish an old decision from today's tag,
        # including metadata-only revisions whose content hash did not change.
        row.update(key=identity(item), fingerprint=item["digest"][:12],
                   snapshot=item["version"], release_id=item["rid"], published=item["published"])
    doc["events"].insert(0, row)
    del doc["events"][80:]


def refresh(doc, batch: Poll):
    old = {identity(i): i for i in doc["items"]}
    items = []
    summary = dict(new=0, edited=0, reopened=0, unchanged=0, aged=0, returned=0,
                   missing=len(batch.unavailable), verified=batch.verified, calls=batch.requests)
    for entry in batch.entries:
        key = identity(entry)
        previous = old.pop(key, None)
        item = {**entry, "key": key, "reviewed": False, "version": 1, "diff": None,
                "reopened": False, "unavailable": False}
        if previous is None:
            summary["new"] += 1
        elif (entry["digest"] != previous["digest"] or entry["rid"] != previous["rid"]
              or entry["published"] != previous["published"] or previous.get("unavailable")):
            was_read = previous["reviewed"]
            item["reopened"] = was_read
            item["version"] = previous["version"] + 1
            reason = ("Returned to the feed" if previous.get("unavailable") else
                      "Release identity changed" if entry["rid"] != previous["rid"] else
                      "Publication time changed" if entry["published"] != previous["published"] else
                      "Same tag, new wording")
            item["diff"] = {
                **delta(previous["body"], entry["body"]), "before": previous["digest"],
                "beforeId": previous["rid"], "beforePublished": previous["published"],
                "reason": reason, "at": stamp(),
            }
            summary["returned" if previous.get("unavailable") else "edited"] += 1
            summary["reopened"] += int(was_read)
            event = f"{label(item)} · {reason.lower()}"
            if was_read:
                event += ". Reopened for review"
            record(doc, "revision", event, item)
        else:
            item = previous
            summary["unchanged"] += 1
        items.append(item)

    # Missing releases get a separate warning. Never infer deletion from absence.
    # A warning persists until the user dismisses it or its tag returns.
    removed = {identity(i) for i in batch.unavailable}
    for key, item in old.items():
        if item["repo"] not in doc["prefs"]["repos"]:
            continue
        if key in removed or item.get("unavailable"):
            if not item.get("unavailable"):
                item.update(unavailable=True, reviewed=False)
                record(doc, "unavailable", label(item) + " could not be verified by ID", item)
            if not item["reviewed"]:
                items.append(item)
        else:
            summary["aged"] += 1
            record(doc, "window", label(item) + " left the two-release window", item)

    doc["items"] = items
    doc["checks"] += 1
    doc["last"] = {"at": stamp(), **summary}
    retain(doc, doc["last"]["at"])
    message = (f'{len(batch.entries)} notes · {summary["new"]} new · '
               f'{summary["edited"]} edited · {summary["reopened"]} reopened')
    if batch.verified:
        message += f" · {batch.verified} edits checked by ID"
    record(doc, "scan", message)


def describe(item, prefs):
    hidden = {"body", "reviewed"}
    public = {k: v for k, v in item.items() if k not in hidden}
    hits = analyze(item["body"], prefs)
    score = hits[0]["score"]
    if item["unavailable"]:
        hits = [dict(kind="missing", score=90, title="Source unavailable",
                     why="The release left the feed and its old ID could not be confirmed.",
                     action="Check the project manually. This does not establish deletion.",
                     quote="", line=0)]
        score = 90
    elif item["diff"]:
        score = max(score, 80)
    state = ("reviewed" if item["reviewed"] else
             "urgent" if score >= 70 else "watch" if score else "quiet")
    public.update(name=REPOS[item["repo"]], status=state, findings=hits, priority=score,
                  chars=len(item["body"]), lines=len(item["body"].splitlines()))
    public["forecast"] = None if item["unavailable"] else counterfactual(item["body"], prefs, hits)
    return public


def package_matches(doc):
    """Join release identities to a pinned PyPI snapshot without trusting tag names alone.

    The offline excerpts and the original notes have separate approved hashes.
    Check the bytes we actually analyzed, even if the stored digest looks familiar.
    A failed join never copies a stale minimum or an external link into the result.
    """
    try:
        data = labels.catalog()
        matches = labels.compare(doc, data)["items"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        matches = None
    for n, item in enumerate(doc["items"]):
        if item.get("unavailable"):
            yield None, "unavailable"
        elif matches is None:
            yield None, "archive"
        elif matches[n]["index"] < 0:
            yield None, "unmatched"
        else:
            yield data["rows"][matches[n]["index"]], None


def package_evidence(item, prefs, row, reason):
    """Only a file-level comparison. A preview never changes the saved runtime."""
    if not row:
        return dict(state="hold", reason=reason, minimum=None, files=[], url=None,
                    projectURL=None, readUTC=None, descriptionMinimum=None,
                    disagreement=False, preview=None)
    meta, capture = row["metadata"], row["capture"]
    result = labels.evaluate(meta, prefs["runtime"])
    minimum, preview = result["floor"], None
    if result["state"] == "below" and minimum in PYTHONS:
        future = analyze(item["body"], {**prefs, "runtime": minimum})
        preview = dict(runtime=minimum, clears=True,
                       remaining=[hit["title"] for hit in future if hit["score"]])
    return dict(state=result["state"], reason=None, minimum=minimum,
                files=deepcopy(meta["files"]), url=capture["url"],
                projectURL=f'https://pypi.org/project/{meta["package"]}/{meta["version"]}/',
                readUTC=capture["read_utc"].replace("+00:00", "Z"),
                descriptionMinimum=meta["description_minimum"],
                disagreement=result["disagreement"], preview=preview)


def view(doc):
    # Keep the note-only status so the interface can show what the text missed.
    # A file alert outranks ordinary watch terms, but never a security or edit cue.
    items = []
    for item, match in zip(doc["items"], package_matches(doc)):
        shown = describe(item, doc["prefs"])
        evidence = package_evidence(item, doc["prefs"], *match)
        # If a new runtime clears the file alert, keep its reopened decision visible.
        score = max(shown["priority"], 35 if item.get("reopened") else 0,
                    {"below": 78, "hold": 35, "meets": 0}[evidence["state"]])
        status = ("reviewed" if item["reviewed"] else
                  "urgent" if score >= 70 else "watch" if score else "quiet")
        shown.update(packageEvidence=evidence, reviewPriority=score, reviewStatus=status)
        items.append(shown)
    return {**doc, "archive": index(doc), "items": items,
            "options": {"topics": TOPICS, "pythons": PYTHONS, "repos": REPOS}}


def edit_policy(doc, prefs):
    validate_prefs(prefs)
    if doc["mode"] == "demo" and prefs["repos"] != DEFAULT_PREFS["repos"]:
        raise SourceError("The offline replay has a fixed source list.")
    previous = doc["prefs"]
    runtime_changed = previous["runtime"] != prefs["runtime"]
    for item, (row, _) in zip(doc["items"], package_matches(doc)):
        if item["reviewed"] and not item["unavailable"]:
            before = analyze(item["body"], previous)
            after = analyze(item["body"], prefs)
            # A reviewed exception belongs to the runtime it was checked against.
            # Changing that runtime warrants a fresh decision, never a source edit.
            recheck = runtime_changed and any(
                h["kind"] == "scope" and h.get("constraint") not in ("future", "reference")
                for h in after)
            # Crossing a file threshold changes the decision even for quiet notes.
            # Also recheck an acknowledged mismatch against a different lower runtime.
            files_changed = row is not None and runtime_changed and any(
                labels.evaluate(row["metadata"], runtime)["state"] == "below"
                for runtime in (previous["runtime"], prefs["runtime"]))
            if files_changed or ((recheck or before != after) and after[0]["score"]):
                item.update(reviewed=False, reopened=True)
                if files_changed:
                    reason = f' · recheck PyPI files for Python {prefs["runtime"]} (was {previous["runtime"]})'
                elif recheck:
                    reason = f' · settings changed. Recheck Python {prefs["runtime"]}'
                else:
                    reason = " matched your updated settings"
                record(doc, "policy", label(item) + reason, item)
    doc["prefs"] = deepcopy(prefs)
    record(doc, "settings", f'Python {prefs["runtime"]} · {len(prefs["topics"])} watched terms')


def brief(doc):
    public = view(doc)
    mode = {"demo": "Offline replay · real excerpts, simulated timing",
            "public": "Anonymous public API · no Sprite",
            "sprite": "Sprites 2 · GitHub connector"}[doc["mode"]]
    totals = {k: sum(i["packageEvidence"]["state"] == k for i in public["items"])
              for k in ("below", "meets", "hold")}
    lines = ["PATCHMAS  /  Release review", mode,
             "Checked " + (doc["last"] or {}).get("at", "never"),
             "Python " + doc["prefs"]["runtime"] + "   ·   Watchlist " +
             (", ".join(doc["prefs"]["topics"]) or "empty"),
             f'PyPI files · {totals["below"]} below minimum · {totals["meets"]} meet minimum · {totals["hold"]} unresolved',
             "Source excerpts are untrusted text. Validate against the links before upgrading.", ""]
    for item in sorted(public["items"], key=lambda x: (x["reviewStatus"] not in ("urgent", "watch"), -x["reviewPriority"])):
        primary = item["findings"][0]
        lines.extend([label(item) + "   /   " + item["reviewStatus"].upper(), item["url"],
                      f'SHA-256  {item["digest"]}'])
        meta = item["packageEvidence"]
        if meta["state"] == "hold":
            lines.append("PyPI snapshot unavailable or unmatched. Verify the files manually.")
        else:
            result = "is below" if meta["state"] == "below" else "meets"
            lines.extend([f'PyPI snapshot · {meta["readUTC"]} · {meta["url"]}',
                          f'Python {doc["prefs"]["runtime"]} {result} the declared {meta["minimum"]} minimum.',
                          "Check other dependencies and platform constraints before installing."])
            lines.extend(f'  {f["name"]}   Requires-Python {f["requires"]}' for f in meta["files"])
            if meta["disagreement"]:
                lines.append(f'The PyPI description says {meta["descriptionMinimum"]}+. The files differ.')
        lines.extend(["GitHub release note", primary["why"], primary["action"]])
        forecast = meta["preview"] or item["forecast"]
        if forecast:
            lines.append(f'What if Python {forecast["runtime"]}? Remaining note cues · ' +
                         (", ".join(forecast["remaining"]) or "none under the configured rules"))
        if item["diff"]:
            d = item["diff"]
            if d["before"] == item["digest"]:
                lines.append(d["reason"] + " · note text unchanged")
            else:
                lines.append(f'{d["reason"]} · previous SHA-256 {d["before"]}')
            if d.get("beforeId") and d["beforeId"] != item["rid"]:
                lines.append(f'Public release ID  {d["beforeId"]} → {item["rid"]}')
            if d.get("beforePublished") and d["beforePublished"] != item["published"]:
                lines.append(f'Published  {d["beforePublished"]} → {item["published"]}')
            lines.extend("  + " + t for t in d["added"]["lines"])
            lines.extend("  - " + t for t in d["removed"]["lines"])
        cited = set()
        for hit in item["findings"]:
            if hit is not primary and hit["kind"] == "scope":
                lines.extend([hit["why"], hit["action"]])
            for witness in (hit, hit.get("related")):
                if witness and witness.get("quote"):
                    key = (witness["line"], witness["quote"])
                    if key not in cited:
                        lines.append(f'  L{witness["line"]}  |  {witness["quote"]}')
                        cited.add(key)
        lines.append("")
    return "\n".join(lines)


class Agent:
    """One SQLite database per transport, optimistic transactions across processes."""
    def __init__(self, root, mode="demo", connector_id=""):
        if mode not in {"demo", "public", "sprite"}:
            raise SourceError("Unknown source mode.")
        self.mode = mode
        self.connector_id = connector_id
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / (mode + ".sqlite3")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY, rev INTEGER, payload TEXT)")
            doc = initial(mode)
            if mode == "demo":
                refresh(doc, replay())
            db.execute("INSERT OR IGNORE INTO state VALUES(1,0,?)", (json.dumps(doc),))

    def read(self):
        with closing(sqlite3.connect(self.path)) as db:
            doc = json.loads(db.execute("SELECT payload FROM state WHERE id=1").fetchone()[0])
        if doc.get("mode") != self.mode:
            raise SourceError("This database belongs to a different source.")
        return doc

    def save(self, doc, previous):
        doc["revision"] = previous + 1
        with closing(sqlite3.connect(self.path)) as db, db:
            change = db.execute("UPDATE state SET rev=?,payload=? WHERE id=1 AND rev=?",
                                (previous+1, json.dumps(doc), previous))
            if change.rowcount != 1:
                raise Stale("A newer scan or decision exists. Please refresh.")
        return doc

    def collect(self, doc):
        if self.mode == "demo":
            batch = replay(doc["revealed"])
        else:
            source = GitHub(self.mode, self.connector_id)
            batch = source.pull(doc["prefs"]["repos"], [i for i in doc["items"] if not i["unavailable"]])
        refresh(doc, batch)

    def act(self, action, revision, payload=None):
        doc = self.read()
        if type(revision) is not int or doc["revision"] != revision:
            raise Stale("This decision was based on an older snapshot. Refresh first.")
        if action == "scan":
            self.collect(doc)
        elif action == "reveal" and self.mode == "demo" and not doc["revealed"]:
            doc["revealed"] = True
            self.collect(doc)
        elif action == "reset" and self.mode == "demo":
            doc = initial("demo")
            self.collect(doc)
        elif action == "settings":
            repos = doc["prefs"]["repos"]
            edit_policy(doc, payload)
            if doc["prefs"]["repos"] != repos:
                self.collect(doc)
        elif action in ("review", "undo"):
            item = next((i for i in doc["items"] if i["key"] == payload), None)
            if not item or item["reviewed"] == (action == "review"):
                raise SourceError("No matching open decision.")
            item.update(reviewed=action == "review", reopened=False)
            record(doc, action, ("Reviewed " if action == "review" else "Restored ") + label(item), item)
        else:
            raise SourceError("That action is unavailable for this source.")
        return self.save(doc, revision)
