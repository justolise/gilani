#!/usr/bin/env bash
set -Eeuo pipefail

: "${DATABASE_MIGRATION_URL:?Set DATABASE_MIGRATION_URL to the database backup connection string}"
: "${BACKUP_ENCRYPTION_KEY_FILE:?Set BACKUP_ENCRYPTION_KEY_FILE to a protected GPG passphrase file}"
: "${BACKUP_S3_URI:?Set BACKUP_S3_URI to the private s3:// bucket/prefix for off-host backups}"

for command in pg_dump gpg aws sha256sum install find date mktemp; do
  command -v "$command" >/dev/null 2>&1 || {
    echo "Required command not found: $command" >&2
    exit 1
  }
done

[[ -r "$BACKUP_ENCRYPTION_KEY_FILE" ]] || {
  echo "Backup encryption key file is not readable." >&2
  exit 1
}
[[ "$BACKUP_S3_URI" == s3://* ]] || {
  echo "BACKUP_S3_URI must begin with s3://." >&2
  exit 1
}

backup_dir="${BACKUP_LOCAL_DIR:-/var/backups/gilaniai}"
retention_days="${BACKUP_RETENTION_DAYS:-14}"
[[ "$retention_days" =~ ^[0-9]+$ ]] || {
  echo "BACKUP_RETENTION_DAYS must be a non-negative integer." >&2
  exit 1
}

umask 077
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilani-db-backup.XXXXXX")"
trap 'rm -rf "$tmp_dir"' EXIT

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
base_name="gilani-postgres-${timestamp}.dump.gpg"
plain_dump="$tmp_dir/gilani-postgres-${timestamp}.dump"
encrypted_dump="$tmp_dir/$base_name"
local_dump="$backup_dir/$base_name"

echo "Creating PostgreSQL custom-format backup..."
pg_dump \
  --format=custom \
  --no-owner \
  --no-acl \
  --file="$plain_dump" \
  "$DATABASE_MIGRATION_URL"

echo "Encrypting backup before it is written to persistent storage..."
gpg --batch --yes --pinentry-mode loopback \
  --passphrase-file "$BACKUP_ENCRYPTION_KEY_FILE" \
  --symmetric --cipher-algo AES256 \
  --output "$encrypted_dump" "$plain_dump"

install -m 600 "$encrypted_dump" "$local_dump"
(
  cd "$backup_dir"
  sha256sum "$base_name" > "$base_name.sha256"
)

remote_base="${BACKUP_S3_URI%/}/$base_name"
echo "Uploading encrypted backup to private object storage..."
aws s3 cp "$local_dump" "$remote_base" --sse AES256 --only-show-errors
aws s3 cp "$local_dump.sha256" "$remote_base.sha256" --sse AES256 --only-show-errors

find "$backup_dir" -type f \
  \( -name 'gilani-postgres-*.dump.gpg' -o -name 'gilani-postgres-*.dump.gpg.sha256' \) \
  -mtime "+$retention_days" -delete

echo "Backup completed: $base_name"
echo "Remote object: $remote_base"
