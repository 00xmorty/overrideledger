#!/usr/bin/env python3
"""Fixture-based tests for overrideledger. No real Mac records are included."""

import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "overrideledger.py")
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, ROOT)

import overrideledger as ol  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)


class RecordParsing(unittest.TestCase):
    def test_suppressed_record_detected(self):
        res = run("--input", os.path.join(FIX, "records-with-suppression.plist"))
        self.assertEqual(res.returncode, ol.EXIT_SUPPRESSED, res.stderr)
        self.assertIn("MEASURED  " + ol.LIVEACT, res.stdout)
        self.assertIn("SUPPRESSED", res.stdout)
        self.assertIn("com.example.hiddenhelper = 0", res.stdout)
        self.assertIn("suppressed: 1", res.stdout)

    def test_all_active_exits_zero(self):
        res = run("--input", os.path.join(FIX, "records-all-active.plist"))
        self.assertEqual(res.returncode, ol.EXIT_OK, res.stderr)
        self.assertIn("[ACTIVE    ] com.example.windowmanager = 1", res.stdout)
        self.assertIn("suppressed: 0", res.stdout)

    def test_missing_key_is_not_measured(self):
        res = run("--input", os.path.join(FIX, "records-absent.plist"))
        self.assertEqual(res.returncode, ol.EXIT_NOT_MEASURED, res.stderr)
        self.assertIn("NOT_MEASURED", res.stdout)
        self.assertIn("key AppAuthorizationRecords absent", res.stdout)
        self.assertIn("absence is not evidence of no permission", res.stdout)
        # known clients are context, never a permission claim
        self.assertIn("com.apple.chronod", res.stdout)

    def test_json_shape(self):
        res = run("--input", os.path.join(FIX, "records-with-suppression.plist"), "--json")
        self.assertEqual(res.returncode, ol.EXIT_SUPPRESSED, res.stderr)
        snap = json.loads(res.stdout)
        self.assertEqual(snap["schema"], 1)
        self.assertEqual(snap["mode"], "offline-fixture")
        self.assertTrue(snap["liveactivities"]["measured"])
        self.assertEqual(snap["liveactivities"]["records"]["com.example.hiddenhelper"], 0)
        self.assertEqual(snap["liveactivities"]["last_authorization_event"], "2026-12-01T09:15:00Z")
        self.assertEqual(snap["liveactivities"]["known_clients"][0], "com.apple.controlcenter")
        self.assertFalse(snap["status_items"]["measured"])

    def test_unreadable_fixture_is_usage_error(self):
        res = run("--input", os.path.join(FIX, "does-not-exist.plist"))
        self.assertEqual(res.returncode, ol.EXIT_USAGE)
        self.assertIn("cannot read fixture", res.stderr)


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="overrideledger-test-")

    def test_save_and_diff(self):
        old = os.path.join(self.tmp, "old.json")
        new = os.path.join(self.tmp, "new.json")
        a = run("--input", os.path.join(FIX, "records-all-active.plist"), "--save", old)
        self.assertEqual(a.returncode, ol.EXIT_OK, a.stderr)
        b = run("--input", os.path.join(FIX, "records-with-suppression.plist"), "--save", new)
        self.assertEqual(b.returncode, ol.EXIT_SUPPRESSED, b.stderr)
        self.assertTrue(os.path.exists(old) and os.path.exists(new))

        diff = run("--diff", old, new)
        self.assertEqual(diff.returncode, ol.EXIT_OK, diff.stderr)
        self.assertIn("+ liveactivities.com.example.hiddenhelper = 0 (SUPPRESSED)", diff.stdout)

    def test_diff_rejects_foreign_json(self):
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w", encoding="utf-8") as handle:
            json.dump({"tool": "something-else"}, handle)
        res = run("--diff", bad, bad)
        self.assertEqual(res.returncode, ol.EXIT_USAGE)
        self.assertIn("not an overrideledger snapshot", res.stderr)


class Helpers(unittest.TestCase):
    def test_verdict_mapping(self):
        self.assertEqual(ol.verdict(0), "SUPPRESSED")
        self.assertEqual(ol.verdict(1), "ACTIVE")
        self.assertEqual(ol.verdict("weird"), "UNKNOWN")

    def test_status_item_keys(self):
        items, err = ol.status_items({
            "NSStatusItem Visible Item-0": False,
            "NSStatusItem VisibleCC Item-0": True,
            "Unrelated": 3,
        })
        self.assertIsNone(err)
        self.assertEqual(items, {"NSStatusItem Visible Item-0": False,
                                 "NSStatusItem VisibleCC Item-0": True})

    def test_status_items_absent(self):
        items, err = ol.status_items({"Unrelated": 3})
        self.assertIsNone(items)
        self.assertIn("no NSStatusItem keys", err)

    def test_export_domain_is_read_only(self):
        with open(TOOL, encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("defaults\", \"write", source)
        self.assertNotIn("subprocess.run([\"defaults\", \"write", source)
        self.assertNotIn("tccutil", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
