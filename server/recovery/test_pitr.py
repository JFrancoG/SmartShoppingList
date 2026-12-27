"""Small offline controls for the physical backup and WAL rehearsal."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from archive import Blocked, LIFETIME, publish
from ci_rehearsals import pitr_report
from pitr import stage, validate
from pitr_archive import Repository, SIZE, chain, check_root

FIRST = "000000010000000000000009"
LAST = "00000001000000000000000B"


class PointInTimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("vault_a", "vault_b", "keys", "control", "target"):
            (self.root / folder).mkdir(mode=0o700)
        publish(self.root / "control/system", b"12345")
        publish(self.root / "keys/recovery.key", os.urandom(32))
        self.repo = Repository(self.root)
        self.record = dict(first=FIRST, end=LAST, time=time.time(), major=18, segment_size=SIZE)

    def test_exact_segment_sequence_across_hex_boundary(self):
        self.assertEqual(validate(self.record), [FIRST, FIRST[:-1] + "A", LAST])

    def test_no_other_timeline_reverse_or_unbounded_range(self):
        for start, end in ((LAST, FIRST), ("00000002" + FIRST[8:], LAST),
                           (FIRST, LAST[:-2] + "FF"), ("../" + FIRST, LAST)):
            with self.subTest(start=start, end=end), self.assertRaises(Blocked):
                chain(start, end)

    def test_no_arbitrary_lab_or_destination(self):
        with self.assertRaises(Blocked):
            check_root(self.root)
        for directory, name in (("vault_a", "../base"), ("..", "base"), ("control", FIRST)):
            with self.assertRaisesRegex(Blocked, "unexpected archive path"):
                self.repo.save(name, b"example", (directory,))

    def test_retry_after_partial_publication_and_conflict(self):
        self.repo.save("base", b"original", ("vault_a",))
        first = (self.root / "vault_a/base").read_bytes()
        self.repo.save("base", b"original")
        self.assertEqual(first, (self.root / "vault_a/base").read_bytes())
        self.assertNotEqual(first, (self.root / "vault_b/base").read_bytes())
        with self.assertRaisesRegex(Blocked, "conflict"):
            self.repo.save("base", b"other")
        self.assertEqual(self.repo.read("vault_b", "base"), b"original")

    def test_foreign_system_or_wrong_key_is_rejected(self):
        self.repo.save("base", b"backup")
        for path in ("control/system", "keys/recovery.key"):
            original = (self.root / path).read_bytes()
            publish(self.root / path, os.urandom(32), replace=True)
            with self.assertRaisesRegex(Blocked, "authentication failed"):
                Repository(self.root).read("vault_b", "base")
            publish(self.root / path, original, replace=True)

    def test_receipt_authentication_and_truncation(self):
        self.repo.save("receipt", b"cut", ("control",))
        path = self.root / "control/receipt"
        sealed = path.read_bytes()
        for damaged in (sealed[:10], sealed[:-1]):
            publish(path, damaged, replace=True)
            with self.assertRaises(Blocked):
                self.repo.read("control", "receipt")

    def test_swapped_or_short_segment_is_rejected(self):
        self.repo.save(FIRST, b"short")
        with self.assertRaisesRegex(Blocked, "invalid WAL size"):
            self.repo.segment(FIRST)
        (self.root / "vault_b" / FIRST).rename(self.root / "vault_b" / LAST)
        with self.assertRaisesRegex(Blocked, "authentication failed"):
            self.repo.segment(LAST)

    def test_missing_tail_cannot_publish_partial_chain(self):
        repo = Mock()
        repo.segment.side_effect = [b"a", b"b", Blocked("missing archive object")]
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            stage(self.root, repo, self.record)
        self.assertEqual(list((self.root / "target").iterdir()), [])

    def test_incompatible_or_stale_receipt(self):
        for change in (dict(major=17), dict(segment_size=2 * SIZE),
                       dict(time=time.time() + 600), dict(time=time.time() - LIFETIME)):
            with self.subTest(change=change), self.assertRaises(Blocked):
                validate({**self.record, **change})

    def test_ci_needs_both_timings_and_complete_volume(self):
        report = dict(segments=3, wal_bytes=3 * SIZE, base_bytes=100, backup_s=1, archive_age_s=2,
                      stage_s=1, latest_s=1, earlier_s=1, loss_to_verified_s=3)
        line = "PITR " + json.dumps(report)
        self.assertEqual(pitr_report(line), line)
        for invalid in ("", line + "\n" + line, "PITR {}", "PITR " + json.dumps(dict(report, wal_bytes=1)),
                        "PITR " + json.dumps(dict(report, latest_s=0)),
                        "PITR " + json.dumps(dict(report, loss_to_verified_s=1)),
                        "PITR " + json.dumps(dict(report, earlier_s=float("nan")))):
            with self.assertRaises(RuntimeError):
                pitr_report(invalid)
