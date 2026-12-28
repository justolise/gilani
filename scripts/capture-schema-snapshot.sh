#!/usr/bin/env bash
set -Eeuo pipefail

: "${SCHEMA_SNAPSHOT_DATABASE_URL:?Set SCHEMA_SNAPSHOT_DATABASE_URL to a read-only PostgreSQL connection URI}"

for command in psql python3 mktemp chmod date mkdir cat; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "Required command not found: $command" >&2
    exit 1
  }
done

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
sql_file="$script_dir/supabase-schema-snapshot.sql"
service_helper="$script_dir/write-pg-service-file.py"
[[ -r "$sql_file" ]] || {
  echo "Snapshot SQL file is missing or unreadable: $sql_file" >&2
  exit 1
}
[[ -r "$service_helper" ]] || {
  echo "PostgreSQL service-file helper is missing or unreadable: $service_helper" >&2
  exit 1
}

umask 077
output_dir="${SCHEMA_SNAPSHOT_OUTPUT_DIR:-$HOME/gilaniai-schema-snapshots}"
[[ ! -L "$output_dir" ]] || {
  echo "Refusing to use a symbolic link as the snapshot output directory." >&2
  exit 1
}
mkdir -p -- "$output_dir"
[[ -d "$output_dir" ]] || {
  echo "Snapshot output path is not a directory." >&2
  exit 1
}
chmod 700 "$output_dir"

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output_file="$output_dir/gilaniai-schema-snapshot-$timestamp.txt"
[[ ! -e "$output_file" && ! -L "$output_file" ]] || {
  echo "Refusing to overwrite existing snapshot: $output_file" >&2
  exit 1
}

tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilaniai-schema-snapshot.XXXXXX")"
chmod 700 "$tmp_dir"
service_file="$tmp_dir/pg_service.conf"
snapshot_file="$tmp_dir/snapshot.txt"
completed=0
output_created=0

cleanup() {
  if [[ "$completed" != "1" && "$output_created" == "1" ]]; then
    rm -f -- "$output_file"
  fi
  rm -rf -- "$tmp_dir"
}
trap cleanup EXIT

echo "Preparing private PostgreSQL connection settings..."
python3 "$service_helper" "$service_file"
unset SCHEMA_SNAPSHOT_DATABASE_URL

echo "Capturing PostgreSQL catalog metadata in a read-only transaction..."
PGOPTIONS="${PGOPTIONS:+$PGOPTIONS }-c default_transaction_read_only=on -c statement_timeout=120000 -c lock_timeout=5000" \
PGSERVICEFILE="$service_file" \
PGSERVICE=gilani_snapshot \
  psql \
    --no-password \
    --no-psqlrc \
    --set ON_ERROR_STOP=1 \
    --no-align \
    --tuples-only \
    --quiet \
    --pset=pager=off \
    --file "$sql_file" > "$snapshot_file"

( set -o noclobber; : > "$output_file" ) || {
  echo "Could not safely create the snapshot output file." >&2
  exit 1
}
output_created=1
cat "$snapshot_file" > "$output_file"
chmod 600 "$output_file"
completed=1

echo "Schema snapshot written to: $output_file"
echo "Review function and view definitions for sensitive literals before sharing."
