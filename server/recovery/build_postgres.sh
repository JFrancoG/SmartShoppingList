#!/usr/bin/env bash
# CI-only installation. No system cluster or background service.
set -euo pipefail
umask 077
prefix="$HOME/pgsql"
[[ $EUID -ne 0 && ! -e "$prefix" ]] || { echo "Use a fresh non-root recovery home" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
archive=postgresql-18.6.tar.bz2
curl -fsSL --retry 3 -o "$archive" "https://ftp.postgresql.org/pub/source/v18.6/$archive"
echo "555610c24d53e4316da5b7d3fc25c279d96856d5e0e23ee308c328c5fa881d9f  $archive" > expected.sha256
sha256sum -c expected.sha256
tar -xjf "$archive"
cd postgresql-18.6
./configure --prefix="$prefix" --without-icu --without-readline
make -s -j4
make -s install
"$prefix/bin/pg_dump" --version
