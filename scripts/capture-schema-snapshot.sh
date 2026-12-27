#!/usr/bin/env bash
set -Eeuo pipefail

: "${SCHEMA_SNAPSHOT_DATABASE_URL:?Set SCHEMA_SNAPSHOT_DATABASE_URL to a read-only PostgreSQL connection string}"

command -v psql >/dev/null 2>&1 || {
  echo "Required command not found: psql" >&2
  exit 1
}

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
sql_file="$script_dir/supabase-schema-snapshot.sql"
[[ -r "$sql_file" ]] || {
  echo "Snapshot SQL file is missing or unreadable: $sql_file" >&2
  exit 1
}

output_dir="${SCHEMA_SNAPSHOT_OUTPUT_DIR:-$HOME/gilaniai-schema-snapshots}"
mkdir -p "$output_dir"
chmod 700 "$output_dir"
umask 077

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output_file="$output_dir/gilaniai-schema-snapshot-$timestamp.txt"
[[ ! -e "$output_file" ]] || {
  echo "Refusing to overwrite existing snapshot: $output_file" >&2
  exit 1
}

echo "Capturing PostgreSQL catalog metadata in a read-only transaction..."
PGOPTIONS="${PGOPTIONS:+$PGOPTIONS }-c default_transaction_read_only=on" \
  psql "$SCHEMA_SNAPSHOT_DATABASE_URL" \
    --no-psqlrc \
    --set ON_ERROR_STOP=1 \
    --no-align \
    --tuples-only \
    --quiet \
    --pset=pager=off \
    --file "$sql_file" > "$output_file"

chmod 600 "$output_file"
echo "Schema snapshot written to: $output_file"
echo "Review it for sensitive literals in function/view definitions before sharing."
