# Minimal continuous integration

[Issue #26](https://github.com/JFrancoG/SmartShoppingList/issues/26) tracks the initial GitHub Actions validation and delivery. The workflow is [CI](../../.github/workflows/ci.yml).

## Checks and triggers

Pull requests targeting `main` and pushes to `main` run four independent jobs. The recovery stack also runs on pull requests targeting `codex/issue-54a-backup-recovery` ([#62](https://github.com/JFrancoG/SmartShoppingList/pull/62)), `codex/issue-54c-recovery-ci` ([#64](https://github.com/JFrancoG/SmartShoppingList/pull/64)), `codex/issue-54g-independent-recovery` ([#67](https://github.com/JFrancoG/SmartShoppingList/pull/67)), `codex/issue-54h-monitoring-retention` ([#68](https://github.com/JFrancoG/SmartShoppingList/pull/68)), `codex/issue-54i-rehearsal-ci` ([#69](https://github.com/JFrancoG/SmartShoppingList/pull/69)), `codex/issue-54j-restore-reconciliation` ([#70](https://github.com/JFrancoG/SmartShoppingList/pull/70)), `codex/issue-54k-integrated-recovery` ([#71](https://github.com/JFrancoG/SmartShoppingList/pull/71)), `codex/issue-54l-capacity-recovery` ([#72](https://github.com/JFrancoG/SmartShoppingList/pull/72)), `codex/issue-54m-single-writer` ([#73](https://github.com/JFrancoG/SmartShoppingList/pull/73)) and `codex/issue-54n-origin-loss` ([#74](https://github.com/JFrancoG/SmartShoppingList/pull/74)). Remove the temporary targets once integrated. The workflow also supports manual runs. Superseded runs for the same PR/ref are cancelled.

- **Contract and design system:** Python validates the API contract/examples and the documented color pairs, generated reports and color assets. Validation is read-only.
- **Server tests (Linux arm64):** the pinned Swift 6.4.0 image builds the server and all existing tests with `Package.resolved`, then executes Swift Testing against an isolated PostgreSQL service. The database name ends in `_testing`; the `db-test` host is already allowed by the test harness. Each job owns its temporary database, without published host ports or production credentials.
- **Offline recovery (Linux amd64)** runs the [restore, reconciliation, monitoring, migration and deletion rehearsals](../../server/recovery/README.md) separately from the ordinary suite. A non-root user in the pinned Swift container runs the archive tests, builds [PostgreSQL 18.6 from a checksum-pinned source archive](../../server/recovery/build_postgres.sh) and builds the Debug server and tests with locked dependencies. Clusters use private sockets and, in selected drills, loopback. The physical standby receives changes while the primary is running. Both use private Unix sockets exclusively.
- **Server runtime image (Linux amd64)** builds the final Release image and starts it against disposable PostgreSQL with test Apple credentials and App Attest configuration. The [image check](../../scripts/check_server_image.sh) verifies migrations, the health response, the contract 0.6 requirement (426 for clients without it), authentication on compatible protected routes (401 without a session), and removal of the legacy todos routes. Startup also loads the bundled App Attest roots; no live Apple request is made.

The ordinary server test database image matches `server/docker-compose.yml`. Images are pinned by digest and actions by commit SHA. The repository token only has `contents: read`, and checkout does not persist it. There is no deploy step, self-hosted runner, signing material or connection to Railway.

The repository checks have a 10-minute limit and each server job has 30 minutes. The server test and image jobs retain `server-ci-logs` and `server-image-ci-logs` for seven days when available, including failed runs. Explicit Bash uses GitHub's `-e -o pipefail` behavior so `tee` cannot hide a build or test failure. First-party warnings remain errors through `Package.swift`. [EXC-001](../dependency-exceptions.md) documents the existing exception.

## Recovery checks

The recovery runner rejects failures, skips and expected failures. It enforces separate minimums of 9 archive, 6 custody, 13 monitoring, 11 CI, 9 capacity, 3 origin-loss and 4 partition tests so new tests cannot mask a missing suite. The original restore and total-loss rehearsals run the Swift source test in a fresh temporary directory. The first requires a cutoff from the original server. The second requires a verified pair of encrypted copies and an independent synchronous PostgreSQL subscriber. It destroys the publisher, staging files, active key and first copy before recovering from the second copy and the live subscriber. The restore must refuse each invalid input for its expected reason, remove the pending and later deletions, and preserve the control account, session, Apple grant, membership, group and three items. Only the final database assertions create the completion marker. A missing marker fails the job even if a test filter or subprocess returns success without exercising the scenario.

The [reconciliation drill](../validation/issue-54-restore-reconciliation.md) adds a separate synthetic cutoff while the source is available. It restores to a socket-only target and checks a logout, an accepted administration transfer and a pending revocation retry. It requires atomic rollback on conflicts and two successful passes against the same cutoff. It never starts the restored application.

The [monitoring drill](../validation/issue-54-monitoring-retention.md) starts a separate Debug server on loopback with a disposable database. It exercises the deletion worker, encrypted copies, replication, local notifications and a watchdog process. It requires the final evidence marker after checking both alerts and recovery. No provider or external messaging is configured.

### Migration, deletion and recovery drills · #54-I, #54-K, #54-L, #54-M, #54-N and #54-O

Seven additional steps run after a successful lab build, even if another drill fails. All seven use the same locked Debug build and PostgreSQL toolchain. Each gets five minutes, a clean process environment, a private PostgreSQL socket and fresh synthetic data. The [CI runner](../../server/recovery/ci_rehearsals.py) requires a zero coordinator exit status and the complete ordered list of markers exactly once.

- **[Integrated recovery](../validation/issue-54-integrated-recovery.md)** runs `recovery/rehearse.sh --integrated`. Each baseline uses one encrypted backup across a failed upgrade and a fresh restore. Require migration, deletion replay, reconciliation and in-memory client checks across restart. Both clusters use private Unix sockets. The final cutoff requires a quiescent source.
- **[Capacity](../validation/issue-54-capacity-recovery.md)** runs `recovery/rehearse.sh --capacity-small`. It adds 1,500 items before the backup, measures the 3 → 12 recovery, then exercises 1 and 4 clients on a separate clone. Require one aggregate report, both rounds, an unchanged recovered database and the success marker. Timings are observations. The timeout bounds the job and sets no service target.
- **[Single-writer cutover](../validation/issue-54-single-writer.md)** runs `recovery/rehearse.sh --cutover`. Require both ordered markers. The old database must refuse connections across restart, an interrupted admission must roll back, and exactly one of two contenders may launch the Swift writer. The test verifies a new item, completion of a pending deletion with a simulated Apple gateway and refusal of another admission.
- **[Abrupt primary loss](../validation/issue-54-origin-loss.md)** runs `recovery/rehearse.sh --origin-loss`. PostgreSQL physically replicates a three-migration database through the upgrade to twelve. Verify synchronous replay, destroy the primary with one transaction still open, check the last acknowledged item on the standby and repeat the original request after promotion and a database restart. Both markers are mandatory.
- **[Network partition](../validation/issue-54-network-partition.md)** runs `recovery/rehearse.sh --partition`. Disconnect a live primary from its physical standby. Block promotion while a writer remains, replay is incomplete or independent verification is unavailable. Require a rejected connection after the old server restarts, a successful write on the promoted target and an identical client retry across target restart. All three markers are mandatory.
- **Migration** runs `rehearse-migration.sh`. Both 3 → 12 and 8 → 12 must pass, followed by the interrupted boot, restore, compatibility and restart summary. A Swift test filter that matches nothing cannot satisfy the two file checks.
- **Deletion** runs `rehearse-deletion.py`. Check all four phases covering lost HTTP response after commit, interrupted purge and rollback, worker recovery during a simulated provider outage, and final revocation and cleanup. Two intentional host crashes are internal to the coordinator. A failing coordinator fails CI.

While [#65](https://github.com/JFrancoG/SmartShoppingList/pull/65) and [#66](https://github.com/JFrancoG/SmartShoppingList/pull/66) are separate, the workflow uses sparse checkouts at fixed commit SHAs for the absent suites. The staging step takes only the two coordinators and four Swift test files from these checkouts. The package, dependency lock, server and all existing tests come from the revision under test. A complete local suite wins. A partial suite fails instead of mixing revisions. When each dependency lands, remove its extra checkout and require those files in the main checkout. If a rehearsal changes before then, verify its new revision and update its pin and marker contract together.

This job uploads no artifacts. Keep its temporary clusters, keys, logs and encrypted archives out of the server log bundles. CI runs a synthetic rehearsal only. It does not configure backup schedules, prove independent key custody or authorize serving restored data.

## Local reproduction

From the repository root, with Python 3.10 or later:

```bash
python3 -m venv /tmp/smartshoppinglist-ci-venv
/tmp/smartshoppinglist-ci-venv/bin/python -m pip install -r scripts/requirements-contract.txt
/tmp/smartshoppinglist-ci-venv/bin/python scripts/validate_contract.py
/tmp/smartshoppinglist-ci-venv/bin/python scripts/validate_design_system.py
```

For server tests, use the isolated PostgreSQL instructions in [the server README](../../server/README.md#postgresql-y-pruebas). Native macOS tests are useful local evidence but do not establish a successful Linux CI run; inspect the linked workflow execution for that result.

For recovery, follow the [local instructions](../../server/recovery/README.md) using a normal user with PostgreSQL 18 on the path. The ordinary Swift suite skips the dedicated recovery fixtures. Check the separate job for `PASS isolated restore`, `PASS isolated reconciliation`, `PASS total loss`, `PASS local monitoring`, `PASS integrated 3 -> 12`, `PASS integrated 8 -> 12`, `PASS capacity small`, `PASS cutover checks`, `PASS cutover, single writer`, both `PASS origin loss` markers and the seven migration and deletion markers described above.

## Scope and limits

For server logic, inspect the arm64 test result. For Dockerfile, packaging or startup changes, inspect the amd64 image result. Reuse a successful job for the exact revision under review. Reproduce the affected check locally when results are missing, a failure needs diagnosis or the working tree changes its inputs.

For iOS logic and coordination, use the [Fast test plan](../../ios/SmartShoppingList/TestPlans/Fast.xctestplan). For local persistence and Keychain, use [Integration](../../ios/SmartShoppingList/TestPlans/Integration.xctestplan). A shared API change also needs the contract validator and the affected client and server tests. Device checks, real Apple services and deployment have separate evidence.
