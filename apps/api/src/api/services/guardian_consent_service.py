from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.provisioning import AuthenticatedPrincipal
from api.core.config import settings
from api.core.errors import (
    BadRequestError,
    NotFoundError,
    RateLimitError,
    ServiceUnavailableError,
)
from api.db.models.identity import GuardianConsent, UserProfile
from api.db.session import set_rls_service_context, set_rls_user_context
from api.email.templates import base_email_template
from api.schemas.auth import GuardianConsentConfirmRequest, GuardianConsentResponse
from api.services.email_service import EmailService

GUARDIAN_CONSENT_POLICY_VERSION = "guardian-consent-v1-2026-12"
CONSENT_EXPIRY = timedelta(hours=72)


class GuardianConsentService:
    """Single-use emailed guardian consent with an auditable decision record."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def request(
        self,
        principal: AuthenticatedPrincipal,
        guardian_email: str,
    ) -> GuardianConsentResponse:
        now = datetime.now(UTC)
        profile = (
            await self._db.execute(
                select(UserProfile).where(UserProfile.user_id == principal.user_id)
            )
        ).scalar_one_or_none()
        if profile is None:
            raise NotFoundError("User profile not found.")
        if principal.email and guardian_email.casefold() == principal.email.casefold():
            raise BadRequestError(
                "Use a parent or legal guardian email address different from the learner's."
            )
        preferences = dict(profile.preferences or {})
        if (
            preferences.get("age_group") == "under_18"
            and preferences.get("guardian_consent_status") == "approved"
        ):
            return GuardianConsentResponse(
                status="approved", message="Verified guardian consent is already recorded."
            )
        recent = await self._db.execute(
            select(GuardianConsent.id).where(
                GuardianConsent.child_user_id == principal.user_id,
                GuardianConsent.created_at >= now - timedelta(hours=24),
            )
        )
        if len(recent.scalars().all()) >= 5:
            raise RateLimitError(
                "Too many guardian-consent emails were requested. Try again later."
            )

        existing = await self._db.execute(
            select(GuardianConsent).where(
                GuardianConsent.child_user_id == principal.user_id,
                GuardianConsent.status == "pending",
            )
        )
        for old_request in existing.scalars().all():
            old_request.status = "expired"

        token = secrets.token_urlsafe(40)
        consent = GuardianConsent(
            id=uuid.uuid4(),
            child_user_id=principal.user_id,
            guardian_email=guardian_email,
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            status="pending",
            policy_version=GUARDIAN_CONSENT_POLICY_VERSION,
            expires_at=now + CONSENT_EXPIRY,
        )
        self._db.add(consent)
        preferences.update(
            {
                "age_group": "under_18",
                "guardian_consent_status": "pending",
                "guardian_consent_policy_version": GUARDIAN_CONSENT_POLICY_VERSION,
            }
        )
        profile.preferences = preferences
        await self._db.commit()

        # Fragments are not sent in HTTP requests or Referer headers, keeping
        # the one-time token out of ordinary proxy and asset access logs.
        url = f"{settings.site_url.rstrip('/')}/guardian-consent#token={token}"
        body = (
            "A learner has asked GilaniAI to process their account information and study content. "
            "Use the secure link below to review the information and provide or decline consent. "
            "The link verifies access to this email address; it does not independently verify "
            "your legal identity or relationship to the learner."
        )
        delivered = await EmailService(self._db).send_email(
            to=guardian_email,
            subject="Review a GilaniAI learner consent request",
            html_content=base_email_template(
                heading="Parent or guardian consent",
                body=body,
                button_text="Review consent request",
                button_url=url,
                footer_note="This one-time link expires in 72 hours.",
            ),
            plain_text=f"{body}\n\nReview the request: {url}\n\nThis link expires in 72 hours.",
            user_id=principal.user_id,
        )
        if not delivered:
            raise ServiceUnavailableError(
                "We could not send the consent email. Please check the address and try again."
            )
        return GuardianConsentResponse(
            status="pending",
            message=(
                "We sent a consent request. The learner account stays locked until a parent "
                "or guardian responds."
            ),
        )

    async def confirm(self, request: GuardianConsentConfirmRequest) -> GuardianConsentResponse:
        token_hash = hashlib.sha256(request.token.encode()).hexdigest()
        result = await self._db.execute(
            text(
                """
                SELECT *
                FROM identity.confirm_guardian_consent(
                    :token_hash,
                    :guardian_name,
                    :relationship,
                    :accepted
                )
                """
            ),
            {
                "token_hash": token_hash,
                "guardian_name": request.guardian_name,
                "relationship": request.relationship,
                "accepted": request.accepted,
            },
        )
        consent = result.mappings().one_or_none()
        if consent is None:
            raise NotFoundError("This consent link is invalid or has already been used.")

        consent_status = consent["out_consent_status"]
        if not consent["out_decision_recorded"]:
            if consent_status == "expired":
                await self._db.commit()
            raise BadRequestError("This consent link has expired or has already been used.")

        child_user_id = consent["out_child_user_id"]
        now = datetime.now(UTC)
        await set_rls_user_context(self._db, child_user_id)
        profile_result = await self._db.execute(
            select(UserProfile).where(UserProfile.user_id == child_user_id)
        )
        profile = profile_result.scalar_one_or_none()
        if profile is not None:
            preferences = dict(profile.preferences or {})
            preferences["guardian_consent_status"] = consent_status
            preferences["guardian_consent_verified_at"] = now.isoformat()
            preferences["guardian_consent_policy_version"] = consent["out_policy_version"]
            profile.preferences = preferences
        await self._db.commit()
        return GuardianConsentResponse(
            status=consent_status,  # type: ignore[arg-type]
            message=(
                "Consent recorded. The learner can now finish setup."
                if request.accepted
                else "Your decision was recorded. The learner account remains locked."
            ),
        )

    async def withdraw(self, principal: AuthenticatedPrincipal) -> GuardianConsentResponse:
        result = await self._db.execute(
            select(GuardianConsent).where(
                GuardianConsent.child_user_id == principal.user_id,
                GuardianConsent.status == "approved",
            )
        )
        consent = result.scalar_one_or_none()
        if consent is None:
            raise NotFoundError("No active guardian consent was found.")
        consent.status = "withdrawn"
        profile_result = await self._db.execute(
            select(UserProfile).where(UserProfile.user_id == principal.user_id)
        )
        profile = profile_result.scalar_one_or_none()
        if profile is not None:
            preferences = dict(profile.preferences or {})
            preferences["guardian_consent_status"] = "withdrawn"
            profile.preferences = preferences
            profile.onboarding_completed = False
        await self._db.commit()
        return GuardianConsentResponse(
            status="withdrawn",
            message="Consent was withdrawn. The learner account is now locked.",
        )
