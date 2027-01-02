"""Stage the two pending test suites and require their end-to-end evidence in CI."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import burst_order
from group_load import ALL_PROFILES as GROUP_PROFILES
from load_generator import GENERATORS
from read_control import controls as read_controls
from mixed_reports import CASES, mixed_reports
from service_objectives import CONTROL_PREFIX, CROSS_ORDER, PROFILES, prepared_controls, reports as service_reports

TESTS = Path("Tests/SmartShoppingListServerTests")
# Temporary sources for the stacked PR. Never bring in another branch's server or package.
FIXTURES = {
    "65": (
        Path("rehearse-deletion.py"),
        TESTS / "Resilience/DeletionRehearsalServer.swift",
    ),
    "66": (
        Path("rehearse-migration.sh"),
        TESTS / "Migration/LegacyShoppingData.swift",
        TESTS / "Migration/LegacySnapshot.swift",
        TESTS / "Migration/MigrationRehearsalTests.swift",
    ),
}

PARTITION_PHASES = (
    "PASS partition, live primary, lingering session and stale standby blocked",
    "PASS partition, replay through fence and old primary rejected after restart",
)

REDUNDANCY_PHASES = (
    *PARTITION_PHASES,
    "PASS redundancy, verified rebuild from promoted writer and synchronous replay",
    "PASS redundancy, both receipts on read-only replacement after writer outage",
)

PITR_PHASES = (
    "PASS pitr, verified physical base and continuous WAL in both vaults",
    "PASS pitr, missing and corrupt WAL and incomplete deletion history rejected",
    "PASS pitr, last archived commit recovered and both deletions applied",
    "PASS pitr, timestamp excludes later commit and preserves both deletions",
    "PASS pitr, both isolated targets verified after source loss",
)

PROMOTED = (
    "PASS promotion, verified synchronous receipt and destroyed original writer",
    "PASS promotion, both vaults verified across the timeline switch",
)


def dual_phases(lost):
    return (
        "PASS joint, physical replica and two failover slots ready",
        f"PASS dual {lost}, both clusters destroyed and isolated promotion verified",
        f"PASS dual {lost}, survivor alone kept acceptance fenced",
        f"PASS dual {lost}, retained slot seeded a replacement still in quarantine",
        f"PASS dual {lost}, divergent evidence refused and both senders verified",
        "PASS joint, original and new acceptances confirmed in order",
        "PASS joint, worker resumed with both histories intact",
        f"PASS dual {lost}, both deletions replayed after losing the promoted writer",
    )


def retention_phases(lost=None):
    before = (
        "PASS joint, physical replica and two failover slots ready",
        "PASS retention, pending job protected even at expiry",
        "PASS retention, terminal cleanup kept only the purged position",
        "PASS retention, dependent backup blocked expiry until two verified copies",
        "PASS retention, early expiry and divergent evidence refused",
        "PASS retention, expired prefix removed synchronously with cleanup still fenced",
        "PASS retention, restart cleaned both vaults and rejected obsolete restore",
    )
    resumed = "PASS retention, worker resumed and next acceptance kept its original sequence"
    if lost is None:
        return (*before, resumed, "PASS retention, retained backup replayed only the remaining deletions")
    return (
        *before,
        f"PASS retained {lost}, subscriber destroyed after expiry with pending work fenced",
        f"PASS retained {lost}, original slot copied only the retained suffix in quarantine",
        f"PASS retained {lost}, expired positions and divergent evidence refused",
        f"PASS retained {lost}, both senders proved synchronous apply before readmission",
        resumed,
        f"PASS retained {lost}, rebuilt history replayed only positions two and three",
    )


COORDINATED_START = (
    "PASS coordinated, original physical base and two synchronous stores ready",
    "PASS coordinated, pending purge refused and old evidence held independently",
    "PASS coordinated, three bases sealed and later deletion confirmed beyond WAL",
)


def promotion_phases(*, interrupted=False, deletions=False, http=False, restart=False, inflight=False,
                     load=None, bounded=False, readiness=False, mixed=None):
    http = http or restart or inflight or load is not None

    def coverage(*markers):
        return tuple("PASS inflight, " + marker for marker in markers) if inflight else ()

    def responses(*markers):
        return tuple("PASS HTTP deletions, " + marker for marker in markers) if http else ()

    def admission(*markers):
        return tuple("PASS promotion deletions, " + marker for marker in markers) if deletions else ()

    client = (
        "PASS client restart, original receipt reconciled after promotion and cleanup ran once",
        "PASS client restart, retryable reply survived exit with local data intact",
        "PASS client restart, both receipts reopened without resubmission or repeated cleanup",
    ) if restart else (
        *responses("original operation reconciled and fresh challenge issued on promoted host"),
        *coverage("receipt loss before dispatch preserved the original challenge",
                  "witness loss withheld private status and session replies",
                  "reconnection and readmission could not release stale replies"),
        *responses("interrupted synchronous commit withheld acceptance and both session signals"),
        *coverage("witness lost during synchronous commit without early acceptance",
                  "verified replacement still required independent job confirmation"),
    )

    if mixed:
        extra = fair = final = ()
        if mixed == "selective":
            label = f"PASS selective admission, {load}"
            extra = (f"{label} overflow isolated and expired queue reused",
                     f"{label} reserved slot isolated until real sender loss",
                     f"{label} late refusal preserved the original withdrawal")
            gate = f"PASS fair admission, {load}"
            fair = (f"PASS fast rearm, {load} loss between probes kept traffic closed",
                    f"PASS service load, {load} shared items, replays and deletion evidence reconciled",
                    f"{gate} mixed traffic reconciled with reserved waiting places",
                    f"{gate} expired submission and cancellation left the challenge intact",
                    f"{gate} FIFO cancellation fenced submission and preserved both sessions",
                    f"{gate} sender loss discarded both waiting mutations")
            final = (f"{label} refusal and withdrawal causes verified",
                     f"{gate} fresh queued submission confirmed exactly once")
        else:
            label = f"PASS mixed load, {load} {mixed}"
        client = (
            *responses("original operation reconciled and fresh challenge issued on promoted host"),
            *extra,
            f"{label} mixed HTTP and synchronous writes reconciled",
            *fair,
            f"{label} sender loss fenced traffic and worker",
            f"{label} recent sample could not authorize a new deletion",
            f"{label} stalled submission drained once without early reopening",
            f"{label} confirmed receipts and sessions restored",
            *final,
        )
    elif readiness:
        client = (
            *responses("original operation reconciled and fresh challenge issued on promoted host"),
            f"PASS readiness, {load} cold and expired routes required two fresh probes",
            f"PASS readiness, {load} loss withdrew traffic through verified sender replacement",
            f"PASS readiness, {load} busy host stayed alive without taking new traffic",
            f"PASS readiness, {load} recovered replication alone could not reopen traffic",
            f"PASS readiness, {load} confirmed both operations before restoring traffic",
        )
    elif load:
        pressure = (
            f"PASS bounded admission, {load} refused mutation intact and resumed one waiting read",
            f"PASS bounded admission, {load} refused overflow and expired one private read",
            f"PASS bounded admission, {load} reserved probes stayed responsive and queue was reusable",
            f"PASS bounded admission, {load} released permits without confirming the pending deletion",
        ) if bounded else (
            f"PASS registry load, {load} delayed while confirmed sessions remained available",
            f"PASS registry load, {load} blocked both connections and queued the burst",
            f"PASS registry load, {load} drained without releasing the unconfirmed job",
        )
        client = (
            *responses("original operation reconciled and fresh challenge issued on promoted host"),
            f"PASS registry load, {load} baseline advanced both independent histories",
            f"PASS registry load, {load} outage fenced requests and worker until verified readmission",
            *pressure,
        )

    deletions = deletions or http
    interrupted = interrupted or deletions
    lost = ("PASS interrupted backup, active sender lost and incomplete transfer rejected",)
    replaced = (
        "PASS interrupted backup, fresh promoted backup verified against archived WAL",
        "PASS interrupted backup, missing replacement, history and WAL blocked release",
    )
    restored = ("PASS interrupted backup, promoted base recovered the post-backup commit and deletion",)
    return (
        *COORDINATED_START,
        "PASS live rotation, three isolated restores verified with publisher online",
        *((f"PASS registry load, physical replay could not replace {load}",) if load else ()),
        *(("PASS client restart, submitted receipt survived exit before source reply",) if restart else
          responses("original connection closed after acceptance before response")),
        *admission("accepted job still unconfirmed on the original writer"),
        *(lost if interrupted else ()),
        "PASS live promotion, writer lost between vaults with an acknowledged open segment",
        *responses("four admission states returned bounded retryable responses"),
        *admission("admission and worker blocked until sender verification",
                   "original operation confirmed only with both histories"),
        *client,
        *responses("both private receipts and four sessions reconciled without duplicate exchange"),
        *((f"PASS registry load, {load} reconciled with one exchange per account",) if load else
          admission("delayed receipt held commit and retries exchanged once")),
        "PASS live promotion, both original subscriptions followed the promoted writer",
        *admission("missing and divergent receipts blocked vault retirement"),
        "PASS live promotion, stale cleaner and incomplete branch blocked retirement",
        *(replaced if interrupted else ()),
        "PASS live promotion, new WAL verified before resuming interrupted evidence release",
        *(("PASS live deletions, missing last receipt blocked recovery after source and vault loss",)
          if deletions else ()),
        "PASS live promotion, parent restored with the surviving deletion after second loss",
        *(restored if interrupted else ()),
        "PASS live promotion, child recovered all four changes and the pending confirmation",
        "PASS interrupted backup, six isolated physical restores verified" if interrupted else
        "PASS live promotion, five isolated physical restores verified",
        *admission("all three pending accounts purged on each final restore"),
    )


EVIDENCE = {
    "selective-admission": (promotion_phases(load="witness", mixed="selective")
                            + promotion_phases(load="receipts", mixed="selective")),
    "mixed-load": tuple(marker for registry, mode in CASES
                        for marker in promotion_phases(load=registry, mixed=mode)),
    "traffic-readiness": (promotion_phases(load="witness", readiness=True)
                          + promotion_phases(load="receipts", readiness=True)),
    "bounded-admission": (promotion_phases(load="witness", bounded=True)
                          + promotion_phases(load="receipts", bounded=True)),
    "registry-load": promotion_phases(load="witness") + promotion_phases(load="receipts"),
    "inflight-coverage": promotion_phases(inflight=True),
    "client-restart": promotion_phases(restart=True),
    "http-deletions": promotion_phases(http=True),
    "promotion-deletions": promotion_phases(deletions=True),
    "interrupted-backup": promotion_phases(interrupted=True),
    "live-promotion": promotion_phases(),
    "live-backups": (
        *COORDINATED_START,
        "PASS live rotation, three isolated restores verified with publisher online",
        "PASS live backups, base 1 streamed during removal and partial delivery resumed",
        "PASS live backups, base 2 streamed during removal and partial delivery resumed",
        "PASS live backups, incomplete history, missing WAL and damaged base blocked release",
        "PASS live rotation, final post-cleanup commit archived in both vaults",
        "PASS live deletions, missing last receipt blocked recovery after source and vault loss",
        "PASS live deletions, early restore replayed all three pending deletions",
        "PASS live backups, new base 1 recovered all changes and deletions",
        "PASS live backups, new base 2 recovered all changes and deletions",
        "PASS live deletions, latest restore matched three confirmations and four changes before purge",
        "PASS live backups, seven isolated physical restores verified",
    ),
    "live-deletions": (
        *COORDINATED_START,
        "PASS live rotation, three isolated restores verified with publisher online",
        "PASS live deletions, third acceptance during WAL removal survived interrupted cleanup",
        "PASS live deletions, stale release and faulty receipts blocked before witness removal",
        "PASS live deletions, fourth acceptance survived interrupted evidence release and retry",
        "PASS live rotation, final post-cleanup commit archived in both vaults",
        "PASS live deletions, missing last receipt blocked recovery after source and vault loss",
        "PASS live deletions, early restore replayed all three pending deletions",
        "PASS live deletions, latest restore matched three confirmations and four changes before purge",
        "PASS live deletions, five isolated physical restores verified",
    ),
    "live-rotation": (
        *COORDINATED_START,
        "PASS live rotation, three isolated restores verified with publisher online",
        "PASS live rotation, partial publication and missing suffix blocked cleanup",
        "PASS live rotation, WAL advanced during removal and the sealed cleanup resumed",
        "PASS live rotation, WAL advanced during interrupted evidence release",
        "PASS live rotation, final post-cleanup commit archived in both vaults",
        "PASS live rotation, both successors recovered and all concurrent commits and deletions verified",
        "PASS live rotation, five isolated physical restores verified",
    ),
    "coordinated-retention": (
        *COORDINATED_START,
        "PASS coordinated, original target required both independent deletions",
        "PASS coordinated, both successors recovered without the expired event",
        "PASS coordinated, obsolete restore, divergent evidence and missing shared WAL refused",
        "PASS coordinated, hold survived interrupted cleanup until both vaults agreed",
        "PASS coordinated, interrupted receipt removal resumed without reviving the held event",
        "PASS coordinated, both remaining bases replayed only the later deletion",
        "PASS coordinated, five isolated physical restores verified",
    ),
    "retained-recovery": retention_phases("witness") + retention_phases("receipts"),
    "evidence-retention": retention_phases(),
    "dual-loss": dual_phases("witness") + dual_phases("receipts"),
    "pending-handoff": (
        "PASS joint, physical replica and two failover slots ready",
        "PASS pending, first deletion independently confirmed",
        "PASS pending, writer lost in SyncRep with second receipt unapplied",
        "PASS pending, isolated promotion covered the exact operation and both origins",
        "PASS pending, original subscription replayed receipt without lifting quarantine",
        "PASS pending, stale grant and missing or divergent proofs refused",
        "PASS pending, verified senders and original job admitted together",
        "PASS pending, original status recovered and worker finished once",
        "PASS pending, both deletions replayed after losing the promoted writer",
    ),
    "joint-handoff": (
        "PASS joint, physical replica and two failover slots ready",
        "PASS joint, both durable origins covered before promotion",
        "PASS joint, isolated subscribers and inherited grant refused",
        "PASS joint, altered witness and missing or divergent proofs refused",
        "PASS joint, both subscriptions held commits and stale sender grants failed",
        "PASS joint, original and new acceptances confirmed in order",
        "PASS joint, worker resumed with both histories intact",
        "PASS joint, both deletions replayed after losing both writers",
    ),
    "receipt-recovery": (
        "PASS receipts, two synchronous stores and missing receipt rollback verified",
        "PASS receipt recovery, original store destroyed after two confirmed deletions",
        "PASS receipt recovery, stale checkpoint and incomplete or divergent copies refused",
        "PASS receipt recovery, reseeded with retained slot and rotated reader still fenced",
        "PASS receipt recovery, replacement held synchronous commit before readmission",
        "PASS receipt recovery, third acceptance and resumed worker followed by writer loss",
        "PASS receipt recovery, three deletions replayed and control account retained",
    ),
    "interrupted-deletion": (
        "PASS receipts, two synchronous stores and missing receipt rollback verified",
        "PASS interruption, cancel local signals withheld and worker blocked",
        "PASS interruption, cancel reconciled against both subscribers",
        "PASS interruption, disconnect local signals withheld and worker blocked",
        "PASS interruption, disconnect reconciled against both subscribers",
        "PASS interruption, writer lost during pending apply and recovery refused",
        "PASS interruption, incomplete recovery kept in quarantine",
    ),
    "receipt-continuity": (
        "PASS receipts, two synchronous stores and missing receipt rollback verified",
        "PASS receipts, witness ahead and reply held before receipt apply",
        "PASS receipts, interrupted subscriber restarted and pending receipt applied",
        "PASS receipts, lost reply reconciled once and stale connection rejected",
        "PASS receipts, concurrent acceptances followed by immediate writer loss",
        "PASS receipts, stale incomplete and divergent evidence refused",
        "PASS receipts, three deletions replayed and control account retained",
    ),
    "witness-recovery": (
        "PASS witness recovery, encrypted snapshot and synchronous witness ready",
        "PASS witness recovery, stopped witness and refused unconfirmed commit",
        "PASS witness recovery, restarted subscriber revalidated before retry",
        "PASS witness recovery, original witness destroyed after two confirmations",
        "PASS witness recovery, replacement reseeded from verified writer and readmitted",
        "PASS witness recovery, three receipts and three witnessed acceptances verified",
        "PASS witness recovery, all three deletions replayed after writer loss",
    ),
    "witness-handoff": (
        "PASS witness, initial backup and synchronized failover slot verified",
        "PASS witness, first acceptance preserved after loss and promotion",
        "PASS witness, proof exchange and acceptance blocked during handoff",
        "PASS witness, same subscription resumed and pending commit waited for remote apply",
        "PASS witness, two distinct acceptances confirmed on the original witness",
        "PASS witness, archived cursor and journal gap refused before recovery",
        "PASS witness, both deletions replayed after losing both writers",
    ),
    "timeline-rotation": (
        *PROMOTED,
        "PASS timeline rotation, live parent and unverified replacements protected",
        "PASS timeline rotation, both PITR targets and latest state from all three bases verified",
        "PASS timeline rotation, expired restore, damaged history, shared WAL and journal gap rejected",
        "PASS timeline rotation, interrupted removal resumed only with intact live dependencies",
        "PASS timeline rotation, both child bases recovered from one vault with both deletions",
        "PASS timeline rotation, seven isolated recoveries verified",
    ),
    "wal-writes": (
        "PASS writes, initial denial and stale transaction rejected across admission windows",
        "PASS writes, missing WAL rolled back concurrent work and closed all public tables",
        "PASS writes, unchanged inventory and pending effect held until fresh dual proof",
        "PASS writes, three distinct deletions witnessed and no pending tokens",
        "PASS writes, worker and application shut down after recovery",
    ),
    "wal-promotion": (
        *PROMOTED,
        "PASS promotion, second writer lost and cross-timeline cleanup refused",
        "PASS promotion, incomplete WAL, history and deletion evidence rejected",
        "PASS promotion, new timeline restored with both receipts and both deletions",
        "PASS promotion, original timestamp restored with both deletions",
        "PASS promotion, verified both restores after two writer losses",
    ),
    "wal-rotation": (
        "PASS rotation, three physical generations verified in both vaults",
        "PASS rotation, oldest timestamp and replacement through latest WAL restored",
        "PASS rotation, expired restore and cleanup with missing shared WAL refused",
        "PASS rotation, interrupted removal resumed and verified in both vaults",
        "PASS rotation, both remaining bases restored with both deletions",
        "PASS rotation, all four restores verified after source loss",
    ),
    "pitr": PITR_PHASES,
    "wal-capacity": (
        PITR_PHASES[0],
        "PASS WAL capacity, PostgreSQL verified segment names across all fourteen projected days",
        *PITR_PHASES[1:],
    ),
    "wal-coverage": (
        "PASS wal, idle marker verified and missing witness blocked deletion",
        "PASS wal, expired grant denied in-flight commit and watchdog alerted",
        "PASS wal, partial and double outage, warning, escalation and write protection",
        "PASS wal, late retries stayed blocked until fresh dual coverage and drain",
        "PASS wal, historical gap revoked admission and fresh proof restored writes",
        *PITR_PHASES,
    ),
    "hosting": (
        "PASS hosting, 1/1 10 homes, 240 requests and 80 receipts",
        "PASS hosting, rebuilt, authenticated and removed disposable hosts",
    ),
    "provision": (
        "PASS provision, missing key and mixed environments rejected before startup",
        "PASS provision, isolated release profiles and authenticated shopping",
        "PASS provision, database outage and migration drift block readiness",
        "PASS provision, automatic restart and recreation with persistent volume",
        "PASS provision, encrypted backup verified and source removed",
        "PASS provision, new cluster, matching data and idempotent retry with Sandbox intact",
        "PASS provision, disposable projects and temporary recovery material removed",
    ),
    "domains": (
        "PASS domains, HTTPS trust, hostname and both associations checked",
        "PASS domains, source session and three pre-cutover invitations prepared",
        "PASS domains, certificate rotation, read-only trial, rollback and cutover",
        "PASS domains, operation replayed once and expired and revoked invitations denied",
        "PASS domains, original link accepted on destination with idempotent retry",
        "PASS domains, guest membership verified after shutdown",
    ),
    "identity": (
        "PASS identity, one validation while leased and rotated grant reused across processes",
        "PASS identity, late rotation revoked only the affected grant after takeover",
        "PASS identity, logout during validation preserved session revocation",
        "PASS identity, provider outage denied access and retry preserved uncertainty",
        "PASS identity, provider rejection isolated from the other grant",
        "PASS identity, deletion waited for rotation and revoked all pending credentials",
        "PASS identity, process loss respected lease expiry and preserved uncertainty",
        "PASS identity, restarted source respects rotation, logout and deletion",
    ),
    "workers": (
        *REDUNDANCY_PHASES,
        "PASS workers, expired, paused and probing workers refused with work due",
        "PASS workers, new deletion purged by destination while existing lease protected",
        "PASS workers, expired job reclaimed and delayed source reply ignored",
        "PASS workers, restarted source refused, single notification and matching replica",
        "PASS workers, original deletion receipt and client access verified after restart",
    ),
    "traffic": (
        *REDUNDANCY_PHASES,
        "PASS traffic, expired and stale leases rejected and pre-write rollback verified",
        "PASS traffic, pending request drained and verified destination serving the same client",
        "PASS traffic, rollback refused after lost reply and both retries preserved",
        "PASS traffic, access and revoked sessions verified after restart",
    ),
    "availability": (
        *REDUNDANCY_PHASES,
        "PASS availability, live HTTP and SQL with blocked API requests and bounded admission",
        "PASS availability, synchronous replay, alert recovery and idempotent retries",
        "PASS availability, clients verified after protected writes resume",
    ),
    "outcomes": (
        *REDUNDANCY_PHASES,
        "PASS outcomes, committed and rolled-back operations with pending Apple effects after restart",
        "PASS outcomes, receipts reconciled, revocations confirmed and single subscription owner",
        "PASS outcomes, repeated reconciliation without duplicate effects or drift",
    ),
    "redundancy": (
        *REDUNDANCY_PHASES,
        "PASS redundancy, synchronized restart and idempotent retries",
    ),
    "partition": (
        *PARTITION_PHASES,
        "PASS partition, single writer after source return and target restart",
    ),
    "origin-loss": (
        "PASS origin loss, synchronous replay, destroyed primary and verified standby",
        "PASS origin loss, committed changes, idempotent retry and verified restart",
    ),
    "cutover": (
        "PASS cutover checks, drained source, rejected reconnect and rolled back interrupted admission",
        "PASS cutover, single writer, resumed deletion and rejected readmission",
    ),
    "capacity": ("PASS capacity small, verified recovery and concurrent requests",),
    "integrated": (
        "PASS integrated 3 -> 12, encrypted restore, migration, deletion replay, reconciliation and restart",
        "PASS integrated 8 -> 12, encrypted restore, migration, deletion replay, reconciliation and restart",
    ),
    "migration": (
        "PASS 3 -> 12 migrations",
        "PASS 8 -> 12 migrations",
        "PASS migration, interrupted boot, isolated restore, client compatibility and restart",
    ),
    "deletion": (
        "PASS concurrent submission, replay and lost HTTP response after commit",
        "PASS crash during purge, rollback and durable lease",
        "PASS automatic lease recovery, provider outage, deferred retries and shared data",
        "PASS original receipt, one completed job, both synthetic revocations and cleanup",
    ),
}


def stage(workspace, destination):
    """Populate an empty lab. Use an entire suite from one revision or stop."""
    if any(destination.iterdir()):
        raise RuntimeError("expected an empty staging directory")
    server = workspace / "server"
    for item in ("Package.swift", "Package.resolved"):
        shutil.copy2(server / item, destination / item)
    for item in ("Sources", "Tests", "recovery"):
        shutil.copytree(server / item, destination / item, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
    for number, paths in FIXTURES.items():
        local = any((server / path).exists() for path in paths)
        source = server if local else workspace / ".drills" / number / "server"
        if not all((source / path).is_file() for path in paths):
            raise RuntimeError(f"incomplete rehearsal #{number}")
        for path in paths:
            if not (destination / path).exists():
                (destination / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source / path, destination / path)
        print(f"Rehearsal #{number} from {'current checkout' if local else 'pinned checkout'}")


def timing_report(output, drill, names):
    prefix = drill.upper() + " "
    reports = [line for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != 1:
        raise RuntimeError(f"expected one {drill} report")
    report = json.loads(reports[0].removeprefix(prefix))
    if (not isinstance(report, dict) or set(report) != set(names)
            or not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in report.values())
            or not all(report[a] < report[b] for a, b in zip(names, names[1:]))):
        raise RuntimeError(f"invalid {drill} timings")
    return reports[0]


def availability_report(output):
    return timing_report(output, "availability", ("detected_ms", "resumed_ms", "verified_write_ms"))


def traffic_report(output):
    return timing_report(output, "traffic", ("read_ms", "receipt_ms"))


def promotion_report(output):
    reports = [line for line in output.splitlines() if line.startswith("PROMOTION ")]
    if len(reports) != 1:
        raise RuntimeError("expected one promotion report")
    report = json.loads(reports[0].removeprefix("PROMOTION "))
    counts = ("parent_segments", "child_segments", "wal_bytes", "base_bytes", "history_bytes")
    times = ("promotion_s", "loss_to_verified_s", "latest_s", "earlier_s")
    if (not isinstance(report, dict) or set(report) != set(counts + times)
            or not all(type(report[k]) is int and report[k] > 0 for k in counts)
            or not 3 <= report["parent_segments"] <= 16 or not 2 <= report["child_segments"] <= 16
            or report["wal_bytes"] != (report["parent_segments"] + report["child_segments"]) * 16 * 1024**2
            or not all(type(report[k]) in (float, int) and math.isfinite(report[k]) and report[k] > 0 for k in times)
            or report["loss_to_verified_s"] < report["latest_s"]):
        raise RuntimeError("invalid promotion evidence")
    return reports[0]


def rotation_report(output):
    reports = [line for line in output.splitlines() if line.startswith("ROTATION ")]
    if len(reports) != 1:
        raise RuntimeError("expected one rotation report")
    report = json.loads(reports[0].removeprefix("ROTATION "))
    counts = {"removed_wal", "retained_wal", "released_wal_bytes", "remaining_bases"}
    segment = 16 * 1024**2
    if (not isinstance(report, dict) or set(report) != counts | {"before", "after"}
            or any(type(report[key]) is not int for key in counts)
            or report["remaining_bases"] != 2 or report["removed_wal"] < 1
            or report["retained_wal"] < 6 or report["retained_wal"] + report["removed_wal"] > 16
            or report["released_wal_bytes"] != report["removed_wal"] * segment):
        raise RuntimeError("invalid rotation evidence")
    check_rotation_sizes(report, report["retained_wal"], report["removed_wal"])
    return reports[0]


def timeline_report(output):
    reports = [line for line in output.splitlines() if line.startswith("TIMELINE ")]
    if len(reports) != 1:
        raise RuntimeError("expected one timeline report")
    report = json.loads(reports[0].removeprefix("TIMELINE "))
    counts = {"parent_removed", "child_removed", "child_kept", "remaining_bases"}
    if (not isinstance(report, dict) or set(report) != counts | {"before", "after"}
            or any(type(report[key]) is not int for key in counts)
            or report["remaining_bases"] != 2 or not 3 <= report["parent_removed"] <= 16
            or report["child_removed"] < 2 or report["child_kept"] < 6
            or report["child_removed"] + report["child_kept"] > 16):
        raise RuntimeError("invalid timeline rotation evidence")
    check_rotation_sizes(report, report["child_kept"], report["parent_removed"] + report["child_removed"])
    return reports[0]


def check_rotation_sizes(report, kept, removed):
    segment = 16 * 1024**2
    for step in ("before", "after"):
        sizes = report[step]
        if (not isinstance(sizes, dict) or set(sizes) != {"vault_a", "vault_b"}
                or any(type(v) is not int for v in sizes.values()) or sizes["vault_a"] != sizes["vault_b"]):
            raise RuntimeError("invalid rotation inventory")
    if (report["after"]["vault_a"] <= kept * segment
            or report["before"]["vault_a"] - report["after"]["vault_a"] <= removed * segment):
        raise RuntimeError("invalid rotation savings")


def wal_report(output):
    reports = [line for line in output.splitlines() if line.startswith("WAL ")]
    if len(reports) != 1:
        raise RuntimeError("expected one WAL report")
    report = json.loads(reports[0].removeprefix("WAL "))
    if (not isinstance(report, dict) or set(report) != {"queued", "wal_bytes", "failures", "blocked_s", "remaining"}
            or not all(type(v) is int for v in report.values())
            or report["queued"] < 2 or report["wal_bytes"] < report["queued"] * 16 * 1024**2
            or report["failures"] < 1 or report["blocked_s"] != 840 or report["remaining"] != 0):
        raise RuntimeError("invalid WAL evidence")
    return reports[0]


def pitr_report(output, *, capacity=False):
    reports = [line for line in output.splitlines() if line.startswith("PITR ")]
    if len(reports) != 1:
        raise RuntimeError("expected one PITR report")
    report = json.loads(reports[0].removeprefix("PITR "))
    counts = ("segments", "wal_bytes", "base_bytes")
    times = ("backup_s", "archive_age_s", "stage_s", "latest_s", "earlier_s", "loss_to_verified_s")
    if (not isinstance(report, dict) or set(report) != set(counts + times)
            or not all(type(report[k]) is int and report[k] > 0 for k in counts)
            or not (17 <= report["segments"] <= 64 if capacity else 3 <= report["segments"] <= 16)
            or report["wal_bytes"] != report["segments"] * 16 * 1024**2
            or not all(type(report[k]) in (float, int) and math.isfinite(report[k])
                       and report[k] > 0 for k in times)
            or report["loss_to_verified_s"] < report["stage_s"] + report["latest_s"]):
        raise RuntimeError("invalid PITR evidence")
    return reports[0]


def wal_capacity_report(output):
    from archive import Blocked
    from wal_capacity import number, report

    pitr = json.loads(pitr_report(output, capacity=True).removeprefix("PITR "))
    lines = [line for line in output.splitlines() if line.startswith("WAL_CAPACITY ")]
    if len(lines) != 1:
        raise RuntimeError("expected one WAL capacity report")
    try:
        result = json.loads(lines[0].removeprefix("WAL_CAPACITY "))
        data = result["measured"]
        expected = report(data)
        if (json.dumps(result, sort_keys=True) != json.dumps(expected, sort_keys=True)
                or data["base_bytes"] != pitr["base_bytes"]
                or number(data["last"]) - number(data["first"]) + 1 != pitr["segments"]
                or not expected["projected"]["high"]["full_slot"]):
            raise RuntimeError("inconsistent WAL capacity evidence")
    except (Blocked, KeyError, TypeError, ValueError) as error:
        raise RuntimeError("invalid WAL capacity evidence") from error
    return lines[0]


def hosting_report(output):
    reports = [line for line in output.splitlines() if line.startswith("HOSTING ")]
    if len(reports) != 1:
        raise RuntimeError("expected one hosting report")
    report = json.loads(reports[0].removeprefix("HOSTING "))
    row, = report["rounds"]
    if (report["vcpu"], report["gib"], row["homes"], row["items"]) != (1, 1, 10, 1380):
        raise RuntimeError("unexpected hosting profile")
    metrics = [report["snapshot_bytes"], report["backup_s"], report["rebuild_s"],
               row["wal_bytes"], row["db_bytes"]]
    for phase in ("separate", "shared"):
        load = row[phase]
        metrics.extend(load[k] for k in ("requests_s", "cpu_ms", "window_s"))
        metrics.extend(load["p95_ms"][k] for k in ("write", "replay", "read"))
    for peaks in (report["rebuild_peak_mib"], row["separate"]["peak_mib"], row["shared"]["peak_mib"]):
        metrics.extend(peaks[k] for k in ("app", "db"))
    if not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in metrics):
        raise RuntimeError("invalid hosting measurements")
    return reports[0]


def readiness_reports(output):
    prefix = "TRAFFIC_READINESS "
    reports = [json.loads(line[len(prefix):]) for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != 2:
        raise RuntimeError("expected two readiness reports")
    times = {"withdraw_ms", "submit_ms", "reopen_ms"}
    for report, registry in zip(reports, ("witness", "receipts")):
        if (not isinstance(report, dict) or set(report) != times | {"registry"}
                or report["registry"] != registry
                or not all(type(report[k]) in (float, int) and 0 < report[k] < math.inf for k in times)
                or not report["withdraw_ms"] < min(1000, report["submit_ms"])
                or report["submit_ms"] >= 5000 or report["reopen_ms"] >= 1000):
            raise RuntimeError("invalid readiness report")
    return [prefix + json.dumps(report, sort_keys=True) for report in reports]


def registry_reports(output, *, bounded=False):
    prefix = "BOUNDED_ADMISSION " if bounded else "REGISTRY_LOAD "
    reports = [json.loads(line[len(prefix):]) for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != 2:
        raise RuntimeError("expected two registry load reports")

    def positive(value):
        return type(value) in (float, int) and 0 < value < math.inf

    groups = {"transaction", "healthy_200", "offline_503", "free_200"}
    times = {"readmission", "submit_503"}
    if bounded:
        groups.add("overflow_503")
        times.update(("resumed_200", "queued_503", "reused_503"))
    else:
        groups.add("queued_200")
        times.update(("pause", "sync_wait", "drain", "status_200"))
    for report, registry in zip(reports, ("witness", "receipts")):
        if (not isinstance(report, dict) or set(report) != groups | times | {"registry"}
                or report["registry"] != registry or not all(positive(report[k]) for k in times)):
            raise RuntimeError("invalid registry load report")
        for group in groups:
            samples = report[group]
            if (not isinstance(samples, dict) or set(samples) != {"n", "min", "p50", "p95", "max"}
                    or type(samples["n"]) is not int or samples["n"] != 20
                    or not all(positive(samples[k]) for k in ("min", "p50", "p95", "max"))
                    or not samples["min"] <= samples["p50"] <= samples["p95"] <= samples["max"]
                    or (group != "transaction" and samples["max"] >= 5000)):
                raise RuntimeError("invalid registry load distribution")
        if bounded:
            if not (report["resumed_200"] < 1000 and report["overflow_503"]["max"] < 750
                    and report["free_200"]["max"] < report["reused_503"]
                    and 1000 <= report["queued_503"] < 2000 and 1000 <= report["reused_503"] < 2000
                    and report["queued_503"] + report["reused_503"] <= report["submit_503"] < 5000):
                raise RuntimeError("invalid bounded admission timings")
        elif not (250 <= report["pause"] <= report["sync_wait"] <= report["submit_503"] < 5000
                and report["pause"] <= report["status_200"] < 5000
                and report["pause"] <= report["queued_200"]["min"]
                and report["drain"] <= report["queued_200"]["max"]):
            raise RuntimeError("invalid saturation timings")
    return [prefix + json.dumps(report, sort_keys=True) for report in reports]


def inflight_failure(output, drill="inflight-coverage"):
    """Report known milestones and source locations without echoing request or database data."""
    expected = EVIDENCE[drill]
    count = 0
    locations = []
    for line in output.splitlines():
        if count < len(expected) and line == expected[count]:
            count += 1
        frame = re.search(r'/recovery/(\w+\.py)", line (\d+)', line)
        if frame:
            locations.append(f"{frame[1]}:{frame[2]}")
        locations.extend(re.findall(r"\b\w+\.swift:\d+(?::\d+)?", line))
        error = re.match(r"^([\w.]+(?:Error|Exception|Blocked)):", line)
        if error:
            locations.append(error[1])
        mismatch = re.fullmatch(r"archive\.Blocked: (expected HTTP \d{3}, received \d{3})", line)
        if mismatch:
            locations.append(mismatch[1])
    print(f"{drill} stopped after {count}/{len(expected)} ordered checks", file=sys.stderr)
    if count:
        print("Last verified:", expected[count - 1], file=sys.stderr)
    if locations:
        print("Failure trace:", " -> ".join(locations[-32:]), file=sys.stderr)


def run(server, drill, image=None, *, sustained=False, fast=False, leg=None, link_ms=None, prepared_cancel=False,
        generator=None, read_wait=False, read_control=False, pool_size=None, group_profile=None, burst=None):
    command = {
        "selective-admission": ["bash", "recovery/rehearse.sh", "--selective-admission"],
        "mixed-load": ["bash", "recovery/rehearse.sh", "--mixed-load"],
        "traffic-readiness": ["bash", "recovery/rehearse.sh", "--traffic-readiness"],
        "bounded-admission": ["bash", "recovery/rehearse.sh", "--bounded-admission"],
        "registry-load": ["bash", "recovery/rehearse.sh", "--registry-load"],
        "inflight-coverage": ["bash", "recovery/rehearse.sh", "--inflight-coverage"],
        "client-restart": ["bash", "recovery/rehearse.sh", "--client-restart"],
        "http-deletions": ["bash", "recovery/rehearse.sh", "--http-deletions"],
        "promotion-deletions": ["bash", "recovery/rehearse.sh", "--promotion-deletions"],
        "interrupted-backup": ["bash", "recovery/rehearse.sh", "--interrupted-backup"],
        "live-promotion": ["bash", "recovery/rehearse.sh", "--live-promotion"],
        "live-backups": ["bash", "recovery/rehearse.sh", "--live-backups"],
        "live-deletions": ["bash", "recovery/rehearse.sh", "--live-deletions"],
        "live-rotation": ["bash", "recovery/rehearse.sh", "--live-rotation"],
        "coordinated-retention": ["bash", "recovery/rehearse.sh", "--coordinated-retention"],
        "retained-recovery": ["bash", "recovery/rehearse.sh", "--retained-recovery"],
        "evidence-retention": ["bash", "recovery/rehearse.sh", "--evidence-retention"],
        "dual-loss": ["bash", "recovery/rehearse.sh", "--dual-loss"],
        "pending-handoff": ["bash", "recovery/rehearse.sh", "--pending-handoff"],
        "joint-handoff": ["bash", "recovery/rehearse.sh", "--joint-handoff"],
        "receipt-recovery": ["bash", "recovery/rehearse.sh", "--receipt-recovery"],
        "interrupted-deletion": ["bash", "recovery/rehearse.sh", "--interrupted-deletion"],
        "receipt-continuity": ["bash", "recovery/rehearse.sh", "--receipt-continuity"],
        "witness-recovery": ["bash", "recovery/rehearse.sh", "--witness-recovery"],
        "witness-handoff": ["bash", "recovery/rehearse.sh", "--witness-handoff"],
        "timeline-rotation": ["bash", "recovery/rehearse.sh", "--timeline-rotation"],
        "wal-writes": ["bash", "recovery/rehearse.sh", "--wal-writes"],
        "wal-promotion": ["bash", "recovery/rehearse.sh", "--wal-promotion"],
        "wal-rotation": ["bash", "recovery/rehearse.sh", "--wal-rotation"],
        "wal-coverage": ["bash", "recovery/rehearse.sh", "--wal-coverage"],
        "wal-capacity": ["bash", "recovery/rehearse.sh", "--wal-capacity"],
        "pitr": ["bash", "recovery/rehearse.sh", "--pitr"],
        "hosting": [sys.executable, "recovery/hosting.py", image or "smartshoppinglistserver:ci", "--quick"],
        "provision": [sys.executable, "recovery/provision.py", image or "smartshoppinglistserver:ci"],
        "domains": ["bash", "recovery/rehearse.sh", "--domains"],
        "identity": ["bash", "recovery/rehearse.sh", "--identity"],
        "workers": ["bash", "recovery/rehearse.sh", "--workers"],
        "traffic": ["bash", "recovery/rehearse.sh", "--traffic"],
        "availability": ["bash", "recovery/rehearse.sh", "--availability"],
        "outcomes": ["bash", "recovery/rehearse.sh", "--outcomes"],
        "redundancy": ["bash", "recovery/rehearse.sh", "--redundancy"],
        "partition": ["bash", "recovery/rehearse.sh", "--partition"],
        "origin-loss": ["bash", "recovery/rehearse.sh", "--origin-loss"],
        "cutover": ["bash", "recovery/rehearse.sh", "--cutover"],
        "capacity": ["bash", "recovery/rehearse.sh", "--capacity-small"],
        "integrated": ["bash", "recovery/rehearse.sh", "--integrated"],
        "migration": ["bash", "rehearse-migration.sh"],
        "deletion": [sys.executable, "rehearse-deletion.py"],
    }[drill]
    if leg is not None:
        if sustained or fast or type(leg) is not int or not 1 <= leg <= len(CROSS_ORDER):
            raise ValueError("use one crossover leg without other load options")
        sustained, fast = True, CROSS_ORDER[leg - 1]
    if fast and not sustained:
        raise ValueError("the short comparison always runs both schedules")
    if sustained:
        if drill != "selective-admission":
            raise ValueError("sustained load requires the admission comparison")
        command[-1] = "--sustained-fast-admission" if fast else "--sustained-admission"
    env = {key: os.environ[key] for key in ("HOME", "PATH")}
    if link_ms is not None:
        if (drill != "selective-admission" or type(link_ms) is not int or link_ms not in PROFILES
                or (sustained and leg is None)):
            raise ValueError("use a short comparison or a numbered leg with 0 or 10 ms")
        env["SL_LINK_MS"] = str(link_ms)
    if generator is not None:
        if generator not in GENERATORS or leg is None or link_ms is None:
            raise ValueError("use --generator with both --leg and --link-ms")
        env["SL_GENERATOR"] = generator
    if read_control:
        if drill != "selective-admission" or sustained or link_ms is not None or generator is not None:
            raise ValueError("use --read-control alone with short selective admission")
        env["SL_READ_CONTROL"] = env["SL_READ_WAIT"] = "1"
    if read_wait:
        if generator != "reserved":
            raise ValueError("use --read-wait with --generator reserved")
        env["SL_READ_WAIT"] = "1"
    if pool_size is not None:
        if not read_wait or type(pool_size) is not int or pool_size not in (2, 4):
            raise ValueError("use --pool-size 2 or 4 only with --read-wait")
        env["SL_READ_POOL_SIZE"] = str(pool_size)
    if group_profile is not None:
        if group_profile not in GROUP_PROFILES or pool_size is None or link_ms != 10:
            raise ValueError("group profiles require --pool-size and --link-ms 10")
        env["SL_GROUP_PROFILE"] = group_profile
    if burst is not None:
        burst_order.check_options(burst, group_profile, pool_size, leg)
        env["SL_BURST_ORDER"] = burst
    if prepared_cancel:
        if link_ms is None or sustained:
            raise ValueError("use --prepared-cancel only with a short --link-ms comparison")
        env["SL_PREPARED_CANCEL"] = "1"
    if leg is not None or link_ms is not None or read_control:
        # The environment above is already restricted, as in rehearse.sh --clean.
        command.insert(2, "--clean")
    if leg is not None:
        env["SL_CROSS_LEG"] = str(leg)
    result = subprocess.run(command, cwd=server, env=env, stdout=subprocess.PIPE, text=True)
    markers = tuple(line for line in result.stdout.splitlines() if line.startswith("PASS "))
    if result.returncode and drill in (
            "inflight-coverage", "registry-load", "bounded-admission", "traffic-readiness", "mixed-load",
            "selective-admission"):
        inflight_failure(result.stdout, drill)
    result.check_returncode()
    if markers != EVIDENCE[drill]:
        raise RuntimeError(f"{drill}: missing, duplicate or out-of-order rehearsal evidence")
    if drill in ("mixed-load", "selective-admission"):
        reports = mixed_reports(result.stdout, selective=drill == "selective-admission", pool_size=pool_size)
        if drill == "selective-admission":
            reports.extend(mixed_reports(result.stdout, fair=True, pool_size=pool_size))
            for schedule in ([fast] if sustained else [False, True]):
                reports.extend(service_reports(result.stdout, sustained, fast=schedule, leg=leg, link_ms=link_ms,
                                               generator=generator, read_wait=read_wait, pool_size=pool_size,
                                               group_profile=group_profile, burst=burst))
        if read_control:
            reports.extend(read_controls(result.stdout))
        if prepared_cancel:
            reports.extend(CONTROL_PREFIX + json.dumps(row, sort_keys=True)
                           for row in prepared_controls(result.stdout, link_ms))
        print(*reports, sep="\n")
    if drill == "traffic-readiness":
        print(*readiness_reports(result.stdout), sep="\n")
    if drill in ("registry-load", "bounded-admission"):
        print(*registry_reports(result.stdout, bounded=drill == "bounded-admission"), sep="\n")
    if drill == "timeline-rotation":
        print(timeline_report(result.stdout))
    if drill == "wal-promotion":
        print(promotion_report(result.stdout))
    if drill == "wal-rotation":
        print(rotation_report(result.stdout))
    if drill == "wal-coverage":
        print(wal_report(result.stdout))
    if drill == "wal-capacity":
        print(wal_capacity_report(result.stdout))
        print(pitr_report(result.stdout, capacity=True))
    if drill in ("pitr", "wal-coverage"):
        print(pitr_report(result.stdout))
    if drill == "hosting":
        print(hosting_report(result.stdout))
    if drill == "traffic":
        print(traffic_report(result.stdout))
    if drill == "availability":
        print(availability_report(result.stdout))
    if drill == "capacity":
        summaries = [line for line in result.stdout.splitlines() if line.startswith("CAPACITY ")]
        if len(summaries) != 1:
            raise RuntimeError("expected one capacity report")
        report = json.loads(summaries[0].removeprefix("CAPACITY "))
        if (report["profile"] != "small" or report["times_ms"]["stop_to_verified"] <= 0
                or [(r["clients"], r["requests"]) for r in report["load"]] != [(1, 75), (4, 300)]):
            raise RuntimeError("unexpected capacity report")
        print(summaries[0])
    print(*markers, sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("stage").add_argument("destination", type=Path)
    for name in EVIDENCE:
        command = commands.add_parser(name)
        if name == "selective-admission":
            command.add_argument("--burst-order", choices=burst_order.ORDERS + burst_order.EDGE_ORDERS,
                                 help="four connections, reference for writer-0..11, early/late for 1..11, "
                                      "other orders for 11..13")
            command.add_argument("--group-profile", choices=GROUP_PROFILES,
                                 help="select a group pattern or writer-N of 14 reads per cycle at 10 ms with --pool-size")
            command.add_argument("--pool-size", type=int, choices=(2, 4),
                                 help="verify and measure the promoted pool limit in a numbered --read-wait run")
            command.add_argument("--read-control", action="store_true",
                                 help="hold one then both application connections with synthetic group locks")
            command.add_argument("--read-wait", action="store_true",
                                 help="observe reads and the connection pool during a reserved generator run")
            command.add_argument("--generator", choices=GENERATORS,
                                 help="measure queue and HTTP times on one numbered link run")
            command.add_argument("--prepared-cancel", action="store_true",
                                 help="also cancel prepared jobs under controlled contention with --link-ms")
            command.add_argument("--link-ms", type=int, choices=PROFILES,
                                 help="local round-trip delay on one registry, short comparison or --leg")
            command.add_argument("--leg", type=int, choices=range(1, len(CROSS_ORDER) + 1),
                                 help="80 s per policy, run legs 1–4 in order (periodic, fast, fast, periodic)")
            command.add_argument("--fast-rearm", action="store_true", help="use completion hints with --sustained")
            command.add_argument("--sustained", action="store_true", help="run 60 seconds per policy and lab")
        if name in ("provision", "hosting"):
            command.add_argument("--image", help="local Release tag (default: smartshoppinglistserver:ci)")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.command == "stage":
        stage(root.parent, args.destination)
    else:
        run(root, args.command, getattr(args, "image", None), sustained=getattr(args, "sustained", False),
            fast=getattr(args, "fast_rearm", False), leg=getattr(args, "leg", None), link_ms=getattr(args, "link_ms", None),
            prepared_cancel=getattr(args, "prepared_cancel", False), generator=getattr(args, "generator", None),
            read_wait=getattr(args, "read_wait", False), read_control=getattr(args, "read_control", False),
            pool_size=getattr(args, "pool_size", None), group_profile=getattr(args, "group_profile", None),
            burst=getattr(args, "burst_order", None))
