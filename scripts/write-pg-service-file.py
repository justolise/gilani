#!/usr/bin/env python3
"""Create a private libpq service file without exposing the DB URI in process arguments."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

SERVICE_NAME = "gilani_private"
ALLOWED_QUERY_KEYS = {
    "application_name",
    "channel_binding",
    "connect_timeout",
    "gssencmode",
    "keepalives",
    "keepalives_count",
    "keepalives_idle",
    "keepalives_interval",
    "sslcert",
    "sslkey",
    "sslmode",
    "sslrootcert",
    "target_session_attrs",
    "tcp_user_timeout",
}
ALLOWED_SSL_MODES = {"require", "verify-ca", "verify-full"}


def quote_service_value(value: str) -> str:
    if any(character in value for character in ("\x00", "\r", "\n")):
        raise ValueError("Connection settings cannot contain control characters.")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def parse_database_uri(
    database_uri: str, *, allow_local_insecure: bool = False
) -> dict[str, str]:
    try:
        parsed = urlsplit(database_uri)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Database connection URI is not a valid PostgreSQL URI.") from exc

    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("Database connection URI must use postgres:// or postgresql://.")
    if not hostname or not parsed.username:
        raise ValueError("The PostgreSQL URI must include a host and username.")

    database_name = unquote(parsed.path.lstrip("/"))
    if not database_name:
        raise ValueError("The PostgreSQL URI must include a database name.")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("The PostgreSQL URI contains an invalid port.")
    if parsed.fragment:
        raise ValueError("The PostgreSQL URI must not contain a fragment.")

    values = {
        "host": hostname,
        "port": str(port or 5432),
        "dbname": database_name,
        "user": unquote(parsed.username),
    }
    if parsed.password is not None:
        values["password"] = unquote(parsed.password)

    for key, value in parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True):
        normalized_key = key.lower()
        if normalized_key not in ALLOWED_QUERY_KEYS:
            raise ValueError(f"Unsupported PostgreSQL connection option: {normalized_key}.")
        if normalized_key in values:
            raise ValueError(f"Duplicate PostgreSQL connection option: {normalized_key}.")
        values[normalized_key] = value

    sslmode = values.get("sslmode", "require").lower()
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    local_insecure_allowed = (
        allow_local_insecure and hostname.lower() in local_hosts and sslmode == "disable"
    )
    if sslmode not in ALLOWED_SSL_MODES and not local_insecure_allowed:
        raise ValueError(
            "TLS is required; only require, verify-ca, or verify-full are accepted. "
            "Explicit sslmode=disable is allowed only for loopback restore drills."
        )
    values["sslmode"] = sslmode

    for key, value in values.items():
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", key):
            raise ValueError("Invalid PostgreSQL connection option name.")
        if not value:
            raise ValueError(f"PostgreSQL connection option {key} must not be empty.")
        quote_service_value(value)

    return values


def write_service_file(output_path: Path, values: dict[str, str]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    descriptor = os.open(output_path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as service_file:
            service_file.write(f"[{SERVICE_NAME}]\n")
            for key, value in values.items():
                service_file.write(f"{key} = {quote_service_value(value)}\n")
    except Exception:
        output_path.unlink(missing_ok=True)
        raise
    os.chmod(output_path, 0o600)


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: write-pg-service-file.py OUTPUT_PATH", file=sys.stderr)
        return 2

    database_uri = os.environ.get("GILANI_PG_SERVICE_DATABASE_URL") or os.environ.get(
        "SCHEMA_SNAPSHOT_DATABASE_URL", ""
    )
    if not database_uri:
        print(
            "GILANI_PG_SERVICE_DATABASE_URL or SCHEMA_SNAPSHOT_DATABASE_URL is required.",
            file=sys.stderr,
        )
        return 2

    try:
        values = parse_database_uri(
            database_uri,
            allow_local_insecure=os.environ.get("GILANI_PG_SERVICE_ALLOW_LOCAL_INSECURE") == "1",
        )
        expected_host = os.environ.get("GILANI_PG_SERVICE_EXPECTED_HOST")
        if expected_host and values["host"].lower() != expected_host.lower():
            raise ValueError("PostgreSQL host does not match the approved restore target.")
        expected_port = os.environ.get("GILANI_PG_SERVICE_EXPECTED_PORT")
        if expected_port and values["port"] != expected_port:
            raise ValueError("PostgreSQL port does not match the approved restore target.")
        expected_database = os.environ.get("GILANI_PG_SERVICE_EXPECTED_DATABASE")
        if expected_database and values["dbname"] != expected_database:
            raise ValueError("PostgreSQL database does not match the approved restore target.")
        write_service_file(Path(sys.argv[1]), values)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print("Private PostgreSQL service configuration prepared.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
