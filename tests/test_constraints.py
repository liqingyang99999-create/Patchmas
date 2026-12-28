"""Regression checks for cross-line evidence and one-variable previews.

All cases are constructed locally. This is not an estimate of field accuracy.
"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from patchmas.agent import Agent, brief, initial, refresh, replay, view
from patchmas.github import Poll, normalize
from patchmas.policy import DEFAULT_PREFS, analyze, counterfactual


def inspect(text, version="3.9"):
    prefs = {**deepcopy(DEFAULT_PREFS), "runtime": version}
    findings = analyze(text, prefs)
    return findings, counterfactual(text, prefs, findings)


def example(text, rid=508, when="2026-12-26T12:34:56Z"):
    """Synthetic release. No provider calls."""
    return normalize("encode/httpx", dict(
        tag_name="99.9.9", id=rid, published_at=when, draft=False, prerelease=False,
        html_url="https://github.com/encode/httpx/releases/tag/99.9.9", body=text))


class Constraints(TestCase):
    def assert_manual(self, text, runtime="3.9"):
        hits, preview = inspect(text, runtime)
        self.assertIsNone(preview, text)
        self.assertFalse({"runtime", "compatible"} & {hit["kind"] for hit in hits}, text)
        hit = next((h for h in hits if h["kind"] == "scope"), None)
        self.assertTrue(hit and hit["score"] > 0 and hit["constraint"], text)
        for ref in (hit, hit.get("related")):
            if ref:
                self.assertIn(ref["quote"], text.splitlines()[ref["line"]-1])
        return hit

    def test_plain_floors_work_across_the_selector(self):
        for minor in range(9, 16):
            floor = f"3.{minor}"
            templates = (
                "Minimum supported version of Python is {v}.",
                "Raise the minimum supported Python to {v}.",
                "Python {v}+ is now required.",
                "Requires at least Python {v}.",
                "The library requires Python >= {v} to install.",
                'requires-python = ">={v}"',
                "Requires-Python: >={v}",
                "python_requires = '>={v}.0'",
            )
            for template in templates:
                text = template.format(v=floor)
                with self.subTest(text=text):
                    old, preview = inspect(text, "3.8")
                    self.assertEqual(old[0]["kind"], "runtime")
                    self.assertEqual(preview, dict(runtime=floor, clears=True, remaining=[]))
                    new, next_preview = inspect(text, floor)
                    self.assertEqual(new[0]["kind"], "compatible")
                    self.assertFalse(new[0]["score"])
                    self.assertIsNone(next_preview)

    def test_cross_line_exceptions_block_both_alarm_clearance_and_minimum_met(self):
        for minor in range(10, 16):
            v = f"3.{minor}"
            for clause in (
                f"except for Python {v}.0 and {v}.1.",
                f"Python !={v}.* due to a regression.",
                f"Python {v} is not supported yet.",
                f"Python {v}.0 through {v}.3 are excluded.",
                f"Known issue: Python {v} crashes on Windows.",
                f"Support for Python {v} was dropped in the final build.",
                f"Note that {v} is currently unsupported.",
            ):
                text = f"Requires Python {v}.\n{clause}"
                with self.subTest(text=text):
                    for runtime in ("3.9", v):
                        hit = self.assert_manual(text, runtime)
                        self.assertEqual(hit["related"], {"line": 2, "quote": clause})

    def test_compound_and_upper_only_metadata(self):
        for text in (
            "Requires-Python: >=3.10,<3.13",
            "Requires Python >=3.10, !=3.12.*",
            "Python ≥ 3.10 and < 3.13 is required.",
            "Requires-Python: ~=3.10.1",
            "Requires-Python: <4",
            "Requires-Python: >=3.10,\n<4",
            "python_requires = '>=3.9, !=3.11.*'",
            "python_version < '3.12'",
            "Python < 3.13.",
            "Python 3.11 or lower is required.",
        ):
            with self.subTest(text=text):
                self.assert_manual(text, "3.13")

    def test_patch_level_and_nonfinal_versions_never_round_to_a_minor(self):
        for suffix in (".1", ".99", ".x", ".*", "rc1", "b2", "-rc.2", ".1.post5"):
            with self.subTest(suffix=suffix):
                self.assert_manual("Requires Python 3.12" + suffix + ".")

    def test_nested_headings_apply_to_children_until_the_next_peer(self):
        text = "## Build and testing\n\n### Linux\n\n- Requires Python 3.13."
        hit = self.assert_manual(text)
        self.assertEqual(hit["line"], 5)
        self.assertEqual(hit["related"]["line"], 3)
        base = "## Optional tools\n### Notes\nUpdated tooling.\n## Runtime\nRequires Python 3.12."
        self.assertEqual(inspect(base)[1]["runtime"], "3.12")

    def test_scope_from_heading_is_visible_even_when_the_heading_is_noise(self):
        for heading in ("## Documentation", "### Windows", "## Future plans",
                        "### Developer tooling", "CI only:", "Build dependencies\n==="):
            text = f"{heading}\n\n- Requires Python 3.13."
            with self.subTest(heading=heading):
                hit = self.assert_manual(text)
                self.assertEqual(hit["related"]["line"], 1)
                self.assertEqual(hit["related"]["quote"], heading.splitlines()[0])

    def test_qualifying_continuations_without_repeated_python_name(self):
        for text in (
            "The package requires Python 3.11,\nonly when building native modules.",
            "Requires Python 3.10.\n- Windows only.",
            "Python >=3.12\n## Known issues\n3.12.1 fails on Windows.",
            "Requires Python 3.12.\n\nAdditional limitations:\n- 3.12.2 is excluded.",
            "Python >=3.12\n- But not Python 3.12!",
            "Requires Python 3.11.\nThis restriction has been lifted.",
            "Requires Python 3.11.\nPython 3.11 only on Windows.",
            "Requires Python 3.11.\nPython 3.12 for CI and examples.",
            "Requires Python 3.11.\nWindows users need Python 3.12.",
            "Requires Python 3.11.\nWindows support requires 3.12.",
            "Requires Python 3.11.\nAdditional notes follow.\nExcept for 3.11.1.",
        ):
            with self.subTest(text=text):
                self.assert_manual(text)

    def test_platform_constraints_on_either_side_of_the_floor(self):
        for text in ("For ARM64 users: requires Python 3.12.",
                     "The client requires Python 3.11 on Windows.",
                     "The client requires Python 3.11 on macOS.",
                     "When building a wheel, this library requires Python 3.11.",
                     "This application requires Python 3.11 only for tests."):
            with self.subTest(text=text):
                self.assert_manual(text)

    def test_temporal_and_quoted_examples_are_never_current_floors(self):
        for text in ("We plan to require Python 3.12 soon.",
                     "## Next major\nRequires Python 3.12.",
                     "Eventually the installer will require Python 3.11.",
                     "The minimum Python version was 3.11.",
                     "Fixed an incorrect warning that said “Requires Python 3.12”.",
                     "> Requires Python 3.11.",
                     "Python 3.12 required in the next release."):
            with self.subTest(text=text):
                hit = self.assert_manual(text)
                self.assertIn(hit["constraint"], ("future", "reference"))

    def test_deprecation_does_not_mean_immediate_withdrawal(self):
        text = "Python 3.9 is deprecated but still supported until the next release."
        hits, preview = inspect(text)
        self.assertIsNone(preview)
        self.assertNotIn("support", {h["kind"] for h in hits})
        self.assertIn("breaking", {h["kind"] for h in hits})

    def test_support_end_in_passive_and_nominal_phrasing(self):
        for text in ("Python 3.9 support has been removed.", "Support for Python 3.9 was dropped.",
                     "End of support for Python 3.9.", "End-of-support for Python 3.9."):
            with self.subTest(text=text):
                hits, preview = inspect(text)
                self.assertEqual([h["kind"] for h in hits], ["support"])
                self.assertIsNone(preview)
                self.assertEqual(inspect(text, "3.11")[0][0]["score"], 0)
        self.assert_manual("Drop support for Python 3.8 and 3.9.")

    def test_explicit_older_support_conflicts_with_later_minimum_in_either_order(self):
        lines = ["Requires Python 3.12.", "Python 3.11 still works."]
        for order in (lines, lines[::-1]):
            hit = self.assert_manual("\n".join(order))
            self.assertEqual(hit["constraint"], "exception")
            self.assertEqual(hit["related"]["quote"], lines[1])

    def test_unrelated_versions_and_resolved_bugs_do_not_disable_a_clear_preview(self):
        for text in ("Django 3.1 now requires Python 3.11.",
                     "Requires Python 3.11.\nRequires Django >=3.2.",
                     "Requires Python 3.11.\nWe fixed a crash on Python 3.12.",
                     "Requires Python 3.11.\nAdded Python 3.13 support.",
                     "Requires Python 3.11.\nAdded Python 3.13 support on Windows.",
                     "Requires Python 3.11.\nDoes not require Python 3.12.",
                     "Requires Python 3.11.\n~~~\nPython !=3.11.*\n~~~"):
            with self.subTest(text=text):
                self.assertEqual(inspect(text)[1]["runtime"], "3.11")

    def test_preview_is_derived_from_the_same_evidence(self):
        simple = "Requires Python 3.11."
        hits, _ = inspect(simple)
        for changed in (simple + "\nPython 3.11 is unsupported.", "Requires Python 3.12.",
                        "No change.", "## Optional\n" + simple):
            self.assertIsNone(counterfactual(changed, DEFAULT_PREFS, hits))
        current = {**DEFAULT_PREFS, "runtime": "3.12"}
        self.assertIsNone(counterfactual(simple, current, hits))

    def test_quotes_keep_original_spacing_and_are_bounded(self):
        original = "The library  requires  **Python 3.12**."
        self.assertEqual(inspect(original)[0][0]["quote"], original)
        prefix = "Notes " * 2000
        hit, _ = inspect(prefix + original)
        self.assertIn(hit[0]["quote"], prefix + original)
        self.assertIn("Python 3.12", hit[0]["quote"])
        self.assertLessEqual(len(hit[0]["quote"]), 186)


class Decisions(TestCase):
    def test_new_runtime_reopens_only_the_affected_review_without_faking_an_edit(self):
        text = "Python >=3.10\nPython !=3.11.* due to an upstream regression."
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            app = Agent(temp)
            doc = initial("demo")
            doc["prefs"]["runtime"] = "3.10"
            refresh(doc, Poll([example(text), replay().entries[2]], [], 0))
            app.save(doc, 0)
            first, second = [item["key"] for item in doc["items"]]
            app.act("review", 1, first)
            app.act("review", 2, second)
            prefs = {**DEFAULT_PREFS, "runtime": "3.11"}
            now = app.act("settings", 3, prefs)
            item, other = view(now)["items"]
            self.assertTrue(item["reopened"])
            self.assertEqual(item["status"], "urgent")
            self.assertIsNone(item["forecast"])
            self.assertIsNone(item["diff"])
            self.assertEqual(item["version"], 1)
            self.assertEqual(other["status"], "reviewed")
            self.assertEqual(now["checks"], 1)
            self.assertEqual([e["kind"] for e in now["events"][:2]], ["settings", "policy"])
            self.assertIn(text.splitlines()[1], brief(now))
            app.act("review", 4, first)
            saved = app.act("settings", 5, prefs)
            self.assertTrue(saved["items"][0]["reviewed"])

    def test_future_notice_does_not_reopen_only_because_the_runtime_changed(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            app = Agent(temp)
            doc = initial("demo")
            refresh(doc, Poll([example("We plan to require Python 3.15 next year.")], [], 0))
            app.save(doc, 0)
            app.act("review", 1, doc["items"][0]["key"])
            new = app.act("settings", 2, {**DEFAULT_PREFS, "runtime": "3.15"})
            self.assertEqual(view(new)["items"][0]["status"], "reviewed")

    def test_brief_deduplicates_citations_per_release_only(self):
        clause = "Deprecates the old FunctionAuth callback."
        text = f"Requires Python 3.11.\n{clause}"
        doc = initial("demo")
        refresh(doc, Poll([example(text)], [], 0))
        report = brief(doc)
        self.assertEqual(report.count(clause), 1)
        self.assertIn("FunctionAuth mentioned", report)
        self.assertIn("Compatibility cue", report)
        other = replay().entries[2]
        other["body"] = text
        refresh(doc, Poll([example(text), other], [], 0))
        self.assertEqual(brief(doc).count(clause), 2)

    def test_metadata_change_shows_public_identifiers_and_preserves_one_hash(self):
        doc = initial("demo")
        release = example("Requires Python 3.11.", rid=508)
        later = {**release, "rid": 909, "published": "2026-12-27T12:34:56Z"}
        refresh(doc, Poll([release], [], 0))
        doc["items"][0]["reviewed"] = True
        refresh(doc, Poll([later], [], 0))
        report = brief(doc)
        self.assertIn("Public release ID  508 → 909", report)
        self.assertIn(release["published"] + " → " + later["published"], report)
        self.assertIn("note text unchanged", report)
        self.assertEqual(report.count(release["digest"]), 1)
        self.assertTrue(doc["items"][0]["reopened"])

    def test_earlier_archives_without_the_timestamp_field_stay_readable(self):
        doc = initial("demo")
        release = example("Minor improvements.")
        refresh(doc, Poll([release], [], 0))
        refresh(doc, Poll([{**release, "rid": 800}], [], 0))
        doc["items"][0]["diff"].pop("beforePublished")
        self.assertIn("Public release ID  508 → 800", brief(doc))
