"""Small independent fixtures for a failed transfer and the new timeline's backup proofs."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import time
import unittest

from archive import Blocked, LIFETIME, publish
from interrupted_backup import replacement_pins
from live_backups import unpack
from pitr_archive import SIZE
from promotion_archive import PromotionRepository, archive_child, attestation, replacement_history
from test_promotion_archive import RECORD, segment
from vault import VAULTS


DATA = b"""START WAL LOCATION: 0/A000028 (file 00000002000000000000000A)
STOP WAL LOCATION: 0/B000000 (file 00000002000000000000000A)
LABEL: sl54au-replacement
START TIMELINE: 2
STOP TIMELINE: 2
"""
FIRST = segment(2, 10)
NAME = FIRST + ".00000028.backup"
BASE = "base." + FIRST


def sha(data):
    return hashlib.sha256(data).hexdigest()


class InterruptedBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in (*VAULTS, "control", "keys", "target/db/pg_wal"):
            (self.root / folder).mkdir(mode=0o700, parents=True)
        publish(self.root / "control/system", b"42")
        publish(self.root / "keys/recovery.key", os.urandom(32))
        self.repo = PromotionRepository(self.root)
        self.repo.save("promotion", attestation(RECORD), ("control",))
        self.repo.save("rotation", b"original decision", ("control",))
        self.cut = b"original decision" + attestation(RECORD)
        self.request = json.dumps([self.cut.hex(), segment(2, 9)]).encode()
        self.wal = self.root / "target/db/pg_wal"
        publish(self.wal / NAME, DATA)
        self.child = [segment(2, i) for i in range(8, 12)]

    def start(self):
        self.repo.save("restart", self.request, ("control",))
        archive_child(self.root, NAME, live=True, replacement=True)

    def complete(self):
        self.start()
        self.repo.save(BASE, b"promoted")
        row = dict(first=FIRST, end=FIRST, base=BASE, early_lsn="0/A000028", history=NAME,
                   time=int(time.time()), major=18, segment_size=SIZE, pins={NAME: sha(DATA), BASE: sha(b"promoted")})
        proof = [sha(self.request + json.dumps(row, sort_keys=True).encode()), BASE, sha(b"promoted")]
        self.repo.save("replacement", json.dumps(proof).encode(), ("control",))
        return dict(child_end=segment(2, 11), replacement=row)

    def test_partial_tar_and_complete_tar_without_manifest_are_not_backups(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            label = tarfile.TarInfo("backup_label")
            label.size = 128
            archive.addfile(label, io.BytesIO(bytes(128)))
        for data in (stream.getvalue()[:535], stream.getvalue()):
            with self.subTest(size=len(data)), tempfile.TemporaryDirectory() as folder:
                with self.assertRaisesRegex(Blocked, "incomplete physical backup"):
                    unpack(data, Path(folder))

    def test_original_promotion_drill_still_rejects_backup_history(self):
        with self.assertRaisesRegex(Blocked, "unexpected live backup"):
            archive_child(self.root, NAME, live=True)
        self.assertFalse(any(self.repo.path(folder, NAME).exists() for folder in VAULTS))

    def test_unrequested_backup_cannot_publish(self):
        with self.assertRaisesRegex(Blocked, "missing archive object"):
            archive_child(self.root, NAME, live=True, replacement=True)
        self.assertFalse(self.repo.path("control", "replacement-history").exists())

    def test_another_rotation_cannot_authorize_history(self):
        self.request = json.dumps(["different", segment(2, 9)]).encode()
        with self.assertRaisesRegex(Blocked, "wrong replacement request"):
            self.start()

    def test_old_label_and_mixed_timelines_are_rejected(self):
        for data in (DATA.replace(b"sl54au-replacement", b"sl54au-source"),
                     DATA.replace(b"STOP TIMELINE: 2", b"STOP TIMELINE: 1"),
                     DATA.replace(b"00000002", b"00000001")):
            with self.subTest(data=data), self.assertRaises(Blocked):
                replacement_history(NAME, data, segment(2, 9))

    def test_history_must_follow_verified_child_frontier(self):
        for previous in (FIRST, segment(2, 11), segment(1, 9)):
            with self.subTest(previous=previous), self.assertRaises(Blocked):
                replacement_history(NAME, DATA, previous)

    def test_retry_repairs_missing_history_without_replacing_other_vault(self):
        self.start()
        original = self.repo.path("vault_b", NAME).read_bytes()
        self.repo.path("vault_a", NAME).unlink()
        archive_child(self.root, NAME, live=True, replacement=True)
        self.assertEqual(self.repo.read("vault_a", NAME), DATA)
        self.assertEqual(self.repo.path("vault_b", NAME).read_bytes(), original)

    def test_second_transfer_cannot_reuse_same_request(self):
        self.start()
        other = FIRST + ".00000048.backup"
        publish(self.wal / other, DATA.replace(b"A000028", b"A000048"))
        with self.assertRaisesRegex(Blocked, "archive object conflict"):
            archive_child(self.root, other, live=True, replacement=True)
        self.assertFalse(self.repo.path("vault_a", other).exists())

    def test_new_base_and_history_are_both_pinned(self):
        pins = replacement_pins(self.repo, self.cut, self.complete(), self.child)
        self.assertEqual(pins, {BASE: sha(b"promoted"), NAME: sha(DATA)})

    def test_post_backup_wal_required(self):
        record = self.complete()
        record["child_end"] = FIRST
        with self.assertRaisesRegex(Blocked, "incomplete replacement coverage"):
            replacement_pins(self.repo, self.cut, record, self.child)

    def test_expired_or_foreign_base_is_rejected(self):
        record = self.complete()
        for key, value in (("time", time.time() - LIFETIME), ("major", 17), ("segment_size", SIZE // 2)):
            row = record["replacement"] | {key: value}
            with self.subTest(key=key), self.assertRaisesRegex(Blocked, "expired or incompatible"):
                replacement_pins(self.repo, self.cut, record | {"replacement": row}, self.child)

    def test_original_generation_cannot_stand_in_for_replacement(self):
        record = self.complete()
        record["replacement"]["base"] = "base." + segment(1, 2)
        with self.assertRaisesRegex(Blocked, "different replacement range"):
            replacement_pins(self.repo, self.cut, record, self.child)

    def test_changed_candidate_in_both_vaults_cannot_reuse_completion_proof(self):
        record = self.complete()
        for folder in VAULTS:
            self.repo.path(folder, BASE).unlink()
        self.repo.save(BASE, b"partial")
        record["replacement"]["pins"][BASE] = sha(b"partial")
        with self.assertRaisesRegex(Blocked, "wrong replacement proof"):
            replacement_pins(self.repo, self.cut, record, self.child)

    def test_one_vault_recovery_needs_both_proofs(self):
        record = self.complete()
        shutil.rmtree(self.root / "vault_a")
        for key in ("proof." + NAME, "replacement"):
            path = self.repo.path("control", key)
            saved = path.read_bytes()
            path.unlink()
            with self.subTest(key=key), self.assertRaisesRegex(Blocked, "missing archive object"):
                replacement_pins(self.repo, self.cut, record, self.child)
            publish(path, saved)
