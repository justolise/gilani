# GilaniAI — Known Limitations & Pre-Staging Blockers

1. **Staging verification unavailable**: no isolated staging PostgreSQL, Redis, Supabase Auth/Storage, HTTPS hostnames or provider sandbox configuration have been provisioned. Repository CI passing does not replace staging acceptance.
2. **Privacy policy approval**: technical account deletion is implemented, but retention periods and legal-hold requirements still need explicit product/legal approval.
3. **AI billing activation**: `AI_BILLING_ENABLED` and `AI_MODEL_ROUTING_ENABLED` remain `false` by default until staging model catalog rows, price versions and plan entitlements are seeded and verified.
4. **Android release acceptance**: CI validates the Android bundle and TypeScript, but a physical-device regression and final EAS release build remain outstanding.
5. **Staging blueprint**: `render.yaml` is production configuration; a separate `render.staging.yaml` and staging services do not currently exist.
