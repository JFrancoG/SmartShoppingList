# Minimal continuous integration

[Issue #26](https://github.com/JFrancoG/SmartShoppingList/issues/26) tracks the initial GitHub Actions validation and delivery. The workflow is [CI](../../.github/workflows/ci.yml).

## Checks and triggers

Pull requests targeting `main` and pushes to `main` run four independent jobs. The recovery stack also runs on pull requests targeting `codex/issue-54a-backup-recovery` ([#62](https://github.com/JFrancoG/SmartShoppingList/pull/62)), `codex/issue-54c-recovery-ci` ([#64](https://github.com/JFrancoG/SmartShoppingList/pull/64)) and `codex/issue-54g-independent-recovery` ([#67](https://github.com/JFrancoG/SmartShoppingList/pull/67)). Remove the temporary targets once integrated. The workflow also supports manual runs. Superseded runs for the same PR/ref are cancelled.

- **Contract and design system:** Python validates the API contract/examples and the documented color pairs, generated reports and color assets. Validation is read-only.
- **Server tests (Linux arm64):** the pinned Swift 6.4.0 image builds the server and all existing tests with `Package.resolved`, then executes Swift Testing against an isolated PostgreSQL service. The database name ends in `_testing`; the `db-test` host is already allowed by the test harness. Each job owns its temporary database, without published host ports or production credentials.
- **Offline recovery (Linux amd64)** runs the [#54-A, #54-G and #54-H rehearsals](../../server/recovery/README.md) separately from the ordinary suite. A non-root user in the pinned Swift container runs the archive tests, builds [PostgreSQL 18.6 from a checksum-pinned source archive](../../server/recovery/build_postgres.sh) and builds the Debug server and tests with locked dependencies. The source listens only on loopback and its private socket. It is stopped before a second socket-only cluster restores synthetic data with a recovered key.
- **Server runtime image (Linux amd64)** builds the final Release image and starts it against disposable PostgreSQL with test Apple credentials and App Attest configuration. The [image check](../../scripts/check_server_image.sh) verifies migrations, the health response, the contract 0.6 requirement (426 for clients without it), authentication on compatible protected routes (401 without a session), and removal of the legacy todos routes. Startup also loads the bundled App Attest roots; no live Apple request is made.

The ordinary server test database image matches `server/docker-compose.yml`. Images are pinned by digest and actions by commit SHA. The repository token only has `contents: read`, and checkout does not persist it. There is no deploy step, self-hosted runner, signing material or connection to Railway.

The repository checks have a 10-minute limit and each server job has 30 minutes. The server test and image jobs retain `server-ci-logs` and `server-image-ci-logs` for seven days when available, including failed runs. Explicit Bash uses GitHub's `-e -o pipefail` behavior so `tee` cannot hide a build or test failure. First-party warnings remain errors through `Package.swift`. [EXC-001](../dependency-exceptions.md) documents the existing exception.

## Recovery checks

The archive runner fails on a test failure, a skip, an expected failure or fewer than 28 tests. Both restore rehearsals run the Swift source test in a fresh temporary directory. The first requires a cutoff from the original server. The second requires a verified pair of encrypted copies and an independent synchronous PostgreSQL subscriber. It destroys the publisher, staging files, active key and first copy before recovering from the second copy and the live subscriber. The restore must refuse each invalid input for its expected reason, remove the pending and later deletions, and preserve the control account, session, Apple grant, membership, group and three items. Only the final database assertions create the completion marker. A missing marker fails the job even if a test filter or subprocess returns success without exercising the scenario.

The [monitoring drill](../validation/issue-54-monitoring-retention.md) starts a separate Debug server on loopback with a disposable database. It exercises the deletion worker, encrypted copies, replication, local notifications and a watchdog process. It requires the final evidence marker after checking both alerts and recovery. No provider or external messaging is configured.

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

For recovery, follow the [local instructions](../../server/recovery/README.md) using a normal user with PostgreSQL 18 on the path. The ordinary Swift suite skips the dedicated recovery fixture. Check the separate job and all three markers `PASS isolated restore`, `PASS total loss` and `PASS local monitoring`.

## Scope and limits

For server logic, inspect the arm64 test result. For Dockerfile, packaging or startup changes, inspect the amd64 image result. Reuse a successful job for the exact revision under review. Reproduce the affected check locally when results are missing, a failure needs diagnosis or the working tree changes its inputs.

For iOS logic and coordination, use the [Fast test plan](../../ios/SmartShoppingList/TestPlans/Fast.xctestplan). For local persistence and Keychain, use [Integration](../../ios/SmartShoppingList/TestPlans/Integration.xctestplan). A shared API change also needs the contract validator and the affected client and server tests. Device checks, real Apple services and deployment have separate evidence.
