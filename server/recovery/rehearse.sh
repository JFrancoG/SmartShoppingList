#!/usr/bin/env bash
# Requires PostgreSQL 18 tools, the recovery venv and an already built Debug test suite.
set -euo pipefail
if [[ ${1:-} != --clean ]]; then
  exec env -i PATH="$PATH" HOME="$HOME" bash "$0" --clean "$@"
fi
shift
case ${1:-} in
  --integrated)
    for count in 3 8; do
      bash "$0" --clean --integrated-"$count"
    done
    exit 0 ;;
  --domains) export SL_LOSS=0 SL_BASELINE=3 SL_DOMAINS=1 ;;
  --identity) export SL_LOSS=0 SL_IDENTITY=1 ;;
  --workers) export SL_LOSS=0 SL_BASELINE=3 SL_PARTITION=1 SL_REDUNDANCY=1 SL_WORKERS=1 ;;
  --traffic) export SL_LOSS=0 SL_BASELINE=3 SL_PARTITION=1 SL_REDUNDANCY=1 SL_TRAFFIC=1 ;;
  --availability) export SL_LOSS=0 SL_BASELINE=3 SL_PARTITION=1 SL_REDUNDANCY=1 SL_AVAILABILITY=1 ;;
  --outcomes) export SL_LOSS=0 SL_BASELINE=3 SL_PARTITION=1 SL_REDUNDANCY=1 SL_OUTCOMES=1 ;;
  --redundancy) export SL_LOSS=0 SL_BASELINE=3 SL_PARTITION=1 SL_REDUNDANCY=1 ;;
  --partition) export SL_LOSS=0 SL_BASELINE=3 SL_PARTITION=1 ;;
  --origin-loss) export SL_LOSS=0 SL_BASELINE=3 SL_ORIGIN_LOSS=1 ;;
  --cutover) export SL_LOSS=0 SL_BASELINE=3 SL_CUTOVER=1 ;;
  --capacity-small|--capacity-standard) export SL_LOSS=0 SL_BASELINE=3 SL_CAPACITY=${1##*-} ;;
  --integrated-3|--integrated-8) export SL_LOSS=0 SL_BASELINE=${1##*-} ;;
  --reconcile) export SL_LOSS=0 SL_RECONCILE=1 ;;
  --monitor) export SL_LOSS=1 SL_MONITOR=1 ;;
  --retained-recovery)
    for lost in witness receipts; do
      bash "$0" --clean --retained-"$lost"
    done
    exit 0 ;;
  --retained-witness|--retained-receipts)
    export SL_LOSS=1 SL_EVIDENCE_RETENTION=1 SL_BASELINE=3 SL_RETAINED_LOSS=${1#--retained-} ;;
  --evidence-retention) export SL_LOSS=1 SL_EVIDENCE_RETENTION=1 SL_BASELINE=3 ;;
  --dual-loss)
    for lost in witness receipts; do
      bash "$0" --clean --dual-"$lost"
    done
    exit 0 ;;
  --dual-witness|--dual-receipts) export SL_LOSS=1 SL_DUAL_LOSS=${1#--dual-} SL_BASELINE=3 ;;
  --pending-handoff) export SL_LOSS=1 SL_PENDING_HANDOFF=1 SL_BASELINE=3 ;;
  --joint-handoff) export SL_LOSS=1 SL_JOINT_HANDOFF=1 SL_BASELINE=3 ;;
  --receipt-recovery) export SL_LOSS=1 SL_RECEIPT_RECOVERY=1 SL_BASELINE=3 ;;
  --interrupted-deletion) export SL_LOSS=1 SL_INTERRUPTED_DELETION=1 SL_BASELINE=3 ;;
  --receipt-continuity) export SL_LOSS=1 SL_RECEIPT_CONTINUITY=1 SL_BASELINE=3 ;;
  --witness-recovery) export SL_LOSS=1 SL_WITNESS_RECOVERY=1 SL_BASELINE=3 ;;
  --witness-handoff) export SL_LOSS=1 SL_WITNESS_HANDOFF=1 SL_BASELINE=3 ;;
  --wal-writes) export SL_LOSS=1 SL_PITR=1 SL_WAL_WRITES=1 SL_BASELINE=3 ;;
  --timeline-rotation) export SL_LOSS=1 SL_PITR=1 SL_WAL_PROMOTION=1 SL_TIMELINE_ROTATION=1 SL_BASELINE=3 ;;
  --wal-promotion) export SL_LOSS=1 SL_PITR=1 SL_WAL_PROMOTION=1 SL_BASELINE=3 ;;
  --selective-admission|--sustained-admission|--sustained-fast-admission)
    if [[ $1 != --selective-admission ]]; then export SL_SUSTAINED=1; fi
    if [[ $1 == --sustained-fast-admission ]]; then export SL_FAST_REARM=1; fi
    for registry in witness receipts; do
      SL_SELECTIVE_ADMISSION=1 SL_TRAFFIC_READINESS=1 SL_BOUNDED_ADMISSION=1 \
        bash "$0" --clean --load-"$registry"
    done
    exit 0 ;;
  --mixed-load)
    for registry in witness receipts; do
      for mode in request periodic; do
        SL_MIXED_LOAD="$mode" SL_TRAFFIC_READINESS=1 SL_BOUNDED_ADMISSION=1 \
          bash "$0" --clean --load-"$registry"
      done
    done
    exit 0 ;;
  --traffic-readiness|--bounded-admission|--registry-load)
    if [[ $1 == --traffic-readiness ]]; then
      export SL_TRAFFIC_READINESS=1
    fi
    if [[ $1 != --registry-load ]]; then
      export SL_BOUNDED_ADMISSION=1
    fi
    for registry in witness receipts; do
      bash "$0" --clean --load-"$registry"
    done
    exit 0 ;;
  --load-witness|--load-receipts|--inflight-coverage|--client-restart|--http-deletions|--promotion-deletions)
    if [[ $1 == --load-* ]]; then
      export SL_REGISTRY_LOAD=${1#--load-}
    fi
    if [[ $1 == --inflight-coverage || $1 == --load-* ]]; then
      # Exercise the blocked commit and the HTTP probe on the same event loop on every host.
      export SL_INFLIGHT_COVERAGE=1 NIO_SINGLETON_GROUP_LOOP_COUNT=1
    fi
    if [[ $1 == --client-restart ]]; then
      export SL_CLIENT_RESTART=1
    fi
    if [[ $1 != --promotion-deletions ]]; then
      export SL_HTTP_DELETIONS=1
    fi
    export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_LIVE_ROTATION=1 SL_LIVE_PROMOTION=1
    export SL_INTERRUPTED_BACKUP=1 SL_LIVE_DELETIONS=1 SL_PROMOTION_DELETIONS=1 SL_BASELINE=3 ;;
  --interrupted-backup)
    export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_LIVE_ROTATION=1 SL_LIVE_PROMOTION=1 SL_INTERRUPTED_BACKUP=1 SL_BASELINE=3 ;;
  --live-promotion) export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_LIVE_ROTATION=1 SL_LIVE_PROMOTION=1 SL_BASELINE=3 ;;
  --live-backups)
    export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_LIVE_ROTATION=1 SL_LIVE_DELETIONS=1 SL_LIVE_BACKUPS=1 SL_BASELINE=3 ;;
  --live-deletions) export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_LIVE_ROTATION=1 SL_LIVE_DELETIONS=1 SL_BASELINE=3 ;;
  --live-rotation) export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_LIVE_ROTATION=1 SL_BASELINE=3 ;;
  --coordinated-retention) export SL_LOSS=1 SL_PITR=1 SL_COORDINATED_RETENTION=1 SL_BASELINE=3 ;;
  --wal-rotation) export SL_LOSS=1 SL_PITR=1 SL_ROTATION=1 ;;
  --wal-coverage) export SL_LOSS=1 SL_PITR=1 SL_WAL_COVERAGE=1 ;;
  --wal-capacity) export SL_LOSS=1 SL_PITR=1 SL_WAL_CAPACITY=1 ;;
  --pitr) export SL_LOSS=1 SL_PITR=1 ;;
  --loss) export SL_LOSS=1 ;;
  "") export SL_LOSS=0 ;;
  *) exit 2 ;;
esac
umask 077
cd "$(dirname "$0")/.."
export SL_LAB SL_PYTHON SL_SOURCE=sl54a_local_testing
SL_PYTHON=$(command -v python3)
"$SL_PYTHON" -c 'import psycopg, cryptography'
for tool in initdb pg_ctl createdb pg_dump pg_restore; do
  [[ $("$tool" --version) == *" 18."* ]] || { echo "PostgreSQL 18 required" >&2; exit 1; }
done
[[ -x .build/debug/SmartShoppingListServer ]]
SL_LAB=$(mktemp -d /tmp/sl54a.XXXXXXXX)
cleanup() {
  for instance in preview/target replacement source witness receipts target; do
    if [[ -f "$SL_LAB/$instance/db/postmaster.pid" ]]; then
      pg_ctl -D "$SL_LAB/$instance/db" -m fast -w stop >/dev/null || return 1
    fi
  done
  rm -rf "$SL_LAB"
}
trap cleanup EXIT
export SL_KEYS="$SL_LAB/keys" SL_BACKUPS="$SL_LAB/backups" SL_HISTORY="$SL_LAB/history"
mkdir "$SL_LAB"/{source,target,escrow,keys,backups,history}
start() {
  export SL_PASSWORD SL_SOCKET_DIR SL_PORT
  SL_SOCKET_DIR=$SL_LAB/$1
  SL_PASSWORD=$("$SL_PYTHON" -c 'import secrets; print(secrets.token_hex(24))')
  printf '%s\n' "$SL_PASSWORD" >"$SL_SOCKET_DIR/password"
  initdb -D "$SL_SOCKET_DIR/db" --locale=C --encoding=UTF8 --auth=scram-sha-256 \
    --pwfile="$SL_SOCKET_DIR/password" -U vapor_test >/dev/null
  SL_PORT=$("$SL_PYTHON" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
  pg_ctl -D "$SL_SOCKET_DIR/db" -l "$SL_SOCKET_DIR/server.log" \
    -o "-h $2 -p $SL_PORT -k $SL_SOCKET_DIR ${3:-}" -w start >/dev/null
}

if [[ $SL_LOSS == 1 ]]; then
  mkdir "$SL_LAB"/{witness,vault_a,vault_b,custodian,control}
  if [[ ${SL_WAL_COVERAGE:-0} == 1 || ${SL_WAL_WRITES:-0} == 1 ]]; then
    mkdir "$SL_LAB"/{supervisor,primary,secondary}
  fi
  if [[ ${SL_COORDINATED_RETENTION:-0} == 1 || ${SL_EVIDENCE_RETENTION:-0} == 1 ||
        -n ${SL_DUAL_LOSS:-} ||
        ${SL_RECEIPT_CONTINUITY:-0} == 1 || ${SL_INTERRUPTED_DELETION:-0} == 1 ||
        ${SL_RECEIPT_RECOVERY:-0} == 1 || ${SL_JOINT_HANDOFF:-0} == 1 || ${SL_PENDING_HANDOFF:-0} == 1 ]]; then
    mkdir "$SL_LAB/receipts"
    start receipts "''"
    export SL_RECEIPT_PORT=$SL_PORT
  fi
  start witness "''"
  export SL_WITNESS_PORT=$SL_PORT
  options="-c wal_level=logical -c synchronous_commit=remote_apply"
  if [[ ${SL_PITR:-0} == 1 ]]; then
    for tool in pg_basebackup pg_verifybackup pg_waldump pg_isready; do
      [[ $("$tool" --version) == *" 18."* ]] || exit 1
    done
    options+=" -c archive_mode=on"
  fi
  if [[ ${SL_EVIDENCE_RETENTION:-0} == 1 || -n ${SL_DUAL_LOSS:-} ||
        ${SL_WITNESS_HANDOFF:-0} == 1 ||
        ${SL_JOINT_HANDOFF:-0} == 1 || ${SL_PENDING_HANDOFF:-0} == 1 ]]; then
    for tool in pg_basebackup pg_verifybackup; do
      [[ $("$tool" --version) == *" 18."* ]] || exit 1
    done
  fi
  if [[ ${SL_COORDINATED_RETENTION:-0} == 1 || ${SL_EVIDENCE_RETENTION:-0} == 1 ||
        -n ${SL_DUAL_LOSS:-} ||
        ${SL_WAL_PROMOTION:-0} == 1 || ${SL_WAL_WRITES:-0} == 1 ||
        ${SL_WITNESS_HANDOFF:-0} == 1 ||
        ${SL_WITNESS_RECOVERY:-0} == 1 || ${SL_RECEIPT_CONTINUITY:-0} == 1 ||
        ${SL_INTERRUPTED_DELETION:-0} == 1 || ${SL_RECEIPT_RECOVERY:-0} == 1 ||
        ${SL_JOINT_HANDOFF:-0} == 1 || ${SL_PENDING_HANDOFF:-0} == 1 ]]; then
    for file in .env .env.testing .env.development; do
      [[ ! -e "$file" ]] || exit 1
    done
    start source "''" "$options"
  else
    start source 127.0.0.1 "$options"
  fi
elif [[ -n ${SL_BASELINE:-} || ${SL_IDENTITY:-0} == 1 ]]; then
  for file in .env .env.testing .env.development; do
    [[ ! -e "$file" ]] || exit 1
  done
  if [[ ${SL_CUTOVER:-0} == 1 ]]; then
    start source "''" "-c max_prepared_transactions=2"
  elif [[ ${SL_ORIGIN_LOSS:-0} == 1 || ${SL_PARTITION:-0} == 1 ]]; then
    for tool in pg_basebackup pg_verifybackup pg_waldump; do
      [[ $("$tool" --version) == *" 18."* ]] || exit 1
    done
    options="-c synchronous_commit=remote_apply"
    if [[ ${SL_PARTITION:-0} == 1 ]]; then
      mkdir "$SL_LAB/control"
      options+=" -k $SL_LAB/source,$SL_LAB/control"
    fi
    start source "''" "$options"
  else
    start source "''"
  fi
else
  start source 127.0.0.1
fi
env -i PATH="$PATH" PGPASSWORD="$SL_PASSWORD" createdb -h "$SL_SOCKET_DIR" -p "$SL_PORT" -U vapor_test "$SL_SOURCE"
if [[ ${SL_DOMAINS:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter domainContinuity
  test -f "$SL_LAB/domains"
  echo "PASS domains, guest membership verified after shutdown"
  exit 0
fi
if [[ ${SL_IDENTITY:-0} == 1 ]]; then
  "$SL_PYTHON" recovery/identity.py
  test -f "$SL_LAB/identity-verified"
  echo "PASS identity, restarted source respects rotation, logout and deletion"
  exit 0
fi
if [[ ${SL_ORIGIN_LOSS:-0} == 1 || ${SL_PARTITION:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT SL_REPLICA=$SL_SOURCE
  swift test --skip-build --filter integratedRecovery
  test -f "$SL_LAB/verified-restart"
  if [[ ${SL_PARTITION:-0} == 1 ]]; then
    test -f "$SL_LAB/partition"
    test -f "$SL_LAB/fence-verified"
    if [[ ${SL_REDUNDANCY:-0} == 1 ]]; then
      test -f "$SL_LAB/redundancy"
      test -f "$SL_LAB/redundancy-verified"
      if [[ ${SL_WORKERS:-0} == 1 ]]; then
        test -f "$SL_LAB/workers"
        test -f "$SL_LAB/workers-verified"
        echo "PASS workers, original deletion receipt and client access verified after restart"
        exit 0
      fi
      if [[ ${SL_TRAFFIC:-0} == 1 ]]; then
        test -f "$SL_LAB/traffic"
        test -f "$SL_LAB/traffic-verified"
        echo "PASS traffic, access and revoked sessions verified after restart"
        exit 0
      fi
      if [[ ${SL_AVAILABILITY:-0} == 1 ]]; then
        test -f "$SL_LAB/availability"
        test -f "$SL_LAB/availability-verified"
        echo "PASS availability, clients verified after protected writes resume"
        exit 0
      fi
      if [[ ${SL_OUTCOMES:-0} == 1 ]]; then
        test -f "$SL_LAB/outcomes"
        test -f "$SL_LAB/outcomes-verified"
        echo "PASS outcomes, repeated reconciliation without duplicate effects or drift"
        exit 0
      fi
      echo "PASS redundancy, synchronized restart and idempotent retries"
      exit 0
    fi
    echo "PASS partition, single writer after source return and target restart"
    exit 0
  fi
  test -f "$SL_LAB/origin-loss"
  echo "PASS origin loss, committed changes, idempotent retry and verified restart"
  exit 0
fi
"$SL_PYTHON" recovery/local.py keygen
if [[ ${SL_COORDINATED_RETENTION:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  if [[ ${SL_PROMOTION_DELETIONS:-0} == 1 ]]; then
    export SL_REPLICA=$SL_SOURCE
  fi
  swift test --skip-build --filter coordinatedRetention
  test -s "$SL_LAB/control/receipt"
  if [[ ${SL_LIVE_PROMOTION:-0} == 1 ]]; then
    if [[ ${SL_PROMOTION_DELETIONS:-0} != 1 ]]; then
      "$SL_PYTHON" recovery/live_promotion.py promote
    fi
    export SL_SOCKET_DIR="$SL_LAB/target"
    "$SL_PYTHON" recovery/live_promotion.py recover
    for marker in before successor newest earlier latest; do
      test -f "$SL_LAB/$marker"
    done
    if [[ ${SL_INTERRUPTED_BACKUP:-0} == 1 ]]; then
      test -f "$SL_LAB/replacement"
      echo "PASS interrupted backup, six isolated physical restores verified"
      if [[ ${SL_PROMOTION_DELETIONS:-0} == 1 ]]; then
        test -f "$SL_LAB/control/checked-4"
        echo "PASS promotion deletions, all three pending accounts purged on each final restore"
      fi
    else
      echo "PASS live promotion, five isolated physical restores verified"
    fi
    exit 0
  fi
  "$SL_PYTHON" recovery/coordinated_retention.py lose
  export SL_SOCKET_DIR="$SL_LAB/target"
  if [[ ${SL_LIVE_ROTATION:-0} == 1 ]]; then
    "$SL_PYTHON" recovery/live_rotation.py recover
    for marker in before successor newest earlier latest; do
      test -f "$SL_LAB/$marker"
    done
    if [[ ${SL_LIVE_BACKUPS:-0} == 1 ]]; then
      test -f "$SL_LAB/added-1"
      test -f "$SL_LAB/added-2"
      echo "PASS live backups, seven isolated physical restores verified"
    elif [[ ${SL_LIVE_DELETIONS:-0} == 1 ]]; then
      echo "PASS live deletions, five isolated physical restores verified"
    else
      echo "PASS live rotation, five isolated physical restores verified"
    fi
    exit 0
  fi
  "$SL_PYTHON" recovery/coordinated_retention.py recover
  for marker in before successor newest earlier latest; do
    test -f "$SL_LAB/$marker"
  done
  echo "PASS coordinated, five isolated physical restores verified"
  exit 0
fi
if [[ ${SL_EVIDENCE_RETENTION:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter deletionEvidenceRetention
  test -s "$SL_LAB/control/retained"
  test ! -e "$SL_LAB/control/quarantined"
  "$SL_PYTHON" recovery/evidence_retention.py lose
  start target "''"
  "$SL_PYTHON" recovery/evidence_retention.py restore
  test -f "$SL_LAB/witness-restored"
  if [[ -n ${SL_RETAINED_LOSS:-} ]]; then
    echo "PASS retained $SL_RETAINED_LOSS, rebuilt history replayed only positions two and three"
  else
    echo "PASS retention, retained backup replayed only the remaining deletions"
  fi
  exit 0
fi
if [[ -n ${SL_DUAL_LOSS:-} ]]; then
  export SL_SOURCE_PORT=$SL_PORT SL_REPLICA=$SL_SOURCE
  swift test --skip-build --filter dualDeletionLoss
  test -s "$SL_LAB/control/accepted"
  test -s "$SL_LAB/control/replaced"
  test ! -e "$SL_LAB/control/quarantined"
  "$SL_PYTHON" recovery/dual_loss.py lose
  start target "''"
  "$SL_PYTHON" recovery/dual_loss.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS dual $SL_DUAL_LOSS, both deletions replayed after losing the promoted writer"
  exit 0
fi
if [[ ${SL_PENDING_HANDOFF:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT SL_REPLICA=$SL_SOURCE
  swift test --skip-build --filter pendingDeletionHandoff
  test -s "$SL_LAB/control/accepted"
  test -s "$SL_LAB/control/reconciled"
  test ! -e "$SL_LAB/control/quarantined"
  "$SL_PYTHON" recovery/pending_handoff.py lose
  start target "''"
  "$SL_PYTHON" recovery/pending_handoff.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS pending, both deletions replayed after losing the promoted writer"
  exit 0
fi
if [[ ${SL_JOINT_HANDOFF:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT SL_REPLICA=$SL_SOURCE
  swift test --skip-build --filter jointDeletionHandoff
  test -s "$SL_LAB/control/accepted"
  "$SL_PYTHON" recovery/joint_handoff.py lose
  start target "''"
  "$SL_PYTHON" recovery/joint_handoff.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS joint, both deletions replayed after losing both writers"
  exit 0
fi
if [[ ${SL_RECEIPT_RECOVERY:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter deletionReceiptRecovery
  test -s "$SL_LAB/control/retired"
  start target "''"
  "$SL_PYTHON" recovery/receipt_recovery.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS receipt recovery, three deletions replayed and control account retained"
  exit 0
fi
if [[ ${SL_INTERRUPTED_DELETION:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter interruptedDeletion
  test -s "$SL_LAB/control/quarantined"
  test ! -e "$SL_LAB/source"
  "$SL_PYTHON" recovery/interrupted_deletion.py interruption-quarantine
  test ! -e "$SL_LAB/witness-restored"
  echo "PASS interruption, incomplete recovery kept in quarantine"
  exit 0
fi
if [[ ${SL_RECEIPT_CONTINUITY:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter deletionReceiptContinuity
  test -s "$SL_LAB/control/retired"
  start target "''"
  "$SL_PYTHON" recovery/receipt_continuity.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS receipts, three deletions replayed and control account retained"
  exit 0
fi
if [[ ${SL_WITNESS_RECOVERY:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter deletionWitnessRecovery
  test -s "$SL_LAB/control/accepted"
  "$SL_PYTHON" recovery/witness_recovery.py retire
  start target "''"
  "$SL_PYTHON" recovery/witness_recovery.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS witness recovery, all three deletions replayed after writer loss"
  exit 0
fi
if [[ ${SL_WITNESS_HANDOFF:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT SL_REPLICA=$SL_SOURCE
  swift test --skip-build --filter deletionWitnessHandoff
  test -s "$SL_LAB/control/accepted"
  "$SL_PYTHON" recovery/witness_handoff.py lose
  start target "''"
  "$SL_PYTHON" recovery/witness_handoff.py restore
  test -f "$SL_LAB/witness-restored"
  echo "PASS witness, both deletions replayed after losing both writers"
  exit 0
fi
if [[ ${SL_WAL_WRITES:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  swift test --skip-build --filter walWriteAdmission
  test -s "$SL_LAB/control/writes-verified"
  echo "PASS writes, worker and application shut down after recovery"
  exit 0
fi
if [[ ${SL_WAL_PROMOTION:-0} == 1 ]]; then
  export SL_SOURCE_PORT=$SL_PORT SL_REPLICA=$SL_SOURCE
  swift test --skip-build --filter walPromotion
  test -s "$SL_LAB/control/receipt"
  export SL_SOCKET_DIR="$SL_LAB/target"
  if [[ ${SL_TIMELINE_ROTATION:-0} == 1 ]]; then
    "$SL_PYTHON" recovery/rehearse_timeline_rotation.py
    for marker in parent across oldest-live successor newest earlier latest; do
      test -f "$SL_LAB/$marker"
    done
    echo "PASS timeline rotation, seven isolated recoveries verified"
    exit 0
  fi
  "$SL_PYTHON" recovery/rehearse_promotion.py recover
  test -f "$SL_LAB/earlier"
  test -f "$SL_LAB/latest"
  echo "PASS promotion, verified both restores after two writer losses"
  exit 0
fi
if [[ ${SL_MONITOR:-0} == 1 ]]; then
  mkdir "$SL_LAB"/{supervisor,primary,secondary}
  "$SL_PYTHON" recovery/rehearse_monitor.py
  test -f "$SL_LAB/monitored"
  echo "PASS local monitoring, external watchdog, delivery and worker retention"
  exit 0
fi
if [[ $SL_LOSS == 0 ]]; then
  cp -p "$SL_KEYS/recovery.key" "$SL_LAB/escrow/"
fi
if [[ -n ${SL_BASELINE:-} ]]; then
  export SL_SOURCE_PORT=$SL_PORT
  start target "''"
  export SL_TARGET SL_INTERRUPTED
  SL_TARGET=$("$SL_PYTHON" -c 'import uuid; print(f"slrestore_{uuid.uuid4().hex}_testing")')
  SL_INTERRUPTED=$("$SL_PYTHON" -c 'import uuid; print(f"slrestore_{uuid.uuid4().hex}_testing")')
  if [[ -n ${SL_CAPACITY:-} ]]; then
    export SL_LOAD
    SL_LOAD=$("$SL_PYTHON" -c 'import uuid; print(f"slrestore_{uuid.uuid4().hex}_testing")')
  fi
  swift test --skip-build --filter integratedRecovery
  test -f "$SL_LAB/integrated-$SL_BASELINE"
  if [[ ${SL_CUTOVER:-0} == 1 ]]; then
    "$SL_PYTHON" recovery/cutover.py
    test -f "$SL_LAB/cutover-verified"
    echo "PASS cutover, single writer, resumed deletion and rejected readmission"
    exit 0
  fi
  if [[ -n ${SL_CAPACITY:-} ]]; then
    "$SL_PYTHON" recovery/capacity.py
    echo "PASS capacity $SL_CAPACITY, verified recovery and concurrent requests"
    exit 0
  fi
  echo "PASS integrated $SL_BASELINE -> 12, encrypted restore, migration, deletion replay, reconciliation and restart"
  exit 0
fi
TEST_DATABASE_HOST=127.0.0.1 TEST_DATABASE_PORT="$SL_PORT" TEST_DATABASE_USERNAME=vapor_test \
  TEST_DATABASE_PASSWORD="$SL_PASSWORD" TEST_DATABASE_NAME="$SL_SOURCE" SL_REHEARSAL=1 \
  swift test --skip-build --filter localRecoverySource
if [[ $SL_LOSS == 1 ]]; then
  # Only paths inside this run's private mktemp tree. No final read or export.
  loss_start=$SECONDS
  if [[ ${SL_PITR:-0} == 1 ]]; then
    if [[ ${SL_WAL_COVERAGE:-0} == 1 ]]; then
      test -s "$SL_LAB/control/wal-report"
      cat "$SL_LAB/control/wal-report"
    fi
    test -s "$SL_LAB/control/receipt"
    if [[ ${SL_ROTATION:-0} != 1 ]]; then
      echo "PASS pitr, verified physical base and continuous WAL in both vaults"
    fi
    export SL_LOSS_TIME SL_LOSS_START
    read -r SL_LOSS_TIME SL_LOSS_START < <("$SL_PYTHON" -c 'import time; print(time.time(), time.monotonic())')
  fi
  pg_ctl -D "$SL_LAB/source/db" -m immediate -w stop >/dev/null
  rm -rf "$SL_LAB"/{source,keys,backups,history}
  mkdir "$SL_LAB"/{keys,backups,history}
  if [[ ${SL_ROTATION:-0} == 1 ]]; then
    export SL_SOCKET_DIR="$SL_LAB/target"
    "$SL_PYTHON" recovery/rehearse_rotation.py
    for marker in before successor earlier latest; do
      test -f "$SL_LAB/$marker"
    done
    echo "PASS rotation, all four restores verified after source loss"
    exit 0
  fi
  rm -rf "$SL_LAB/vault_a"
  if [[ ${SL_PITR:-0} == 1 ]]; then
    export SL_SOCKET_DIR="$SL_LAB/target"
    "$SL_PYTHON" recovery/pitr.py
    test -f "$SL_LAB/earlier"
    test -f "$SL_LAB/latest"
    echo "PASS pitr, both isolated targets verified after source loss"
    exit 0
  fi
  unset SL_PASSWORD SL_SOURCE SL_SOCKET_DIR SL_PORT
  start target "''"
  "$SL_PYTHON" recovery/rehearsal.py loss
  test -f "$SL_LAB/verified"
  echo "Time from loss to isolated verification (seconds) $((SECONDS - loss_start))"
  echo "PASS total loss, synchronous deletion witness, independent archives and split custody"
  exit 0
fi
test -s "$SL_LAB/cut"
pg_ctl -D "$SL_SOCKET_DIR/db" -m fast -w stop >/dev/null
rm "$SL_KEYS/recovery.key"
unset SL_SOURCE
start target "''"
"$SL_PYTHON" recovery/rehearsal.py verify
# A successful process exit alone does not establish that the restore assertions ran.
if [[ ${SL_RECONCILE:-0} == 1 ]]; then
  test -f "$SL_LAB/reconciled"
  echo "PASS isolated reconciliation, revoked session, transfer, deletion retries, rollback and replay"
  exit 0
fi
test -f "$SL_LAB/verified"
echo "PASS isolated restore, post-snapshot deletion, survivor, missing/wrong key, tamper, stale history and gaps"
