#!/usr/bin/env bash
# Synthetic data only. Two disposable databases, no published application.
set -euo pipefail
cd "$(dirname "$0")"
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
  unix://*) ;;
  *) echo "Local Docker socket required" >&2; exit 1 ;;
esac
test -z "${DOCKER_HOST:-}" || exit 1
image=$(awk '/^x-postgres-image:/ {print $3}' docker-compose.yml)
[[ "$image" == postgres:*@sha256:* ]]
swift build --build-tests --force-resolved-versions
source_id=''
target_id=''
cleanup() {
  for id in "$target_id" "$source_id"; do
    if [[ -n "$id" ]]; then docker rm -fv "$id" >/dev/null; fi
  done
}
trap cleanup EXIT
start_db() {
  docker run -d --tmpfs /var/lib/postgresql -p 127.0.0.1::5432 \
    -e POSTGRES_USER=vapor_test -e POSTGRES_PASSWORD=vapor_test_password \
    -e POSTGRES_DB=smartshoppinglist_testing "$image"
}
source_id=$(start_db)
target_id=$(start_db)
for id in "$source_id" "$target_id"; do
  for ((i=0;i<60;i++)); do
    if docker exec "$id" pg_isready -h 127.0.0.1 -U vapor_test -d smartshoppinglist_testing >/dev/null; then break; fi
    sleep 1
  done
  docker exec "$id" pg_isready -h 127.0.0.1 -U vapor_test -d smartshoppinglist_testing
done
export TEST_DATABASE_HOST=127.0.0.1 TEST_DATABASE_USERNAME=vapor_test
export TEST_DATABASE_PASSWORD=vapor_test_password TEST_DATABASE_NAME=smartshoppinglist_testing
export TEST_DATABASE_PORT RECOVERY_PORT RECOVERY_SOURCE="$source_id" RECOVERY_TARGET="$target_id"
TEST_DATABASE_PORT=$(docker port "$source_id" 5432/tcp | cut -d: -f2)
RECOVERY_PORT=$(docker port "$target_id" 5432/tcp | cut -d: -f2)
[[ "$TEST_DATABASE_PORT" =~ ^[0-9]+$ && "$RECOVERY_PORT" =~ ^[0-9]+$ && "$TEST_DATABASE_PORT" != "$RECOVERY_PORT" ]]
swift test --skip-build --filter encryptedRecoveryRehearsal
