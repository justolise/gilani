#!/usr/bin/env bash
set -Eeuo pipefail

: "${DATABASE_MIGRATION_URL:?Set DATABASE_MIGRATION_URL to a libpq PostgreSQL connection URI}"
: "${BACKUP_ENCRYPTION_KEY_FILE:?Set BACKUP_ENCRYPTION_KEY_FILE to a protected GPG passphrase file}"
: "${BACKUP_S3_URI:?Set BACKUP_S3_URI to the private s3:// bucket/prefix for off-host backups}"

for command in pg_dump python3 gpg aws sha256sum install find date mktemp chmod mkdir stat id; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "Required command not found: $command" >&2
    exit 1
  }
done

[[ "$BACKUP_S3_URI" == s3://* && "$BACKUP_S3_URI" != *[[:space:]]* ]] || {
  echo "BACKUP_S3_URI must be a whitespace-free s3:// bucket/prefix." >&2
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
  echo "Backup encryption key must be owned by the current backup identity." >&2
  exit 1
}

backup_dir="${BACKUP_LOCAL_DIR:-/var/backups/gilaniai}"
retention_days="${BACKUP_RETENTION_DAYS:-14}"
[[ "$retention_days" =~ ^[0-9]+$ ]] || {
  echo "BACKUP_RETENTION_DAYS must be a non-negative integer." >&2
  exit 1
}
[[ ! -L "$backup_dir" ]] || {
  echo "Refusing to use a symbolic link as the backup directory." >&2
  exit 1
}

umask 077
mkdir -p -- "$backup_dir"
[[ -d "$backup_dir" ]] || {
  echo "Backup output path is not a directory." >&2
  exit 1
}
chmod 700 "$backup_dir"

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
service_helper="$script_dir/write-pg-service-file.py"
[[ -r "$service_helper" ]] || {
  echo "PostgreSQL service-file helper is missing or unreadable." >&2
  exit 1
}

timestamp="$(date -u +%Y%m%dT%H%M%S%N)"
base_name="gilani-postgres-${timestamp}.dump.gpg"
plain_dump_name="gilani-postgres-${timestamp}.dump"
local_dump="$backup_dir/$base_name"
local_checksum="$local_dump.sha256"
remote_base="${BACKUP_S3_URI%/}/$base_name"

[[ ! -e "$local_dump" && ! -L "$local_dump" && ! -e "$local_checksum" && ! -L "$local_checksum" ]] || {
  echo "Refusing to overwrite an existing backup artifact." >&2
  exit 1
}

tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilani-db-backup.XXXXXX")"
chmod 700 "$tmp_dir"
trap 'rm -rf -- "$tmp_dir"' EXIT

service_file="$tmp_dir/pg_service.conf"
plain_dump="$tmp_dir/$plain_dump_name"
encrypted_dump="$tmp_dir/$base_name"

echo "Preparing private PostgreSQL connection settings..."
GILANI_PG_SERVICE_DATABASE_URL="$DATABASE_MIGRATION_URL" \
  python3 "$service_helper" "$service_file"
unset DATABASE_MIGRATION_URL GILANI_PG_SERVICE_DATABASE_URL

echo "Creating PostgreSQL custom-format backup..."
PGSERVICEFILE="$service_file" \
PGSERVICE=gilani_private \
PGOPTIONS="${PGOPTIONS:+$PGOPTIONS }-c default_transaction_read_only=on -c statement_timeout=0" \
  pg_dump \
    --no-password \
    --format=custom \
    --no-owner \
    --no-acl \
    --lock-wait-timeout=5000 \
    --file="$plain_dump"

echo "Encrypting backup before it is written to persistent storage..."
gpg --batch --yes --pinentry-mode loopback \
  --passphrase-file "$BACKUP_ENCRYPTION_KEY_FILE" \
  --symmetric --cipher-algo AES256 \
  --output "$encrypted_dump" "$plain_dump"

install -m 600 "$encrypted_dump" "$local_dump"
(
  cd "$backup_dir"
  sha256sum -- "$base_name" > "$local_checksum"
)
chmod 600 "$local_checksum"

remote_checksum="$remote_base.sha256"
echo "Uploading encrypted backup and checksum to private object storage..."
aws s3 cp "$local_dump" "$remote_base" --sse AES256 --only-show-errors
aws s3 cp "$local_checksum" "$remote_checksum" --sse AES256 --only-show-errors

find "$backup_dir" -type f \
  \( -name 'gilani-postgres-*.dump.gpg' -o -name 'gilani-postgres-*.dump.gpg.sha256' \) \
  -mtime "+$retention_days" -delete

echo "Backup completed: $base_name"
echo "Remote object: $remote_base"
