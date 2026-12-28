"""Small encrypted fixtures for live backup publication, identity and recovery boundaries."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from archive import Blocked, LIFETIME, publish
from live_backups import additions, candidate
from pitr_archive import Repository, SIZE, append_live, history, tail_proof
from test_wal_rotation import segment


class LiveBackupTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, SL_LIVE_BACKUPS="1"))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("vault_a", "vault_b", "control", "keys"):
            (root / folder).mkdir(mode=0o700)
        publish(root / "control/system", b"42")
        publish(root / "keys/recovery.key", os.urandom(32))
        self.repo = Repository(root)
        self.cut = segment(10)
        self.receipt = json.dumps(dict(records=[dict(end=self.cut)])).encode()
        self.repo.save("receipt", self.receipt, ("control",))
        self.name = segment(12) + ".00000028.backup"
        self.data = b"""START WAL LOCATION: 0/C000028 (file 00000001000000000000000C)
STOP WAL LOCATION: 0/D000120 (file 00000001000000000000000D)
LABEL: sl54as-1
START TIMELINE: 1
STOP TIMELINE: 1
"""
        self.repo.save("request.1", tail_proof(self.receipt, self.cut, b"LABEL: sl54as-1"), ("control",))

    def stage(self, **changes):
        append_live(self.repo, self.name, self.data)
        self.repo.save("deletions.3", b"deletions", ("control",))
        base = "base." + segment(12)
        row = dict(first=segment(12), end=segment(13), early_lsn="0/C000028", base=base, history=self.name,
                   pins={base: "base-digest", self.name: hashlib.sha256(self.data).hexdigest()},
                   time=int(time.time()), major=18, segment_size=SIZE,
                   catalog=hashlib.sha256(self.receipt).hexdigest(), confirmed=hashlib.sha256(b"deletions").hexdigest())
        row.update(changes)
        raw = json.dumps(row).encode()
        self.repo.save("candidate.1", raw, ("control",))
        return hashlib.sha256(raw).digest()

    def test_end_lsn_on_boundary_belongs_to_previous_segment(self):
        data = self.data.replace(b"D000120", b"E000000")
        self.assertEqual(history(self.name, data, 1, self.cut), (segment(12), segment(13), "0/C000028", "0/E000000"))

    def test_reject_retired_or_overlapping_backup(self):
        with self.assertRaisesRegex(Blocked, "wrong backup boundary"):
            history(self.name, self.data, 1, segment(12))

    def test_history_cannot_rename_a_different_wal_range(self):
        for name in (segment(11) + ".00000028.backup", segment(12) + ".00000029.backup"):
            with self.assertRaisesRegex(Blocked, "wrong backup boundary"):
                history(name, self.data, 1, self.cut)

    def test_ambiguous_or_foreign_history_never_reaches_a_vault(self):
        for data in (self.data + b"STOP TIMELINE: 2\n", self.data + self.data,
                     self.data.replace(b"D000120", b"C000120"), self.data.replace(b"sl54as", b"other")):
            with self.assertRaises(Blocked):
                append_live(self.repo, self.name, data)
        self.assertFalse(self.repo.path("vault_a", self.name).exists())

    def test_only_requested_history_for_this_cut_can_publish(self):
        self.repo.path("control", "request.1").unlink()
        self.repo.save("request.1", tail_proof(b"other", self.cut, b"LABEL: sl54as-1"), ("control",))
        with self.assertRaisesRegex(Blocked, "unrequested backup"):
            append_live(self.repo, self.name, self.data)

    def test_history_retry_repairs_only_missing_copy(self):
        append_live(self.repo, self.name, self.data)
        original = self.repo.path("vault_a", self.name).read_bytes()
        self.repo.path("vault_b", self.name).unlink()
        append_live(self.repo, self.name, self.data)
        self.assertEqual(self.repo.read("vault_b", self.name), self.data)
        self.assertEqual(self.repo.path("vault_a", self.name).read_bytes(), original)

    def test_second_history_cannot_replace_the_first_for_the_same_slot(self):
        append_live(self.repo, self.name, self.data)
        other = self.name.replace("28.backup", "29.backup")
        with self.assertRaisesRegex(Blocked, "archive object conflict"):
            append_live(self.repo, other, self.data.replace(b"C000028", b"C000029"))
        self.assertFalse(self.repo.path("vault_a", other).exists())

    def test_unfinished_first_delivery_blocks_second_history(self):
        self.stage()
        self.repo.save("complete.1", b"wrong", ("control",))
        with self.assertRaisesRegex(Blocked, "unfinished first backup"):
            append_live(self.repo, self.name, self.data.replace(b"sl54as-1", b"sl54as-2"))

    def test_candidate_cannot_move_to_another_deletion_frontier(self):
        self.stage(confirmed="different")
        with self.assertRaisesRegex(Blocked, "different backup cut"):
            candidate(self.repo, self.receipt, 1, self.cut)

    def test_candidate_cannot_rename_an_old_base(self):
        self.stage(base="base." + self.cut)
        with self.assertRaisesRegex(Blocked, "different backup history"):
            candidate(self.repo, self.receipt, 1, self.cut)

    def test_expired_candidate_cannot_be_renewed_by_retry(self):
        self.stage(time=int(time.time()) - LIFETIME)
        with self.assertRaisesRegex(Blocked, "expired recovery set"):
            candidate(self.repo, self.receipt, 1, self.cut)

    def test_partial_delivery_cannot_be_counted_as_published(self):
        self.stage()
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            additions(self.repo, self.receipt, segment(13), 2)

    def test_seal_cannot_be_reused_for_another_candidate(self):
        self.stage()
        self.repo.save("complete.1", b"wrong", ("control",))
        with self.assertRaisesRegex(Blocked, "different published backup"):
            additions(self.repo, self.receipt, segment(13), 2)

    def test_complete_base_needs_its_own_archived_end(self):
        self.repo.save("complete.1", self.stage(), ("control",))
        with self.assertRaisesRegex(Blocked, "unexpected backup frontier"):
            additions(self.repo, self.receipt, segment(12), 2)
