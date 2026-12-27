"""Retention, fork boundaries and destructive-operation gates with private synthetic files."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import unittest
from unittest.mock import patch
import uuid

from archive import Archives, Blocked, DAY, LIFETIME, publish
from ci_rehearsals import timeline_report
from pitr_archive import SIZE
from promotion_archive import HISTORY, PromotionRepository, attestation
from timeline_rotation import classify, proof
from vault import VAULTS
from wal_rotation import CUT, MAX_AGE, retire


def segment(timeline, number):
    return f"{timeline:08X}00000000{number:08X}"


def history(timeline, number):
    return segment(timeline, number) + ".00000028.backup"


FORK = b"1\t0/8000138\tno recovery target specified\n"


def generation(n, age):
    first = segment(2, n)
    return dict(first=first, end=segment(2, n + 2), early_lsn=f"0/{n+1:X}000010",
                late_lsn=f"0/{n+2:X}000010", base="base." + first, history=history(2, n),
                created=CUT - age, original=CUT - age)


class TimelineRotationTests(unittest.TestCase):
    def setUp(self):
        self.old = dict(first=segment(1, 2), base="base", history=history(1, 2),
                        created=CUT - LIFETIME, original=CUT - MAX_AGE + 60)
        self.middle = generation(10, DAY)
        self.new = generation(13, 1)
        self.keep = {HISTORY, history(2, 10), history(2, 13), self.middle["base"], self.new["base"],
                     *(segment(2, n) for n in range(10, 16))}
        self.remove = {"base", history(1, 2), history(1, 6), segment(1, 8) + ".partial",
                       *(segment(1, n) for n in range(1, 8)), segment(2, 8), segment(2, 9)}
        self.index = dict(start=segment(1, 1), first=segment(1, 2), end=segment(1, 7), seed=history(1, 6),
                          early_lsn="0/3000010", ack="0/8000100", fork="0/8000138", partial=True,
                          child_end=segment(2, 15), late_lsn="0/F000010", last=0, source=str(uuid.uuid4()),
                          time=int(time.time()), major=18, segment_size=SIZE,
                          records=[self.old, self.middle, self.new], pins=dict.fromkeys(self.keep | self.remove))

    def test_exact_expiry_preserves_shared_suffix_and_history(self):
        before = classify(self.index, FORK, CUT - 1)
        self.assertEqual(before.keep, self.keep | self.remove)
        self.assertFalse(before.retire)
        plan = classify(self.index, FORK, CUT)
        self.assertEqual(plan.keep, self.keep)
        self.assertEqual(plan.retire, self.remove)
        self.assertEqual(plan.bases, (self.middle["base"], self.new["base"]))

    def test_deadline_from_original_event_is_not_reset_by_backup(self):
        self.old.update(created=CUT - 2 * DAY, original=CUT - MAX_AGE)
        self.assertFalse(classify(self.index, FORK, CUT - 1).retire)
        self.assertEqual(classify(self.index, FORK, CUT).retire, self.remove)

    def test_retention_conflict_in_live_suffix(self):
        self.new.update(original=CUT - MAX_AGE)
        with self.assertRaisesRegex(Blocked, "live chain"):
            classify(self.index, FORK, CUT)

    def test_no_single_or_expired_replacement(self):
        for now in (CUT + LIFETIME - DAY, CUT + LIFETIME):
            with self.subTest(now=now), self.assertRaisesRegex(Blocked, "two live"):
                classify(self.index, FORK, now)

    def test_malformed_clocks_and_duplicate_generation(self):
        for changes in (dict(created=True), dict(original=0), dict(created=CUT), dict(created=self.old["created"])):
            with self.subTest(changes=changes), patch.dict(self.middle, changes), self.assertRaises(Blocked):
                classify(self.index, FORK, CUT)

    def test_wrong_timeline_overlap_and_untracked_tail(self):
        for changes in (dict(first=segment(1, 7)), dict(first=segment(2, 12)), dict(end=segment(2, 14)),
                        dict(base="../base"), dict(history=history(2, 10)), dict(early_lsn="0/9000001")):
            with self.subTest(changes=changes), patch.dict(self.new, changes), self.assertRaises(Blocked):
                classify(self.index, FORK, CUT)

    def test_unrelated_branch_and_missing_parent_wal(self):
        for name in ("00000003.history", segment(2, 16), segment(1, 8), segment(1, 4), HISTORY):
            pins = {k: None for k in set(self.index["pins"]) ^ {name}}
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "inventory"):
                classify(self.index | {"pins": pins}, FORK, CUT)

    def test_incompatible_history_or_seed(self):
        with self.assertRaisesRegex(Blocked, "branch point"):
            classify(self.index, FORK.replace(b"138", b"139"), CUT)
        with self.assertRaisesRegex(Blocked, "parent histories"):
            classify(self.index | {"seed": history(1, 2)}, FORK, CUT)

    def lab(self):
        root = Path("/tmp") / f"sl54a.{uuid.uuid4().hex}"
        root.mkdir(mode=0o700)
        self.addCleanup(shutil.rmtree, root)
        for folder in (*VAULTS, "control", "keys", "backups", "history", "target"):
            (root / folder).mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {f"SL_{d.upper()}": str(root / d)
                                                 for d in ("keys", "backups", "history")}))
        publish(root / "control/system", b"12345")
        publish(root / "keys/recovery.key", os.urandom(32))
        self.repo = PromotionRepository(root)
        # Scale the object bytes only. PostgreSQL positions still use real segment arithmetic.
        self.enterContext(patch("wal_rotation.SIZE", 32))
        for name in self.index["pins"]:
            data = FORK if name == HISTORY else os.urandom(32)
            self.repo.save(name, data)
            self.index["pins"][name] = hashlib.sha256(data).hexdigest()
        self.journal = dict(source=self.index["source"], last=1, floor=0, time=int(time.time()),
                            rows=[[1, str(uuid.uuid4())]])
        with Archives() as store:
            store.write(store.journal, self.journal)
        receipt = json.dumps(self.index).encode()
        self.repo.save("promotion", attestation(self.index), ("control",))
        self.repo.save("receipt", receipt, ("control",))
        self.repo.save("successor", proof(receipt, self.index), ("control",))

    def assert_blocked(self, reason):
        with self.assertRaisesRegex(Blocked, reason):
            retire(self.repo, CUT, promoted=True)
        self.assertFalse(self.repo.path("control", "rotation").exists())
        for vault in VAULTS:
            self.assertTrue(self.repo.path(vault, "base").is_file())

    def test_publisher_or_staged_recovery_prevents_cleanup(self):
        self.lab()
        for directory in ("target/db", "target/wal"):
            path = self.repo.root / directory
            path.mkdir(mode=0o700)
            self.assert_blocked("publisher or restore")
            path.rmdir()

    def test_equal_but_substituted_copies_in_both_vaults(self):
        self.lab()
        for vault in VAULTS:
            self.repo.path(vault, self.new["base"]).unlink()
        self.repo.save(self.new["base"], b"replacement")
        self.assert_blocked("changed since catalog")

    def test_changed_deletion_evidence_invalidates_replacement(self):
        self.lab()
        self.journal["rows"][0][1] = str(uuid.uuid4())
        with Archives() as store:
            store.write(store.journal, self.journal)
        self.assert_blocked("unverified replacement")

    def test_missing_candidate_without_intent_is_not_a_resume(self):
        self.lab()
        self.repo.path("vault_b", self.old["history"]).unlink()
        self.assert_blocked("inventory")

    def test_late_removal_is_reported_after_both_directories_are_clean(self):
        self.lab()
        with self.assertRaisesRegex(Blocked, "late archive removal"):
            retire(self.repo, CUT + 61, promoted=True)
        for vault in VAULTS:
            self.assertEqual({p.name for p in (self.repo.root / vault).iterdir()}, self.keep)

    def test_ci_requires_both_timelines_and_verified_savings_in_both_vaults(self):
        def report(**changes):
            row = dict(before=dict.fromkeys(VAULTS, 17 * SIZE), after=dict.fromkeys(VAULTS, 6 * SIZE + 10),
                       parent_removed=7, child_removed=2, child_kept=6, remaining_bases=2)
            return "TIMELINE " + json.dumps(row | changes)

        self.assertEqual(timeline_report(report()), report())
        for line in ("", report() + "\n" + report(), report(parent_removed=True), report(child_removed=0),
                     report(child_kept=5), report(child_kept=15), report(remaining_bases=1),
                     report(after=dict(vault_b=7 * SIZE)), report(before=dict.fromkeys(VAULTS, 15 * SIZE))):
            with self.subTest(line=line), self.assertRaises(RuntimeError):
                timeline_report(line)
