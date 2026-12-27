"""One real PostgreSQL fork is exercised by CI. These cases isolate its safety boundaries."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from archive import Blocked, publish
from ci_rehearsals import promotion_report
from pitr_archive import Repository, SIZE
from promotion_archive import (HISTORY, PromotionRepository, archive_child, attestation, dependencies,
                               history_fork, stage, verify)
from vault import VAULTS
from wal_rotation import CUT, classify


def segment(timeline, number):
    return f"{timeline:08X}00000000{number:08X}"


HISTORY_DATA = b"1\t0/8000138\tno recovery target specified\n"
RECORD = dict(first=segment(1, 2), end=segment(1, 7), child_end=segment(2, 9), early_lsn="0/30000B0",
              ack="0/8000138", fork="0/8000138", late_lsn="0/9000230")


class PromotionArchiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in (*VAULTS, "keys", "control", "target"):
            (self.root / folder).mkdir(mode=0o700)
        publish(self.root / "control/system", b"12345")
        publish(self.root / "keys/recovery.key", os.urandom(32))
        self.repo = PromotionRepository(self.root)
        self.repo.save("promotion", attestation(RECORD), ("control",))
        self.wal = self.root / "target/db/pg_wal"
        self.wal.mkdir(parents=True, mode=0o700)

    def test_child_carries_the_unfinished_parent_segment(self):
        parent, child = dependencies(RECORD, HISTORY_DATA)
        self.assertEqual(parent, [segment(1, n) for n in range(2, 8)])
        self.assertEqual(child, [segment(2, 8), segment(2, 9)])
        self.assertNotIn(segment(1, 8), parent)

    def test_single_parent_and_matching_fork_only(self):
        for history in (b"", HISTORY_DATA * 2, b"2\t0/8000138\tother\n", b"1 0/7000018 other\n",
                        b"1 1/8000138 other\n", b"1 0/8000138\n"):
            with self.subTest(history=history), self.assertRaises(Blocked):
                dependencies(RECORD, history)

    def test_timeline_range_and_replay_positions(self):
        for field, value in (("end", segment(1, 6)), ("first", segment(2, 2)),
                             ("child_end", segment(1, 9)), ("child_end", segment(2, 8)),
                             ("child_end", segment(2, 24)), ("early_lsn", "0/100"),
                             ("ack", "0/8000139"), ("ack", "0/7000010"), ("late_lsn", "0/8000140"),
                             ("late_lsn", "0/A000001"), ("late_lsn", "bad")):
            with self.subTest(field=field), self.assertRaises(Blocked):
                dependencies(RECORD | {field: value}, HISTORY_DATA)

    def test_legacy_archive_and_rotation_do_not_accept_new_lineage(self):
        with self.assertRaisesRegex(Blocked, "multi-timeline"):
            classify(RECORD, CUT)
        legacy = Repository(self.root)
        for name in (HISTORY, segment(2, 8), segment(1, 8) + ".partial"):
            with self.assertRaisesRegex(Blocked, "unexpected archive path"):
                legacy.path("vault_b", name)

    def test_only_exact_history_can_be_published(self):
        publish(self.wal / HISTORY, b"1 0/8000130 wrong\n")
        with self.assertRaisesRegex(Blocked, "branch point"):
            archive_child(self.root, HISTORY)
        publish(self.wal / HISTORY, HISTORY_DATA, replace=True)
        archive_child(self.root, HISTORY)
        for vault in VAULTS:
            self.assertEqual(history_fork(self.repo.read(vault, HISTORY)), RECORD["fork"])

    def test_source_must_be_gone_and_promotion_authenticated(self):
        (self.root / "source").mkdir()
        with self.assertRaisesRegex(Blocked, "old publisher"):
            archive_child(self.root, HISTORY)
        (self.root / "source").rmdir()
        publish(self.root / "control/promotion", os.urandom(64), replace=True)
        with self.assertRaisesRegex(Blocked, "authentication"):
            archive_child(self.root, HISTORY)

    def test_no_extra_timeline_paths_or_partial_as_complete_wal(self):
        for name in ("../base", "00000003.history", segment(3, 8), segment(1, 8),
                     segment(2, 7), segment(2, 24), segment(1, 7) + ".partial"):
            with self.subTest(name=name), self.assertRaises(Blocked):
                archive_child(self.root, name)
        publish(self.wal / segment(2, 8), b"short")
        with self.assertRaisesRegex(Blocked, "size"):
            archive_child(self.root, segment(2, 8))

    def test_parent_retry_never_creates_or_overwrites_a_copy(self):
        name = segment(1, 6)
        payload = os.urandom(SIZE)
        publish(self.wal / name, payload)
        self.repo.save(name, payload, ("vault_a",))
        with self.assertRaisesRegex(Blocked, "missing"):
            archive_child(self.root, name)
        self.assertFalse(self.repo.path("vault_b", name).exists())
        self.repo.save(name, payload, ("vault_b",))
        archive_child(self.root, name)
        publish(self.wal / name, os.urandom(SIZE), replace=True)
        with self.assertRaisesRegex(Blocked, "conflict"):
            archive_child(self.root, name)
        self.assertTrue(all(self.repo.read(d, name) == payload for d in VAULTS))

    def test_receipt_must_match_independent_promotion_record(self):
        with self.assertRaisesRegex(Blocked, "unconfirmed"):
            verify(self.repo, RECORD | {"ack": "0/8000130"})

    def test_unexpected_branch_or_unacknowledged_tail_aborts_restore(self):
        self.repo.save(HISTORY, HISTORY_DATA)
        for name in ("00000003.history", segment(2, 10), segment(1, 8)):
            path = self.root / "vault_b" / name
            publish(path, b"unexpected")
            with self.assertRaisesRegex(Blocked, "archive branch"):
                stage(self.root, self.repo, RECORD)
            path.unlink()

    def test_gap_cannot_publish_staging_directory(self):
        self.repo.save(HISTORY, HISTORY_DATA)
        self.repo.save("base", b"base")
        with self.assertRaisesRegex(Blocked, "missing"):
            stage(self.root, self.repo, RECORD)
        self.assertFalse((self.root / "target/wal").exists())

    def test_divergence_between_vaults_blocks_coverage(self):
        self.repo.save(HISTORY, HISTORY_DATA)
        self.repo.save("base", b"one", ("vault_a",))
        self.repo.save("base", b"two", ("vault_b",))
        with self.assertRaisesRegex(Blocked, "different archive contents"):
            verify(self.repo, RECORD)

    def test_ci_requires_counts_and_timings_from_both_branches(self):
        def report(**changes):
            row = dict(parent_segments=6, child_segments=2, wal_bytes=8 * SIZE, base_bytes=1000, history_bytes=69,
                       promotion_s=1, loss_to_verified_s=4, latest_s=2, earlier_s=1)
            return "PROMOTION " + json.dumps(row | changes)

        self.assertEqual(promotion_report(report()), report())
        for line in ("", report() + "\n" + report(), report(parent_segments=0), report(child_segments=True),
                     report(child_segments=1, wal_bytes=7 * SIZE), report(wal_bytes=1), report(history_bytes=0),
                     report(earlier_s=float("nan")), report(latest_s=5), report(promotion_s=0)):
            with self.subTest(line=line), self.assertRaises(RuntimeError):
                promotion_report(line)
