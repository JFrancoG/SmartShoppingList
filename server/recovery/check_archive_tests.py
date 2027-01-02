"""Reject missing or skipped recovery and CI checks."""
from collections import Counter
from pathlib import Path
import unittest


def modules(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from modules(item)
        else:
            yield type(item).__module__


if __name__ == "__main__":
    root = str(Path(__file__).resolve().parent)
    suite = unittest.defaultTestLoader.discover(root)
    counts = Counter(modules(suite))
    for module, minimum in (
        ("test_archive", 11),
        ("test_vault", 6),
        ("test_monitor", 13),
        ("test_backup_coverage", 21),
        ("test_ci_rehearsals", 52),
        ("test_capacity", 9),
        ("test_origin_loss", 3),
        ("test_network_partition", 4),
        ("test_redundancy", 5),
        ("test_outcomes", 5),
        ("test_availability", 7),
        ("test_traffic", 7),
        ("test_workers", 6),
        ("test_identity", 7),
        ("test_domains", 5),
        ("test_provision", 7),
        ("test_hosting", 9),
        ("test_hosting_budget", 17),
        ("test_pitr", 10),
        ("test_wal_capacity", 12),
        ("test_wal_coverage", 12),
        ("test_wal_rotation", 15),
        ("test_promotion_archive", 13),
        ("test_timeline_rotation", 14),
        ("test_witness_handoff", 10),
        ("test_witness_recovery", 12),
        ("test_receipt_continuity", 11),
        ("test_interrupted_deletion", 6),
        ("test_receipt_recovery", 9),
        ("test_joint_handoff", 8),
        ("test_pending_handoff", 8),
        ("test_dual_loss", 9),
        ("test_evidence_retention", 12),
        ("test_retained_recovery", 9),
        ("test_coordinated_retention", 10),
        ("test_live_rotation", 12),
        ("test_live_deletions", 10),
        ("test_live_backups", 14),
        ("test_live_promotion", 16),
        ("test_interrupted_backup", 14),
        ("test_promotion_deletions", 10),
        ("test_http_deletions", 12),
        ("test_client_restart", 12),
        ("test_inflight_coverage", 12),
        ("test_registry_load", 14),
        ("test_bounded_admission", 15),
        ("test_traffic_readiness", 15),
        ("test_mixed_load", 15),
        ("test_selective_admission", 15),
        ("test_admission_diagnostics", 14),
        ("test_fair_admission", 15),
        ("test_service_load", 14),
        ("test_service_diagnostics", 10),
        ("test_fast_rearm", 17),
        ("test_crossed_rearm", 14),
        ("test_host_latency", 19),
        ("test_cancel_pressure", 17),
        ("test_load_generator", 18),
        ("test_read_wait", 20),
        ("test_pool_size", 17),
        ("test_group_load", 13),
        ("test_read_concentration", 14),
        ("test_burst_order", 14),
        ("test_adverse_report", 12),
    ):
        if counts[module] < minimum:
            raise SystemExit(f"Expected at least {minimum} tests in {module}")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.expectedFailures:
        raise SystemExit("Recovery tests must pass without omissions")
