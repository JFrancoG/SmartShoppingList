"""Refuse unsafe deployment plans and incompatible recovery material without starting Docker."""
import json
import unittest
from unittest.mock import Mock, patch

from archive import Blocked
from provision import Host, LEDGER, Shopping, binding, check_ledger, credentials, image_id, restore, validate


class ProvisionTests(unittest.TestCase):
    def setUp(self):
        self.host = Host("production", "sha256:" + "1" * 64, credentials())

    def test_remote_context_and_unexpected_image_rejected_before_launch(self):
        with patch("provision.docker", return_value=b"ssh://remote.test") as command:
            with self.assertRaisesRegex(Blocked, "unexpected image"):
                image_id("other/image:ci")
            command.assert_not_called()
            with self.assertRaisesRegex(Blocked, "local Docker socket"):
                image_id("smartshoppinglistserver:ci")
            self.assertEqual(command.call_count, 1)

    def test_absent_secrets_cannot_reach_compose(self):
        for key in ("LAB_SIGNING_KEY", "LAB_STORE_KEY", "LAB_VAULT", "LAB_PASSWORD", "LAB_ADMIN_PASSWORD"):
            with self.subTest(key=key), patch.dict(self.host.env, {key: ""}), patch("provision.docker") as command:
                with self.assertRaisesRegex(Blocked, "incomplete secrets"):
                    self.host.plan()
                command.assert_not_called()

    def test_no_external_network_or_public_port(self):
        project = self.host.project
        network = {"internal": False, "name": project + "_default"}
        plan = {"services": {"app": {"ports": [8080]}, "db": {}}, "networks": {"default": network}}
        with self.assertRaisesRegex(Blocked, "network isolation"):
            validate(plan, project, "production", self.host.image)
        network["internal"] = True
        with self.assertRaisesRegex(Blocked, "unsafe service"):
            validate(plan, project, "production", self.host.image)

    def test_migration_count_alone_is_insufficient(self):
        for ledger in (LEDGER[:-1], LEDGER[::-1], LEDGER[:-1] + [LEDGER[0]], LEDGER + ["extra|1"],
                       LEDGER[:-1] + [LEDGER[-1].replace("|1", "|2")]):
            with self.subTest(rows=ledger), self.assertRaisesRegex(Blocked, "unexpected migration history"):
                check_ledger("\n".join(ledger))

    def test_wrong_account_or_group_blocks_readiness_before_replay(self):
        shopping = Shopping()
        shopping.group = "original"
        for user, group in (("other", shopping.group), (shopping.user, "other")):
            host = Mock()
            host.request.return_value = json.dumps({"id": user, "group": {"id": group}})
            with self.assertRaisesRegex(Blocked, "unexpected account or group"):
                shopping.check(host)
            host.request.assert_called_once_with("me", shopping.token)

    def test_wrong_release_keys_or_cutoff_never_reach_database(self):
        metadata = {**binding(self.host), "source": "initial", "inventory": "before"}
        archive = Mock()
        with patch.object(self.host, "cluster") as cluster:
            for field in ("mode", "image", "keys", "inventory"):
                changed = {**metadata, field: "another"}
                archive.snapshot.return_value = changed, b"PGDMP"
                expected = metadata if field == "inventory" else changed
                with self.subTest(field=field), self.assertRaisesRegex(Blocked, "wrong recovery set"):
                    restore(self.host, archive, "copy", expected)
            cluster.assert_not_called()

    def test_same_cluster_or_populated_target_never_receives_dump(self):
        metadata = {**binding(self.host), "source": "original"}
        archive = Mock()
        archive.snapshot.return_value = metadata, b"PGDMP"
        with patch.object(self.host, "cluster", side_effect=["original", "new"]), \
                patch.object(self.host, "sql", return_value="1"), patch("provision.docker") as command:
            with self.assertRaisesRegex(Blocked, "original cluster"):
                restore(self.host, archive, "copy", metadata)
            with self.assertRaisesRegex(Blocked, "target not empty"):
                restore(self.host, archive, "copy", metadata)
            command.assert_not_called()
