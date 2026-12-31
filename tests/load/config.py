"""Pure validation helpers for the staging-only Locust load harness."""

from __future__ import annotations

import os
import re
from pathlib import Path
import stat
from urllib.parse import urlparse


class LoadTestConfigurationError(ValueError):
    """Raised when the staging load-test configuration is unsafe or invalid."""


PRODUCTION_HOSTS = {
    "gilaniai.site",
    "www.gilaniai.site",
    "api.gilaniai.site",
    "gilaniai.vercel.app",
}


def load_synthetic_tokens(token_file: str) -> tuple[str, ...]:
    if not token_file:
        raise LoadTestConfigurationError("GILANI_LOAD_TEST_TOKENS_FILE is required.")

    path = Path(token_file).expanduser()
    if path.is_symlink() or not path.is_file():
        raise LoadTestConfigurationError(
            "The synthetic token file must be a regular file, not a symlink."
        )

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise LoadTestConfigurationError(
            "The synthetic token file could not be opened safely."
        ) from exc

    with os.fdopen(descriptor, "r", encoding="utf-8") as token_stream:
        metadata = os.fstat(token_stream.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise LoadTestConfigurationError("The synthetic token file must be a regular file.")
        if metadata.st_size > 8 * 1024 * 1024:
            raise LoadTestConfigurationError("The synthetic token file exceeds the 8 MiB limit.")
        if stat.S_IMODE(metadata.st_mode) & 0o077:
            raise LoadTestConfigurationError(
                "The synthetic token file must not grant group or other access."
            )
        current_uid = os.getuid() if hasattr(os, "getuid") else metadata.st_uid
        if metadata.st_uid != current_uid:
            raise LoadTestConfigurationError(
                "The synthetic token file must be owned by the load-test operator."
            )
        tokens = tuple(
            line.strip()
            for line in token_stream.read().splitlines()
            if line.strip()
        )

    if not tokens:
        raise LoadTestConfigurationError("The synthetic token file is empty.")
    if len(tokens) != len(set(tokens)):
        raise LoadTestConfigurationError("The synthetic token file contains duplicate JWTs.")
    if any(
        len(token) > 8192
        or len(token.split(".")) != 3
        or any(not re.fullmatch(r"[A-Za-z0-9_-]+", part) for part in token.split("."))
        for token in tokens
    ):
        raise LoadTestConfigurationError("Every load-test token must be a valid-shaped JWT.")

    return tokens

def validate_staging_origin(configured_host: str, allowed_host: str) -> str:
    configured = configured_host[:-1] if configured_host.endswith("/") else configured_host
    allowed = allowed_host[:-1] if allowed_host.endswith("/") else allowed_host
    if not configured or configured != allowed:
        raise LoadTestConfigurationError(
            "The --host value must exactly match GILANI_LOAD_TEST_ALLOWED_HOST."
        )

    try:
        parsed = urlparse(configured)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise LoadTestConfigurationError("The staging API origin is malformed.") from exc

    if (
        parsed.scheme != "https"
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise LoadTestConfigurationError(
            "The load-test host must be a bare HTTPS origin without credentials or a path."
        )
    if hostname.lower().rstrip(".") in PRODUCTION_HOSTS:
        raise LoadTestConfigurationError("Refusing to run the load test against production.")
    if port is not None and not 1 <= port <= 65535:
        raise LoadTestConfigurationError("The staging API origin has an invalid port.")

    return configured


def validate_user_count(expected_value: str, actual_users: int, token_count: int) -> int:
    try:
        expected_users = int(expected_value)
    except (TypeError, ValueError) as exc:
        raise LoadTestConfigurationError(
            "GILANI_LOAD_TEST_EXPECTED_USERS must be a positive integer."
        ) from exc

    if expected_users < 1 or actual_users < 1:
        raise LoadTestConfigurationError("The expected and configured user counts must be positive.")
    if actual_users != expected_users:
        raise LoadTestConfigurationError(
            "GILANI_LOAD_TEST_EXPECTED_USERS must equal the Locust -u user count."
        )
    if token_count < expected_users:
        raise LoadTestConfigurationError(
            "The synthetic JWT pool must contain at least one unique token per virtual user."
        )

    return expected_users


def token_for_user(tokens: tuple[str, ...], token_index: int) -> str:
    if token_index < 0 or token_index >= len(tokens):
        raise LoadTestConfigurationError("The synthetic JWT token pool was exhausted.")
    return tokens[token_index]
