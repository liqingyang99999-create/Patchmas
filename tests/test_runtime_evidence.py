"""Offline checks for the join between release notes and pinned package files."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from patchmas import labels
from patchmas.agent import Agent, brief, edit_policy, initial, refresh, replay, view
from patchmas.github import Poll
from patchmas.policy import DEFAULT_PREFS, PYTHONS, analyze


CLICK = "pallets/click@8.5.1"
HTTPX = "encode/httpx@0.29.0"
FLASK = "pallets/flask@3.1.3"


def sample(revealed=False):
    doc = initial("demo")
    refresh(doc, replay(revealed))
    return doc


def item(doc, key):
    return next(row for row in doc["items"] if row["key"] == key)


class FileEvidence(TestCase):
    def assert_held(self, release, reason):
        evidence = release["packageEvidence"]
        self.assertEqual(evidence["state"], "hold")
        self.assertEqual(evidence["reason"], reason)
        self.assertEqual(evidence["files"], [])
        self.assertFalse(evidence["disagreement"])
        for field in ("minimum", "preview", "url", "projectURL", "descriptionMinimum", "readUTC"):
            self.assertIsNone(evidence[field])

    def test_quiet_note_is_urgent_only_after_reading_the_files(self):
        doc = sample()
        prior = deepcopy(doc)
        with patch.object(labels, "fetch", side_effect=AssertionError("network")):
            now = view(doc)
        self.assertEqual(doc, prior)
        release = item(now, CLICK)
        self.assertEqual(release["findings"], analyze(item(doc, CLICK)["body"], doc["prefs"]))
        self.assertEqual((release["status"], release["priority"]), ("quiet", 0))
        self.assertEqual(release["reviewStatus"], "urgent")
        self.assertGreaterEqual(release["reviewPriority"], 70)
        self.assertEqual(sum(r["reviewStatus"] == "urgent" for r in now["items"]), 4)
        e = release["packageEvidence"]
        self.assertEqual(e["minimum"], "3.10")
        self.assertEqual(e["state"], "below")
        self.assertEqual(e["url"], "https://pypi.org/pypi/click/8.5.1/json")
        self.assertEqual(e["projectURL"], "https://pypi.org/project/click/8.5.1/")
        self.assertRegex(e["readUTC"], r"^2026-12-26T\d\d:\d\d:\d\dZ$")
        self.assertEqual([f["requires"] for f in e["files"]], [">=3.10", ">=3.10"])
        self.assertEqual(e["preview"], dict(runtime="3.10", clears=True, remaining=[]))
        self.assertIsNone(release["forecast"])
        self.assertFalse(e["disagreement"])

    def test_file_preview_preserves_watch_terms_and_edit_context(self):
        for revealed in (False, True):
            doc = sample()
            if revealed:
                refresh(doc, replay(True))
            old = deepcopy(doc)
            shown = item(view(doc), HTTPX)
            e = shown["packageEvidence"]
            self.assertTrue(e["disagreement"])
            self.assertEqual((e["descriptionMinimum"], e["minimum"]), ("3.9", "3.10"))
            self.assertEqual(e["preview"]["remaining"], ["FunctionAuth mentioned"])
            if revealed:
                self.assertEqual(shown["forecast"], e["preview"])
                self.assertEqual(shown["priority"], 100)
                self.assertEqual(shown["reviewPriority"], 100)
                self.assertEqual(shown["diff"]["added"]["count"], 1)
            self.assertEqual(doc, old)

    def test_all_supported_runtimes_agree_with_the_separate_file_checker(self):
        for runtime in PYTHONS:
            with self.subTest(runtime=runtime):
                doc = sample()
                doc["prefs"]["runtime"] = runtime
                shown = view(doc)
                expected = labels.compare(doc)
                self.assertEqual([i["packageEvidence"]["state"] for i in shown["items"]],
                                 [i["state"] for i in expected["items"]])
                for i in shown["items"]:
                    e = i["packageEvidence"]
                    if e["state"] == "below":
                        self.assertEqual(e["preview"]["runtime"], e["minimum"])
                    else:
                        self.assertIsNone(e["preview"])
                if runtime == "3.10":
                    self.assertEqual(expected["below"], 0)
                    self.assertEqual(item(shown, HTTPX)["reviewStatus"], "watch")
                    self.assertEqual(item(shown, FLASK)["reviewStatus"], "urgent")

    def test_stale_metadata_or_local_body_cannot_inherit_known_evidence(self):
        for change in ({"rid": 1234}, {"published": "2026-02-02T01:02:03Z"},
                       {"body": "Manually changed local copy"}, {"digest": "0"*64},
                       {"url": "https://example.invalid/tag/8.5.1"},
                       {"tag": "9.1", "key": "pallets/click@9.1"}):
            with self.subTest(change=change):
                doc = sample()
                item(doc, CLICK).update(change)
                release = item(view(doc), change.get("key", CLICK))
                self.assert_held(release, "unmatched")
                self.assertEqual(labels.compare(doc)["held"], 1)
                self.assertIn(release["reviewStatus"], ("watch", "urgent"))
                self.assertNotIn("click-8.5.1.tar.gz", brief(doc))

    def test_compact_receipts_keep_the_same_matches_without_full_bodies(self):
        doc = sample()
        compact = view(doc)
        self.assertTrue(all("body" not in row for row in compact["items"]))
        self.assertEqual(labels.compare(compact), labels.compare(doc))

    def test_duplicate_keys_do_not_reuse_pinned_files(self):
        doc = sample()
        doc["items"].append(deepcopy(item(doc, CLICK)))
        held = [r for r in view(doc)["items"] if r["key"] == CLICK]
        self.assertEqual(len(held), 2)
        for row in held:
            self.assert_held(row, "unmatched")

    def test_replay_excerpts_are_not_live_evidence(self):
        for mode in ("public", "sprite"):
            doc = sample()
            doc["mode"] = mode
            for release in view(doc)["items"]:
                self.assert_held(release, "unmatched")

    def test_archive_failure_falls_back_to_manual_review(self):
        doc = sample()
        changed = deepcopy(labels.catalog())
        changed["rows"][0]["metadata"]["files"][0]["requires"] = ">=3.8"
        for overrides in (dict(return_value=changed), dict(side_effect=OSError("offline"))):
            with patch.object(labels, "catalog", **overrides):
                for release in view(doc)["items"]:
                    self.assert_held(release, "archive")
                self.assertIn("6 unresolved", brief(doc))
                self.assertNotIn("Requires-Python", brief(doc))

    def test_view_cannot_mutate_cached_catalog(self):
        doc = sample()
        info = item(view(doc), CLICK)["packageEvidence"]
        info["files"][0]["requires"] = ">=3.8"
        self.assertEqual(item(view(doc), CLICK)["packageEvidence"]["files"][0]["requires"], ">=3.10")

    def test_missing_source_overrides_a_matching_digest(self):
        doc = sample()
        old = item(doc, CLICK)
        kept = [r for r in replay().entries if r["rid"] != old["rid"]]
        refresh(doc, Poll(kept, [old], 0))
        release = item(view(doc), CLICK)
        self.assert_held(release, "unavailable")
        self.assertEqual(release["reviewStatus"], "urgent")
        self.assertEqual(release["findings"][0]["kind"], "missing")

    def test_brief_has_provenance_and_files_even_for_quiet_notes(self):
        doc = sample()
        text = brief(doc)
        self.assertIn("3 below minimum", text)
        self.assertIn("Click 8.5.1   /   URGENT", text)
        self.assertIn("https://pypi.org/pypi/click/8.5.1/json", text)
        self.assertIn("The PyPI description says 3.9+", text)
        self.assertIn("click-8.5.1.tar.gz   Requires-Python >=3.10", text)
        self.assertIn("click-8.5.1-py3-none-any.whl", text)
        self.assertIn("Remaining note cues · FunctionAuth mentioned", text)


class FileDecisions(TestCase):
    def test_newly_failing_runtime_reopens_a_previously_quiet_review(self):
        doc = sample()
        doc["prefs"]["runtime"] = "3.10"
        for release in doc["items"]:
            release["reviewed"] = True
        edit_policy(doc, DEFAULT_PREFS)
        now = view(doc)
        self.assertEqual(item(now, CLICK)["reviewStatus"], "urgent")
        self.assertTrue(item(now, CLICK)["reopened"])
        self.assertEqual(item(now, FLASK)["reviewStatus"], "reviewed")
        self.assertTrue(any("PyPI files" in e["text"] and e.get("key") == CLICK for e in now["events"]))
        self.assertEqual(now["checks"], 1)
        self.assertIsNone(item(now, CLICK)["diff"])

    def test_a_cleared_file_alert_stays_visible_until_acknowledged(self):
        with TemporaryDirectory(dir=Path.cwd()) as root:
            app = Agent(root)
            app.act("review", 0, CLICK)
            new_prefs = {**DEFAULT_PREFS, "runtime": "3.10"}
            doc = app.act("settings", 1, new_prefs)
            release = item(view(doc), CLICK)
            self.assertEqual(release["packageEvidence"]["state"], "meets")
            self.assertTrue(release["reopened"])
            self.assertEqual(release["reviewStatus"], "watch")
            app.act("review", 2, CLICK)
            app = Agent(root)
            current = app.act("scan", 3)
            self.assertEqual(item(view(current), CLICK)["reviewStatus"], "reviewed")
            saved = app.act("settings", 4, {**new_prefs, "runtime": "3.11"})
            self.assertEqual(item(view(saved), CLICK)["reviewStatus"], "reviewed")

    def test_unrelated_settings_do_not_override_a_prior_decision(self):
        doc = sample()
        item(doc, CLICK)["reviewed"] = True
        edit_policy(doc, {**DEFAULT_PREFS, "topics": ["ImageCms"]})
        r = item(view(doc), CLICK)
        self.assertEqual(r["reviewStatus"], "reviewed")
        self.assertEqual(r["packageEvidence"]["state"], "below")
        self.assertFalse(r["reopened"])
