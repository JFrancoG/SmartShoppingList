# Changelog

## [Unreleased]

### Maintenance

- 2026-12-30 | 🔧 chore(recovery): check backup coverage in both environments

- 2026-12-30 | 🔧 chore(recovery): compare hosting terms and recovery costs

- 2026-12-29 | 👷 ci(recovery): rebalance parallel recovery jobs

- 2026-12-28 | 🔧 chore(recovery): update hosting capacity and total cost estimates

- 2026-12-28 | 👷 ci(recovery): report in-flight rehearsal failure locations

- 2026-12-28 | 👷 ci(server): split offline recovery into two parallel jobs

- 2026-12-26 | 👷 ci(server): run migration and deletion rehearsals

- 2026-12-24 | 👷 ci(server): automate offline recovery checks

- 2026-11-16 | 📦 build(ios): persist build 9 in project settings

- 2026-11-16 | 📦 build(ios): prepare internal TestFlight build 9

### Added

- 2026-12-15 | ✨ feat(quotas): raise free pending items per store to 50

- 2026-11-09 | ✨ feat(account)!: add persistent account deletion

- 2026-11-07 | ✨ feat(ios): isolate distributed data and stabilize refreshes

- 2026-10-16 | ✨ feat(ui): polish controls and Sandbox tools

- 2026-10-10 | ✨ feat(premium): add verified subscriptions and downgrade handling

- 2026-10-10 | ✨ feat(stores): add capacity limits and store archiving

- 2026-10-09 | ✨ feat(groups): add multiple memberships and local switching

- 2026-10-09 | ✨ feat(groups): add transferable administration

- 2026-09-27 | ✨ feat(intents): add Siri shopping actions

- 2026-09-26 | ✨ feat(ui): adapt controls to iPhone Duo folds

- 2026-09-26 | ✨ feat(ui): streamline shopping flows and styling

- 2026-09-25 | ✨ feat(shopping): add inline store voice queries

- 2026-09-25 | ✨ feat(shopping): edit and cancel pending items

- 2026-09-25 | ✨ feat(design): add semantic colors in four appearances

- 2026-09-24 | ✨ feat(ios): select app icon by device capability

- 2026-09-24 | ✨ feat(ios): localize the app in English and Spanish

- 2026-09-22 | ✨ feat(purchase): add atomic purchases with recoverable retries

- 2026-09-19 | ✨ feat(shared): add shared shopping flow
- 2026-09-19 | ✨ feat(ios): add editable shopping drafts

### Documentation

- 2026-12-15 | 📝 docs(release): plan free launch and store listing

- 2026-12-15 | 📝 docs(privacy): prepare rights and provider reviews

- 2026-11-16 | 📝 docs(ios): record internal build 9 preparation

- 2026-11-09 | 📝 docs(account): prepare Sandbox deletion rehearsal

- 2026-11-07 | 📝 docs(release): record device acceptance

- 2026-11-07 | 📝 docs(release): record build 5 distribution

- 2026-11-07 | 📝 docs(release): clarify Release audit evidence

- 2026-11-07 | 📝 docs(release): record validated internal build 5

- 2026-11-04 | 📝 docs(ci): clarify validation by change

- 2026-10-29 | 📝 docs(premium): reconcile Sandbox validation evidence

- 2026-10-09 | 📝 docs: plan group access and premium quotas

- 2026-09-27 | 📝 docs: simplify demo links

- 2026-09-27 | 📝 docs: record hackathon submission

- 2026-09-27 | 📝 docs: record final Release validation

- 2026-09-25 | 📝 docs: record voice query delivery scope

- 2026-09-25 | 📝 docs: record server restart validation

- 2026-09-24 | 📝 docs: complete draft validation evidence

- 2026-09-24 | 📝 docs: record Device Hub microphone limitation

- 2026-09-24 | 📝 docs: reconcile delivery validation status

- 2026-09-24 | 📝 docs: consolidate bilingual validation evidence

- 2026-09-23 | 📝 docs(design): define accessible design system

- 2026-09-22 | 📝 docs: consolidate physical purchase validation

- 2026-09-22 | 📝 docs: consolidate hosted validation evidence
- 2026-09-22 | 📝 docs: record Linux review and delivery blockers
- 2026-09-22 | 📝 docs: record validation and plan optional Siri support
- 2026-09-21 | 📝 docs: accept scoped App Intents warning exception
- 2026-09-19 | 📝 docs(api): define the MVP contract and executable examples
- 2026-09-19 | 📝 docs: organize MVP tracking

### Fixed

- 2026-12-15 | 🐛 fix(server): isolate deployment entitlements

- 2026-12-15 | 🐛 fix(server): minimise request diagnostics

- 2026-12-14 | 🐛 fix(ios): show unconfirmed deletion status once

- 2026-11-19 | 🐛 fix(ios): shorten the assume administration button

- 2026-11-17 | 🐛 fix(ios): recover expired deletion preparation

- 2026-11-16 | 🐛 fix(ios): preserve deletion identity and navigation

- 2026-11-14 | 🐛 fix(ios): improve account deletion confirmation contrast

- 2026-11-14 | 🐛 fix(ios): reconcile pending account deletion from Settings

- 2026-11-11 | 🐛 fix(ios): reset Settings after account deletion

- 2026-11-11 | 🐛 fix(premium): verify Apple's App Attest receipts during recovery

- 2026-11-10 | 🐛 fix(ios): isolate deletion previews from Release

- 2026-10-29 | 🐛 fix(groups): allow the first free group during downgrade transition

- 2026-10-19 | 🐛 fix(ios): stabilize refunds and acknowledge notices

- 2026-10-15 | 🐛 fix(premium): clarify group labels and premium expiry

- 2026-10-15 | 🐛 fix(premium): separate free-group settings and restore action

- 2026-10-14 | 🐛 fix(premium): clarify premium status and purchase actions

- 2026-10-14 | 🐛 fix(premium): accept renewals signed before period start

- 2026-10-12 | 🐛 fix(server): diagnose invalid Apple startup configuration safely

- 2026-10-12 | 🐛 fix(server): preserve resource bundles in server image

- 2026-10-12 | 🐛 fix(server): restrict todo routes to local environments

- 2026-09-27 | 🐛 fix(ios): refine shopping confirmations

- 2026-09-27 | 🐛 fix(ios): streamline signed-out flows

- 2026-09-25 | 🐛 fix(ios): restore stable cancellation presentation

- 2026-09-25 | 🐛 fix(ios): anchor cancellation alerts to products

- 2026-09-25 | 🐛 fix(ios): restore shopping accessibility context

- 2026-09-25 | 🐛 fix(ios): close unavailable product editors

- 2026-09-25 | 🐛 fix(purchase): deselect changed products automatically

- 2026-09-25 | 🐛 fix(ios): avoid duplicate shopping alerts

- 2026-09-25 | 🐛 fix(purchase): preserve safe store loading states

- 2026-09-24 | 🐛 fix(ios): fix draft extraction and pending notices

- 2026-09-24 | 🐛 fix(ios): improve draft editor accessibility

- 2026-09-24 | 🐛 fix(ios): present shopping notices above scrollable content

- 2026-09-22 | 🐛 fix(server): preserve authentication error responses
- 2026-09-22 | 🐛 fix(ios): harden draft interpretation and dictation

### Tests

- 2027-01-02 | ✅ test(recovery): measure onset under adverse read orders

- 2027-01-02 | ✅ test(recovery): compare read arrival order in bursts

- 2027-01-01 | ✅ test(recovery): measure recovery by read concentration

- 2027-01-01 | ✅ test(recovery): compare clustered and spread shopping reads

- 2027-01-01 | ✅ test(recovery): compare two and four PostgreSQL connections

- 2026-12-31 | ✅ test(recovery): trace read latency and PostgreSQL pool pressure

- 2026-12-31 | ✅ test(recovery): separate client wait from HTTP latency

- 2026-12-31 | ✅ test(recovery): verify cancellation under sustained latency

- 2026-12-31 | ✅ test(recovery): measure latency across registry links

- 2026-12-31 | ✅ test(recovery): compare sustained rearm in both orders

- 2026-12-30 | ✅ test(recovery): compare rearm after concurrent mutations
- 2026-12-29 | ✅ test(recovery): trace refusals by operation and load phase
- 2026-12-29 | ✅ test(recovery): measure sustained shopping and deletion load

- 2026-12-29 | ✅ test(recovery): protect queued deletions and cancellations

- 2026-12-29 | ✅ test(recovery): diagnose refusals and traffic withdrawal

- 2026-12-29 | ✅ test(recovery): isolate deletion capacity refusals

- 2026-12-29 | ✅ test(recovery): measure mixed load and readiness cost

- 2026-12-29 | ✅ test(recovery): verify traffic withdrawal

- 2026-12-29 | ✅ test(recovery): bound deletion admission

- 2026-12-29 | ✅ test(recovery): measure deletion registry load

- 2026-12-28 | ✅ test(recovery): keep admission responsive during blocked commits

- 2026-12-28 | ✅ test(recovery): verify coverage loss during HTTP requests

- 2026-12-28 | ✅ test(recovery): verify deletion client restart during promotion

- 2026-12-28 | ✅ test(recovery): verify deletion HTTP replies across promotion

- 2026-12-28 | ✅ test(recovery): confirm new deletions across replica promotion

- 2026-12-28 | ✅ test(recovery): replace interrupted backups after promotion

- 2026-12-28 | ✅ test(recovery): promote a replica during live WAL rotation

- 2026-12-28 | ✅ test(recovery): create physical backups during live WAL rotation

- 2026-12-28 | ✅ test(recovery): preserve new deletions during live WAL rotation

- 2026-12-28 | ✅ test(recovery): rotate backups and evidence during WAL archiving

- 2026-12-27 | ✅ test(recovery): measure WAL capacity across retention

- 2026-12-27 | ✅ test(recovery): coordinate deletion expiry with WAL rotation

- 2026-12-27 | ✅ test(recovery): rebuild subscribers after evidence expiry

- 2026-12-27 | ✅ test(recovery): retire expired deletion evidence safely

- 2026-12-27 | ✅ test(recovery): lose writer and one subscriber together

- 2026-12-27 | ✅ test(recovery): recover pending deletion on promotion

- 2026-12-27 | ✅ test(recovery): transfer witness and receipts on promotion

- 2026-12-27 | ✅ test(recovery): rebuild the lost deletion receipt store

- 2026-12-27 | ✅ test(recovery): interrupt deletion confirmation safely

- 2026-12-27 | ✅ test(recovery): confirm deletion receipts before replying

- 2026-12-27 | ✅ test(recovery): recover the deletion witness after restart or loss

- 2026-12-27 | ✅ test(recovery): transfer the deletion witness across promotion

- 2026-12-27 | ✅ test(recovery): rotate backups and WAL across promotion

- 2026-12-27 | ✅ test(recovery): gate app and worker writes on WAL coverage

- 2026-12-27 | ✅ test(recovery): rehearse WAL recovery after standby promotion

- 2026-12-27 | ✅ test(recovery): rehearse physical backup and WAL rotation

- 2026-12-27 | ✅ test(recovery): rehearse WAL coverage loss and write guards

- 2026-12-27 | ✅ test(recovery): rehearse point-in-time recovery

- 2026-12-27 | ✅ test(recovery): measure hosting load and costs

- 2026-12-26 | ✅ test(recovery): rehearse server provisioning and rebuild

- 2026-12-26 | ✅ test(recovery): rehearse HTTPS cutover and invitation continuity

- 2026-12-26 | ✅ test(server): rehearse grant renewal across Vapor processes

- 2026-12-26 | ✅ test(server): rehearse worker handoff during traffic cutover

- 2026-12-26 | ✅ test(server): rehearse traffic cutover and safe rollback

- 2026-12-26 | ✅ test(server): rehearse API availability during replica loss

- 2026-12-26 | ✅ test(server): reconcile lost replies and pending effects

- 2026-12-26 | ✅ test(server): rebuild redundancy after standby promotion

- 2026-12-26 | ✅ test(server): rehearse network partition and primary fencing

- 2026-12-26 | ✅ test(server): recover changes after abrupt primary loss

- 2026-12-26 | ✅ test(server): rehearse single-writer cutover

- 2026-12-26 | ✅ test(server): measure capacity and recovery times

- 2026-12-26 | ✅ test(server): rehearse recovery across schema upgrades

- 2026-12-26 | ✅ test(server): rehearse reconciliation after an isolated restore

- 2026-12-25 | ✅ test(server): rehearse monitoring, alerts and data retention

- 2026-12-25 | ✅ test(server): rehearse recovery after total server loss

- 2026-12-24 | ✅ test(server): rehearse offline recovery

- 2026-12-15 | ✅ test(server): rehearse encrypted recovery

- 2026-09-22 | ✅ test(purchase): cover changes after selection

### Maintenance

- 2026-11-10 | 📦 build(ios): prepare internal build 6

- 2026-10-12 | 🔧 chore(ios): isolate Sandbox builds and local storage

- 2026-09-27 | 🔧 chore: finalize delivery documentation and UI

- 2026-09-27 | 🔧 chore: prepare Smart List for delivery

- 2026-09-25 | 👷 ci: add server and repository checks

- 2026-09-25 | 🔧 chore(ios): organize app, shared code and resources

- 2026-09-22 | 📦 build(server): refresh HTTP and configuration dependencies
- 2026-09-21 | 🔧 chore(ios): configure hosted shared shopping
- 2026-09-19 | 🔧 chore(server): prepare hosted configuration
- 2026-09-19 | 🔧 chore(server): validate Vapor bootstrap
- 2026-09-19 | 🔧 chore: initialize iOS and Vapor workspace
