"""Synthetic SQLite states and simulated PyPI responses only."""
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from patchmas import followup as app
from patchmas.agent import Agent, initial, refresh, replay
from patchmas.github import NoRedirect, Poll, normalize


CLICK = "pallets/click"
TAG = "8.6.0"
URL = "https://pypi.org/pypi/click/8.6.0/json"
LIVE = "--approved-public-read"


def note(repo=CLICK, tag=TAG, rid=50):
    return normalize(repo, dict(tag_name=tag, id=rid, published_at="2026-12-27T12:00:00Z",
                               html_url=f"https://github.com/{repo}/releases/tag/{tag}",
                               draft=False, prerelease=False, body="private-local-sentinel"))


def document():
    return dict(info=dict(name="Click", version=TAG, requires_python=">=3.10", yanked=False),
                urls=[dict(filename="click-8.6.0" + suffix, packagetype=kind,
                           requires_python=">=3.10", yanked=False)
                      for suffix, kind in (("-py3-none-any.whl", "bdist_wheel"), (".tar.gz", "sdist"))])


class Reply(BytesIO):
    status = 200

    def __init__(self, body=None):
        super().__init__(json.dumps(document()).encode() if body is None else body)
        self.headers = Message()
        self.headers["Content-Type"] = "application/json"

    def geturl(self):
        return URL


class Followup(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        mock = patch.object(app, "build_opener")
        self.build = mock.start()
        self.addCleanup(mock.stop)
        self.open = self.build.return_value.open
        self.open.side_effect = lambda *a, **kw: Reply()

    def save(self, rows=None, mode="public", mutate=lambda d: None):
        agent = Agent(self.root, mode)
        doc = initial(mode)
        rows = [note()] if rows is None else rows
        doc["prefs"]["repos"] = list(dict.fromkeys(r["repo"] for r in rows))
        refresh(doc, Poll(rows, [], 2 * len(doc["prefs"]["repos"])))
        mutate(doc)
        agent.save(doc, agent.read()["revision"])
        return agent.path

    def run_cli(self, *opts, mode="public"):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = app.main(["--state-dir", str(self.root), "--source", mode, *opts])
        self.assertNotIn("private-local-sentinel", out.getvalue())
        return rc, out.getvalue()

    def test_dry_by_default_no_writes_or_http(self):
        path = self.save()
        before = path.read_bytes()
        rc, text = self.run_cli()
        self.assertEqual(rc, 0)
        self.assertIn("DRY RUN", text)
        self.assertIn(URL, text)
        self.assertEqual(before, path.read_bytes())
        self.build.assert_not_called()

    def test_only_explicit_approval_and_live_mode_no_custom_endpoints(self):
        for args in (["--approved"], ["--url", URL], ["--approved-public-read=true"]):
            with self.assertRaises(SystemExit):
                self.run_cli(*args)
        with self.assertRaises(SystemExit):
            self.run_cli(LIVE, mode="demo")
        self.assertEqual(self.run_cli(LIVE)[0], 2)
        self.assertEqual(list(self.root.iterdir()), [])
        self.build.assert_not_called()

    def test_exact_get_and_read_only_sprite_scan(self):
        path = self.save(mode="sprite", mutate=lambda d: d["items"][0].update(reviewed=True))
        before = path.read_bytes()
        rc, text = self.run_cli(LIVE, mode="sprite")
        self.assertEqual(rc, 0)
        for piece in ("BELOW", "3.10", "Read UTC", URL, "release ID 50", ".whl", ".tar.gz"):
            self.assertIn(piece, text)
        proxy, redirect = self.build.call_args.args
        self.assertEqual(proxy.proxies, {})
        self.assertIsInstance(redirect, NoRedirect)
        self.assertIsNone(redirect.redirect_request(None))
        self.open.assert_called_once()
        req, = self.open.call_args.args
        self.assertEqual((req.full_url, req.get_method(), req.data), (URL, "GET", None))
        self.assertFalse(req.has_header("Authorization"))
        self.assertEqual(path.read_bytes(), before)

    def test_existing_tags_even_with_new_hashes_and_other_projects_are_ignored(self):
        self.save([note(tag="8.5.1"), note("psf/requests", rid=60)])
        self.assertIn("0 eligible", self.run_cli(LIVE)[1])
        self.build.assert_not_called()

    def test_skip_unavailable_and_noncanonical_tags(self):
        for tag in ("v8.6.0", "8.6", "8.6.0.post1", "08.6.0", "８.６.０", "8.6.0.1"):
            self.save([note(tag=tag)])
            self.assertIn("0 eligible", self.run_cli(LIVE)[1])
        self.save(mutate=lambda d: d["items"][0].update(unavailable=True))
        self.assertIn("0 eligible", self.run_cli(LIVE)[1])
        for tag in ("8.6.0/../../", "8.6.0?token", "8.6.0\n", "8.6.0rc1", "8.5.0"):
            with self.assertRaises(ValueError):
                app.endpoint(CLICK, tag)
        self.build.assert_not_called()

    def test_replay_and_tampering_fail_before_requests(self):
        changes = [lambda d: d["last"].update(calls=0),
                   lambda d: d.update(archive=[]), lambda d: d["archive"][0].update(body="wrong"),
                   lambda d: d["items"][0].update(key="x"), lambda d: d["items"][0].update(rid=14),
                   lambda d: d["items"][0].update(body="wrong"), lambda d: d["items"][0].update(url=URL)]
        for change in changes:
            self.save(mutate=change)
            self.assertEqual(self.run_cli(LIVE)[0], 2)
        self.save(replay().entries, mutate=lambda d: d["last"].update(calls=0))
        self.assertEqual(self.run_cli(LIVE)[0], 2)
        self.save(mutate=lambda d: d.update(mode="demo"))
        self.assertEqual(self.run_cli(LIVE)[0], 2)
        self.build.assert_not_called()

    def test_reject_ambiguous_or_oversize_window_before_requests(self):
        for rows in ([note(), note(rid=54)], [note(), note(tag="8.6.1")],
                     [note(tag=f"8.6.{i}", rid=i+23) for i in range(3)]):
            self.save(rows)
            self.assertEqual(self.run_cli(LIVE)[0], 2)
        self.build.assert_not_called()

    def test_six_requests_at_most_no_retries_or_error_leaks(self):
        self.save([note(repo, f"9.9.{n}", rid=n+4) for n, repo in enumerate(list(app.labels.CATALOG)*2)])
        self.open.side_effect = OSError("private-local-sentinel")
        rc, text = self.run_cli(LIVE)
        self.assertEqual(rc, 1)
        self.assertEqual(self.open.call_count, 6)
        self.assertEqual(text.count("MANUAL REVIEW"), 6)

    def test_untrusted_responses_are_never_printed_or_followed(self):
        self.save()
        bad = Reply()
        bad.geturl = lambda: "https://example.invalid/"
        html = Reply()
        html.headers.replace_header("Content-Type", "text/html")
        short = Reply()
        short.headers["Content-Length"] = "90000"
        self.open.side_effect = [bad, html, short, Reply(b'{"info":1,"info":2}'), Reply(b"x"*(app.LIMIT+1)),
                                 HTTPError(URL, 302, "private-local-sentinel", {}, BytesIO())]
        for _ in range(6):
            rc, text = self.run_cli(LIVE)
            self.assertEqual(rc, 1)
            self.assertIn("MANUAL REVIEW", text)
            self.assertNotIn("BELOW", text)
        self.assertEqual(self.open.call_count, 6)

    def test_inconsistent_or_incomplete_metadata_is_held(self):
        for change in (lambda d: d["info"].update(yanked=True), lambda d: d["info"].update(version="x"),
                       lambda d: d["info"].update(name="other"), lambda d: d["urls"].pop(),
                       lambda d: d["urls"][0].update(filename="click-8.6.0-private-local-sentinel"),
                       lambda d: d["urls"][0].update(requires_python=">=3.9"),
                       lambda d: d["info"].update(requires_python=">=3.9,<3.11"),
                       lambda d: d["urls"][0].update(yanked=True),
                       lambda d: d["urls"].append(d["urls"][0])):
            data = document()
            change(data)
            with self.assertRaises(ValueError):
                app.assess(CLICK, TAG, "3.9", data)

    def test_meets_only_file_floor_and_flags_conflicting_description(self):
        data = document()
        self.assertIn("MEETS", app.assess(CLICK, TAG, "3.10", data))
        data["info"]["description"] = "Click requires Python 3.9+."
        text = app.assess(CLICK, TAG, "3.9", data)
        for piece in ("BELOW", "MANUAL REVIEW", "description says 3.9+"):
            self.assertIn(piece, text)
