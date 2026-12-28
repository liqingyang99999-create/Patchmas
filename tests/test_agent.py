"""The offline replay, decision memory and policy. No external services."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from patchmas.archive import audit, KEEP
from patchmas.agent import Agent, Stale, brief, initial, refresh, replay, view
from patchmas.github import Poll, SourceError
from patchmas.policy import DEFAULT_PREFS, analyze, clean, counterfactual, delta, validate_prefs


class Policy(TestCase):
    def test_human_version_order(self):
        for runtime in ("3.8","3.9","3.10","3.12"):
            prefs={**DEFAULT_PREFS, "runtime":runtime}
            hit=analyze("Minimum supported Python version is now 3.10.",prefs)[0]
            self.assertEqual(hit["kind"],"runtime" if runtime in ("3.8","3.9") else "compatible")

    def test_unambiguous_python_floors(self):
        examples = {
            "Minimum supported Python version is now 3.10": "3.10",
            "Requires Python 3.10 or newer.": "3.10",
            "Minimum Python version bumped from 3.9 to 3.10.": "3.10",
            "Python 3.10+ is now required.": "3.10",
            "Requires Python >= 3.10.": "3.10",
            "No breaking changes. Requires Python 3.11.": "3.11",
            "The minimum supported Python version was raised to 3.11.": "3.11",
            "Requires Python 3.10.0 or newer.": "3.10",
            "Improves docs. No breaking changes, but requires Python 3.11.": "3.11",
        }
        for text, floor in examples.items():
            with self.subTest(text=text):
                hits = analyze(text, DEFAULT_PREFS)
                self.assertEqual([h["kind"] for h in hits], ["runtime"])
                self.assertEqual(hits[0]["minimum"], floor)
                self.assertEqual(hits[0]["quote"], text)
                self.assertEqual(counterfactual(text, DEFAULT_PREFS, hits),
                                 dict(runtime=floor, clears=True, remaining=[]))

    def test_dropped_runtime_is_not_an_inferred_minimum(self):
        for text in ("Drop Python 3.9 support.", "Python 3.9 is no longer supported.",
                     "Drop support for Python 3.9.", "No longer supports Python 3.9.",
                     "Removed support for Python 3.9.", "Dropped Python 3.9 support."):
            with self.subTest(text=text):
                hits = analyze(text, DEFAULT_PREFS)
                self.assertEqual([h["kind"] for h in hits], ["support"])
                self.assertNotIn("minimum", hits[0])
                self.assertIsNone(counterfactual(text, DEFAULT_PREFS, hits))
                other = analyze(text, {**DEFAULT_PREFS, "runtime": "3.11"})
                self.assertEqual([h["kind"] for h in other], ["other_runtime"])
                self.assertEqual(other[0]["score"], 0)

    def test_no_false_global_requirement_for_scoped_and_compound_notes(self):
        for text in ("Requires Python 3.10 for the CLI and requires Python 3.12 for the worker.",
                     "Requires Python 3.10 or newer for optional testing only.",
                     "This optional feature requires Python 3.11.",
                     "Requires Python 3.10. Requires Python 3.11.",
                     "Requires Python 3.10 or 3.12.",
                     "Requires Python >=3.10,<3.13.",
                     "This feature requires Python 3.10.4.",
                     "The worker requires Python 3.12.",
                     "Requires Python 3.11 only."):
            with self.subTest(text=text):
                for current in ("3.9", "3.12"):
                    prefs = {**DEFAULT_PREFS, "runtime": current}
                    hits = analyze(text, prefs)
                    self.assertEqual(hits[0]["kind"], "scope")
                    self.assertGreaterEqual(hits[0]["score"], 70)
                    self.assertEqual(hits[0]["quote"], text)
                    self.assertNotIn("minimum", hits[0])
                    self.assertIsNone(counterfactual(text, prefs, hits))

    def test_multiple_lines_retain_both_witnesses(self):
        text = "Notes\nRequires Python 3.10.\n\nWorker requires Python 3.12."
        hits = analyze(text, DEFAULT_PREFS)
        self.assertEqual(hits[0]["kind"], "scope")
        self.assertEqual(hits[0]["line"], 2)
        self.assertEqual(hits[0]["related"], {"line": 4, "quote": "Worker requires Python 3.12."})
        self.assertIsNone(counterfactual(text, DEFAULT_PREFS, hits))

    def test_adding_support_and_lifting_a_requirement_are_quiet(self):
        for text in ("The package no longer requires Python 3.12.", "Added Python 3.12 support.",
                     "Will not drop support for Python 3.9.", "Python 3.10 is no longer required."):
            with self.subTest(text=text):
                self.assertEqual(analyze(text, DEFAULT_PREFS)[0]["kind"], "quiet")

    def test_optional_sentence_does_not_taint_unrelated_floor(self):
        text = "Optional testing improved. Requires Python 3.11 or newer."
        self.assertEqual(analyze(text, DEFAULT_PREFS)[0]["minimum"], "3.11")

    def test_inline_markdown_preserves_original_quotes(self):
        for text, kind in [("* Requires **Python 3.10**!", "runtime"),
                           ("Minimum supported Python version is now `3.10`.", "runtime"),
                           ("• **Python 3.10**+ is required.", "runtime"),
                           ("Drop support for **Python 3.9**.", "support"),
                           ("This optional plugin requires `Python 3.11`.", "scope")]:
            with self.subTest(text=text):
                hits = analyze(text, DEFAULT_PREFS)
                self.assertEqual([h["kind"] for h in hits], [kind])
                self.assertEqual(hits[0]["quote"], text)

    def test_long_context_and_formatting_keep_the_evidence(self):
        text = "Release notes " + "**old** " * 300 + "Requires Python `3.11`."
        hit = analyze(text, DEFAULT_PREFS)[0]
        self.assertEqual(hit["minimum"], "3.11")
        self.assertIn("Python `3.11`", hit["quote"])
        self.assertEqual(analyze("Requires Python" + " " * 95000, DEFAULT_PREFS)[0]["score"], 0)

    def test_runtime_outside_selector_has_no_what_if(self):
        text = "Python 3.17+ is now required."
        hits = analyze(text, DEFAULT_PREFS)
        self.assertEqual(hits[0]["minimum"], "3.17")
        self.assertIsNone(counterfactual(text, DEFAULT_PREFS, hits))

    def test_negative_or_conditional_phrasing(self):
        for line in ("No breaking changes.", "Should not result in breaking changes",
                     "A release may introduce potentially breaking changes",
                     "No security issues found", "This does not require Python 3.11",
                     "A non-breaking change", "No removals"):
            self.assertEqual(analyze(line, DEFAULT_PREFS)[0]["score"],0,line)

    def test_positive_security_signal_not_erased_by_later_negation(self):
        hits=analyze("Security fix release. No breaking changes.",DEFAULT_PREFS)
        self.assertEqual([i["kind"] for i in hits],["security"])

    def test_help_text_is_not_a_deprecation_event(self):
        self.assertEqual(analyze("Align deprecated help text with the option labels",DEFAULT_PREFS)[0]["score"],0)
        self.assertEqual(analyze("Translate only the `(DEPRECATED)` label.",DEFAULT_PREFS)[0]["score"],0)
        self.assertEqual(analyze("The stream functions are deprecated",DEFAULT_PREFS)[0]["kind"],"breaking")
        self.assertEqual(analyze("Removed a typo in documentation",DEFAULT_PREFS)[0]["score"],0)

    def test_quiet_sample_skips_version_heading(self):
        sample=analyze("## 1.2.0\n\nFixed alignment.",DEFAULT_PREFS)[0]
        self.assertEqual(sample["line"],3)
        self.assertEqual(sample["quote"],"Fixed alignment.")

    def test_watchlist_whole_words_and_case(self):
        self.assertEqual(analyze("FunctionAuthExtra",DEFAULT_PREFS)[0]["score"],0)
        self.assertEqual(analyze("We expose FUNCTIONAUTH.",DEFAULT_PREFS)[0]["kind"],"interest")

    def test_compatibility_and_security_ranking(self):
        notes="FunctionAuth available.\nRemoved the prior method.\nA security issue is mentioned.\nRequires Python >=3.12"
        findings=analyze(notes,DEFAULT_PREFS)
        self.assertEqual([hit["kind"] for hit in findings],["runtime","security","breaking","interest"])
        self.assertEqual(findings[0]["line"],4)
        self.assertEqual(findings[0]["quote"],notes.splitlines()[3])

    def test_counterfactual_does_not_update_profile(self):
        prefs=deepcopy(DEFAULT_PREFS)
        body="Python >=3.11\nFunctionAuth"
        result=counterfactual(body,prefs,analyze(body,prefs))
        self.assertTrue(result["clears"])
        self.assertEqual(result["remaining"],["FunctionAuth mentioned"])
        self.assertEqual(prefs,DEFAULT_PREFS)

    def test_empty_or_only_fenced_notes_need_human_review(self):
        for body in ("   ","https://example.invalid","~~~\nRemoved Python\n~~~","<p>Example</p>"):
            self.assertEqual(analyze(body,DEFAULT_PREFS)[0]["kind"],"empty")

    def test_quotes_are_plain_text_and_bounded(self):
        self.assertNotIn("\u202e",clean("a\u202eb"))
        self.assertNotIn("\x1b",clean("\x1b[31m"))
        text="z"*600 + " Removed method " + "a"*100
        quote=analyze(text,DEFAULT_PREFS)[0]["quote"]
        self.assertIn("Removed",quote)
        self.assertLess(len(quote),200)

    def test_delta_preserves_counts_and_bounds_display(self):
        a=delta("x\nx\ny","x\na\nb\nc\nd\ne\nf")
        self.assertEqual(a["removed"]["count"],2)
        self.assertEqual(a["added"]["count"],6)
        self.assertEqual(len(a["added"]["lines"]),4)

    def test_only_synthetic_profile_choices(self):
        for prefs in (None,{}, {**DEFAULT_PREFS, "runtime":"other"},
                      {**DEFAULT_PREFS,"topics":["private phrase"]},
                      {**DEFAULT_PREFS,"topics":["JSON","JSON"]},
                      {**DEFAULT_PREFS,"repos":[]}, {**DEFAULT_PREFS,"key":True}):
            with self.assertRaises(SourceError):
                validate_prefs(prefs)


class Memory(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.app=Agent(self.temp.name)
        self.first=self.app.read()["items"][0]["key"]

    def test_six_notes_two_pending(self):
        doc=view(self.app.read())
        self.assertEqual(len(doc["items"]),6)
        self.assertEqual(doc["last"]["calls"],0)
        self.assertEqual(sum(i["status"] in {"urgent","watch"} for i in doc["items"]),2)
        self.assertEqual(doc["items"][2]["findings"][0]["kind"],"security")
        self.assertTrue(all("body" not in i and "reviewed" not in i for i in doc["items"]))

    def test_offline_replay_cannot_hit_network(self):
        with patch("patchmas.agent.GitHub") as gh:
            self.app.act("scan",0)
            self.app.act("reveal",1)
            self.app.act("reset",2)
            gh.assert_not_called()

    def test_review_survives_restart_and_unchanged_read(self):
        self.app.act("review",0,self.first)
        app=Agent(self.temp.name)
        doc=app.act("scan",1)
        self.assertTrue(doc["items"][0]["reviewed"])
        self.assertEqual(doc["last"]["unchanged"],6)
        self.assertEqual(doc["last"]["edited"],0)

    def test_new_evidence_invalidates_prior_decision(self):
        before=self.app.act("review",0,self.first)
        after=self.app.act("reveal",1)
        item=after["items"][0]
        self.assertTrue(item["reopened"])
        self.assertFalse(item["reviewed"])
        self.assertEqual(item["version"],2)
        self.assertEqual(item["diff"]["before"],before["items"][0]["digest"])
        self.assertEqual(item["diff"]["added"]["count"],1)
        self.assertEqual(item["diff"]["removed"]["count"],0)
        self.assertEqual(after["last"]["reopened"],1)
        self.assertEqual(after["last"]["edited"],1)
        self.assertEqual(view(after)["items"][0]["forecast"]["runtime"],"3.10")

    def test_prior_review_and_revision_keep_distinct_snapshot_references(self):
        before = self.app.act("review", 0, self.first)
        after = self.app.act("reveal", 1)
        events = [e for e in view(after)["events"] if e.get("key") == self.first]
        self.assertEqual([e["snapshot"] for e in events], [2, 1])
        self.assertEqual([e["fingerprint"] for e in events],
                         [after["items"][0]["digest"][:12], before["items"][0]["digest"][:12]])
        self.assertEqual(events[0]["release_id"], events[1]["release_id"])

    def test_multiple_requirements_in_export(self):
        doc = self.app.read()
        doc["items"][0]["body"] = "Security fix.\nRequires Python 3.10.\nTests require Python 3.12."
        note = brief(doc).split("SHA-256", 2)[1]
        self.assertIn("multiple Python requirements", note)
        self.assertIn("L2  |  Requires Python 3.10.", note)
        self.assertIn("L3  |  Tests require Python 3.12.", note)
        self.assertNotIn("What if", note)

    def test_same_content_new_release_id_reopens(self):
        doc=self.app.act("review",0,self.first)
        batch=replay()
        batch.entries[0]["rid"]+=1000
        refresh(doc,batch)
        self.assertIn("identity",doc["items"][0]["diff"]["reason"])
        events = [e for e in doc["events"] if e.get("key") == self.first]
        self.assertEqual(events[0]["fingerprint"], events[1]["fingerprint"])
        self.assertNotEqual(events[0]["release_id"], events[1]["release_id"])
        self.assertTrue(doc["items"][0]["reopened"])

    def test_review_revised_once_not_every_scan(self):
        self.app.act("reveal",0)
        self.app.act("review",1,self.first)
        doc=self.app.act("scan",2)
        self.assertTrue(doc["items"][0]["reviewed"])
        self.assertFalse(doc["items"][0]["reopened"])
        self.assertEqual(doc["last"]["reopened"],0)

    def test_undo_is_local(self):
        self.app.act("review",0,self.first)
        doc=self.app.act("undo",1,self.first)
        self.assertFalse(doc["items"][0]["reviewed"])
        self.assertEqual(doc["events"][0]["kind"],"undo")

    def test_invalid_edit_or_review_rejected(self):
        for command,value in (("review","not here"),("undo",self.first),
                              ("publish",None),("settings",{})):
            with self.assertRaises(SourceError):
                self.app.act(command,0,value)
        self.assertEqual(self.app.read()["revision"],0)

    def test_stale_actions_and_racing_saves_rejected(self):
        original=self.app.read()
        self.app.act("reveal",0)
        with self.assertRaises(Stale):
            self.app.act("review",0,self.first)
        with self.assertRaises(Stale):
            self.app.save(original,0)
        self.assertEqual(self.app.read()["revision"],1)

    def test_live_and_offline_stores_are_disjoint(self):
        for mode in ("public","sprite"):
            other=Agent(self.temp.name,mode)
            self.assertFalse(other.read()["items"])
            for command in ("reset","reveal"):
                with self.assertRaises(SourceError):
                    other.act(command,0)
        self.assertEqual(len(list(Path(self.temp.name).glob("*.sqlite3"))),3)

    def test_failed_live_scan_does_not_rewrite_archive(self):
        live=Agent(self.temp.name,"public")
        with patch("patchmas.agent.GitHub") as g:
            g.return_value.pull.return_value=replay()
            before=live.act("scan",0)
            g.return_value.pull.side_effect=SourceError("No network")
            with self.assertRaises(SourceError):
                live.act("scan",1)
            self.assertEqual(live.read(),before)

    def test_reopening_only_affected_policy_decisions(self):
        self.app.act("reveal",0)
        self.app.act("review",1,self.first)
        second=self.app.read()["items"][2]["key"]
        self.app.act("review",2,second)
        after=self.app.act("settings",3,{**DEFAULT_PREFS,"runtime":"3.12"})
        self.assertFalse(after["items"][0]["reviewed"])
        self.assertTrue(after["items"][2]["reviewed"])
        self.assertFalse(view(after)["items"][0]["forecast"])

    def test_shrinking_demo_watchlist_refused(self):
        with self.assertRaises(SourceError):
            self.app.act("settings",0,{**DEFAULT_PREFS,"repos":["encode/httpx"]})

    def test_unavailable_source_can_return(self):
        doc=self.app.read()
        absent=doc["items"][0]
        refresh(doc,Poll(replay().entries[1:],[absent],3))
        self.assertTrue(doc["items"][-1]["unavailable"])
        self.assertIn("does not establish deletion",view(doc)["items"][-1]["findings"][0]["action"])
        refresh(doc,replay())
        self.assertEqual(doc["last"]["returned"],1)

    def test_history_limit(self):
        doc=initial("demo")
        for _ in range(110):
            refresh(doc,replay())
        self.assertEqual(len(doc["events"]),80)
        self.assertEqual(doc["checks"],110)

    def test_export_omits_sensitive_plumbing(self):
        doc=self.app.act("reveal",0)
        report=brief(doc)
        self.assertIn("simulated timing",report)
        self.assertIn("What if Python 3.10",report)
        self.assertIn("https://github.com/encode/httpx/releases/tag/0.29.0",report)
        exported=json.dumps(view(doc))
        for key in ("connector_id","Authorization","gateway_base_url","guard","\\u0000"):
            self.assertNotIn(key,exported)

    def test_archived_versions_are_verifiable_offline(self):
        self.app.act("reveal",0)
        doc=self.app.act("scan",1)
        self.assertEqual(len(doc["archive"]),7)
        self.assertTrue(all("body" not in r for r in view(doc)["archive"]))
        with patch("patchmas.agent.GitHub") as gh:
            report=audit(self.app.path,"demo")
            self.assertEqual(report["verified_snapshots"],7)
            self.assertEqual(report["network_calls"],0)
            gh.assert_not_called()

    def test_inconsistent_archive_detected(self):
        doc=self.app.read()
        doc["archive"][0]["body"]="local change"
        self.app.save(doc,0)
        with self.assertRaisesRegex(SourceError,"integrity"):
            audit(self.app.path,"demo")

    def test_archive_cannot_exceed_budget(self):
        doc=self.app.read()
        for number in range(100,100+KEEP+4):
            batch=replay()
            batch.entries[0]["rid"]=number
            refresh(doc,batch)
        self.assertEqual(len(doc["archive"]),KEEP)
        self.app.save(doc,0)
        self.assertEqual(audit(self.app.path,"demo")["verified_snapshots"],KEEP)

    def test_audit_is_never_a_network_trigger(self):
        other=Path(self.temp.name)/"uninitialized.sqlite3"
        with self.assertRaises(SourceError):
            audit(other,"public")
        self.assertFalse(other.exists())
