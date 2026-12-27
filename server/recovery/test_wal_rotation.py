"""Small encrypted fixtures and synthetic retention clocks, without a running database."""
import json
import os
from pathlib import Path
import shutil
import unittest
import uuid
from unittest.mock import patch

from archive import Blocked, DAY, LIFETIME, publish
from ci_rehearsals import rotation_report
from pitr_archive import Repository, SIZE
from vault import VAULTS
from wal_rotation import CUT, MAX_AGE, classify, replacement_proof, retire


def segment(n):
    return f"0000000100000000{n:08X}"


def generation(first, age):
    return dict(first=segment(first), end=segment(first + 2), major=18, segment_size=SIZE,
                base="base." + segment(first), history=segment(first) + ".00000028.backup",
                created=CUT - age, original=CUT - age)


class RotationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [generation(2, LIFETIME), generation(5, DAY), generation(8, 1)]
        self.index = dict(start=segment(1), records=self.rows)
        self.plan = classify(self.index, CUT)

    def test_exact_boundary_and_shared_suffix(self):
        before = classify(self.index, CUT - 1)
        self.assertFalse(before.retire)
        self.assertEqual(self.plan.retire, {self.rows[0]["base"], self.rows[0]["history"],
                                            *(segment(i) for i in range(1, 5))})
        self.assertEqual(len(self.plan.keep), 10)
        self.assertTrue({segment(i) for i in range(5, 11)} <= self.plan.keep)
        self.assertEqual(self.plan.keep | self.plan.retire, before.keep)

    def test_original_event_deadline_can_precede_backup_expiry(self):
        self.rows[0].update(created=CUT - 2 * DAY, original=CUT - MAX_AGE)
        self.assertFalse(classify(self.index, CUT - 1).retire)
        self.assertEqual(classify(self.index, CUT), self.plan)

    def test_expired_data_inside_live_chain_is_not_silently_removed(self):
        self.rows[2]["original"] = CUT - MAX_AGE
        with self.assertRaisesRegex(Blocked, "live chain"):
            classify(self.index, CUT)

    def test_no_deletion_of_last_copy(self):
        with self.assertRaisesRegex(Blocked, "no live"):
            classify(self.index, CUT + LIFETIME)

    def test_invalid_clocks(self):
        for key, value in (("original", False), ("original", CUT), ("created", CUT + 1), ("created", 0)):
            with self.subTest(key=key, value=value), patch.dict(self.rows[1], {key: value}):
                with self.assertRaisesRegex(Blocked, "clock"):
                    classify(self.index, CUT)

    def test_unordered_mixed_or_unsafe_generations(self):
        for key, value in (("first", segment(2)), ("base", "../base"), ("major", 17),
                           ("history", self.rows[0]["history"]), ("end", segment(9)),
                           ("first", "00000002" + segment(5)[8:])):
            with self.subTest(key=key), patch.dict(self.rows[1], {key: value}):
                with self.assertRaises(Blocked):
                    classify(self.index, CUT)

    def lab(self, *, proof=True):
        self.root = Path("/tmp") / f"sl54a.{uuid.uuid4().hex}"
        self.root.mkdir(mode=0o700)
        self.addCleanup(shutil.rmtree, self.root)
        for folder in (*VAULTS, "control", "keys"):
            (self.root / folder).mkdir(mode=0o700)
        publish(self.root / "control/system", b"12345")
        publish(self.root / "keys/recovery.key", os.urandom(32))
        self.repo = Repository(self.root)
        # Keep the actual encryption, filesystem and strict naming. Scale only the in-memory payload.
        self.enterContext(patch("wal_rotation.SIZE", 32))
        for row in self.rows:
            row["segment_size"] = 32
        self.receipt = json.dumps(self.index).encode()
        self.repo.save("receipt", self.receipt, ("control",))
        if proof:
            self.proof(self.rows[1]["base"])
        for name in self.plan.retire | self.plan.keep:
            self.repo.save(name, os.urandom(32))

    def proof(self, base):
        self.repo.save("successor", replacement_proof(self.receipt, base, self.rows[-1]["end"]), ("control",))

    def intact(self):
        for vault in VAULTS:
            self.assertTrue(all(self.repo.path(vault, n).exists() for n in self.plan.retire))
        self.assertFalse(self.repo.path("control", "rotation").exists())

    def test_missing_or_unrelated_restore_proof(self):
        self.lab(proof=False)
        with self.assertRaisesRegex(Blocked, "missing"):
            retire(self.repo, CUT)
        self.proof(self.rows[0]["base"])
        with self.assertRaisesRegex(Blocked, "replacement"):
            retire(self.repo, CUT)
        self.intact()

    def test_late_removal_fails_retention_even_after_verified_cleanup(self):
        self.rows[0]["original"] = CUT - MAX_AGE
        self.lab()
        with self.assertRaisesRegex(Blocked, "late archive removal"):
            retire(self.repo, CUT + 1)
        for vault in VAULTS:
            self.assertEqual({p.name for p in (self.root / vault).iterdir()}, self.plan.keep)

    def test_publisher_still_present(self):
        self.lab()
        (self.root / "source").mkdir()
        with self.assertRaisesRegex(Blocked, "publisher"):
            retire(self.repo, CUT)
        self.intact()

    def test_unknown_file_and_alias_abort_both_vaults(self):
        self.lab()
        path = self.repo.path("vault_b", segment(6))
        other = self.root / "unrelated"
        path.rename(other)
        path.symlink_to(other)
        with self.assertRaisesRegex(Blocked, "unsafe"):
            retire(self.repo, CUT)
        path.unlink()
        os.link(other, path)
        with self.assertRaisesRegex(Blocked, "aliased"):
            retire(self.repo, CUT)
        other.unlink()
        publish(self.root / "vault_b/unknown", b"unknown")
        with self.assertRaisesRegex(Blocked, "inventory"):
            retire(self.repo, CUT)
        self.intact()

    def test_corruption_and_different_authenticated_payloads(self):
        self.lab()
        name = self.rows[-1]["base"]
        path = self.repo.path("vault_b", name)
        path.write_bytes(os.urandom(60))
        with self.assertRaisesRegex(Blocked, "authentication"):
            retire(self.repo, CUT)
        path.unlink()
        self.repo.save(name, b"other", ("vault_b",))
        with self.assertRaisesRegex(Blocked, "different"):
            retire(self.repo, CUT)
        self.intact()

    def test_missing_candidate_without_intent_is_not_a_retry(self):
        self.lab()
        self.repo.path("vault_a", segment(1)).unlink()
        with self.assertRaisesRegex(Blocked, "inventory"):
            retire(self.repo, CUT)
        self.assertFalse(self.repo.path("control", "rotation").exists())
        self.assertTrue(self.repo.path("vault_b", segment(1)).exists())

    def test_interruption_inside_one_vault_and_missing_required_file_on_retry(self):
        self.lab()
        original = Path.unlink

        def stop(path, *args, **kwargs):
            if path.name == segment(2):
                raise InterruptedError
            return original(path, *args, **kwargs)

        with patch.object(Path, "unlink", stop), self.assertRaises(InterruptedError):
            retire(self.repo, CUT)
        self.assertFalse(self.repo.path("vault_a", segment(1)).exists())
        shared = self.repo.path("vault_b", segment(8))
        data = shared.read_bytes()
        shared.unlink()
        with self.assertRaisesRegex(Blocked, "inventory"):
            retire(self.repo, CUT + 1)
        self.assertTrue(self.repo.path("vault_a", segment(2)).exists())
        publish(shared, data)
        final = retire(self.repo, CUT + 2)
        self.assertEqual(retire(self.repo, CUT + 3), final)
        for vault in VAULTS:
            self.assertEqual({p.name for p in (self.root / vault).iterdir()}, self.plan.keep)

    def test_different_intent_does_not_authorize_deletion(self):
        self.lab()
        self.repo.save("rotation", b"stale", ("control",))
        with self.assertRaisesRegex(Blocked, "different rotation"):
            retire(self.repo, CUT)
        self.assertTrue(self.repo.path("vault_a", segment(1)).exists())

    def test_ci_requires_both_inventories_and_real_savings(self):
        def report(**changes):
            row = dict(before=dict.fromkeys(VAULTS, 11 * SIZE), after=dict.fromkeys(VAULTS, 6 * SIZE + 1),
                       removed_wal=4, retained_wal=6, released_wal_bytes=4 * SIZE, remaining_bases=2)
            return "ROTATION " + json.dumps(row | changes)

        self.assertEqual(rotation_report(report()), report())
        for line in ("", report() + "\n" + report(), report(remaining_bases=1), report(removed_wal=True),
                     report(after=dict(vault_a=7 * SIZE)), report(released_wal_bytes=1),
                     report(after=dict.fromkeys(VAULTS, 9 * SIZE)), report(retained_wal=5)):
            with self.subTest(line=line), self.assertRaises(RuntimeError):
                rotation_report(line)
