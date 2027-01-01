#!/usr/bin/env bash
set -Eeuo pipefail

: "${BACKUP_FILE:?Set BACKUP_FILE to the downloaded encrypted .dump.gpg file}"
: "${BACKUP_ENCRYPTION_KEY_FILE:?Set BACKUP_ENCRYPTION_KEY_FILE to the protected GPG passphrase file}"
: "${RESTORE_DATABASE_URL:?Set RESTORE_DATABASE_URL to an EMPTY disposable PostgreSQL connection URI}"
: "${RESTORE_TARGET_CONFIRM:?Set RESTORE_TARGET_CONFIRM=EMPTY_DISPOSABLE_DATABASE to proceed}"
: "${RESTORE_TARGET_ALLOWED_HOST:?Set RESTORE_TARGET_ALLOWED_HOST to the exact approved restore host}"
: "${RESTORE_TARGET_ALLOWED_PORT:?Set RESTORE_TARGET_ALLOWED_PORT to the exact approved restore port}"
: "${RESTORE_TARGET_ALLOWED_DATABASE:?Set RESTORE_TARGET_ALLOWED_DATABASE to the exact disposable database name}"

for command in gpg pg_restore psql sha256sum mktemp python3 chmod stat id; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "Required command not found: $command" >&2
    exit 1
  }
done

[[ "$RESTORE_TARGET_CONFIRM" == "EMPTY_DISPOSABLE_DATABASE" ]] || {
  echo "Restore refused: explicit disposable-database confirmation is required." >&2
  exit 1
}
[[ -f "$BACKUP_FILE" && ! -L "$BACKUP_FILE" && -r "$BACKUP_FILE" ]] || {
  echo "Backup file must be a readable regular file, not a symlink." >&2
  exit 1
}
[[ -f "$BACKUP_ENCRYPTION_KEY_FILE" && ! -L "$BACKUP_ENCRYPTION_KEY_FILE" && -r "$BACKUP_ENCRYPTION_KEY_FILE" ]] || {
  echo "Backup encryption key must be a readable regular file, not a symlink." >&2
  exit 1
}
key_mode="$(stat -c '%a' "$BACKUP_ENCRYPTION_KEY_FILE")"
if (( (8#$key_mode & 077) != 0 )); then
  echo "Backup encryption key permissions must not grant group or other access." >&2
  exit 1
fi
[[ "$(stat -c '%u' "$BACKUP_ENCRYPTION_KEY_FILE")" == "$(id -u)" ]] || {
  echo "Backup encryption key must be owned by the current restore identity." >&2
  exit 1
}

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
service_helper="$script_dir/write-pg-service-file.py"
[[ -r "$service_helper" ]] || {
  echo "PostgreSQL service-file helper is missing or unreadable." >&2
  exit 1
}

checksum_file="$BACKUP_FILE.sha256"
[[ -f "$checksum_file" && ! -L "$checksum_file" ]] || {
  echo "Missing checksum file or checksum path is a symlink: $checksum_file" >&2
  exit 1
}
(
  cd "$(dirname -- "$BACKUP_FILE")"
  sha256sum --check "$(basename -- "$checksum_file")"
)

umask 077
tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilani-db-restore.XXXXXX")"
chmod 700 "$tmp_dir"
trap 'rm -rf -- "$tmp_dir"' EXIT
service_file="$tmp_dir/pg_service.conf"
plain_dump="$tmp_dir/restore.dump"

echo "Preparing private disposable-database connection settings..."
GILANI_PG_SERVICE_DATABASE_URL="$RESTORE_DATABASE_URL" \
GILANI_PG_SERVICE_ALLOW_LOCAL_INSECURE=1 \
GILANI_PG_SERVICE_EXPECTED_HOST="$RESTORE_TARGET_ALLOWED_HOST" \
GILANI_PG_SERVICE_EXPECTED_PORT="$RESTORE_TARGET_ALLOWED_PORT" \
GILANI_PG_SERVICE_EXPECTED_DATABASE="$RESTORE_TARGET_ALLOWED_DATABASE" \
  python3 "$service_helper" "$service_file"
unset RESTORE_DATABASE_URL GILANI_PG_SERVICE_DATABASE_URL

echo "Checking that the approved restore target is empty..."
existing_objects="$(
  PGSERVICEFILE="$service_file" PGSERVICE=gilani_private \
    psql --no-password -XAtq -v ON_ERROR_STOP=1 -c "
      SELECT
        (SELECT count(*)
         FROM pg_class AS c
         JOIN pg_namespace AS n ON n.oid = c.relnamespace
         WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
           AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')
           AND NOT EXISTS (
             SELECT 1 FROM pg_depend AS d
             WHERE d.classid = 'pg_class'::regclass
               AND d.objid = c.oid
               AND d.deptype = 'e'
           ))
        +
        (SELECT count(*)
         FROM pg_namespace AS n
         WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'public')
           AND n.nspname NOT LIKE 'pg_toast%'
           AND NOT EXISTS (
             SELECT 1 FROM pg_depend AS d
             WHERE d.classid = 'pg_namespace'::regclass
               AND d.objid = n.oid
               AND d.deptype = 'e'
           ))
        +
        (SELECT count(*)
         FROM pg_proc AS p
         JOIN pg_namespace AS n ON n.oid = p.pronamespace
         WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
           AND NOT EXISTS (
             SELECT 1 FROM pg_depend AS d
             WHERE d.classid = 'pg_proc'::regclass
               AND d.objid = p.oid
               AND d.deptype = 'e'
           ))
        +
        (SELECT count(*)
         FROM pg_type AS t
         JOIN pg_namespace AS n ON n.oid = t.typnamespace
         WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
           AND t.typtype IN ('c', 'd', 'e')
           AND NOT EXISTS (
             SELECT 1 FROM pg_depend AS d
             WHERE d.classid = 'pg_type'::regclass
               AND d.objid = t.oid
               AND d.deptype = 'e'
           ))
    "
)"
[[ "$existing_objects" == "0" ]] || {
  echo "Restore refused: approved target contains $existing_objects user objects." >&2
  exit 1
}

echo "Decrypting backup into a private temporary directory..."
gpg --batch --yes --pinentry-mode loopback \
  --passphrase-file "$BACKUP_ENCRYPTION_KEY_FILE" \
  --output "$plain_dump" --decrypt "$BACKUP_FILE"

pg_restore --list "$plain_dump" >/dev/null
echo "Restoring into the confirmed empty disposable database..."
PGSERVICEFILE="$service_file" \
  pg_restore \
    --no-password \
    --exit-on-error \
    --single-transaction \
    --no-owner \
    --no-acl \
    --dbname="service=gilani_private" \
    "$plain_dump"

restored_tables="$(
  PGSERVICEFILE="$service_file" PGSERVICE=gilani_private \
    psql --no-password -XAtq -v ON_ERROR_STOP=1 -c "
      SELECT count(*)
      FROM pg_class AS c
      JOIN pg_namespace AS n ON n.oid = c.relnamespace
      WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
        AND c.relkind IN ('r', 'p')
        AND NOT EXISTS (
          SELECT 1 FROM pg_depend AS d
          WHERE d.classid = 'pg_class'::regclass
            AND d.objid = c.oid
            AND d.deptype = 'e'
        )
    "
)"
[[ "$restored_tables" =~ ^[0-9]+$ && "$restored_tables" -gt 0 ]] || {
  echo "Restore finished but no user tables were found." >&2
  exit 1
}

echo "Restore drill completed. User tables restored: $restored_tables"
echo "Run the API migration, RLS, pgvector and application smoke tests against this database."
