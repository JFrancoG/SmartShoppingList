"""Negative controls for CI orchestration. The actual drills run in separate steps."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import unittest

from ci_rehearsals import EVIDENCE, run, stage


class RehearsalGateTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_empty_success_cannot_replace_the_migration_test(self):
        (self.root / "rehearse-migration.sh").write_text("exit 0\n")
        with self.assertRaisesRegex(RuntimeError, "missing"):
            run(self.root, "migration")

    def test_both_baselines_required_even_with_a_summary(self):
        (self.root / "rehearse-migration.sh").write_text(
            "echo 'PASS 8 -> 12 migrations'\n"
            "echo 'PASS migration, interrupted boot, isolated restore, client compatibility and restart'\n"
        )
        with self.assertRaisesRegex(RuntimeError, "missing"):
            run(self.root, "migration")

    def test_integrated_run_requires_both_reconciled_destinations(self):
        (self.root / "recovery").mkdir()
        (self.root / "recovery/rehearse.sh").write_text(
            "echo 'PASS integrated 3 -> 12, encrypted restore, migration, deletion replay, reconciliation and restart'\n"
        )
        with self.assertRaisesRegex(RuntimeError, "missing"):
            run(self.root, "integrated")

    def test_cutover_requires_both_fencing_and_a_successful_writer(self):
        (self.root / "recovery").mkdir()
        script = self.root / "recovery/rehearse.sh"
        for marker in (
            "PASS cutover checks, drained source, rejected reconnect and rolled back interrupted admission",
            "PASS cutover, single writer, resumed deletion and rejected readmission",
        ):
            with self.subTest(marker=marker):
                script.write_text(f"echo '{marker}'\n")
                with self.assertRaisesRegex(RuntimeError, "missing"):
                    run(self.root, "cutover")

    def test_origin_loss_needs_pre_promotion_and_post_restart_evidence(self):
        (self.root / "recovery").mkdir()
        script = self.root / "recovery/rehearse.sh"
        first = "PASS origin loss, synchronous replay, destroyed primary and verified standby"
        last = "PASS origin loss, committed changes, idempotent retry and verified restart"
        for markers in ((first,), (last,), (last, first), (first, last, last)):
            with self.subTest(markers=markers):
                script.write_text("".join(f"echo '{marker}'\n" for marker in markers))
                with self.assertRaises(RuntimeError):
                    run(self.root, "origin-loss")

    def test_partition_requires_all_three_phases_once_in_order(self):
        (self.root / "recovery").mkdir()
        script = self.root / "recovery/rehearse.sh"
        first, second, last = EVIDENCE["partition"]
        for markers in ((first, second), (second, last), (first, last),
                        (second, first, last), (first, second, last, last)):
            with self.subTest(markers=markers):
                script.write_text("".join(f"echo '{marker}'\n" for marker in markers))
                with self.assertRaisesRegex(RuntimeError, "missing"):
                    run(self.root, "partition")

    def test_redundancy_requires_partition_rebuild_outage_and_restart(self):
        self.check_phases("redundancy", 5, "partition")

    def test_outcomes_requires_pending_settled_and_verified_after_rebuild(self):
        self.check_phases("outcomes", 7, "redundancy")

    def test_availability_requires_loss_replay_and_client_evidence(self):
        self.check_phases("availability", 7, "redundancy")

    def test_traffic_requires_rollback_drain_retries_and_client_checks(self):
        self.check_phases("traffic", 8, "availability")

    def test_worker_handoff_requires_claims_late_reply_restart_and_notification(self):
        self.check_phases("workers", 9, "traffic")

    def test_identity_requires_distinct_hosts_interruption_and_restart(self):
        self.check_phases("identity", 8, "workers")

    def test_domains_requires_trust_rollback_replay_and_membership(self):
        self.check_phases("domains", 6, "identity")

    def test_evidence_retention_requires_expiry_interruption_and_replay(self):
        self.check_phases("evidence-retention", 9, "joint-handoff")

    def test_selective_admission_requires_both_registries_and_busy_slot_evidence(self):
        self.check_phases("selective-admission", 68, "mixed-load")

    def test_mixed_load_requires_both_policies_for_each_registry(self):
        self.check_phases("mixed-load", 128, "traffic-readiness")

    def test_traffic_readiness_requires_both_runs_and_rejects_queue_only(self):
        self.check_phases("traffic-readiness", 64, "bounded-admission")

    def test_bounded_admission_requires_both_runs_and_rejects_unprotected_load(self):
        self.check_phases("bounded-admission", 66, "registry-load")

    def test_registry_load_requires_both_complete_runs_in_order(self):
        self.check_phases("registry-load", 64, "inflight-coverage")

    def test_inflight_requires_all_three_cuts_and_rejects_the_ordinary_http_run(self):
        self.check_phases("inflight-coverage", 32, "http-deletions")

    def test_inflight_failure_reports_progress_and_locations_without_raw_output(self):
        (self.root / "recovery").mkdir()
        first = EVIDENCE["inflight-coverage"][0]
        (self.root / "recovery/rehearse.sh").write_text(
            f"echo '{first}'\n"
            "echo 'PASS unverified private data'\n"
            'echo \'  File "/tmp/recovery/inflight_coverage.py", line 39, in release\'\n'
            "echo 'archive.Blocked: private data'\n"
            "echo 'Issue recorded at DeletionPromotionHTTP.swift:77:9 with private data'\n"
            "echo 'archive.Blocked: expected HTTP 503, received 200'\n"
            "exit 17\n"
        )
        report = StringIO()
        with redirect_stderr(report), self.assertRaises(subprocess.CalledProcessError) as failure:
            run(self.root, "inflight-coverage")
        self.assertEqual(failure.exception.returncode, 17)
        self.assertIn("1/32", report.getvalue())
        self.assertIn(first, report.getvalue())
        self.assertIn("inflight_coverage.py:39 -> archive.Blocked -> DeletionPromotionHTTP.swift:77:9",
                      report.getvalue())
        self.assertIn("expected HTTP 503, received 200", report.getvalue())
        self.assertNotIn("private", report.getvalue())

    def test_client_restart_needs_both_exits_and_cannot_reuse_in_memory_http_results(self):
        self.check_phases("client-restart", 28, "http-deletions")

    def test_http_requires_lost_reply_bounded_refusal_and_both_clients(self):
        self.check_phases("http-deletions", 27, "promotion-deletions")

    def test_promotion_requires_pending_acceptance_sender_checks_and_delayed_confirmation(self):
        self.check_phases("promotion-deletions", 22, "interrupted-backup")

    def test_interrupted_backup_requires_sender_failure_replacement_and_six_restores(self):
        self.check_phases("interrupted-backup", 15, "live-promotion")

    def test_live_promotion_requires_both_timelines_and_both_losses(self):
        self.check_phases("live-promotion", 11, "live-rotation")

    def test_live_backups_requires_both_concurrent_backups_and_seven_restores(self):
        self.check_phases("live-backups", 14, "live-deletions")

    def test_live_deletions_requires_new_acceptances_and_both_replays(self):
        self.check_phases("live-deletions", 12, "live-rotation")

    def test_live_rotation_requires_concurrent_publication_and_recovery(self):
        self.check_phases("live-rotation", 10, "coordinated-retention")

    def test_coordinated_retention_requires_all_restores_and_both_interruptions(self):
        self.check_phases("coordinated-retention", 10, "wal-rotation")

    def test_retained_recovery_requires_both_replacements_once_in_order(self):
        self.check_phases("retained-recovery", 26, "evidence-retention")
        self.check_variants("retained-recovery", 13)

    def test_dual_loss_requires_both_replacements_once_in_order(self):
        self.check_phases("dual-loss", 16, "joint-handoff")
        self.check_variants("dual-loss", 8)

    def check_variants(self, drill, size):
        script = self.root / "recovery/rehearse.sh"
        first, second = EVIDENCE[drill][:size], EVIDENCE[drill][size:]
        for markers in (first, second, first + first, second + second, second + first):
            script.write_text("".join(f"echo '{marker}'\n" for marker in markers))
            with self.assertRaisesRegex(RuntimeError, "missing"):
                run(self.root, drill)

    def test_pending_handoff_requires_gap_quarantine_reconciliation_and_restore(self):
        self.check_phases("pending-handoff", 9, "joint-handoff")

    def test_joint_handoff_requires_both_subscribers_and_post_promotion_replay(self):
        self.check_phases("joint-handoff", 8, "witness-handoff")

    def test_receipt_recovery_requires_loss_reseed_readmission_and_restore(self):
        self.check_phases("receipt-recovery", 7, "receipt-continuity")

    def test_interruption_requires_cancel_disconnect_worker_and_quarantine(self):
        self.check_phases("interrupted-deletion", 7, "receipt-continuity")

    def test_receipts_require_interruption_concurrency_and_post_loss_replay(self):
        self.check_phases("receipt-continuity", 7, "witness-recovery")

    def test_witness_recovery_requires_restart_replacement_and_final_replay(self):
        self.check_phases("witness-recovery", 7, "witness-handoff")

    def test_witness_handoff_requires_both_acceptances_and_final_recovery(self):
        self.check_phases("witness-handoff", 7, "wal-promotion")

    def test_timeline_rotation_requires_post_cleanup_recovery(self):
        self.check_phases("timeline-rotation", 8, "wal-promotion")

    def test_write_guard_requires_outage_pending_effect_and_recovery(self):
        self.check_phases("wal-writes", 5, "wal-coverage")

    def test_promotion_requires_both_timelines_and_both_deletions(self):
        self.check_phases("wal-promotion", 7, "wal-rotation")

    def test_rotation_requires_interruption_and_all_restores(self):
        self.check_phases("wal-rotation", 6, "pitr")

    def test_wal_coverage_also_requires_both_recoveries(self):
        self.check_phases("wal-coverage", 10, "pitr")

    def test_capacity_needs_the_long_window_and_both_physical_restores(self):
        self.check_phases("wal-capacity", 6, "pitr")

    def test_both_pitr_recoveries_required(self):
        self.check_phases("pitr", 5, "origin-loss")

    def test_provision_requires_all_seven_phases_including_cleanup(self):
        self.check_phases("provision", 7, "domains")

    def check_phases(self, drill, count, shorter):
        (self.root / "recovery").mkdir()
        script = self.root / "recovery" / ("provision.py" if drill == "provision" else "rehearse.sh")
        line = "print('{}')\n" if drill == "provision" else "echo '{}'\n"
        complete = EVIDENCE[drill]
        self.assertEqual(len(complete), count)
        invalid = [complete[:i] + complete[i + 1:] for i in range(len(complete))]
        invalid.extend((EVIDENCE[shorter], complete[::-1], complete + complete[-1:]))
        for markers in invalid:
            with self.subTest(markers=markers):
                script.write_text("".join(line.format(marker) for marker in markers))
                with self.assertRaisesRegex(RuntimeError, "missing"):
                    run(self.root, drill)

    def test_four_identical_lines_do_not_prove_four_phases(self):
        (self.root / "rehearse-deletion.py").write_text(
            "for _ in range(4): print('PASS crash during purge, rollback and durable lease')\n"
        )
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            run(self.root, "deletion")

    def test_late_process_failure_cannot_be_hidden_by_success_markers(self):
        (self.root / "rehearse-migration.sh").write_text(
            "echo 'PASS 3 -> 12 migrations'\n"
            "echo 'PASS 8 -> 12 migrations'\n"
            "echo 'PASS migration, interrupted boot, isolated restore, client compatibility and restart'\n"
            "exit 17\n"
        )
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            run(self.root, "migration")
        self.assertEqual(failure.exception.returncode, 17)


class RehearsalStagingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lab = self.root / "lab"
        self.lab.mkdir()
        self.server = self.root / "server"
        for folder in ("Sources", "Tests", "recovery"):
            (self.server / folder).mkdir(parents=True)
        for file in ("Package.swift", "Package.resolved", "Sources/Server.swift"):
            (self.server / file).write_text("current")
        self.deletion = self.root / ".drills/65/server"
        self.migration = self.root / ".drills/66/server"
        tests = Path("Tests/SmartShoppingListServerTests")
        self.host = tests / "Resilience/DeletionRehearsalServer.swift"
        (self.deletion / self.host.parent).mkdir(parents=True)
        (self.deletion / self.host).write_text("pinned")
        (self.deletion / "rehearse-deletion.py").write_text("pinned")
        (self.deletion / ".env").write_text("excluded")
        (self.migration / tests / "Migration").mkdir(parents=True)
        for file in ("LegacyShoppingData.swift", "LegacySnapshot.swift", "MigrationRehearsalTests.swift"):
            (self.migration / tests / "Migration" / file).write_text("pinned")
        (self.migration / "rehearse-migration.sh").write_text("pinned")
        (self.migration / "Package.swift").write_text("excluded")

    def test_fallback_is_test_only_and_local_suite_wins(self):
        (self.server / self.host.parent).mkdir(parents=True)
        (self.server / self.host).write_text("current")
        (self.server / "rehearse-deletion.py").write_text("current")
        stage(self.root, self.lab)
        self.assertEqual((self.lab / "Package.swift").read_text(), "current")
        self.assertEqual((self.lab / self.host).read_text(), "current")
        self.assertEqual((self.lab / "rehearse-deletion.py").read_text(), "current")
        self.assertEqual((self.lab / "rehearse-migration.sh").read_text(), "pinned")
        self.assertFalse((self.lab / ".env").exists())
        self.assertFalse((self.server / "rehearse-migration.sh").exists())

    def test_partial_local_suite_cannot_mix_revisions(self):
        (self.server / "rehearse-deletion.py").write_text("current")
        with self.assertRaisesRegex(RuntimeError, "incomplete rehearsal #65"):
            stage(self.root, self.lab)

    def test_missing_pinned_file_is_fatal(self):
        (self.deletion / self.host).unlink()
        with self.assertRaisesRegex(RuntimeError, "incomplete rehearsal #65"):
            stage(self.root, self.lab)
