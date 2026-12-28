"""Consistency of the two redacted run records, checked offline."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import hashlib
import json
import re

from patchmas import labels, server

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'patchmas' / 'static'


class CapturedEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (STATIC / 'run.json').read_text(encoding='utf8')
        cls.initial = json.loads(cls.raw)
        cls.second = json.loads((ROOT / 'docs' / 'sprite-check.json').read_bytes())
        cls.rows = {r['repo']+'@'+r['tag']: r for r in labels.verify(labels.catalog())}

    def test_browser_uses_the_expected_receipt(self):
        script = (STATIC / 'run.js').read_text(encoding='utf8')
        pin, = re.findall(r"const expected='([a-f0-9]{64})'", script)
        self.assertEqual(hashlib.sha256(self.raw.encode()).hexdigest(), pin)
        self.assertEqual(self.initial['source']['connector'], 'GitHub')
        self.assertEqual(self.initial['connector_check']['http_200'], 6)

    def test_six_unique_notes_match_archive_by_publication_and_digest(self):
        records = self.initial['releases']
        self.assertCountEqual((r['repo']+'@'+r['tag'] for r in records), self.rows.keys())
        for release in records:
            saved = self.rows[release['repo']+'@'+release['tag']]
            self.assertEqual((release['published'], release['notes_sha256']),
                             (saved['published'], saved['digest']))

    def test_both_scans_retained_the_same_decision(self):
        self.assertEqual(self.initial['review']['tag'], self.second['reviewed_public_tag'])
        self.assertTrue(self.initial['review']['retained'])
        self.assertTrue(self.second['review_survived_restart_and_rescan'])
        for first, second in [(self.initial['scans'][0], self.initial['scans'][1]),
                              (self.second['first_scan'], self.second['second_scan'])]:
            self.assertEqual((first['new'], second['unchanged'], second['new']), (6, 6, 0))
            self.assertLess(first['at'], second['at'])
        self.assertEqual(self.second['offline_audit']['verified_snapshots'], 6)
        self.assertEqual(self.second['second_scan']['reopened'], 0)
        self.assertEqual(self.second['request_counts'], [6, 6])

    def test_file_rules_recover_the_quiet_release(self):
        entries = self.second['file_evidence']
        self.assertCountEqual((r['release'] for r in entries), self.rows)
        for record in entries:
            row = self.rows[record['release']]
            self.assertEqual(record['files'], len(row['metadata']['files']))
            self.assertEqual(record['note_status'], row['observed_status'])
            self.assertEqual(record['floor'], labels.floor(row['metadata']))
            self.assertEqual(record['state'], labels.evaluate(row['metadata'], '3.9')['state'])
        recovered = [r['release'] for r in entries if
                     r['combined_status'] == 'urgent' and r['note_status'] == 'quiet']
        self.assertEqual(recovered, ['pallets/click@8.5.1'])

    def test_preview_recomputes_both_columns(self):
        self.assertEqual([r['python'] for r in self.second['comparisons']], ['3.9', '3.10'])
        for column in self.second['comparisons']:
            states = {k: labels.evaluate(r['metadata'], column['python'])['state']
                      for k, r in self.rows.items()}
            self.assertEqual(column['hold'], list(states.values()).count('hold'))
            self.assertCountEqual(column['versions_below_min'], [k for k in states if states[k]=='below'])
            self.assertEqual(column['below'], len(column['versions_below_min']))
        self.assertEqual(self.second['runtime_after_preview'], '3.9')

    def test_live_switch_cannot_be_abbreviated(self):
        with patch('patchmas.server.Agent') as agent, redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                server.main(['--once','--source','sprite','--approved'])
            self.assertEqual(error.exception.code, 2)
            agent.assert_not_called()
