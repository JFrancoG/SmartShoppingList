"""Synthetic backup inventories. No credentials, Railway binary or connected environments needed."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from backup_coverage import DAY, ENVIRONMENTS, read, report
from railway_inventory import collect

NOW = 1_800_000_000


def inventory(now=NOW):
    return {env: dict(observed=now, schedules=[dict(kind="DAILY", retention=6 * DAY)],
                      backups=[dict(created=now - 3600, expires=now + 5 * DAY, daily=True)])
            for env in ENVIRONMENTS}


def proofs(now=NOW):
    return {env: dict(observed=now, copy=now - 3600, vault_a_until=now + 12 * DAY,
                      vault_b_until=now + 11 * DAY, history=now - 60, keys=now - DAY,
                      restore=now - DAY, replay=now - DAY) for env in ENVIRONMENTS}


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.data, self.proofs = inventory(), proofs()
        self.hosted = self.data["production"]
        self.backup = self.hosted["backups"][0]
        self.proof = self.proofs["production"]

    def issues(self, source="provider"):
        result = report(self.data, self.proofs, NOW)
        self.assertFalse(result["ok"])
        self.assertTrue(result["environments"]["sandbox"]["ok"])
        return result["environments"]["production"][source]["issues"]

    def test_both_environments_and_independent_evidence_required(self):
        self.assertTrue(report(self.data, self.proofs, NOW)["ok"])
        result = report(self.data, None, NOW)
        self.assertFalse(result["ok"])
        for env in ENVIRONMENTS:
            self.assertEqual(result["environments"][env]["independent"]["issues"], ["unverified"])
        self.data.pop("sandbox")
        self.assertFalse(report(self.data, self.proofs, NOW)["ok"])

    def test_single_manual_copy_after_eighteen_days(self):
        self.hosted["schedules"] = []
        self.backup.update(created=NOW - 18 * DAY, expires=NOW + 12 * DAY, daily=False)
        self.assertEqual(self.issues(), ["last_copy_expiring", "no_schedule", "old_copy"])
        self.backup["expires"] = NOW + 14 * DAY
        self.backup["created"] = NOW - 16 * DAY
        self.assertIn("last_copy_expiring", self.issues())

    def test_no_backup_even_with_schedule(self):
        self.hosted["backups"] = []
        self.assertEqual(self.issues(), ["no_live_copy", "no_recent_daily_copy"])

    def test_manual_copy_cannot_cover_a_failed_daily_run(self):
        self.backup.update(daily=False, expires=NOW + 20 * DAY)
        self.assertEqual(self.issues(), ["no_recent_daily_copy"])
        self.hosted["schedules"][0]["kind"] = "WEEKLY"
        self.assertEqual(self.issues(), ["no_daily_schedule"])

    def test_copy_age_boundary_and_latest_live_selection(self):
        self.backup.update(created=NOW - 90000, expires=NOW + 20 * DAY)
        self.assertEqual(self.issues(), ["no_recent_daily_copy", "old_copy"])
        self.backup["created"] += 1
        self.assertTrue(report(self.data, self.proofs, NOW)["ok"])

    def test_rotation_distinguishes_first_and_last_expiry(self):
        self.hosted["backups"].append(dict(created=NOW - 4 * DAY, expires=NOW + 60, daily=True))
        result = report(self.data, self.proofs, NOW)
        self.assertTrue(result["ok"])
        row = result["environments"]["production"]["provider"]
        self.assertEqual((row["age_seconds"], row["remaining_seconds"]), (3600, 5 * DAY))
        self.assertLess(row["next_expiry"], row["last_expiry"])
        self.backup["expires"] = NOW + 2 * DAY
        self.assertEqual(self.issues(), ["last_copy_expiring"])

    def test_absent_expiry_or_expired_backup_never_counts(self):
        for expires, reason in ((None, "unknown_expiry"), (NOW, "expired")):
            with self.subTest(expires=expires):
                self.backup["expires"] = expires
                self.assertIn(reason, self.issues())
                self.assertIn("no_live_copy", self.issues())

    def test_retention_checks_include_schedules_and_older_versions(self):
        self.hosted["schedules"].append(dict(kind="MONTHLY", retention=89 * DAY))
        self.assertEqual(self.issues(), ["retention_exceeded"])
        self.hosted["schedules"][1]["retention"] = None
        self.assertEqual(self.issues(), ["unknown_retention"])
        self.hosted["schedules"].pop()
        self.hosted["backups"].append(dict(created=NOW - 29 * DAY, expires=NOW + DAY, daily=False))
        self.assertTrue(report(self.data, self.proofs, NOW)["ok"])
        self.hosted["backups"][1]["expires"] += 1
        self.assertEqual(self.issues(), ["retention_exceeded"])

    def test_stale_snapshot_and_future_observations(self):
        self.assertIn("stale_inventory", report(self.data, self.proofs, NOW + DAY)[
            "environments"]["production"]["provider"]["issues"])
        self.hosted["observed"] += 1
        self.assertEqual(self.issues(), ["invalid"])

    def test_reject_malformed_or_contradictory_copy_metadata(self):
        for key, value in (("daily", 1), ("created", NOW + 1), ("expires", NOW - DAY),
                           ("expires", True), ("created", 1.5), ("owner", "private")):
            with self.subTest(key=key):
                self.hosted["backups"] = [dict(self.backup, **{key: value})]
                self.assertEqual(self.issues(), ["invalid"])

    def test_each_vault_must_have_a_verified_unexpired_copy(self):
        self.proof.update(vault_a_until=NOW, vault_b_until=None)
        self.assertEqual(self.issues("independent"), ["expired_vault_a", "unverified_vault_b"])
        self.proof.update(vault_a_until=NOW + 90000, vault_b_until=NOW + 31 * DAY)
        self.assertEqual(self.issues("independent"), ["expiring_vault_a", "retention_exceeded"])

    def test_recent_history_must_cover_the_verified_copy(self):
        self.proof["history"] = self.proof["copy"] - 1
        self.assertEqual(self.issues("independent"), ["history_before_copy"])
        self.proof["history"] = self.proof["copy"]
        self.assertTrue(report(self.data, self.proofs, NOW)["ok"])

    def test_stale_drills_keys_history_and_old_copy_are_independent_alerts(self):
        self.proof.update(copy=NOW - 90000, history=NOW - 7200, restore=NOW - 30 * DAY,
                          keys=None, replay=None)
        self.assertEqual(self.issues("independent"), ["old_copy", "stale_history", "stale_restore",
                                                     "unverified_keys", "unverified_replay"])
        self.proof["keys"] = NOW + 1
        self.assertEqual(self.issues("independent"), ["invalid"])

    def test_duplicate_keys_oversized_and_unreadable_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "private"
            self.assertFalse(report(read(path), self.proofs, NOW)["ok"])
            for raw in ('{"production":{},"production":{},"sandbox":{}}', json.dumps(self.data) + " " * 65536,
                        'null', '[]', '{'):
                path.write_text(raw)
                self.assertEqual(read(path), {})

    def test_offline_cli_template_and_exit_codes_without_raw_input(self):
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("backup_coverage.py"))]
        with tempfile.TemporaryDirectory() as root:
            inv, proof = Path(root) / "private", Path(root) / "proof"
            now = int(time.time())
            inv.write_text(json.dumps(inventory(now)))
            proof.write_bytes(subprocess.check_output([*cmd, "--template"]))
            args = [*cmd, "--inventory", str(inv), "--evidence", str(proof)]
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 1)
            proof.write_text(json.dumps(proofs(now)))
            self.assertTrue(json.loads(subprocess.check_output(args))["ok"])
            inv.write_text("private-body")
            failed = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual((failed.returncode, failed.stderr), (1, ""))
            self.assertNotIn("private", failed.stdout)
            self.assertNotIn(root, failed.stdout)


class RailwayMetadataTests(unittest.TestCase):
    def setUp(self):
        self.project = dict(name="SmartShoppingList", id="private-project", deletedAt=None,
                            environments=dict(edges=[dict(node=dict(name=e, id=e, canAccess=True))
                                                     for e in ENVIRONMENTS]))
        self.projects = [self.project]
        self.pages = {}
        self.listings = {}
        for env in ENVIRONMENTS:
            node = dict(service=dict(name="Postgres-test"), id="private-" + env,
                        state="READY", isPendingDeletion=False)
            page = dict(pageInfo=dict(hasNextPage=False, hasPreviousPage=False), edges=[dict(node=node)])
            self.pages[env] = dict(environment=dict(projectId="private-project", name=env, volumeInstances=page))
            self.listings[node["id"]] = dict(
                backups=[dict(id="private-copy", scheduleId="private-schedule",
                              createdAt="2026-12-30T13:00:00+01:00", expiresAt="2027-01-05T12:00:00Z")],
                schedules=[dict(id="private-schedule", kind="DAILY", retentionSeconds=6 * DAY)])
        self.production = self.pages["production"]["environment"]["volumeInstances"]

    def fake_cli(self, command, **options):
        self.assertEqual(options["stderr"], subprocess.DEVNULL)
        self.assertEqual(options["stdin"], subprocess.DEVNULL)
        self.assertTrue(options["check"])
        if command == ["railway", "list", "--json"]:
            data = self.projects
        else:
            binary, action, document, flag, args = command
            self.assertEqual((binary, action, flag), ("railway", "api", "--variables"))
            self.assertTrue(document.startswith("query "))
            self.assertNotIn("mutation", document.lower())
            resource = json.loads(args)["id"]
            if document.startswith("query Volumes("):
                data = self.pages[resource]
            else:
                self.assertIn("volumeInstanceBackupList(", document)
                self.assertIn("volumeInstanceBackupScheduleList(", document)
                data = dict(data=self.listings[resource])
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(data).encode())

    def collect(self):
        with patch("railway_inventory.subprocess.run", side_effect=self.fake_cli) as run:
            result = collect(ENVIRONMENTS)
            self.assertLessEqual(run.call_count, 5)
            self.assertNotIn("private", json.dumps(result))
            return result

    def test_only_read_queries_and_schedule_linkage_with_timezone_normalization(self):
        self.listings["private-sandbox"]["backups"][0]["scheduleId"] = "previous"
        with patch("railway_inventory.time.time", return_value=1798635600):
            data = self.collect()
        backup = data["production"]["backups"][0]
        self.assertTrue(backup["daily"])
        self.assertFalse(data["sandbox"]["backups"][0]["daily"])
        result = report(data, proofs(1798635600), 1798635600)["environments"]
        self.assertEqual(result["production"]["provider"]["latest"], "2026-12-30T12:00:00+00:00")
        self.assertTrue(result["production"]["ok"])
        self.assertFalse(result["sandbox"]["ok"])

    def test_missing_or_ambiguous_project_and_shared_volume_are_blocked(self):
        for projects in ([], [self.project, self.project]):
            self.projects = projects
            self.assertEqual(self.collect(), dict.fromkeys(ENVIRONMENTS))
        self.projects = [self.project]
        self.production["edges"][0]["node"]["id"] = "private-sandbox"
        self.assertEqual(self.collect(), dict.fromkeys(ENVIRONMENTS))

    def test_partial_or_ambiguous_volume_list_preserves_other_environment(self):
        self.production["pageInfo"]["hasNextPage"] = True
        self.assertIsNone(self.collect()["production"])
        self.production["pageInfo"]["hasNextPage"] = False
        self.production["edges"] *= 2
        data = self.collect()
        self.assertIsNone(data["production"])
        self.assertIsNotNone(data["sandbox"])

    def test_wrong_project_environment_or_unready_service(self):
        row = self.pages["production"]["environment"]
        node = self.production["edges"][0]["node"]
        for target, key, bad in ((row, "projectId", "other"), (row, "name", "sandbox"),
                                 (node, "state", "PENDING"), (node, "isPendingDeletion", True),
                                 (node, "service", dict(name="other"))):
            with self.subTest(key=key), patch.dict(target, {key: bad}):
                self.assertIsNone(self.collect()["production"])

    def test_partial_api_error_duplicate_copy_and_naive_time_are_unavailable(self):
        with patch.dict(self.pages["production"], errors=[dict(message="private")]):
            self.assertIsNone(self.collect()["production"])
        backups = self.listings["private-production"]["backups"]
        with patch.dict(backups[0], createdAt="2026-12-30T12:00:00"):
            self.assertIsNone(self.collect()["production"])
        backups *= 2
        self.assertIsNone(self.collect()["production"])

    def test_cli_failure_does_not_disclose_command_or_suggest_empty_inventory(self):
        for error in (FileNotFoundError("private"), subprocess.TimeoutExpired("private", 30),
                      subprocess.CalledProcessError(1, ["private"])):
            with patch("railway_inventory.subprocess.run", side_effect=error):
                data = collect(ENVIRONMENTS)
                result = report(data, proofs(), NOW)
                self.assertFalse(result["ok"])
                self.assertNotIn("private", json.dumps(result))
                self.assertEqual(result["environments"]["sandbox"]["provider"]["issues"], ["unavailable"])
