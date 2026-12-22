"""
Unit tests for the provider-neutral JWTTokenVerifier.
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from api.auth.token_verifier import JWTTokenVerifier
from api.core.errors import UnauthorizedError

TEST_SECRET = "unit-test-only-hmac-secret-at-least-32-bytes"
TEST_ISSUER = "https://auth.example.test"
TEST_AUDIENCE = "authenticated"


def _make_token(claims: dict[str, object], secret: str = TEST_SECRET) -> str:
    return jwt.encode(claims, secret, algorithm="HS256")


def test_verify_valid_token():
    verifier = JWTTokenVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwt_secret=TEST_SECRET,
    )
    token = _make_token(
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "email": "student@example.test",
            "email_verified": True,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        }
    )

    claims = verifier.verify(token)
    assert claims.issuer == TEST_ISSUER
    assert claims.subject == "11111111-1111-1111-1111-111111111111"
    assert claims.email == "student@example.test"
    assert claims.email_verified is True
    assert claims.issued_at > 0


def test_verify_rejects_expired_token():
    verifier = JWTTokenVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwt_secret=TEST_SECRET,
    )
    token = _make_token(
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        }
    )

    with pytest.raises(UnauthorizedError):
        verifier.verify(token)


def test_verify_rejects_wrong_audience():
    verifier = JWTTokenVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwt_secret=TEST_SECRET,
    )
    token = _make_token(
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": TEST_ISSUER,
            "aud": "wrong-audience",
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        }
    )

    with pytest.raises(UnauthorizedError):
        verifier.verify(token)


def test_verify_rejects_unconfigured_verifier():
    verifier = JWTTokenVerifier(issuer=TEST_ISSUER, audience=TEST_AUDIENCE)
    with pytest.raises(UnauthorizedError):
        verifier.verify("any.token.here")


def test_verify_rejects_token_without_issued_at():
    verifier = JWTTokenVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwt_secret=TEST_SECRET,
    )
    token = _make_token(
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        }
    )

    with pytest.raises(UnauthorizedError):
        verifier.verify(token)


def test_verify_rejects_missing_issuer_or_audience_configuration():
    verifier = JWTTokenVerifier(
        issuer="",
        audience=TEST_AUDIENCE,
        jwt_secret=TEST_SECRET,
    )
    with pytest.raises(UnauthorizedError, match="issuer and audience"):
        verifier.verify("any.token.here")



def test_verify_does_not_coerce_string_email_verified_to_true():
    verifier = JWTTokenVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwt_secret=TEST_SECRET,
    )
    token = _make_token(
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "email": "student@example.test",
            "email_verified": "false",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        }
    )

    claims = verifier.verify(token)

    assert claims.email_verified is False
