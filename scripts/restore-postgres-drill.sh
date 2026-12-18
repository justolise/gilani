#!/usr/bin/env bash
set -Eeuo pipefail

: "${BACKUP_FILE:?Set BACKUP_FILE to the downloaded encrypted .dump.gpg file}"
: "${BACKUP_ENCRYPTION_KEY_FILE:?Set BACKUP_ENCRYPTION_KEY_FILE to the protected GPG passphrase file}"
: "${RESTORE_DATABASE_URL:?Set RESTORE_DATABASE_URL to an EMPTY disposable PostgreSQL database}"
: "${RESTORE_TARGET_CONFIRM:?Set RESTORE_TARGET_CONFIRM=EMPTY_DISPOSABLE_DATABASE to proceed}"

[[ "$RESTORE_TARGET_CONFIRM" == "EMPTY_DISPOSABLE_DATABASE" ]] || {
  echo "Restore refused: explicit disposable-database confirmation is required." >&2
  exit 1
}
[[ -f "$BACKUP_FILE" && -r "$BACKUP_FILE" ]] || {
  echo "Backup file does not exist or is not readable." >&2
  exit 1
}
[[ -r "$BACKUP_ENCRYPTION_KEY_FILE" ]] || {
  echo "Backup encryption key file is not readable." >&2
  exit 1
}

for command in gpg pg_restore psql sha256sum mktemp; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "Required command not found: $command" >&2
    exit 1
  }
done

checksum_file="$BACKUP_FILE.sha256"
[[ -f "$checksum_file" ]] || {
  echo "Missing checksum file: $checksum_file" >&2
  exit 1
}
(
  cd "$(dirname "$BACKUP_FILE")"
  sha256sum --check "$(basename "$checksum_file")"
)

existing_objects="$(psql "$RESTORE_DATABASE_URL" -XAtq -v ON_ERROR_STOP=1 -c "
  SELECT count(*)
  FROM pg_class AS c
  JOIN pg_namespace AS n ON n.oid = c.relnamespace
  WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
    AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')
")"
[[ "$existing_objects" == "0" ]] || {
  echo "Restore refused: target database contains $existing_objects user objects." >&2
  exit 1
}

umask 077
tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilani-db-restore.XXXXXX")"
trap 'rm -rf "$tmp_dir"' EXIT
plain_dump="$tmp_dir/restore.dump"

echo "Decrypting backup into a private temporary directory..."
gpg --batch --yes --pinentry-mode loopback \
  --passphrase-file "$BACKUP_ENCRYPTION_KEY_FILE" \
  --output "$plain_dump" --decrypt "$BACKUP_FILE"

pg_restore --list "$plain_dump" >/dev/null
echo "Restoring into the confirmed empty disposable database..."
pg_restore \
  --exit-on-error \
  --single-transaction \
  --no-owner \
  --no-acl \
  --dbname="$RESTORE_DATABASE_URL" \
  "$plain_dump"

restored_tables="$(psql "$RESTORE_DATABASE_URL" -XAtq -v ON_ERROR_STOP=1 -c "
  SELECT count(*)
  FROM pg_tables
  WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
")"
[[ "$restored_tables" -gt 0 ]] || {
  echo "Restore finished but no user tables were found." >&2
  exit 1
}

echo "Restore drill completed. User tables restored: $restored_tables"
echo "Run the API migration, RLS, pgvector and application smoke tests against this database."
