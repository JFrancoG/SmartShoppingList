#!/usr/bin/env bash
# Synthetic data only. No listener, shared cluster, container daemon or external credentials.
set -euo pipefail
if [[ ${1:-} != --isolated ]]; then
  exec env -i HOME="$HOME" PATH="$PATH" bash "$0" --isolated
fi
umask 077
cd "$(dirname "$0")"
for file in .env .env.testing .env.development; do
  [[ ! -e "$file" ]] || { echo "Use a clean worktree without Vapor dotenv files" >&2; exit 1; }
done
for tool in initdb pg_ctl createdb pg_dump pg_restore; do
  [[ $("$tool" --version) == *" 18."* ]] || { echo "PostgreSQL 18 required" >&2; exit 1; }
done
swift build --build-tests --force-resolved-versions --jobs 3

lab=$(mktemp -d /tmp/sl54b-test.XXXXXXXX)
cleanup() {
  if [[ -f "$lab/data/postmaster.pid" ]]; then
    pg_ctl -D "$lab/data" -m fast -w stop >/dev/null || return 1
  fi
  rm -rf "$lab"
}
trap cleanup EXIT
initdb -D "$lab/data" --locale=C --encoding=UTF8 --auth-local=trust --auth-host=reject -U vapor_test >/dev/null
pg_ctl -D "$lab/data" -l "$lab/postgres.log" -o "-h '' -p 55432 -k $lab" -w start >/dev/null
for db in sl54_m{3,8}_{upgrade,restore}_testing; do
  createdb -h "$lab" -p 55432 -U vapor_test -T template0 "$db"
done
SL_MIGRATION_LAB="$lab" swift test --skip-build --filter offlineMigrationRehearsal
# swift test may exit successfully when a filter matches no tests.
for count in 3 8; do
  test -f "$lab/verified-$count"
  echo "PASS $count -> 12 migrations"
done
echo "PASS migration, interrupted boot, isolated restore, client compatibility and restart"
