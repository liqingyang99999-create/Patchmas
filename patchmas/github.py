"""GET-only, public-project transport. Sprite never falls back to direct HTTPS."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

REPOS = {
    "encode/httpx": "HTTPX",
    "pallets/flask": "Flask",
    "pallets/click": "Click",
    "python-pillow/Pillow": "Pillow",
    "psf/requests": "Requests",
    "pydantic/pydantic": "Pydantic",
    "pallets/werkzeug": "Werkzeug",
    "superfly/flyctl": "flyctl",
}
DEFAULTS = tuple(REPOS)[:3]
MAX_REPOS, WINDOW, PAGE = 3, 2, 10
MAX_BODY, MAX_JSON = 96_000, 4 * 1024 * 1024
MAX_RECHECKS = MAX_REPOS * WINDOW
PIN = re.compile(r"[A-Za-z0-9_-]{1,160}")
GATEWAY = re.compile(r"http://sprite\.internal/v1/gateway/github/([A-Za-z0-9_-]{1,160})/?")
TAG = re.compile(r"v?\d+(?:\.\d+){1,3}(?:\.post\d+)?")
CLOCK = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


class SourceError(Exception):
    """Safe for display. Omit headers, user IDs, connection objects and raw URLs."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def sprite_url(expected: str) -> str:
    if not PIN.fullmatch(expected):
        raise SourceError("Inspect the dedicated GitHub connector and pin its ID first.")
    try:
        output = subprocess.run(
            ["sprite-env", "connectors", "find", "github"],
            shell=False, capture_output=True, check=True, timeout=8,
        ).stdout
        if len(output) > 128_000:
            raise ValueError()
        selection = json.loads(output)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SourceError("GitHub discovery failed. Run inside a Sprites 2 Sprite.") from None
    if not isinstance(selection, dict) or selection.get("match") != "connected":
        raise SourceError("This Sprite has no connected GitHub gateway. Check its access policy.")
    connector = selection.get("connector")
    if not isinstance(connector, dict):
        raise SourceError("Unexpected connector metadata.")
    url = connector.get("gateway_base_url")
    match = GATEWAY.fullmatch(url) if isinstance(url, str) else None
    if not match or match.group(1) != expected:
        raise SourceError("The discovered gateway differs from the expected GitHub connector.")
    return url.rstrip("/")


def validate_repos(repos):
    if not isinstance(repos, (list, tuple)) or not 1 <= len(repos) <= MAX_REPOS:
        raise SourceError("Choose one to three projects.")
    if any(not isinstance(r, str) or r not in REPOS for r in repos) or len(set(repos)) != len(repos):
        raise SourceError("Choose unique public projects from the catalog.")


def normalize(repo: str, raw: dict) -> dict | None:
    if repo not in REPOS or not isinstance(raw, dict):
        raise SourceError("Unexpected GitHub response.")
    if raw.get("draft") is not False or raw.get("prerelease") is not False:
        return None
    tag, published, key = raw.get("tag_name"), raw.get("published_at"), raw.get("id")
    if not isinstance(tag, str) or not TAG.fullmatch(tag) or len(tag) > 64:
        return None
    if type(key) is not int or key <= 0 or key >= 2**53:
        raise SourceError("Invalid release ID.")
    try:
        if not isinstance(published, str) or not CLOCK.fullmatch(published):
            raise ValueError()
        datetime.strptime(published, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise SourceError("Invalid publication date.") from None
    expected = f"https://github.com/{repo}/releases/tag/{tag}"
    if raw.get("html_url") != expected:
        raise SourceError("Release URL does not match the selected project and tag.")
    body = raw.get("body")
    if body is None:
        body = ""
    if not isinstance(body, str) or len(body) > MAX_BODY:
        raise SourceError("Unexpected note size. Nothing was clipped or marked complete.")
    body = body.replace("\r\n", "\n").replace("\r", "\n").strip()
    try:
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    except UnicodeError:
        raise SourceError("Unreadable release note.") from None
    return dict(repo=repo, tag=tag, rid=key, published=published,
                url=expected, body=body, digest=digest)


@dataclass
class Poll:
    entries: list[dict]
    unavailable: list[dict]
    requests: int
    verified: int = 0


class GitHub:
    def __init__(self, transport, expected_id=""):
        if transport not in ("public", "sprite"):
            raise SourceError("Pick a supported transport.")
        self.base = sprite_url(expected_id) if transport == "sprite" else "https://api.github.com"
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.requests = 0

    def _get(self, path, *, allow_missing=False):
        # Paths are assembled from strict catalog entries and integer release IDs.
        request = Request(self.base + path, method="GET", headers={
            "User-Agent": "Patchmas-read-only-release-agent/1.0",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        self.requests += 1
        try:
            with self.opener.open(request, timeout=9) as response:
                if response.status != 200:
                    raise SourceError("The provider did not return a complete response.")
                raw = response.read(MAX_JSON + 1)
                if len(raw) > MAX_JSON:
                    raise SourceError("Provider response was too large.")
                return json.loads(raw)
        except HTTPError as exc:
            exc.close()
            if exc.code == 404 and allow_missing:
                return None
            if exc.code in (403, 429) and exc.headers and exc.headers.get("X-RateLimit-Remaining") == "0":
                reset = exc.headers.get("X-RateLimit-Reset", "")
                if reset.isdigit() and len(reset) == 10:
                    when = datetime.fromtimestamp(int(reset), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                    raise SourceError(f"API quota exhausted. Retry after {when}.") from None
            raise SourceError(f"GitHub returned HTTP {exc.code}. Check quotas, scopes and repository policy.") from None
        except (OSError, ValueError, URLError, HTTPException, RecursionError):
            raise SourceError("Could not read a valid response. Check the network and try later.") from None

    def pull(self, repos, prior=()):
        validate_repos(repos)
        latest, missing, verified = [], [], 0
        if len(prior) > MAX_RECHECKS:
            raise SourceError("The saved monitoring window exceeds the recheck budget.")
        for repo in repos:
            meta = self._get("/repos/" + repo)
            if (not isinstance(meta, dict) or meta.get("private") is not False
                or meta.get("visibility") != "public" or meta.get("full_name") != repo):
                raise SourceError("Public visibility or project identity could not be verified.")
            page = self._get(f"/repos/{repo}/releases?per_page={PAGE}")
            if not isinstance(page, list) or len(page) > PAGE:
                raise SourceError("Unexpected release page.")
            stable = [entry for r in page if (entry := normalize(repo, r)) is not None]
            stable.sort(key=lambda x: (x["published"], x["rid"]), reverse=True)
            if not stable:
                raise SourceError("No supported stable releases in the first ten results.")
            if len({r["tag"] for r in stable}) != len(stable):
                raise SourceError("Ambiguous duplicate tags on one release page.")
            # Re-read changed items independently by ID before accepting an edit.
            # A missing row could just have moved out of the first page.
            # 404 means unavailable, never 'deleted'.
            present = {r["tag"] for r in stable}
            live = {r["tag"]: r for r in stable[:WINDOW]}
            for old in (p for p in prior if p["repo"] == repo):
                new = live.get(old["tag"])
                if new:
                    if all(new[f] == old[f] for f in ("digest", "published", "rid")):
                        continue
                    detail = self._get(f"/repos/{repo}/releases/{new['rid']}")
                    if normalize(repo, detail) != new:
                        raise SourceError("List and detail disagree. The last complete snapshot is intact.")
                    new["double_read"] = True
                    verified += 1
                    continue
                if old["tag"] in present:
                    continue
                key = old["rid"]
                if type(key) is not int or key <= 0 or key >= 2**53:
                    raise SourceError("Local release identity could not be verified.")
                record = self._get(f"/repos/{repo}/releases/{key}", allow_missing=True)
                found = normalize(repo, record) if record is not None else None
                if not found or found["tag"] != old["tag"] or found["rid"] != key:
                    missing.append(old)
            latest.extend(stable[:WINDOW])
        return Poll(latest, missing, self.requests, verified)
