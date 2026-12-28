"""Offline source identity and release label tests. No third-party packages."""
from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from unittest import TestCase
from unittest.mock import patch

from patchmas.agent import Agent, initial, refresh, replay, view
from patchmas import labels as L
from patchmas.server import server


def report(revealed=False):
    doc = initial("demo")
    refresh(doc, replay(revealed))
    result = view(doc)
    result.pop("options")
    return result


def public():
    d = report()
    d["mode"] = "public"
    for row, item in zip(L.catalog()["rows"], d["items"]):
        item["digest"] = row["digest"]
    return d


class ReceiptFiles(TestCase):
    def test_valid_receipt_and_optional_utf8_bom(self):
        original = report()
        body = json.dumps(original, ensure_ascii=False, indent=2).encode()
        for raw in [body, b'\xef\xbb\xbf'+body, body.replace(b'\n', b'\r\n')]:
            self.assertEqual(L.compare(L.decode_receipt(raw)), L.compare(original))

    def test_duplicate_names_even_nested_and_escaped(self):
        src = json.dumps(report())
        for text in ['{"x":1,"x":2}', r'{"x":"extra","\u0078":true}',
                     r'{"inside":[{"mode":"demo","\u006dode":"public"}]}']:
            with self.assertRaisesRegex(ValueError, 'Repeated'):
                L.decode_receipt((src[:-1]+',"extra":'+text+'}').encode())
        item = L.decode_receipt((src[:-1]+',"extra":[{"x":1},{"x":2}]}').encode())
        self.assertEqual(L.compare(item)['held'], 0)

    def test_malformed_encodings_size_and_extensions(self):
        src = json.dumps(report())
        body = src.encode()
        self.assertEqual(L.compare(L.decode_receipt(body.ljust(1_500_000)))['held'], 0)
        for raw in [b'', body.ljust(1_500_001), src.encode("utf-16"), b'{', b'\xff', b'\xc0\x80',
                    (src[:-1]+',"unused":NaN}').encode(), (src[:-1]+',"unused":Infinity}').encode()]:
            with self.assertRaises(ValueError):
                L.decode_receipt(raw)

    def test_preserve_declared_profile_before_recalculating(self):
        for bad in [None, 'unknown', True, '2.7', [], {}]:
            doc = report()
            doc['prefs']['runtime'] = bad
            with self.assertRaises((ValueError, TypeError)):
                L.decode_receipt(json.dumps(doc).encode())


class PackageLabels(TestCase):
    def test_eight_minor_lines_six_releases(self):
        for n in range(8, 16):
            request = public()
            request["prefs"]["runtime"] = "3." + str(n)
            result = L.compare(request)
            expected = ["below" if n < minimum else "meets" for minimum in [10, 8, 9, 9, 10, 10]]
            self.assertEqual([s["state"] for s in result["items"]], expected)
            self.assertEqual(result["below"], expected.count("below"))
            self.assertEqual(result["contrasts"], 1)
            self.assertEqual(result["held"], 0)

    def test_both_excerpt_snapshots(self):
        self.assertNotEqual(report()["items"][0]["digest"], report(True)["items"][0]["digest"])
        for revealed in [False, True]:
            result = L.compare(report(revealed))
            self.assertEqual(result["held"], 0)
            self.assertEqual(result["below"], 3)

    def test_excerpt_digests_cannot_stand_in_for_unchanged_full_note(self):
        for live in ["public", "sprite"]:
            d = report()
            d["mode"] = live
            self.assertEqual(L.compare(d)["held"], 6)
            d = public()
            d["mode"] = live
            self.assertEqual(L.compare(d)["held"], 0)
        d["mode"] = "demo"
        self.assertEqual(L.compare(d)["held"], 6)

    def test_release_identity_fields(self):
        for k, v in [("tag","0.29.0.1"), ("repo","example/doc"), ("rid", 1), ("rid", True),
                     ("digest", "f"*64), ("key", "encode/httpx@0.28.3"), ("url", "missing"),
                     ("published", "2025-01-01T15:15:05Z"), ("unavailable", None), ("unavailable", True)]:
            req = public()
            req["items"][0][k] = v
            result = L.compare(req)
            self.assertEqual(result["held"], 1, k)
            self.assertEqual(result["items"][0], dict(index=-1,state="hold",key=None))
            self.assertEqual(result["contrasts"], 0, k)

    def test_repeats_unmatched_and_omissions(self):
        d = public()
        d["items"] = [d["items"][0], d["items"][0], dict(key="unknown/text@1.0"), d["items"][4]]
        result = L.compare(d)
        self.assertEqual(result["held"], 3)
        self.assertNotIn("unknown/text", json.dumps(result))
        self.assertEqual(result["items"][-1]["index"], 4)
        self.assertEqual(result["below"], 1)

    def test_unrecognized_receipts(self):
        for v in [None, {}, [], dict(prefs=None), dict(report(), mode="file"),
                  dict(report(), prefs={"runtime":"3.7"}), dict(report(),items=[]),
                  dict(report(), items=[dict(key="a")]*37), dict(report(), items=[dict(key=None)])]:
            self.assertIsNone(L.summary(v))
            with self.assertRaises(ValueError):
                L.compare(v)

    def test_hold_mixed_requirements_and_yanks(self):
        m = L.catalog()["rows"][0]["metadata"]
        for path, value in [(["yanked"],True), (["requires"], None), (["files"],[]),
                            (["files",0,"yanked"],True), (["files",0,"requires"],">=3.9"),
                            (["files",0,"name"],"httpx-0.29.0.1-py3-none-any.whl"),
                            (["files",1,"name"],"httpx-0.29.01.tar.gz"),
                            (["files",1,"kind"],"other"), (["files",1,"name"],None)]:
            changed = deepcopy(m)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            self.assertEqual(L.evaluate(changed, "3.12")["state"], "hold")
        for spec in [">=3.8,<3.11", ">=3.10.1", "==3.10", ">=03.10", "~=3.10", ">=3.09", ""]:
            changed = deepcopy(m)
            changed["requires"] = spec
            for f in changed["files"]:
                f["requires"] = spec
            self.assertIsNone(L.floor(changed))

    def test_description_requires_a_unique_named_sentence(self):
        plain = "HTTPX requires Python 3.9+."
        self.assertEqual(L.prose_minimum(plain, "httpx"), "3.9")
        for text in [None, "", "Requires Python 3.9", plain + " Except legacy modes.",
                     plain + "\n" + plain, "Click requires Python 3.8+.", "HTTPX requires Python 3.9.1+."]:
            self.assertIsNone(L.prose_minimum(text, "httpx"))

    def test_no_silent_archive_edits(self):
        for action in ("reorder","yank","digest","rewrite","redate","omit"):
            d = deepcopy(L.catalog())
            row = d["rows"][0]
            if action == "reorder":
                d["rows"].reverse()
            elif action == "yank":
                row["metadata"]["files"][0]["yanked"] = True
            elif action == "digest":
                row["digest"] = "0"*64
            elif action == "rewrite":
                row["metadata"]["description_minimum"] = "3.10"
            elif action == "redate":
                row["published"] = "2025-12-01T00:00:00Z"
            else:
                row["metadata"]["files"].pop()
            with self.assertRaises(ValueError):
                L.verify(d)

    def test_normalization_and_identity(self):
        r = L.catalog()["rows"][0]
        m = r["metadata"]
        data = dict(info=dict(name="HTTPX",version=r["tag"],requires_python=m["requires"],
                              description="HTTPX requires Python 3.9+.",yanked=False),
                    urls=[dict(filename=f["name"],packagetype=f["kind"],requires_python=f["requires"],
                               yanked=False) for f in reversed(m["files"])])
        self.assertEqual(L.normalize_document(r["repo"],r["tag"],data), m)
        for k,v in [("name","other"),("version","0.28.1")]:
            item = deepcopy(data)
            item["info"][k] = v
            with self.assertRaises(ValueError):
                L.normalize_document(r["repo"],r["tag"],item)
        self.assertEqual(L.api_url("pallets/click","8.5.1"),"https://pypi.org/pypi/click/8.5.1/json")
        with self.assertRaises(ValueError):
            L.api_url("pallets/click","9.0")

    def test_no_request_or_receipt_leak(self):
        d = public()
        original = deepcopy(d)
        d["items"][0]["findings"][0]["quote"]="local-only-text"
        with patch.object(L, "build_opener",side_effect=AssertionError("offline")):
            result = L.compare(d)
        self.assertEqual(result, L.compare(original))
        self.assertNotIn("local-only-text", json.dumps(result))

    def test_loopback_matches_export_without_revealing_review_state(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp, patch.object(L, "fetch", side_effect=AssertionError("offline")):
            a=Agent(tmp)
            with server(a) as s:
                t=threading.Thread(target=s.serve_forever,daemon=True)
                t.start()
                def call(path, expected=200, **headers):
                    c=HTTPConnection("127.0.0.1",s.server_port,timeout=5)
                    try:
                        c.request("GET",path,headers=headers)
                        z=c.getresponse()
                        body=z.read()
                        self.assertEqual(z.status,expected)
                        return body
                    finally:
                        c.close()
                try:
                    before=a.read()
                    req=json.loads(call("/api/receipt"))
                    state=json.loads(call("/api/state"))
                    raw=call("/api/labels")
                    self.assertNotIn(s.guard.encode(),raw)
                    self.assertNotIn(b'"events"',raw)
                    data=json.loads(raw)
                    self.assertEqual(data["selection"],L.compare(req))
                    self.assertEqual(data["selection"],state["packageIndex"])
                    self.assertEqual(data["catalog"],L.catalog())
                    self.assertNotIn("packageIndex",req)
                    for f in ["/labels","/labels.css","/labels.js"]:
                        self.assertTrue(call(f))
                    call("/api/labels",403,**{"Sec-Fetch-Site":"cross-site"})
                    with patch.object(L,"catalog",side_effect=ValueError("modified")):
                        call("/api/labels",503)
                        self.assertIsNone(json.loads(call("/api/state"))["packageIndex"])
                    self.assertEqual(before,a.read())
                finally:
                    s.shutdown()
                    t.join()

