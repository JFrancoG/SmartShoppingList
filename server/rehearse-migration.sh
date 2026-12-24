#!/usr/bin/env bash
# Synthetic data only. No listener, shared cluster, container daemon or external credentials.
set -euo pipefail
if [[ ${1:-} != --isolated ]]; then
  exec env -i HOME="$HOME" PATH="$PATH" bash "$0" --isolated
fi
umask 077
cd "$(dirname "$0")"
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
for db in sl54b_upgrade_testing sl54b_restore_testing; do
  createdb -h "$lab" -p 55432 -U vapor_test -T template0 "$db"
done
SL_MIGRATION_LAB="$lab" swift test --skip-build --filter offlineMigrationRehearsal
# swift test may exit successfully when a filter matches no tests.
test -f "$lab/verified"
echo "PASS migration, interrupted boot, isolated restore, client compatibility and restart"
