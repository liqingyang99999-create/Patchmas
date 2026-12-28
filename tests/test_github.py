"""Connector and HTTP contract tests. All requests here use fake transports."""
from __future__ import annotations

from io import BytesIO
import json
import subprocess
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from patchmas.github import GitHub, SourceError, normalize, sprite_url, NoRedirect, MAX_BODY, MAX_JSON

REPO = "encode/httpx"
GATEWAY = "http://sprite.internal/v1/gateway/github/conn_test"
META = {"private": False, "visibility": "public", "full_name": REPO}


def entry(tag="2.0.0", key=10, body="New feature", **overrides):
    return {**dict(id=key, tag_name=tag, draft=False, prerelease=False, body=body,
                   html_url=f"https://github.com/{REPO}/releases/tag/{tag}",
                   published_at="2026-11-16T10:00:00Z"), **overrides}


def selection(url=GATEWAY, match="connected"):
    return Mock(stdout=json.dumps({"match": match, "connector": {
        "gateway_base_url": url, "account": "HIDDEN_ACCOUNT", "manage_url": "SECRET"}}).encode())


class Response(BytesIO):
    status = 200

    def __init__(self, obj):
        super().__init__(json.dumps(obj).encode())


class Connector(TestCase):
    @patch("patchmas.github.subprocess.run")
    def test_discovery_and_pin(self, run):
        run.return_value = selection(GATEWAY + "/")
        self.assertEqual(sprite_url("conn_test"), GATEWAY)
        run.assert_called_once_with(["sprite-env", "connectors", "find", "github"], shell=False,
                                    capture_output=True, check=True, timeout=8)

    @patch("patchmas.github.subprocess.run")
    def test_missing_pin_never_calls_cli(self, run):
        for value in ("", "..", " has spaces", "x"*200):
            with self.assertRaises(SourceError):
                sprite_url(value)
        run.assert_not_called()

    @patch("patchmas.github.subprocess.run")
    def test_denied_or_missing_gateway(self, run):
        for match in ("restricted", "available", "none", None):
            run.return_value = selection(match=match)
            with self.subTest(match=match), self.assertRaises(SourceError) as result:
                GitHub("sprite", "conn_test")
            self.assertNotIn("SECRET", str(result.exception))

    @patch("patchmas.github.subprocess.run")
    def test_malformed_or_off_domain(self, run):
        for url in (None, "https://api.github.com", GATEWAY+"?redirect=1",
                    GATEWAY+"/../", GATEWAY+"#fragment", GATEWAY.replace("github", "box"),
                    GATEWAY.replace("sprite.internal", "sprite.internal.invalid"),
                    GATEWAY.replace("sprite.internal", "user@sprite.internal")):
            run.return_value = selection(url=url)
            with self.subTest(url=url), self.assertRaises(SourceError):
                GitHub("sprite", "conn_test")

    @patch("patchmas.github.subprocess.run")
    def test_wrong_connection(self, run):
        run.return_value = selection()
        with self.assertRaises(SourceError):
            GitHub("sprite", "conn_other")

    @patch("patchmas.github.subprocess.run")
    def test_bad_discovery_output(self, run):
        for output in (b"", b"[]", b"x"*200000, b'{"match":"connected"}'):
            run.return_value = Mock(stdout=output)
            with self.assertRaises(SourceError):
                sprite_url("conn_test")

    @patch("patchmas.github.subprocess.run")
    def test_no_direct_retry_on_discovery_failure(self, run):
        run.side_effect = subprocess.TimeoutExpired("private details", 1)
        with patch("patchmas.github.build_opener") as build:
            with self.assertRaises(SourceError) as caught:
                GitHub("sprite", "conn_test")
            build.assert_not_called()
            self.assertNotIn("private", str(caught.exception))

    @patch("patchmas.github.subprocess.run")
    def test_gateway_only_get_no_authorization(self, run):
        run.return_value = selection()
        gh = GitHub("sprite", "conn_test")
        gh.opener.open = Mock(side_effect=[Response(META),Response([entry()])])
        report = gh.pull([REPO])
        self.assertEqual(report.requests, 2)
        self.assertEqual(len(report.entries), 1)
        for n, req in enumerate(gh.opener.open.call_args_list):
            request = req.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.full_url, GATEWAY+"/repos/"+REPO+("" if n==0 else "/releases?per_page=10"))
            self.assertNotIn("Authorization", request.headers)
            self.assertNotIn("Cookie", request.headers)
            self.assertIsNone(request.data)

    def test_redirects_disabled(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://invalid.invalid"))

    def test_exhausted_budget_is_actionable(self):
        gh = GitHub("public")
        error = HTTPError("http://secret", 403, "text", {
            "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1800000000"}, BytesIO(b""))
        gh.opener.open = Mock(side_effect=error)
        with self.assertRaisesRegex(SourceError, "UTC") as failure:
            gh.pull([REPO])
        self.assertNotIn("secret", str(failure.exception))
        self.assertEqual(gh.requests, 1)

    @patch("patchmas.github.subprocess.run")
    def test_no_anonymous_fallback_after_gateway_failure(self, run):
        run.return_value = selection()
        gh = GitHub("sprite", "conn_test")
        gh.opener.open = Mock(side_effect=HTTPError("secret", 403, "", {}, BytesIO(b"no")))
        with self.assertRaisesRegex(SourceError, "403"):
            gh.pull([REPO])
        self.assertEqual(gh.opener.open.call_count, 1)
        self.assertTrue(gh.opener.open.call_args.args[0].full_url.startswith(GATEWAY))

    def test_response_bounds_and_invalid_json(self):
        for bad in (b"x"*(MAX_JSON+2),b"{"):
            gh = GitHub("public")
            obj = Response({})
            obj.seek(0)
            obj.write(bad)
            obj.seek(0)
            gh.opener.open = Mock(return_value=obj)
            with self.assertRaises(SourceError):
                gh.pull([REPO])


class PublicPolicy(TestCase):
    def test_only_selected_catalog_names(self):
        for bad in (["../"], ["https://github.com"], [REPO, REPO], [],
                    ["encode/httpx", "pallets/flask", "pallets/click", "pallets/werkzeug"]):
            gh = GitHub("public")
            with patch.object(gh, "_get") as get, self.assertRaises(SourceError):
                gh.pull(bad)
            get.assert_not_called()

    def test_no_notes_after_metadata_reject(self):
        for meta in ({}, {**META, "private": True}, {**META, "visibility": "internal"},
                     {**META, "full_name": "other/project"}):
            gh=GitHub("public")
            with patch.object(gh,"_get", return_value=meta) as get, self.assertRaises(SourceError):
                gh.pull([REPO])
            self.assertEqual(get.call_count, 1)

    def test_no_draft_unstable_or_unsafe_tags(self):
        for r in (entry(draft=True),entry(prerelease=True),entry("v9.8.7-beta.4"),
                  entry("1/../x"),entry("latest"),entry(draft=None)):
            self.assertIsNone(normalize(REPO,r))

    def test_newline_normalization(self):
        normalized = normalize(REPO,entry(body="one\r\ntwo\r\n"))
        canonical = normalize(REPO,entry(body="one\ntwo"))
        self.assertEqual(normalized["digest"], canonical["digest"])
        self.assertEqual(normalize(REPO,entry(body=None))["body"], "")

    def test_reject_large_or_malformed(self):
        for bad in (entry(body="a"*(MAX_BODY+1)), entry(key=0), entry(key=True),
                    entry(body={}), entry(published_at="2026-15-31T00:00:00Z"),
                    entry(html_url="javascript:alert(0)"),entry(body="\ud800")):
            with self.assertRaises(SourceError):
                normalize(REPO,bad)

    def test_rolling_window_cannot_prove_deletion(self):
        old = normalize(REPO,entry("1.0.0", key=1))
        gh=GitHub("public")
        with patch.object(gh,"_get", side_effect=[META,[entry()],entry("1.0.0",key=1)]) as read:
            poll=gh.pull([REPO],[old])
        self.assertFalse(poll.unavailable)
        self.assertEqual(read.call_args.args[0], "/repos/encode/httpx/releases/1")

    def test_missing_only_after_id_check(self):
        old = normalize(REPO,entry("1.0.0",key=1))
        gh=GitHub("public")
        with patch.object(gh,"_get", side_effect=[META,[entry()],None]):
            poll=gh.pull([REPO],[old])
        self.assertEqual(poll.unavailable,[old])

    def test_double_read_on_same_tag_edit(self):
        old=normalize(REPO,entry())
        amended=entry(body="Different")
        gh=GitHub("public")
        with patch.object(gh,"_get",side_effect=[META,[amended],amended]) as get:
            poll=gh.pull([REPO],[old])
        self.assertTrue(poll.entries[0]["double_read"])
        self.assertEqual(poll.verified,1)
        self.assertEqual(get.call_count,3)

    def test_disagreeing_sources_rejected(self):
        old=normalize(REPO,entry())
        gh=GitHub("public")
        with patch.object(gh,"_get",side_effect=[META,[entry(body="Different")],entry()]):
            with self.assertRaisesRegex(SourceError,"disagree"):
                gh.pull([REPO],[old])

    def test_unchanged_needs_no_detail(self):
        gh=GitHub("public")
        with patch.object(gh,"_get",side_effect=[META,[entry()]]) as get:
            gh.pull([REPO],[normalize(REPO,entry())])
        self.assertEqual(get.call_count,2)

    def test_sort_by_publication_and_keep_two(self):
        gh=GitHub("public")
        entries=[entry("1.0",5),entry("2.0",6),entry("3.0",7),entry("4.0",8,draft=True)]
        with patch.object(gh,"_get",side_effect=[META,entries]):
            poll=gh.pull([REPO])
        self.assertEqual([e["tag"] for e in poll.entries],["3.0","2.0"])

    def test_no_ambiguous_or_empty_pages(self):
        for page in ([],[entry(),entry()],["bad"],{},[entry()]*11):
            gh=GitHub("public")
            with patch.object(gh,"_get",side_effect=[META,page]), self.assertRaises(SourceError):
                gh.pull([REPO])
