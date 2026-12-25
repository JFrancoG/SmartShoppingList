import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.keywrap import InvalidUnwrap

from archive import Archives, Blocked, DAY, LIFETIME, keygen
import vault


class IndependentCopyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for directory in ("keys", "backups", "history", "control", "custodian", "escrow", *vault.VAULTS):
            (self.root / directory).mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {
            "SL_" + name.upper(): str(self.root / name) for name in ("keys", "backups", "history")
        }))
        self.clock = self.enterContext(patch("time.time", return_value=1800000000))
        keygen()
        self.key = self.root / "keys" / "recovery.key"
        self.store = self.enterContext(Archives())
        self.first = self.daily()

    def daily(self):
        header = dict(source="A", last=0, floor=0, time=self.clock.return_value)
        name = self.store.save_snapshot(header, b"PGDMP synthetic")
        self.store.write(self.store.journal, dict(header, rows=[]))
        vault.replicate(self.root, self.store, name)
        return name

    def test_both_holders_required_and_no_cleartext_in_copies(self):
        vault.seal(self.root)
        original = self.key.read_bytes()
        with self.assertRaises(FileExistsError):
            vault.seal(self.root)
        self.key.unlink()
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(original, path.read_bytes())
                self.assertNotIn(b"PGDMP synthetic", path.read_bytes())
        for path in (self.root / "custodian/wrapping.key", self.root / "escrow/sealed.key"):
            saved = path.rename(path.with_suffix(".offline"))
            with self.assertRaises(FileNotFoundError):
                vault.unseal(self.root)
            saved.rename(path)
            self.assertFalse(self.key.exists())
        vault.unseal(self.root)
        self.assertEqual(self.key.read_bytes(), original)
        with self.assertRaises(FileExistsError):
            vault.unseal(self.root)

    def test_wrong_holder_or_modified_envelope_cannot_publish_key(self):
        vault.seal(self.root)
        self.key.unlink()
        for path in (self.root / "custodian/wrapping.key", self.root / "escrow/sealed.key"):
            data = path.read_bytes()
            path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            with self.assertRaises(InvalidUnwrap):
                vault.unseal(self.root)
            self.assertFalse(self.key.exists())
            path.write_bytes(data)

    def test_failed_second_write_does_not_acknowledge_new_version(self):
        with self.assertRaises(FileExistsError):
            vault.replicate(self.root, self.store, self.first)
        (self.root / "vault_b").rename(self.root / "offline")
        with self.assertRaises(FileNotFoundError):
            self.daily()
        self.assertEqual(vault.latest(self.root), self.first)
        self.assertEqual(vault.alert(self.root, self.store), "ALERT invalid or missing copy")

    def test_absence_alert_independent_of_file_modification_times(self):
        self.clock.return_value += DAY + 3599
        self.assertIsNone(vault.alert(self.root, self.store))
        (self.root / "control/snapshot").touch()
        self.clock.return_value += 1
        self.assertEqual(vault.alert(self.root, self.store), "ALERT missing daily run")

    def test_corruption_and_unsafe_receipt_are_reported(self):
        (self.root / "vault_a" / self.first / "history.enc").write_bytes(b"damaged")
        self.assertEqual(vault.alert(self.root, self.store), "ALERT invalid or missing copy")
        (self.root / "control/snapshot").write_text("../" + self.first)
        with self.assertRaisesRegex(Blocked, "invalid receipt"):
            vault.latest(self.root)

    def test_expiration_removes_both_artifacts_of_each_old_copy(self):
        self.clock.return_value += LIFETIME - 3600
        second = self.daily()
        self.clock.return_value += 3599
        vault.expire(self.root, self.store)
        for directory in vault.VAULTS:
            (self.root / directory / self.first / self.first).touch()
        self.clock.return_value += 1
        vault.expire(self.root, self.store)
        for directory in vault.VAULTS:
            self.assertFalse((self.root / directory / self.first).exists())
            self.assertEqual({p.name for p in (self.root / directory / second).iterdir()}, {second, "history.enc"})
        self.assertIsNone(vault.alert(self.root, self.store))
