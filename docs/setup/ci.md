# Minimal continuous integration

[Issue #26](https://github.com/JFrancoG/SmartShoppingList/issues/26) tracks the initial GitHub Actions validation and delivery. The workflow is [CI](../../.github/workflows/ci.yml).

## Checks and triggers

Pull requests targeting `main` and pushes to `main` run five independent jobs. The recovery stack also runs on pull requests targeting `codex/issue-54a-backup-recovery` ([#62](https://github.com/JFrancoG/SmartShoppingList/pull/62)), `codex/issue-54c-recovery-ci` ([#64](https://github.com/JFrancoG/SmartShoppingList/pull/64)), `codex/issue-54g-independent-recovery` ([#67](https://github.com/JFrancoG/SmartShoppingList/pull/67)), `codex/issue-54h-monitoring-retention` ([#68](https://github.com/JFrancoG/SmartShoppingList/pull/68)), `codex/issue-54i-rehearsal-ci` ([#69](https://github.com/JFrancoG/SmartShoppingList/pull/69)), `codex/issue-54j-restore-reconciliation` ([#70](https://github.com/JFrancoG/SmartShoppingList/pull/70)), `codex/issue-54k-integrated-recovery` ([#71](https://github.com/JFrancoG/SmartShoppingList/pull/71)), `codex/issue-54l-capacity-recovery` ([#72](https://github.com/JFrancoG/SmartShoppingList/pull/72)), `codex/issue-54m-single-writer` ([#73](https://github.com/JFrancoG/SmartShoppingList/pull/73)), `codex/issue-54n-origin-loss` ([#74](https://github.com/JFrancoG/SmartShoppingList/pull/74)), `codex/issue-54o-network-partition` ([#75](https://github.com/JFrancoG/SmartShoppingList/pull/75)), `codex/issue-54p-rebuild-redundancy` ([#76](https://github.com/JFrancoG/SmartShoppingList/pull/76)), `codex/issue-54q-uncertain-outcomes` ([#77](https://github.com/JFrancoG/SmartShoppingList/pull/77)), `codex/issue-54r-replica-availability` ([#78](https://github.com/JFrancoG/SmartShoppingList/pull/78)), `codex/issue-54s-traffic-cutover` ([#79](https://github.com/JFrancoG/SmartShoppingList/pull/79)), `codex/issue-54t-worker-handoff` ([#80](https://github.com/JFrancoG/SmartShoppingList/pull/80)), `codex/issue-54u-identity-handoff` ([#81](https://github.com/JFrancoG/SmartShoppingList/pull/81)), `codex/issue-54v-domain-continuity` ([#82](https://github.com/JFrancoG/SmartShoppingList/pull/82)), `codex/issue-54w-server-provisioning` ([#83](https://github.com/JFrancoG/SmartShoppingList/pull/83)), `codex/issue-54x-hosting-capacity` ([#84](https://github.com/JFrancoG/SmartShoppingList/pull/84)), `codex/issue-54y-point-in-time-recovery` ([#85](https://github.com/JFrancoG/SmartShoppingList/pull/85)), `codex/issue-54z-wal-coverage` ([#86](https://github.com/JFrancoG/SmartShoppingList/pull/86)), `codex/issue-54aa-wal-rotation` ([#87](https://github.com/JFrancoG/SmartShoppingList/pull/87)), `codex/issue-54ab-wal-promotion` ([#88](https://github.com/JFrancoG/SmartShoppingList/pull/88)), `codex/issue-54ac-wal-write-coverage` ([#89](https://github.com/JFrancoG/SmartShoppingList/pull/89)), `codex/issue-54ad-wal-timeline-rotation` ([#90](https://github.com/JFrancoG/SmartShoppingList/pull/90)), `codex/issue-54ae-deletion-witness-handoff` ([#91](https://github.com/JFrancoG/SmartShoppingList/pull/91)), `codex/issue-54af-deletion-witness-recovery` ([#92](https://github.com/JFrancoG/SmartShoppingList/pull/92)), `codex/issue-54ag-deletion-receipt-continuity` ([#93](https://github.com/JFrancoG/SmartShoppingList/pull/93)), `codex/issue-54ah-interrupted-deletion` ([#94](https://github.com/JFrancoG/SmartShoppingList/pull/94)), `codex/issue-54ai-receipt-recovery` ([#95](https://github.com/JFrancoG/SmartShoppingList/pull/95)), `codex/issue-54aj-joint-handoff` ([#96](https://github.com/JFrancoG/SmartShoppingList/pull/96)), `codex/issue-54ak-interrupted-handoff` ([#97](https://github.com/JFrancoG/SmartShoppingList/pull/97)), `codex/issue-54al-dual-loss` ([#98](https://github.com/JFrancoG/SmartShoppingList/pull/98)), `codex/issue-54am-evidence-retention` ([#99](https://github.com/JFrancoG/SmartShoppingList/pull/99)), `codex/issue-54an-retained-recovery` ([#100](https://github.com/JFrancoG/SmartShoppingList/pull/100)), `codex/issue-54ao-coordinated-retention` ([#101](https://github.com/JFrancoG/SmartShoppingList/pull/101)), `codex/issue-54ap-wal-capacity` ([#102](https://github.com/JFrancoG/SmartShoppingList/pull/102)), `codex/issue-54aq-live-rotation` ([#103](https://github.com/JFrancoG/SmartShoppingList/pull/103)), `codex/issue-54ar-live-deletions` ([#104](https://github.com/JFrancoG/SmartShoppingList/pull/104)), `codex/issue-54as-live-backups` ([#105](https://github.com/JFrancoG/SmartShoppingList/pull/105)), `codex/issue-54at-live-promotion` ([#106](https://github.com/JFrancoG/SmartShoppingList/pull/106)), `codex/issue-54au-interrupted-backup` ([#107](https://github.com/JFrancoG/SmartShoppingList/pull/107)), `codex/issue-54av-promotion-deletions` ([#108](https://github.com/JFrancoG/SmartShoppingList/pull/108)), `codex/issue-54aw-http-deletions` ([#109](https://github.com/JFrancoG/SmartShoppingList/pull/109)), `codex/issue-54-parallel-recovery` ([#110](https://github.com/JFrancoG/SmartShoppingList/pull/110)), `codex/issue-54ax-client-restart` ([#111](https://github.com/JFrancoG/SmartShoppingList/pull/111)), `codex/issue-54ay-inflight-coverage` ([#112](https://github.com/JFrancoG/SmartShoppingList/pull/112)), `codex/issue-54az-hosting-budget` ([#113](https://github.com/JFrancoG/SmartShoppingList/pull/113)), `codex/issue-54ba-registry-load` ([#114](https://github.com/JFrancoG/SmartShoppingList/pull/114)), `codex/issue-54bb-bounded-admission` ([#115](https://github.com/JFrancoG/SmartShoppingList/pull/115)), `codex/issue-54bc-traffic-readiness` ([#116](https://github.com/JFrancoG/SmartShoppingList/pull/116)), `codex/issue-54bd-mixed-load` ([#117](https://github.com/JFrancoG/SmartShoppingList/pull/117)), `codex/issue-54be-selective-admission` ([#118](https://github.com/JFrancoG/SmartShoppingList/pull/118)), `codex/issue-54bf-admission-diagnostics` ([#119](https://github.com/JFrancoG/SmartShoppingList/pull/119)), `codex/issue-54bg-fair-admission` ([#120](https://github.com/JFrancoG/SmartShoppingList/pull/120)), `codex/issue-54bh-service-objectives` ([#121](https://github.com/JFrancoG/SmartShoppingList/pull/121)), `codex/issue-54ci-rebalance` ([#122](https://github.com/JFrancoG/SmartShoppingList/pull/122)), `codex/issue-54bi-refusal-diagnostics` ([#123](https://github.com/JFrancoG/SmartShoppingList/pull/123)), `codex/issue-54bj-fast-rearm` ([#124](https://github.com/JFrancoG/SmartShoppingList/pull/124)), `codex/issue-54bk-hosting-options` ([#125](https://github.com/JFrancoG/SmartShoppingList/pull/125)), `codex/issue-54bl-backup-coverage` ([#126](https://github.com/JFrancoG/SmartShoppingList/pull/126)), `codex/issue-54bm-sustained-rearm` ([#127](https://github.com/JFrancoG/SmartShoppingList/pull/127)), `codex/issue-54bn-host-latency` ([#128](https://github.com/JFrancoG/SmartShoppingList/pull/128)), `codex/issue-54bo-sustained-latency` ([#129](https://github.com/JFrancoG/SmartShoppingList/pull/129)), `codex/issue-54bp-load-generator` ([#130](https://github.com/JFrancoG/SmartShoppingList/pull/130)), `codex/issue-54bq-read-wait` ([#131](https://github.com/JFrancoG/SmartShoppingList/pull/131)), `codex/issue-54br-pool-size` ([#132](https://github.com/JFrancoG/SmartShoppingList/pull/132)), `codex/issue-54bs-group-contention` ([#133](https://github.com/JFrancoG/SmartShoppingList/pull/133)), `codex/issue-54bt-read-concentration` ([#134](https://github.com/JFrancoG/SmartShoppingList/pull/134)), and `codex/issue-54bu-burst-order` ([#135](https://github.com/JFrancoG/SmartShoppingList/pull/135)). Remove the temporary targets once integrated. The workflow also supports manual runs. Superseded runs for the same PR/ref are cancelled.

- **Contract and design system:** Python validates the API contract/examples and the documented color pairs, generated reports and color assets. It also checks that the two recovery jobs cover each offline drill exactly once. Validation is read-only.
- **Server tests (Linux arm64):** the pinned Swift 6.4.0 image builds the server and all existing tests with `Package.resolved`, then executes Swift Testing against an isolated PostgreSQL service. The database name ends in `_testing`; the `db-test` host is already allowed by the test harness. Each job owns its temporary database, without published host ports or production credentials.
- **Recovery - backups and WAL (Linux amd64)** covers restore, reconciliation, total loss, point-in-time recovery, WAL archiving, rotation, promotions during live backups and deletions, registry load, bounded admission and traffic readiness.
- **Recovery - deletions and continuity (Linux amd64)** covers witnesses, receipts, evidence retention, monitoring, service continuity, migrations and deletion retries.
- **Server runtime image (Linux amd64)** builds the final Release image and starts it against disposable PostgreSQL with test Apple credentials and App Attest configuration. The [image check](../../scripts/check_server_image.sh) verifies migrations, the health response, the contract 0.6 requirement (426 for clients without it), authentication on compatible protected routes (401 without a session), and removal of the legacy todos routes. Startup also loads the bundled App Attest roots; no live Apple request is made. The same job runs the [isolated rebuild](../validation/issue-54-server-provisioning.md) using the exact local image ID and disposable Compose projects.

The ordinary server test database image matches `server/docker-compose.yml`. Images are pinned by digest and actions by commit SHA. The repository token only has `contents: read`, and checkout does not persist it. There is no deploy step, self-hosted runner, signing material or connection to Railway.

The repository checks have a 10-minute limit and each server job has 30 minutes. The server test and image jobs retain `server-ci-logs` and `server-image-ci-logs` for seven days when available, including failed runs. Explicit Bash uses GitHub's `-e -o pipefail` behavior so `tee` cannot hide a build or test failure. First-party warnings remain errors through `Package.swift`. [EXC-001](../dependency-exceptions.md) documents the existing exception.

## Recovery checks

The [rehearsals](../../server/recovery/README.md) run in two independent jobs with no `needs` dependency. YAML anchors reuse the setup definitions. Each runner checks out its own sources, stages a clean workspace and runs the archive tests as an unprivileged user. It builds [PostgreSQL 18.6 from a checksum-pinned archive](../../server/recovery/build_postgres.sh) and the locked Swift Debug suite in its own container. Clusters use private sockets and selected exercises use loopback. The physical standby receives changes over a private Unix socket.

| Job | Steps in the [#109 baseline](https://github.com/JFrancoG/SmartShoppingList/actions/runs/52339750687/job/161879748723) | Drills | Drill time | Estimated time with setup |
| --- | --- | ---: | ---: | ---: |
| `recovery-backups` | 9–18 and 30–36 | 17 | 9m 28s | 18m 05s |
| `recovery-continuity` | 19–29 and 37–51 | 26 | 9m 08s | 17m 45s |

The table describes the initial split. The original run took 27m 21s. These estimates add the same 8m 37s setup (steps 1–8) to each group, excluding queueing and teardown. [PR #110](https://github.com/JFrancoG/SmartShoppingList/actions/runs/52350103332) measured 13m 00s and 15m 44s respectively, with 13m of overlap and 28m 44s of combined runner time.

The current split is **21 drills in `recovery-backups` and 29 in `recovery-continuity`**. The [bounded admission drill](#bounded-deletion-admission--54-bb) now runs between registry load and traffic readiness in the first job. The second keeps in-flight coverage, mixed traffic and the comparison of admission policies. The sustained workload stays outside CI.

The table below estimates the effect of moving just `bounded-admission` using the recorded step and job durations. It adds that step to backups and subtracts it from continuity, keeping setup and all other timings fixed. The last column measures headroom against the 30-minute limit for the longer estimated job.

| Run | Backups observed | Continuity observed | Step moved | Backups estimated | Continuity estimated | Headroom |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [#119](https://github.com/JFrancoG/SmartShoppingList/actions/runs/52521362453) | 25m 23s | 26m 08s | 2m 02s | 27m 25s | 24m 06s | 2m 35s |
| [#120](https://github.com/JFrancoG/SmartShoppingList/actions/runs/52538906425) | 19m 37s | 26m 03s | 1m 59s | 21m 36s | 24m 04s | 5m 56s |
| [#121](https://github.com/JFrancoG/SmartShoppingList/actions/runs/52555446395) | 23m 14s | 28m 32s | 2m 19s | 25m 33s | 26m 13s | 3m 47s |

The smallest headroom across these runs increases from 1m 28s to an estimated 2m 35s. On #119 the longer job would have taken 1m 17s more. Runner speed varies. Check actual durations, overlap and completion on the same revision after the move.

After a successful build, each drill runs even if an earlier drill failed, unless the workflow was cancelled. A failure still fails its job. When adding a drill, assign it to one job and check the balance against recent step timings. The [coverage validator](../../scripts/validate_recovery_ci.py) compares both jobs with the CI runner’s evidence list and the four direct shell commands. The Docker drills `provision` and `hosting` stay in `server-image`.

The recovery runner rejects failures, skips and expected failures. It enforces separate minimums of 11 archive, 6 custody, 13 monitoring, 52 CI, 9 capacity, 3 origin-loss, 4 partition, 5 redundancy, 5 reconciliation, 7 availability, 7 traffic, 6 worker, 7 identity, 5 domain, 7 provisioning, 9 hosting, 13 hosting budget, 10 point-in-time recovery, 12 WAL capacity, 12 WAL coverage, 15 rotation, 13 promotion, 14 cross-timeline rotation, 10 witness handoff, 12 witness recovery, 11 receipt continuity, 6 interrupted deletion, 9 receipt recovery, 8 joint handoff, 8 pending handoff, 9 dual loss, 12 evidence retention, 9 retained recovery, 10 coordinated retention, 12 live rotation, 10 concurrent deletion, 14 concurrent physical backup, 16 live promotion, 14 interrupted backup, 10 promotion deletion, 12 HTTP deletion, 12 client restart, 12 in-flight coverage, 14 registry load, 15 bounded admission, 15 traffic readiness, 15 mixed load, 15 selective admission, 14 admission diagnostics and 15 fair admission tests so new tests cannot mask a missing suite. The original restore and total-loss rehearsals run the Swift source test in a fresh temporary directory. The first requires a cutoff from the original server. The second requires a verified pair of encrypted copies and an independent synchronous PostgreSQL subscriber. It destroys the publisher, staging files, active key and first copy before recovering from the second copy and the live subscriber. The restore must refuse each invalid input for its expected reason, remove the pending and later deletions, and preserve the control account, session, Apple grant, membership, group and three items. Only the final database assertions create the completion marker. A missing marker fails the job even if a test filter or subprocess returns success without exercising the scenario.

The [reconciliation drill](../validation/issue-54-restore-reconciliation.md) adds a separate synthetic cutoff while the source is available. It restores to a socket-only target and checks a logout, an accepted administration transfer and a pending revocation retry. It requires atomic rollback on conflicts and two successful passes against the same cutoff. It never starts the restored application.

The [monitoring drill](../validation/issue-54-monitoring-retention.md) starts a separate Debug server on loopback with a disposable database. It exercises the deletion worker, encrypted copies, replication, local notifications and a watchdog process. It requires the final evidence marker after checking both alerts and recovery. No provider or external messaging is configured.

### Migration, deletion and recovery drills · #54-I, #54-K, #54-L, #54-M, #54-N, #54-O, #54-P, #54-Q, #54-R, #54-S, #54-T, #54-U and #54-V

The following fourteen steps in `recovery-continuity` use the same locked Debug build and PostgreSQL toolchain. Each gets five minutes, a clean process environment, a private PostgreSQL socket and fresh synthetic data. The [CI runner](../../server/recovery/ci_rehearsals.py) requires a zero coordinator exit status and the complete ordered list of markers exactly once.

- **[Integrated recovery](../validation/issue-54-integrated-recovery.md)** runs `recovery/rehearse.sh --integrated`. Each baseline uses one encrypted backup across a failed upgrade and a fresh restore. Require migration, deletion replay, reconciliation and in-memory client checks across restart. Both clusters use private Unix sockets. The final cutoff requires a quiescent source.
- **[Capacity](../validation/issue-54-capacity-recovery.md)** runs `recovery/rehearse.sh --capacity-small`. It adds 1,500 items before the backup, measures the 3 → 12 recovery, then exercises 1 and 4 clients on a separate clone. Require one aggregate report, both rounds, an unchanged recovered database and the success marker. Timings are observations. The timeout bounds the job and sets no service target.
- **[Single-writer cutover](../validation/issue-54-single-writer.md)** runs `recovery/rehearse.sh --cutover`. Require both ordered markers. The old database must refuse connections across restart, an interrupted admission must roll back, and exactly one of two contenders may launch the Swift writer. The test verifies a new item, completion of a pending deletion with a simulated Apple gateway and refusal of another admission.
- **[Abrupt primary loss](../validation/issue-54-origin-loss.md)** runs `recovery/rehearse.sh --origin-loss`. PostgreSQL physically replicates a three-migration database through the upgrade to twelve. Verify synchronous replay, destroy the primary with one transaction still open, check the last acknowledged item on the standby and repeat the original request after promotion and a database restart. Both markers are mandatory.
- **[Network partition](../validation/issue-54-network-partition.md)** runs `recovery/rehearse.sh --partition`. Disconnect a live primary from its physical standby. Block promotion while a writer remains, replay is incomplete or independent verification is unavailable. Require a rejected connection after the old server restarts, a successful write on the promoted target and an identical client retry across target restart. All three markers are mandatory.
- **[Rebuild redundancy](../validation/issue-54-redundancy.md)** runs `recovery/rehearse.sh --redundancy`. Repeat the partition, keep the old database fenced and build a fresh physical standby from the promoted writer. Require synchronous replay, both client receipts on the replacement during a writer outage and idempotent retries after restart. The two initial partition markers and all three redundancy markers must appear in order.
- **[Lost replies and pending effects](../validation/issue-54-uncertain-outcomes.md)** runs `recovery/rehearse.sh --outcomes`. Restart the protected writer with a committed batch, a rolled-back batch and two uncertain responses from simulated providers. Check the original operation IDs, deferred revocation, exclusive subscription ownership and notification replay. Require identical inventories on both databases after a second pass. All seven markers must appear in order.
- **[Replica loss and API availability](../validation/issue-54-replica-availability.md)** runs `recovery/rehearse.sh --availability`. Stop the synchronous replacement while the writer stays up. Use HTTP over a private Unix socket to prove that a batch and an authenticated read can stall while liveness and a simple SQL read succeed. Check the test-only admission limit, local incident delivery, verified reopening and identical retries. Require seven ordered markers and one timing report with three increasing elapsed times.
- **[Traffic cutover and safe rollback](../validation/issue-54-traffic-cutover.md)** runs `recovery/rehearse.sh --traffic`. Switch one private HTTP endpoint between two Vapor instances sharing a protected writer. Verify lease expiry, authenticated admission, draining and rollback before destination writes. Lose a successful response, restart the proxy, reject rollback and compare both retries with their stored receipts. Require eight ordered markers and one report of client timings.
- **[Background worker handoff](../validation/issue-54-worker-handoff.md)** runs `recovery/rehearse.sh --workers`. Reject inactive workers, transfer queued and interrupted deletions, ignore a late reply and redeliver the same simulated App Store notification. Require all nine markers in order, matching writer and replica inventories and the original deletion receipt after restart. The worker admission trigger exists only in the disposable database.
- **[Identity handoff](../validation/issue-54-identity-handoff.md)** runs `recovery/rehearse.sh --identity`. Require eight ordered markers from two independent Vapor processes sharing one isolated PostgreSQL writer. Check renewal, late replies, logout, provider outage, grant rejection, deletion, a deliberate process crash and a fresh process after restart. Only the test host with an interrupted renewal may exit unsuccessfully.
- **[Domain continuity](../validation/issue-54-domain-continuity.md)** runs `recovery/rehearse.sh --domains`. Six ordered markers cover private HTTPS and AASA, existing invitations, certificate rotation and rollback, operation replay and rejected links, successful acceptance and the persisted membership. The iOS storage and link tests run separately on a simulator.
- **Migration** runs `rehearse-migration.sh`. Both 3 → 12 and 8 → 12 must pass, followed by the interrupted boot, restore, compatibility and restart summary. A Swift test filter that matches nothing cannot satisfy the two file checks.
- **Deletion** runs `rehearse-deletion.py`. Check all four phases covering lost HTTP response after commit, interrupted purge and rollback, worker recovery during a simulated provider outage, and final revocation and cleanup. Two intentional host crashes are internal to the coordinator. A failing coordinator fails CI.

While [#65](https://github.com/JFrancoG/SmartShoppingList/pull/65) and [#66](https://github.com/JFrancoG/SmartShoppingList/pull/66) are separate, the workflow uses sparse checkouts at fixed commit SHAs for the absent suites. The staging step takes only the two coordinators and four Swift test files from these checkouts. The package, dependency lock, server and all existing tests come from the revision under test. A complete local suite wins. A partial suite fails instead of mixing revisions. When each dependency lands, remove its extra checkout and require those files in the main checkout. If a rehearsal changes before then, verify its new revision and update its pin and marker contract together.

Neither recovery job uploads artifacts. Keep their temporary clusters, keys, logs and encrypted archives out of the server log bundles. CI runs a synthetic rehearsal only. It does not configure backup schedules, prove independent key custody or authorize serving restored data.

### Provisioning and rebuild · #54-W

The Docker exercise runs in `server-image` on the Ubuntu runner. Both recovery jobs run their Python controls without Docker access. After the baseline startup check has pulled the pinned PostgreSQL image, run `python3 recovery/ci_rehearsals.py provision` from `server/` with the recovery dependencies installed. The wrapper requires seven ordered results covering configuration rejection, profile isolation, database readiness, restart and persistence, encrypted backup and source removal, restore and replay, and cleanup. An empty successful exit fails the job. Keep configuration, database payloads and private keys out of workflow artifacts.

### Hosting capacity · #54-X

The same image job runs the [bounded hosting rehearsal](../validation/issue-54-hosting-capacity.md) after provisioning. It pulls a pinned Python client, checks one constrained profile on cgroup v2, exercises separate and shared lists, then rebuilds and writes again. The wrapper requires the correct workload, positive measurements and cleanup. Timing thresholds and provider prices are excluded from the pass criteria. The other three profiles and the larger volumes run manually.

### Physical backup and point-in-time recovery · #54-Y

`recovery-backups` runs `python3 recovery/ci_rehearsals.py pitr` in a disposable lab. The [exercise](../validation/issue-54-point-in-time-recovery.md) uses the real PostgreSQL archiver and restores twice after losing the source, the working key and one vault. The five ordered markers require publication, negative controls, the last archived state, the earlier timestamp and final verification. One aggregate report must include the complete WAL range and timings for both runs. No latency threshold or remote storage is involved.

### WAL capacity and storage cost · #54-AP

`recovery-backups` runs `python3 recovery/ci_rehearsals.py wal-capacity`. The [retention window rehearsal](../validation/issue-54-wal-capacity.md) measures three synthetic write profiles, verifies projected filenames with PostgreSQL and restores both ends of a physical sample of 17–64 segments. The runner checks six ordered markers, matches the PITR measurements to the sample and recalculates the 14-day projections for both vaults. The high-load scenario must exhaust its 100 GB allowance. CI stores no full-size 14-day archive.

### WAL archive coverage · #54-Z

`recovery-backups` runs `python3 recovery/ci_rehearsals.py wal-coverage` with its non-root PostgreSQL 18 installation. The [coverage rehearsal](../validation/issue-54-wal-coverage.md) interrupts archive delivery, exercises the deletion witness, tests expiry during a transaction, checks both local alert inboxes and restores the resulting physical backup twice. It uses a simulated clock for the minute thresholds. The gate requires five WAL results and all five PITR results in order, together with the backlog, failure, blocking, drain and recovery measurements.

### Physical backup and WAL rotation · #54-AA

`recovery-backups` runs `python3 recovery/ci_rehearsals.py wal-rotation`. The [rotation rehearsal](../validation/issue-54-wal-rotation.md) requires three encrypted generations in both local vaults, four verified restores, rejection of an expired generation and a gap in shared WAL, and recovery after the cleaner exits between vaults. Six ordered results and a single `ROTATION` report must agree with the remaining bases, WAL counts and storage reduction in both directories. Retention ages are simulated. No remote storage or user backup can be selected.

### WAL continuity after standby promotion · #54-AB

`recovery-backups` runs `python3 recovery/ci_rehearsals.py wal-promotion` as an unprivileged user. The [promotion rehearsal](../validation/issue-54-wal-promotion.md) requires seven ordered results and one `PROMOTION` report. The lab loses two writers in succession, verifies the fork in both local vaults, refuses single-timeline cleanup and checks for missing or damaged history and WAL. It restores both sides of the promotion from one physical backup and one remaining vault. Both recoveries must honor both deletions. Segment counts, byte totals and local timings are checked independently of production objectives.

### WAL admission for application and background writes · #54-AC

`recovery-backups` runs `python3 recovery/ci_rehearsals.py wal-writes` on a disposable migrated database. The [write admission rehearsal](../validation/issue-54-wal-writes.md) requires five ordered results. It checks expiry, witness loss, the rollback of an in-flight write, refusal across all public tables, an unchanged inventory during the outage, and recovery after fresh WAL reaches both vaults. The real deletion worker uses a simulated Apple gateway. CI verifies three witnessed deletions and an empty token queue before shutdown. The SQL guards are lab fixtures only.

### Physical backup rotation after promotion · #54-AD

`recovery-backups` runs `python3 recovery/ci_rehearsals.py timeline-rotation`. The [rotation rehearsal](../validation/issue-54-timeline-rotation.md) requires eight ordered results, seven real restores and a single `TIMELINE` report. The two replacement backups must recover through the latest archived change before the old base expires. A crash between vaults must not allow cleanup to resume with missing shared WAL. The remaining vault has to restore both child backups and honor both deletions. CI compares the inventory sizes in both vaults and checks segment counts on either side of the fork.

### Deletion witness handoff · #54-AE

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py witness-handoff`. The [handoff rehearsal](../validation/issue-54-witness-handoff.md) requires seven ordered results. It follows one logical subscription from the original writer to the promoted standby, blocks acceptance during the switch and checks that a commit waits for the subscriber. After losing both writers, it restores a snapshot taken before either deletion and verifies the surviving account. Missing, duplicate or reordered results fail the job.

### Deletion witness restart and loss · #54-AF

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py witness-recovery`. The [recovery rehearsal](../validation/issue-54-witness-recovery.md) requires seven ordered results. It stops the original subscriber, verifies its restart, destroys its data and rebuilds on an empty cluster. The surviving writer must match independent evidence before copying. The new connection must apply a synchronous probe before the next deletion. Finally, the test loses the writer and restores a snapshot that predates all three deletions.

### Independent deletion receipts · #54-AG

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py receipt-continuity`. The [receipt rehearsal](../validation/issue-54-receipt-continuity.md) requires seven ordered results. It interrupts one synchronous subscriber while a deletion is waiting for its receipt, reconciles a lost response and overlaps two more requests. After immediate writer loss, the surviving witness must agree with the receipt store before the old backup can be restored. Missing, stale or altered evidence must block recovery.

### Interrupted deletion confirmation · #54-AH

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py interrupted-deletion`. The [interruption rehearsal](../validation/issue-54-interrupted-deletion.md) cancels a synchronous wait, disconnects a committing service connection and loses the writer before receipt application. A local acceptance alone must never release the response or worker in this lab. Both surviving cases require one exchange and two distinct simulated revocations. The last case must keep recovery in quarantine across attempts.

### Loss of the independent receipt store · #54-AI

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py receipt-recovery`. The [receipt recovery rehearsal](../validation/issue-54-receipt-recovery.md) destroys the subscriber after two confirmed deletions. The surviving writer, witness and prior checkpoint must agree before the replacement can copy the original receipts. Keep acceptance and the worker blocked through credential rotation and synchronous verification. After a third deletion, lose the writer and replay all three deletions from the surviving backup and external records.

### Deletion witness and receipt handoff during promotion · #54-AJ

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py joint-handoff`. The [joint handoff rehearsal](../validation/issue-54-joint-handoff.md) requires physical replay to cover both failover slots and both durable subscriber positions. Preserve the two original subscriptions. Refuse new deletions and worker claims during partial reconnection. Verify synchronous apply on each subscriber and reject stale grants after reconnecting either one. After losing the promoted writer, replay both deletions on the older encrypted backup.

### Interrupted deletion during promotion · #54-AK

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py pending-handoff`. The [pending handoff rehearsal](../validation/issue-54-pending-handoff.md) destroys the original writer during synchronous commit. The same receipt subscription must replay the missing record from the isolated promoted replica. Keep the operation in quarantine until both histories, the prepared operation, both sessions and synchronous apply agree. Verify one Apple exchange, two distinct simulated revocations and recovery from the earlier encrypted backup after losing the promoted writer.

### Loss of the writer and either independent subscriber · #54-AL

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py dual-loss`. The [dual loss rehearsal](../validation/issue-54-dual-loss.md) starts two fresh labs. Each issues immediate stops concurrently for the primary and one subscriber. Check the surviving record, the prior checkpoint, both synchronized slots and physical replay before isolated promotion. Rebuild only the lost subscriber from the promoted database through its retained slot. Require both subscribers to demonstrate synchronous apply before resuming deletion acceptance and worker claims. Each run must recover both deletions after losing the promoted writer.

### Deletion evidence retention · #54-AM

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py evidence-retention`. The [retention rehearsal](../validation/issue-54-evidence-retention.md) requires a completed purge, matching independent histories and two verified copies covering the expired prefix. It simulates expiry using the original acceptance time. The worker, new acceptances and ordinary restore must stay blocked across an interruption after the database commit. Recovery must clean both encrypted histories, reject an obsolete cutoff and replay the two remaining deletions after losing both servers, one vault and the active key. This checks logical removal in disposable stores. Physical erasure and provider retention require separate verification.

### Subscriber recovery after deletion evidence expiry · #54-AN

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py retained-recovery`. The [two recovery scenarios](../validation/issue-54-retained-recovery.md) start independently after the first event expires. First destroy the witness, then in a fresh lab destroy the receipt subscriber. The replacement must use the original slot, preserve the confirmed lower bound and event time, reject stale or divergent data and demonstrate synchronous apply before admission. Both scenarios must block restore, worker claims and new acceptances during recovery, then restore from the surviving vault and replay positions 2 and 3.

### Coordinated retention of deletions, physical backups and WAL · #54-AO

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py coordinated-retention`. The [five physical restores](../validation/issue-54-coordinated-retention.md) establish which deletions each base needs. Both successor restores must succeed before rotation. Both vaults must retain the shared WAL and finish removing the expired chain before releasing its deletion evidence. The drill interrupts each cleanup in turn, then loses one vault and restores both remaining bases using only the second deletion. This covers one frozen timeline with both independent subscribers available.

### Backup and evidence rotation during WAL archiving · #54-AQ

`recovery-backups` runs `python3 recovery/ci_rehearsals.py live-rotation`. The [live rotation rehearsal](../validation/issue-54-live-rotation.md) verifies three isolated restores before cleanup, pauses PostgreSQL between vaults, archives another commit during removal and stops the cleaner after syncing the first vault. It rejects premature release and corrupted WAL during a second interruption. After losing the publisher, the active key and one vault, two more restores check the pending deletion and the last recovery point must contain all four post-cut changes. The frozen-archive rehearsal remains separate.

### Account deletions during live WAL rotation · #54-AR

`recovery-backups` runs `python3 recovery/ci_rehearsals.py live-deletions`. The [concurrent deletion rehearsal](../validation/issue-54-live-deletions.md) accepts two more requests through the Swift service during file removal and evidence release. A stale decision must leave the witness intact. Missing or divergent receipts must stop cleanup, and a missing final receipt must block recovery. Require all twelve ordered markers, including five isolated restores, replay of three pending deletions from the earlier recovery point and reconciliation of all four changes at the latest one. The fixed-history run alone cannot satisfy this check.

### Physical backups during live WAL rotation · #54-AS

`recovery-backups` runs `python3 recovery/ci_rehearsals.py live-backups`. The [concurrent backup rehearsal](../validation/issue-54-live-backups.md) requires PostgreSQL to report progress for the same backup sender between unlinks in each vault. Verify both new bases against archived WAL and their own backup history. Resume each incomplete delivery, reject damaged or missing dependencies and verify that the original retirement decision is unchanged. After source, active key and first vault loss, recover the two new bases and both retained predecessors. Require fourteen ordered checks and seven restore markers, including three previews. The separate #54-AR run cannot satisfy this check.

### Replica promotion during live WAL rotation · #54-AT

`recovery-backups` runs `python3 recovery/ci_rehearsals.py live-promotion`. The [promotion rehearsal](../validation/issue-54-live-promotion.md) destroys the writer between vaults, with an acknowledged change still in the open WAL segment. Require both logical slots and subscriber origins to be covered before promotion. Verify the original retirement decision, timeline history, parent and child WAL and both independent deletion records before resuming. A new segment must reach both vaults during removal in the second vault. Interrupt evidence release and reject damaged WAL on retry. After the second writer, active key and first vault are lost, recover both timelines and apply the pending deletion. The job requires five restore markers and eleven ordered checks.

### Replica promotion during an unfinished physical backup · #54-AU

`recovery-backups` runs `python3 recovery/ci_rehearsals.py interrupted-backup`. The [interrupted backup rehearsal](../validation/issue-54-interrupted-backup.md) observes the same PostgreSQL sender transferring bytes and destroys the source before the stream completes. Require a failed client, a rejected partial tar and unchanged inventories. Promote the replica and take a fresh backup on timeline two. Verify its manifest against archived WAL. Missing backup data, history or WAL must block evidence release. After losing the promoted writer, active key and first vault, recover a pre-promotion point and replay the same post-backup commit from both timelines. Require fifteen ordered checks and six restore markers. Keep the original live promotion and live backup drills independent.

### New account deletions during replica promotion · #54-AV

`recovery-backups` runs `python3 recovery/ci_rehearsals.py promotion-deletions`. The [deletion handoff rehearsal](../validation/issue-54-promotion-deletions.md) carries an accepted operation across writer loss during a physical backup. Block the worker and the next request before the simulated Apple exchange with neither subscriber, either subscriber alone or both still unverified. Confirm the original operation only after verifying both histories. Delay the next receipt and observe the service waiting in `SyncRep`. Reject stale retirement decisions, incorrect session bindings and incomplete evidence. Require all 22 ordered checks, six restore markers and replay of three pending deletions in each final restore.

### Deletion HTTP responses during promotion · #54-AW

`recovery-backups` runs `python3 recovery/ci_rehearsals.py http-deletions`. The [HTTP rehearsal](../validation/issue-54-http-deletions.md) drives two socket-only Vapor hosts using the existing 0.6 routes. Disconnect after local acceptance and before delivery, then require a bounded `503` with `Retry-After` during all four stages of subscriber reconnection. Create a fresh challenge on the promoted writer. Interrupt its synchronous commit while receipt apply is blocked. Require the test middleware to withhold the local `202` and both session signals until independent confirmation. Verify private status, cancellation, rejected retries and session isolation. Require all 27 ordered markers and six physical restores. The service-only run remains separate.

### Deletion client restart during promotion · #54-AX

`recovery-backups` runs `python3 recovery/ci_rehearsals.py client-restart`. The [restart rehearsal](../validation/issue-54-client-restart.md) stops the submitting processes before the first reply and after a retryable response to the second operation. Fresh clients only query private status using the saved receipt. Require 28 ordered markers including the two exits, preserved local data during uncertainty, one cleanup per confirmed operation and six physical restores. The in-memory #54-AW drill cannot substitute for this run.

### Coverage loss during HTTP requests · #54-AY

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py inflight-coverage`. The [rehearsal](../validation/issue-54-inflight-coverage.md) disconnects the receipt subscriber before dispatch and the witness before returning successful replies and during synchronous commit. Require 32 ordered markers including five `PASS inflight,` checks and six physical restores. An old request must receive `503` even when a fresh request for the same session succeeds after readmission. The shorter #54-AW run cannot satisfy this check. Force a single NIO event loop with two PostgreSQL connections on the promoted test host so the blocked commit and the admission query must share the same pool. On subprocess failure, report the verified prefix and source locations from captured output without printing raw responses.

### Backup coverage · #54-BL

Both recovery jobs run `test_backup_coverage` via `recovery/check_archive_tests.py`. Synthetic inventories and a simulated CLI check both environments, age and expiry boundaries, schedule linkage, independent evidence and incomplete responses. CI never needs provider access. A live inventory requires the explicit local option described in the [coverage procedure](../validation/issue-54-backup-coverage.md).

### Hosting budget · #54-AZ and #54-BK

Both recovery jobs run `test_hosting_budget` in the existing Python gate. The [offline estimate](../validation/issue-54-hosting-budget.md) reuses the measured WAL sample from #112. Check independent registry and vault prices, overlapping generations, quota rejection, advances for 1, 6 and 12 months, monthly replacement costs, annual totals and renewal. From `server/`, compare `python3 recovery/hosting_budget.py --compare-terms` with the [nine-row CSV](../validation/issue-54-hosting-budget.csv). No supplier API, live pricing or new drill is required.

### Independent deletion registry load · #54-BA

`recovery-backups` runs `python3 recovery/ci_rehearsals.py registry-load` with seven minutes for both [scenarios](../validation/issue-54-registry-load.md). Require 64 ordered checks, six physical restores per scenario and two aggregate `REGISTRY_LOAD` reports in milliseconds, witness first. Each scenario must show that physical replay alone cannot release a commit. On the promoted host, check the refusal window, verified readmission, availability with a free connection and the burst waiting for both connections. Each HTTP series has 20 samples. The 250 ms minimum hold and five-second HTTP deadline check the experiment itself. Do not treat these as hosting targets.

### Bounded deletion admission · #54-BB

`recovery-backups` runs `python3 recovery/ci_rehearsals.py bounded-admission` with a seven-minute limit. The [drill](../validation/issue-54-bounded-admission.md) uses the same two connections as #54-BA. Require 66 ordered checks, 12 physical restores and two `BOUNDED_ADMISSION` reports in milliseconds, witness first. Test an early admission and two consecutive queue expirations during a real synchronous commit. Check 20 retryable overflow replies and 20 successful session probes per run. Both sessions of the pending deletion must return a retryable error until confirmation. Keep #54-BA as the unprotected comparison.

### Deletion traffic readiness · #54-BC

`recovery-backups` runs `python3 recovery/ci_rehearsals.py traffic-readiness` with a seven-minute limit. The [drill](../validation/issue-54-traffic-readiness.md) uses a private Unix proxy in front of the promoted test host. It checks cold startup, expired signals, sender replacement, a blocked commit and an unconfirmed acceptance for each independent registry. The process must keep answering `/hello` while the proxy refuses new requests. Two fresh checks for the same epoch are required to reopen. CI requires 64 ordered markers and two `TRAFFIC_READINESS` reports in registry order. Timings cover local HTTP checks, including four refusals under one second, a pending submission under five seconds and reopening under one second after confirmation.

### Mixed load and readiness cost · #54-BD

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py mixed-load` with ten minutes for four isolated scenarios. The [drill](../validation/issue-54-mixed-load.md) compares a preflight per request with independent polling. Each policy must face both registry failures. In each run, 20 bursts of four HTTP clients overlap with synchronous writes to the two registries. CI requires 128 ordered markers, four aggregate reports, all response counts reconciled, fresh coverage before reopening and one exchange per account. A submission after a recent healthy sample must leave the challenge intact when coverage is lost. A transport failure invalidates the run. Performance results are observations on a shared runner. Neither policy has to win.

### Selective deletion admission · #54-BE

`recovery-continuity` runs `python3 recovery/ci_rehearsals.py selective-admission` with a seven-minute limit. The [drill](../validation/issue-54-selective-admission.md) checks queue overflow, expiry and reuse, reserved session capacity, and sender loss during a held reply. It repeats the #54-BD workload with periodic checks and a private, generation-specific capacity signal. The signal cannot renew or reopen a route. An unclassified upstream error still withdraws traffic. The two selective reports include successful responses for each client, local refusals and queue expiry. No fixed throughput target is assumed.

### Refusal and withdrawal diagnostics · #54-BF

The same step runs the [diagnostic checks](../validation/issue-54-admission-diagnostics.md) without a second workload. Hold one real refusal across loss of each registry. The original withdrawal must survive its arrival. For each of the 80-request windows, reconcile proxy refusals against the first cause of closure, server refusals against their disposition, and both layers against the client totals. Check failed probes, cumulative and longest withdrawal and whether the last interval remains open at the end of sampling. Accept only aggregate fields and bounded labels. Keep transport loss fatal. The number of withdrawals under load can be zero.

### Fair deletion admission · #54-BG

The [fair admission drill](../validation/issue-54-fair-admission.md) runs in the same seven-minute `selective-admission` step. Its 82 ordered markers and four aggregate reports remain mandatory. For each registry, repeat the 80-request workload on a new private proxy with one FIFO waiting place per operation and a separate session path. Compare `SELECTIVE_ADMISSION` with `FAIR_ADMISSION`. Check queue counts, wait bounds and withdrawals. A pending operation cannot survive a loss of coverage, even if traffic resumes immediately.

Exercise an actual prepared cancellation before a submission and the opposite order during a stalled synchronous commit. Require no late acceptance after cancellation, an intact challenge after expiry or withdrawal and independent confirmation of the single accepted operation. These controls are outside the measured bursts. The post-load fault timings in the selective report come from the shared recovery phase on the fair proxy. The controlled outcomes are mandatory. Throughput and the relative ranking of the two policies are observations.

### Service objectives and sustained load · #54-BH

Four `SERVICE_LOAD` reports cover the two admission policies in opposite orders across the two labs. Each short run offers 220 requests over four seconds. Check operation counts, ordering, successful latency percentiles, missed arrivals and the first success after overload. Verify every new item and its persisted receipt, idempotent retries and visibility to another member. The exact restoration checks still run with their original fixtures.

Run `python3 recovery/ci_rehearsals.py selective-admission --sustained` separately from CI for the [full 13,200-request comparison](../validation/issue-54-service-objectives.md). The short run exercises the pipeline. Provisional service objectives are reported separately from functional pass criteria. A transport failure, broken invariants, an operation with zero successes across a complete policy run or missing evidence fails the step.

### Refusals by operation and load phase · #54-BI

Each load report must account for every client HTTP 503 by operation and scheduled phase. The proxy records the first withdrawal cause for interrupted FIFO waiters. The validator reconciles the 96 rows with the proxy and Vapor totals, forwarded requests, failed probes and withdrawal causes. Missed arrivals are counted separately. Missing, duplicate, inconsistent or unexpected fields fail the existing step in the continuity job.

The [sustained comparison](../validation/issue-54-service-diagnostics.md) adds `proxy_503`, `vapor_503` and an allowlisted reason breakdown to the CSV. Only a complete sustained run can produce this export.

### Reopening after concurrent operations · #54-BJ

The same seven-minute comparison now requires **86 ordered markers and twelve reports**. Four `FAST_LOAD` reports complement four periodic `SERVICE_LOAD` reports and the four existing admission reports. The short comparison offers 1,760 requests. Both schedules use the same coverage gate and client mix. A successful mutation can advance at most two checks per eligible withdrawal. A completion alone cannot reopen traffic. Disconnect each real registry between the two checks and verify continued refusal through sender replacement. The new timing checks distinguish completed closures, observed completions and windows ending with traffic still closed.

Run each [sustained schedule](../validation/issue-54-fast-rearm.md) separately with `--sustained` or `--sustained --fast-rearm` to fit the existing server deadline. Each requires 86 markers and eight reports. Use `recovery/rearm_comparison.py` on both outputs together. The short run cannot establish a latency or availability gain.

### Sustained rearm in both orders · #54-BM

The two recovery jobs run `test_crossed_rearm` as part of the Python gate. The short comparison retains its seven-minute limit and both original schedules. Run the [four-leg local comparison](../validation/issue-54-crossed-rearm.md) separately, with 20 seconds per phase and 120 peak status requests per window. Require both schedule orders, 16 validated windows and one classified outcome per eligible withdrawal. The comparison rejects missing, repeated or reordered legs before exporting any CSV rows.

### Registry link latency · #54-BN

Both recovery jobs run the offline `test_host_latency` checks. The regular admission drill keeps its original timing, markers and reports. The [local link comparison](../validation/issue-54-host-latency.md) is opt-in. Use `--link-ms 0` for the relay control or `--link-ms 10` to delay one subscription per lab. Use the same option on all four numbered legs and the crossed exporter for a sustained comparison. Keep the read-only observer on separately authorized test hosts outside CI. No external database configuration or credentials belong in Actions.

### Sustained latency and cancellation under pressure · #54-BO

Both recovery jobs run the offline `test_cancel_pressure` checks. The [sustained comparison and prepared cancellation controls](../validation/issue-54-sustained-latency.md) run separately outside CI. Use `cancel_pressure.py` to validate all eight numbered runs before exporting. Use `--prepared` on the two short runs with `--prepared-cancel` to verify actionable cancellations, retries and late submissions under controlled contention. The regular CI drill keeps the same workload and deadline.

### Load generator capacity and HTTP timing · #54-BP

Both recovery jobs run the offline `test_load_generator` checks. The [paired comparison](../validation/issue-54-load-generator.md) requires numbered legs and an explicit link delay. Use `--generator shared` or `--generator reserved` in the documented order. The exporter validates the complete set of runs before publishing any timings. The regular admission drill retains the eight shared workers and its original reporting format. The long comparison stays outside CI.

### Read latency and PostgreSQL pool pressure · #54-BQ

Both recovery jobs run the offline `test_read_wait` checks. The [paired read investigation](../validation/issue-54-read-wait.md) uses `--read-wait` only with numbered legs, reserved workers and an explicit link delay. Only the test target exposes the local checkout probe and read timings. Use `--read-control` separately to hold one and then both connections on the private fixture. The additional observations and the long runs stay outside ordinary CI.

### PostgreSQL connection limits under saturation · #54-BR

Both recovery jobs run the offline `test_pool_size` checks. The [local comparison](../validation/issue-54-pool-size.md) uses `--pool-size 2` and `--pool-size 4` on numbered `--read-wait` runs. Each lab checks the actual limit with blocked readers before collecting timed windows. Use `read_wait_report.py --compare-pools` to validate all 16 runs together. The ordinary admission drill keeps two connections and the existing reports. The long comparison stays outside CI.

### Shopping group contention · #54-BS

Both recovery jobs run the offline `test_group_load` checks. The [local comparison](../validation/issue-54-group-contention.md) pairs `--group-profile clustered` and `--group-profile spread` at 10 ms with two and four connections. Only the read destinations change within each cycle. Run `read_wait_report.py --compare-groups` on all 16 series to reconcile group counts, lock samples and service outcomes. The sustained experiment stays outside CI.

### Recovery by read concentration · #54-BT

Both recovery jobs run the offline `test_read_concentration` checks. The [local sweep](../validation/issue-54-read-concentration.md) varies the number of reads offered to the writer's group with `--group-profile writer-N`. It keeps 14 scheduled reads per cycle and the same per-group phase totals. The exporter checks both rounds in full before reporting the first recovery p99 breach and the first strict majority of breaches. The 40 sustained runs stay outside CI.

### Stress burst order · #54-BU

Both recovery jobs run the offline `test_burst_order` checks. The [local experiment](../validation/issue-54-burst-order.md) varies only the order of read destinations during stress. With `--burst-order`, the private Vapor test server returns monotonic entry times for successful store reads and batch submissions. Only aggregate counts leave the lab. The 36 sustained runs stay outside CI.

### Adverse read order · #54-BV

Both recovery jobs run the offline `test_adverse_report` checks. The [local sweep](../validation/issue-54-adverse-order.md) compares contiguous early and late blocks of other-group reads with the reference at 1–11 writer-group reads per cycle, plus one zero-concentration control per round. The 68 sustained runs stay outside CI.

## Local reproduction

From the repository root, with Python 3.10 or later:

```bash
python3 -m venv /tmp/smartshoppinglist-ci-venv
/tmp/smartshoppinglist-ci-venv/bin/python -m pip install -r scripts/requirements-ci.txt
/tmp/smartshoppinglist-ci-venv/bin/python -B scripts/validate_recovery_ci.py
/tmp/smartshoppinglist-ci-venv/bin/python scripts/validate_contract.py
/tmp/smartshoppinglist-ci-venv/bin/python scripts/validate_design_system.py
```

For server tests, use the isolated PostgreSQL instructions in [the server README](../../server/README.md#postgresql-y-pruebas). Native macOS tests are useful local evidence but do not establish a successful Linux CI run; inspect the linked workflow execution for that result.

For recovery, follow the [local instructions](../../server/recovery/README.md) using a normal user with PostgreSQL 18 on the path. The ordinary Swift suite skips the dedicated recovery fixtures. Check the two recovery jobs for `PASS isolated restore`, `PASS isolated reconciliation`, `PASS total loss`, `PASS local monitoring`, `PASS integrated 3 -> 12`, `PASS integrated 8 -> 12`, `PASS capacity small`, `PASS cutover checks`, `PASS cutover, single writer`, both `PASS origin loss` markers, the partition, redundancy, outcomes, availability, traffic, worker, identity and domain markers, the five `PASS writes` markers, the timeline rotation results, seven `PASS witness,` markers, seven `PASS witness recovery,` markers, seven `PASS receipts,` markers for continuity, the initial receipt check followed by six `PASS interruption,` markers for interrupted confirmation, the initial receipt check followed by six `PASS receipt recovery,` markers for subscriber loss, eight `PASS joint,` markers for joint handoff, the initial joint check followed by eight `PASS pending,` markers for interrupted handoff, two groups of eight markers for dual loss (witness first, receipts second), the initial joint check followed by eight `PASS retention,` markers for evidence retention, two groups of 13 markers for subscriber recovery after expiry (witness first, receipts second), ten `PASS coordinated,` markers for coordinated retention, the five PITR markers with the WAL capacity check in second position for #54-AP, the first three coordinated checks followed by seven `PASS live rotation,` markers for #54-AQ, the twelve checks for #54-AR (three coordinated, two shared live rotation and seven live deletion markers in the order enforced by the runner), the fourteen checks for #54-AS, the eleven checks for #54-AT, the fifteen checks for #54-AU, the twenty-two checks for #54-AV, the twenty-seven checks for #54-AW, the twenty-eight checks for #54-AX, the thirty-two checks for #54-AY, the two sets of thirty-two checks for #54-BA, the two sets of thirty-three for #54-BB, the two sets of thirty-two for #54-BC, the four sets of thirty-two for #54-BD, the two sets of thirty-four for #54-BE and the seven migration and deletion markers described above.

## Scope and limits

For server logic, inspect the arm64 test result. For Dockerfile, packaging or startup changes, inspect the amd64 image result. Reuse a successful job for the exact revision under review. Reproduce the affected check locally when results are missing, a failure needs diagnosis or the working tree changes its inputs.

For iOS logic and coordination, use the [Fast test plan](../../ios/SmartShoppingList/TestPlans/Fast.xctestplan). For local persistence and Keychain, use [Integration](../../ios/SmartShoppingList/TestPlans/Integration.xctestplan). A shared API change also needs the contract validator and the affected client and server tests. Device checks, real Apple services and deployment have separate evidence.
