"""Small private vaults for the immutable cut and the append-only WAL suffix."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from archive import Blocked, publish
from live_rotation import checked_suffix, exclusive, frontier, tail
from pitr_archive import Repository, append_live
from test_wal_rotation import segment
from wal_rotation import Plan, inspect, remove_prefix


class LiveRotationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("vault_a", "vault_b", "control", "keys"):
            (self.root / folder).mkdir(mode=0o700)
        publish(self.root / "control/system", b"42")
        publish(self.root / "keys/recovery.key", os.urandom(32))
        self.repo = Repository(self.root)
        self.receipt = json.dumps(dict(records=[dict(end=segment(10))])).encode()
        self.repo.save("receipt", self.receipt, ("control",))
        self.payload = b"live segment"
        for module in ("pitr_archive", "wal_rotation"):
            self.enterContext(patch(module + ".SIZE", len(self.payload)))

    def test_only_exact_contiguous_frontier_after_cut(self):
        self.assertEqual(frontier(self.receipt, segment(14), 4), [segment(i) for i in range(11, 15)])
        for end, count in ((10, 0), (12, 1), (12, 3), (15, 5)):
            with self.assertRaises(Blocked):
                frontier(self.receipt, segment(end), count)

    def test_retries_cannot_recreate_superseded_data(self):
        for name in (segment(1), segment(10), "base." + segment(10), segment(10) + ".00000028.backup",
                     "00000002000000000000000B", segment(15)):
            with self.assertRaises(Blocked):
                append_live(self.repo, name, self.payload)
        self.assertEqual(list((self.root / "vault_a").iterdir()), [])

    def test_second_archive_needs_prior_proof(self):
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            append_live(self.repo, segment(12), self.payload)
        self.assertFalse(self.repo.path("vault_b", segment(12)).exists())

    def test_partial_delivery_resumes_without_replacing_first_copy(self):
        name = segment(11)
        self.repo.save(name, self.payload, ("vault_a",))
        original = self.repo.path("vault_a", name).read_bytes()
        append_live(self.repo, name, self.payload)
        append_live(self.repo, name, self.payload)
        self.assertEqual(self.repo.path("vault_a", name).read_bytes(), original)
        self.assertEqual(self.repo.segment(name), self.payload)
        self.assertEqual(tail(self.repo, self.receipt, name, 1), {name: hashlib.sha256(self.payload).hexdigest()})

    def test_conflicting_retry_cannot_create_new_evidence(self):
        append_live(self.repo, segment(11), self.payload)
        with self.assertRaisesRegex(Blocked, "different live retry"):
            append_live(self.repo, segment(11), bytes(len(self.payload)))
        self.assertEqual(self.repo.segment(segment(11)), self.payload)

    def test_proof_cannot_move_to_another_catalog(self):
        append_live(self.repo, segment(11), self.payload)
        other = json.dumps(dict(records=[dict(end=segment(10))], changed=True)).encode()
        with self.assertRaisesRegex(Blocked, "wrong WAL proof"):
            tail(self.repo, other, segment(11), 1)

    def test_identical_replacement_in_both_vaults_does_not_match_sealed_proof(self):
        name = segment(11)
        append_live(self.repo, name, self.payload)
        for folder in ("vault_a", "vault_b"):
            self.repo.path(folder, name).unlink()
        self.repo.save(name, bytes(len(self.payload)))
        with self.assertRaisesRegex(Blocked, "wrong WAL proof"):
            tail(self.repo, self.receipt, name, 1)

    def test_missing_vault_or_unlisted_file_blocks_release(self):
        name = segment(11)
        append_live(self.repo, name, self.payload)
        pins = tail(self.repo, self.receipt, name, 1)
        self.repo.save(segment(12), self.payload, ("vault_a",))
        with self.assertRaisesRegex(Blocked, "inventory"):
            inspect(self.repo, {name}, pins=pins)
        self.repo.path("vault_a", segment(12)).unlink()
        self.repo.path("vault_a", name).unlink()
        with self.assertRaisesRegex(Blocked, "inventory"):
            inspect(self.repo, {name}, pins=pins)

    def test_archive_failure_or_backlog_blocks_cleanup(self):
        db = Mock()
        for result in ((segment(11), False), (None, True)):
            db.execute.return_value.fetchone.return_value = result
            with self.assertRaisesRegex(Blocked, "not caught up"):
                checked_suffix(self.repo, self.receipt, {}, 1, db)

    def test_second_cleaner_cannot_enter_and_archiver_has_a_separate_lock(self):
        path = self.repo.path("control", "receipt")
        with exclusive(path, "busy"):
            with self.assertRaisesRegex(Blocked, "busy"), exclusive(path, "busy"):
                self.fail("overlapping cleaners")
            append_live(self.repo, segment(11), self.payload)
        with exclusive(path, "busy"):
            self.assertEqual(self.repo.segment(segment(11)), self.payload)

    def test_overlapping_plan_refused_before_unlink(self):
        name = segment(10)
        self.repo.save(name, self.payload)
        plan = Plan(frozenset([name]), frozenset([name]), ())
        with self.assertRaisesRegex(Blocked, "unsafe retirement"):
            remove_prefix(self.repo, "vault_a", plan)
        self.assertEqual(self.repo.read("vault_a", name), self.payload)

    def test_concurrent_append_survives_prefix_removal(self):
        plan = Plan(frozenset([segment(10)]), frozenset([segment(1), segment(2)]), ())
        for name in plan.keep | plan.retire:
            self.repo.save(name, self.payload)
        remove_prefix(self.repo, "vault_a", plan,
                      after_unlink=lambda: append_live(self.repo, segment(11), self.payload))
        remove_prefix(self.repo, "vault_b", plan)
        inspect(self.repo, {segment(10), segment(11)})
