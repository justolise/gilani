# GilaniAI Security Test Matrix (SECURITY_TEST_MATRIX.md)

**Classification:** Engineering Standard  
**Document Owner:** Principal Application Security Engineer & Test Automation Lead  
**Scope:** Authentication, Authorization, Database Isolation, Input Validation, Financial Integrity, and AI Safety

---

## 1. Authentication & Session Verification Matrix

| Test ID     | Scenario                                         | Expected Behavior                                             | Automated Test Location                            | Status      |
| :---------- | :----------------------------------------------- | :------------------------------------------------------------ | :------------------------------------------------- | :---------- |
| **AUTH-01** | Request OTP with valid Kenyan email or phone     | 6-digit OTP generated, hashed in memory/Redis, SMS/Email sent | `test_auth_api.py::test_request_otp`               | 🟢 VERIFIED |
| **AUTH-02** | Request OTP with invalid phone format            | Rejects with 422 Unprocessable Content                        | `test_auth_api.py::test_request_otp_invalid_phone` | 🟢 VERIFIED |
| **AUTH-03** | Verify valid OTP                                 | Returns JWT token pair (access + refresh)                     | `test_auth_api.py::test_verify_otp_success`        | 🟢 VERIFIED |
| **AUTH-04** | Verify expired OTP (>600s)                       | Rejects with 400 Bad Request ("Expired verification code")    | `test_auth_api.py::test_verify_otp_expired`        | 🟢 VERIFIED |
| **AUTH-05** | Access protected route with forged JWT signature | Rejects with 401 Unauthorized                                 | `test_token_verifier.py::test_invalid_signature`   | 🟢 VERIFIED |
| **AUTH-06** | Access protected route with expired JWT          | Rejects with 401 Unauthorized                                 | `test_token_verifier.py::test_expired_token`       | 🟢 VERIFIED |
| **AUTH-07** | Access protected route with incorrect audience   | Rejects with 401 Unauthorized                                 | `test_token_verifier.py::test_invalid_audience`    | 🟢 VERIFIED |
| **AUTH-08** | Complete onboarding with valid curriculum        | Persists grade level and curriculum into user profile         | `test_auth_api.py::test_complete_profile`          | 🟢 VERIFIED |

---

## 2. Authorization & RBAC Test Matrix

| Test ID     | Scenario                                                     | Role Tested | Expected Behavior                                         | Automated Test Location                                                  | Status      |
| :---------- | :----------------------------------------------------------- | :---------- | :-------------------------------------------------------- | :----------------------------------------------------------------------- | :---------- |
| **RBAC-01** | Student accesses `/v1/admin/users`                           | `student`   | Rejects with 403 Forbidden                                | `test_rbac_guards.py::test_student_blocked_from_admin`                   | 🟢 VERIFIED |
| **RBAC-02** | Teacher accesses `/v1/admin/users`                           | `teacher`   | Rejects with 403 Forbidden                                | `test_rbac_guards.py::test_teacher_blocked_from_admin`                   | 🟢 VERIFIED |
| **RBAC-03** | Admin accesses `/v1/admin/users`                             | `admin`     | Returns 200 OK with user list                             | `test_admin.py::test_admin_list_users`                                   | 🟢 VERIFIED |
| **RBAC-04** | Admin attempts to self-demote admin role                     | `admin`     | Rejects with 403 Forbidden ("Admin cannot self-revoke")   | `test_admin.py::test_admin_cannot_self_demote`                           | 🟢 VERIFIED |
| **RBAC-05** | Student attempts to resolve teacher escalation               | `student`   | Rejects with 403 Forbidden                                | `test_phase6.py::test_student_cannot_resolve_escalation`                 | 🟢 VERIFIED |
| **RBAC-06** | Teacher resolves student escalation                          | `teacher`   | Updates status to 'resolved' and logs audit event         | `test_phase6.py::test_teacher_resolves_escalation`                       | 🟢 VERIFIED |
| **RBAC-07** | Cron endpoint `/v1/notifications/digest` with invalid secret | None        | Rejects with 403 Forbidden ("Invalid cron secret header") | `test_parity_services.py::test_notifications_digest_cron_invalid_secret` | 🟢 VERIFIED |

---

## 3. Multi-Tenant Isolation & BOLA/IDOR Matrix

| Test ID     | Scenario                                                  | Target Resource | Expected Behavior                                   | Automated Test Location                                  | Status                   |
| :---------- | :-------------------------------------------------------- | :-------------- | :-------------------------------------------------- | :------------------------------------------------------- | :----------------------- |
| **IDOR-01** | Student A accesses Student B's conversation ID            | `Conversation`  | Returns 404 Not Found (filtered out by RLS / query) | `test_phase4.py::test_cross_student_conversation_hidden` | 🟢 VERIFIED              |
| **IDOR-02** | Student A accesses Student B's uploaded note ID           | `Document`      | Returns 404 Not Found                               | `test_phase5.py::test_cross_student_note_hidden`         | 🟢 VERIFIED              |
| **IDOR-03** | Student A attempts to submit quiz attempt for Student B   | `QuizAttempt`   | Rejects or maps to Student A exclusively            | `test_phase6.py::test_quiz_attempt_ownership`            | 🟢 VERIFIED              |
| **IDOR-04** | Database RLS policy isolation under `app.current_user_id` | All RLS tables  | Verified at SQL engine level on actual PostgreSQL   | `integration/test_rls_isolation.py`                      | 🟡 REQUIRES PG CONTAINER |

---

## 3.1 Teacher, School, and Student Relationship Isolation

| Test ID | Scenario | Expected Behavior | Automated Test Location | Status |
| :-- | :-- | :-- | :-- | :-- |
| SCH-01 | Verified school teacher reads the school roster | Scoped roster function returns minimal details for active students; raw membership rows remain hidden | `integration/test_teacher_school_roster_rls.py` | 🟡 CI integration |
| SCH-02 | Teacher requests another school's roster | No student records are returned without an active membership in that school | `integration/test_teacher_school_roster_rls.py` | 🟡 CI integration |
| SCH-03 | Independent teacher requests a school roster | No school roster records are returned | `integration/test_teacher_school_roster_rls.py` | 🟡 CI integration |
| SCH-04 | Pending student membership is read by a school teacher | Pending students are excluded from the roster | `integration/test_teacher_school_roster_rls.py` | 🟡 CI integration |
| SCH-05 | Student attempts to approve their own pending school membership | Database RLS prevents the status change; only an administrator can approve | `integration/test_teacher_school_roster_rls.py` | 🟡 CI integration |
| SCH-06 | Teacher requests a student from the roster | A separate student-accepted teacher relationship is required before learning profile access | `test_teacher_assignments.py` | 🟢 VERIFIED |

---

## 4. Financial & Payment Integrity Matrix

| Test ID    | Scenario                                        | Expected Behavior                                                   | Automated Test Location                                       | Status      |
| :--------- | :---------------------------------------------- | :------------------------------------------------------------------ | :------------------------------------------------------------ | :---------- |
| **PAY-01** | Initiate STK push with valid phone and Pro plan | Generates Daraja STK request, writes pending payment                | `test_phase7.py::test_initiate_mpesa_payment_success`         | 🟢 VERIFIED |
| **PAY-02** | Initiate STK push with invalid phone prefix     | Rejects with 422 Unprocessable Content                              | `test_phase7.py::test_initiate_mpesa_payment_validates_phone` | 🟢 VERIFIED |
| **PAY-03** | Client attempts to tamper with plan price       | Server ignores client amount and uses authoritative price (500 KES) | `test_phase7.py::test_payment_amount_server_controlled`       | 🟢 VERIFIED |
| **PAY-04** | Duplicate Daraja callback delivery              | Idempotent handling; records single ledger transaction              | `test_phase7.py::test_mpesa_callback_idempotent`              | 🟢 VERIFIED |
| **PAY-05** | Failed payment callback (ResultCode != 0)       | Marks payment status as 'failed'; credits 0 tokens                  | `test_phase7.py::test_mpesa_callback_failure_handling`        | 🟢 VERIFIED |

---

## 5. AI Safety & Abuse Protection Matrix

| Test ID   | Scenario                                                            | Expected Behavior                                        | Automated Test Location                             | Status      |
| :-------- | :------------------------------------------------------------------ | :------------------------------------------------------- | :-------------------------------------------------- | :---------- |
| **AI-01** | Prompt contains instruction override attempt                        | Guardrail blocks prompt or neutralizes injection         | `test_ai_gateway.server.test.ts` / `test_phase4.py` | 🟢 VERIFIED |
| **AI-02** | Model whitelist enforcement (e.g. client requests unapproved model) | Server falls back to approved default (gemini-2.5-flash) | `test_phase4.py::test_send_message_model_whitelist` | 🟢 VERIFIED |
| **AI-03** | Free tier student exceeds daily message quota                       | Redis limiter returns 429 Too Many Requests              | `test_phase7.py::test_rate_limiter_exceeded_quota`  | 🟢 VERIFIED |
| **AI-04** | Quota reset at East Africa Time (EAT) midnight                      | Daily counter resets to 0 at 00:00 EAT                   | `test_rate-limit.server.test.ts`                    | 🟢 VERIFIED |


---

## 6. Chat Attachment Security & Lifecycle

| Test ID | Scenario | Expected Behavior | Automated Test Location |
| :-- | :-- | :-- | :-- |
| ATT-01 | Upload valid attachment | Returns a durable UUID scoped to the authenticated user and a temporary preview URL | `test_chat_attachment_security.py::TestChatAttachmentUpload::test_upload_returns_durable_user_scoped_reference` |
| ATT-02 | MIME signature or filename extension mismatch | Rejects with 422 before storage write | `test_chat_attachment_security.py::TestChatAttachmentUpload::test_upload_rejects_mismatched_file_before_storage` |
| ATT-03 | Attachment exceeds configured byte limit | Rejects with 413 before storage write | `test_chat_attachment_security.py::TestChatAttachmentUpload::test_upload_rejects_oversized_file_before_storage` |
| ATT-04 | Signed URL creation fails after upload | Deletes the just-uploaded object before returning the error | `test_chat_attachment_security.py::TestChatAttachmentUpload::test_upload_removes_object_if_signed_url_creation_fails` |
| ATT-05 | Renew a historical attachment URL | Signs only the authenticated user's storage namespace with a 5-minute expiry | `test_chat_attachment_security.py::TestChatAttachmentUrlRenewal::test_renewal_uses_authenticated_users_storage_namespace` |
| ATT-06 | Another user supplies the same attachment UUID | Storage lookup remains scoped to the requesting user's namespace | `test_chat_attachment_security.py::TestChatAttachmentUrlRenewal::test_another_user_cannot_request_the_original_users_storage_key` |
| ATT-07 | Legacy signed URL contains path traversal | Rejects before making an outbound request | `test_chat_attachment_security.py::TestLegacyAttachmentUrlValidation` |
| ATT-08 | Legacy signed URL contains userinfo or a nonstandard port | Rejects before making an outbound request | `test_chat_attachment_security.py::TestLegacyAttachmentUrlValidation` |

