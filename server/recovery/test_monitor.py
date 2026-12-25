from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from alerts import tick
from monitor import missed, record
from retention import evaluate

DAY = 86400
NOW = int(datetime(2026, 12, 25, tzinfo=timezone.utc).timestamp())


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("primary", "secondary", "supervisor"):
            (self.root / folder).mkdir(mode=0o700)

    def messages(self, inbox):
        rows = [json.loads(p.read_bytes()) for p in (self.root / inbox).glob("*.json")]
        return [(r["event"], r["code"]) for r in sorted(rows, key=lambda row: row["at"])]

    def test_watchdog_without_application_or_database_credentials(self):
        def watch():
            return subprocess.run([sys.executable, Path(__file__).with_name("monitor.py"), "watch"],
                                  env={"SL_LAB": str(self.root)}, capture_output=True)
        result = watch()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["alerts"], ["monitor_silent"])
        self.assertEqual(watch().returncode, 1)
        self.assertEqual(self.messages("primary"), [("open", "monitor_silent")])

    def test_heartbeat_timeout_escalation_and_recovery(self):
        tick(self.root, NOW, {})
        self.assertEqual(tick(self.root, NOW + 599), [])
        self.assertEqual(tick(self.root, NOW + 600), ["monitor_silent"])
        tick(self.root, NOW + 1499)
        self.assertEqual(self.messages("secondary"), [])
        tick(self.root, NOW + 1500)
        tick(self.root, NOW + 1510)
        self.assertEqual(self.messages("secondary"), [("escalated", "monitor_silent")])
        tick(self.root, NOW + 1600, {})
        self.assertEqual(tick(self.root, NOW + 1610), [])
        self.assertEqual(self.messages("primary"), [("open", "monitor_silent"), ("resolved", "monitor_silent")])
        self.assertEqual(self.messages("secondary")[-1], ("closed", "monitor_silent"))

    def test_unavailable_destination_retries_and_independent_escalation(self):
        offline = (self.root / "primary").rename(self.root / "offline")
        alerts = tick(self.root, NOW, {"purge_overdue": True})
        self.assertIn("delivery_failed", alerts)
        tick(self.root, NOW + 900, {"database_unavailable": True})
        self.assertEqual(self.messages("secondary"), [("escalated", "purge_overdue")])
        offline.rename(self.root / "primary")
        self.assertEqual(tick(self.root, NOW + 901, {"database_unavailable": False}), ["purge_overdue"])
        self.assertEqual(self.messages("primary"), [
            ("open", "purge_overdue"), ("open", "database_unavailable"), ("resolved", "database_unavailable")
        ])
        self.assertEqual(tick(self.root, NOW + 902, {"purge_overdue": False}), [])

    def test_old_alert_receipts_removed_but_live_incident_survives(self):
        tick(self.root, NOW, {"http_unavailable": True})
        tick(self.root, NOW + 900, {})
        tick(self.root, NOW + 14 * DAY - 1, {})
        self.assertEqual(len(self.messages("primary")), 1)
        self.assertEqual(tick(self.root, NOW + 14 * DAY, {}), ["http_unavailable"])
        self.assertEqual(self.messages("primary"), [])
        self.assertEqual(len(self.messages("secondary")), 1)

    def test_immediate_job_failure_cannot_mask_absent_monitor(self):
        record(self.root, "daily", "failed", NOW)
        record(self.root, "daily", "ok", NOW + 1)
        self.assertEqual(self.messages("primary"), [("open", "job_daily")])
        self.assertEqual(tick(self.root, NOW + 2), ["job_daily", "monitor_silent"])

    def test_freshness_requires_success_not_file_time(self):
        for job, seconds in (("daily", 90000), ("checkpoint", 7200)):
            self.assertTrue(missed(self.root, job, NOW))
            record(self.root, job, "ok", NOW)
            self.assertTrue(missed(self.root, job, NOW - 1))
            self.assertFalse(missed(self.root, job, NOW + seconds - 1))
            (self.root / "supervisor" / job).touch()
            self.assertTrue(missed(self.root, job, NOW + seconds))
            record(self.root, job, "failed", NOW)
            self.assertTrue(missed(self.root, job, NOW))


class RetentionTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = root / "inventory.json"
        self.row = dict(observed=NOW, complete=True, limit=30, count=2,
                        oldest=NOW-29*DAY, marker=NOW-31*DAY, removed=NOW-DAY)

    def report(self, **rows):
        self.path.write_text(json.dumps({"environment": "lab", "surfaces": rows}))
        return evaluate(self.path, "lab", NOW)

    def test_visible_window_cannot_override_longer_provider_policy(self):
        report = self.report(http=dict(self.row, limit=90, oldest=NOW-7*DAY),
                             edge=dict(self.row, limit=31), backups=self.row)
        self.assertEqual(report["http"], "policy")
        self.assertEqual(report["edge"], "policy")
        self.assertEqual(report["backups"], "ok")
        self.assertEqual(report["replicas"], "unknown")

    def test_expiry_counts_from_original_event_and_requires_erasure_evidence(self):
        report = self.report(wal=dict(self.row, oldest=NOW-30*DAY),
                             versions=dict(self.row, removed=None),
                             replicas=dict(self.row, removed=NOW-DAY+1),
                             deletion_history=dict(self.row, complete=False),
                             monitoring=dict(self.row, observed=NOW-DAY))
        for key, status in (("wal", "overdue"), ("versions", "unknown"), ("replicas", "late"),
                            ("deletion_history", "unknown"), ("monitoring", "stale")):
            self.assertEqual(report[key], status)

    def test_shorter_declared_limit_and_expiry_since_observation(self):
        report = self.report(backups=dict(self.row, limit=14),
                             versions=dict(self.row, limit=14, count=0, oldest=None),
                             http=dict(self.row, oldest=NOW-30*DAY, observed=NOW-1))
        self.assertEqual(report["backups"], "overdue")
        self.assertEqual(report["versions"], "late")
        self.assertEqual(report["http"], "stale")

    def test_support_uses_calendar_months_since_closure(self):
        # 1 March 2023 to 1 March 2024 includes the leap day.
        closed = int(datetime(2023, 3, 1, tzinfo=timezone.utc).timestamp())
        now = closed + 366 * DAY
        row = dict(observed=now-1, complete=True, limit=12, count=1, oldest=closed,
                   marker=closed-DAY, removed=now-2*DAY)
        self.report(support=row)
        self.assertEqual(evaluate(self.path, "lab", now-1)["support"], "ok")
        self.report(support=dict(row, observed=now))
        self.assertEqual(evaluate(self.path, "lab", now)["support"], "overdue")

    def test_wrong_environment_future_time_and_ambiguous_evidence_block(self):
        self.report(http=self.row)
        self.assertEqual(set(evaluate(self.path, "production", NOW).values()), {"invalid"})
        for invalid in (dict(self.row, observed=NOW+1), dict(self.row, count=False),
                        dict(self.row, count=0), dict(self.row, removed=NOW-40*DAY)):
            self.assertEqual(self.report(http=invalid)["http"], "invalid")
        self.path.write_text('{"environment":"lab","surfaces":{},"surfaces":{}}')
        self.assertEqual(set(evaluate(self.path, "lab", NOW).values()), {"invalid"})

    def test_template_is_incomplete_until_every_surface_has_evidence(self):
        cli = [sys.executable, Path(__file__).with_name("retention.py"), "lab"]
        data = json.loads(subprocess.check_output([*cli, "--template"]))
        self.path.write_text(json.dumps(data))
        self.assertEqual(set(evaluate(self.path, "lab", NOW).values()), {"unknown"})
        for key in data["surfaces"]:
            data["surfaces"][key] = dict(self.row, limit=12 if key == "support" else 30)
        self.path.write_text(json.dumps(data))
        self.assertEqual(set(evaluate(self.path, "lab", NOW).values()), {"ok"})

    def test_cli_suppresses_untrusted_input_and_fails_closed(self):
        self.path.write_text('{"private-sentinel":"sensitive"}')
        result = subprocess.run([sys.executable, Path(__file__).with_name("retention.py"), "lab", self.path],
                                capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, b"")
        self.assertNotIn(b"private-sentinel", result.stdout)
        self.assertEqual(set(json.loads(result.stdout).values()), {"invalid"})
