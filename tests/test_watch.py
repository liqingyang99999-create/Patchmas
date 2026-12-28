"""All watches use a fake GitHub transport, alarm and clock."""
import io
import os
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from patchmas.agent import Agent, replay, view
from patchmas.github import Poll, SourceError
from patchmas import watch


PIN = "example_private_id"


class Watch(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.agent = Agent(self.root, "sprite", PIN)
        self.enter_patch(patch.dict(os.environ, PATCHMAS_CONNECTOR_ID=PIN))
        self.network = self.enter_patch(patch("patchmas.agent.GitHub"))
        self.pull = self.network.return_value.pull
        self.sleep = self.enter_patch(patch("patchmas.watch.time.sleep"))
        self.clock = self.enter_patch(patch("patchmas.watch.signal"))

    def enter_patch(self, obj):
        self.addCleanup(obj.stop)
        return obj.start()

    def run_cli(self, *args):
        self.out, self.err = io.StringIO(), io.StringIO()
        with redirect_stdout(self.out), redirect_stderr(self.err):
            return watch.main(["--state-dir", str(self.root), *args])

    def run_scans(self, count):
        return self.run_cli("--approved-public-read", "--checks", str(count), "--interval", "45")

    def test_bounds_and_explicit_consent(self):
        for bad in [[], ["--checks", "1"], ["--approved", "--checks", "1"],
                    ["--approved-public-read", "--checks", "0"],
                    ["--approved-public-read", "--checks", "13", "--interval", "30"],
                    ["--approved-public-read", "--checks", "2", "--interval", "29"],
                    ["--approved-public-read", "--checks", "2", "--interval", "301"],
                    ["--approved-public-read", "--checks", "4", "--interval", "201"],
                    ["--approved-public-read", "--checks", "1", "--unknown", PIN]]:
            with self.subTest(bad=bad), self.assertRaises(SystemExit) as err:
                self.run_cli(*bad)
            self.assertEqual(err.exception.code, 2)
            self.assertNotIn(PIN, self.err.getvalue())
        for pin in ["", "/not-a-pin"]:
            with patch.dict(os.environ, PATCHMAS_CONNECTOR_ID=pin):
                self.assertEqual(self.run_scans(1), 2)
        self.network.assert_not_called()
        self.sleep.assert_not_called()
        self.clock.alarm.assert_not_called()

    def test_bounded_check_and_reopened_once_across_restarts(self):
        self.pull.side_effect = [replay(), replay(), replay(True), replay(True), replay(True)]
        self.assertEqual(self.run_scans(2), 0)
        self.sleep.assert_called_once_with(45)
        self.clock.alarm.assert_any_call(900)
        self.clock.alarm.assert_called_with(0)
        self.assertEqual(self.out.getvalue().count("| NEW |"), 6)
        doc = self.agent.read()
        for item in view(doc)["items"]:
            self.assertIn(f'{item["name"]} {item["tag"]} | {item["reviewStatus"]}', self.out.getvalue())
        self.agent.act("review", doc["revision"], doc["items"][0]["key"])
        self.assertEqual(self.run_scans(2), 0)
        self.assertEqual(len(self.out.getvalue().splitlines()), 1)
        self.assertIn("| REOPENED | HTTPX 0.29.0 |", self.out.getvalue())
        self.assertEqual(self.run_scans(1), 0)
        self.assertEqual(self.out.getvalue(), "")
        self.assertEqual(self.network.call_count, 5)
        self.assertEqual(self.sleep.call_count, 2)
        for call in self.network.call_args_list:
            self.assertEqual(call.args, ("sprite", PIN))

    def test_missing_reported_once_and_returned(self):
        base = replay()
        missing = Poll(base.entries[1:], [base.entries[0]], 1)
        self.pull.side_effect = [base, missing, deepcopy(missing), replay()]
        self.assertEqual(self.run_scans(4), 0)
        self.assertEqual(self.out.getvalue().count("UNVERIFIED"), 1)
        self.assertEqual(self.out.getvalue().count("RETURNED"), 1)

    def test_failed_read_suppresses_secret_and_stops_without_save(self):
        self.pull.side_effect = [replay(), SourceError(PIN + " untrusted \x1b[2J")]
        self.assertEqual(self.run_scans(3), 1)
        self.assertEqual(self.pull.call_count, 2)
        self.sleep.assert_called_once_with(45)
        self.assertEqual(self.agent.read()["checks"], 1)
        for secret in [PIN, "untrusted", "\x1b", "FunctionAuth"]:
            self.assertNotIn(secret, self.out.getvalue() + self.err.getvalue())

    def test_review_during_scan_wins(self):
        self.pull.return_value = replay()
        self.assertEqual(self.run_scans(1), 0)

        def other_review(*_):
            doc = self.agent.read()
            self.agent.act("review", doc["revision"], doc["items"][0]["key"])
            return replay(True)

        self.pull.side_effect = other_review
        self.assertEqual(self.run_scans(2), 1)
        self.assertTrue(self.agent.read()["items"][0]["reviewed"])
        self.assertIn("inbox changed", self.err.getvalue())
        self.assertEqual(self.out.getvalue(), "")

    def test_modified_archive_stops_before_polling(self):
        self.pull.return_value = replay()
        self.assertEqual(self.run_scans(1), 0)
        doc = self.agent.read()
        doc["archive"][0]["body"] = "altered"
        self.agent.save(doc, doc["revision"])
        self.assertEqual(self.run_scans(1), 1)
        self.assertEqual(self.pull.call_count, 1)
        self.assertEqual(self.agent.read()["archive"][0]["body"], "altered")

    def test_limits_and_interrupt_restore_alarm(self):
        for error, code in [(watch.WatchLimit(), 1), (KeyboardInterrupt(), 130)]:
            self.pull.side_effect = error
            self.assertEqual(self.run_scans(2), code)
            self.assertEqual(self.agent.read()["checks"], 0)
            self.clock.alarm.assert_called_with(0)
            self.clock.signal.assert_called_with(self.clock.SIGALRM, self.clock.signal.return_value)
        self.sleep.assert_not_called()
