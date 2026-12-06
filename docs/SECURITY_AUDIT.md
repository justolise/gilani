# GilaniAI Initial Security Audit Report (SECURITY_AUDIT.md)

**Audit Date:** November 2026  
**Auditor:** Principal Application Security Engineer  
**Audit Target:** Monorepo commit `9ba8592` (`migration/monorepo-foundation`)  
**Scope:** Architecture, Source Code, Database Migrations, APIs, Dependencies, and Operational Controls

---

## 1. Executive Summary & Audit Overview

A comprehensive Phase 0 security audit of the GilaniAI repository was executed. The platform exhibits strong foundational security designs:

- The FastAPI backend (`apps/api`) implements strict role-based guards, a provider-neutral JWT verifier, and transactions that isolate users via PostgreSQL Row-Level Security (RLS).
- Password authentication has been completely removed in favor of short-lived OTPs.
- Sensitive financial operations (M-Pesa STK push) control amounts and plan upgrades exclusively on the server.

However, several critical and high-priority gaps remain across environment management, webhook validation, and production IP controls.

---

## 2. Security Findings Register

### SEC-01: Daraja M-Pesa Callback Endpoint Lacks Safaricom IP Allowlisting

- **Component**: `apps/api/src/api/api/v1/payments.py` (`/v1/payments/mpesa/callback`)
- **Severity**: **HIGH**
- **Status**: **PARTIALLY IMPLEMENTED**
- **Description**: The callback endpoint validates payload structure and matches `CheckoutRequestID` against existing database payments. However, the endpoint currently accepts connections from any IP address without verifying that the caller originates from Safaricom Daraja's trusted IP ranges.
- **Security Impact**: An attacker could probe the endpoint with crafted callback payloads, attempting to trigger state transitions or discover internal identifiers.
- **Remediation**: Implement reverse-proxy or FastAPI middleware IP allowlisting restricting `/v1/payments/mpesa/callback` to Safaricom Daraja production IP blocks (`196.201.214.200/29`, `196.201.213.114/32`, `196.201.214.206/32`, `196.201.214.207/32`), combined with querying the transaction status API before settling token credits.
- **Required Test**: Negative test verifying that callback requests originating from unlisted IP addresses are rejected with HTTP 403 Forbidden.

---

### SEC-02: Legacy TanStack / Supabase Server Functions Still Present in Repository Root

- **Component**: `src/server/*`, `src/fns/*`
- **Severity**: **MEDIUM**
- **Status**: **PARTIALLY IMPLEMENTED** (Migration in progress)
- **Description**: The repository maintains legacy server routes and Supabase client calls (`src/server/supabase.ts`, `src/fns/admin.server-fns.ts`) alongside the new FastAPI backend (`apps/api`).
- **Security Impact**: Dual backend implementations create risk of configuration drift, accidental exposure of legacy endpoints, and divergent security policies.
- **Remediation**: Complete the migration of frontend client hooks to point exclusively to `apps/api` and deprecate/prune `src/server/` and `src/fns/` once Phase 9 is verified.
- **Required Test**: Automated route inventory diff confirming all active client requests target the FastAPI gateway.

---

### SEC-03: Web Push Subscriptions Lack Cryptographic Signature Verification

- **Component**: `apps/api/src/api/api/v1/notifications.py` (`/v1/notifications/push/subscribe`)
- **Severity**: **MEDIUM**
- **Status**: **IMPLEMENTED BUT UNVERIFIED**
- **Description**: The endpoint accepts Web Push subscription JSON payloads (endpoint, p256dh key, auth secret) and stores them in the database. Validation of the endpoint domain is minimal.
- **Security Impact**: Malicious endpoints could be supplied to induce Server-Side Request Forgery (SSRF) when dispatching push notifications.
- **Remediation**: Validate that subscription endpoints match known push service domains (e.g., `*.push.apple.com`, `fcm.googleapis.com`, `updates.push.services.mozilla.com`).
- **Required Test**: Unit test rejecting arbitrary private IP or internal hostname push endpoints.

---

### SEC-04: Lack of Automated Secret Scanning in CI Workflow

- **Component**: `.github/workflows/ci.yml`
- **Severity**: **HIGH**
- **Status**: **NOT IMPLEMENTED**
- **Description**: The current GitHub Actions workflow (`ci.yml`) executes linters, type checks, and tests, but lacks an automated static analysis security scanner (e.g., `gitleaks`, `trufflehog`) or dependency vulnerability scanner (e.g., `pip-audit`, `pnpm audit`).
- **Security Impact**: Accidental commit of development secrets, API keys, or vulnerable dependencies could go undetected until production deployment.
- **Remediation**: Add a security job to `.github/workflows/ci.yml` incorporating `gitleaks` and dependency auditing.
- **Required Test**: CI gate test demonstrating pipeline failure upon introduction of a synthetic test credential.

---

### SEC-05: Missing Strict Request Body Size Limits at Reverse Proxy Layer

- **Component**: Infrastructure / FastAPI Gateway
- **Severity**: **LOW**
- **Status**: **PARTIALLY IMPLEMENTED**
- **Description**: Note uploads enforce a 10MB limit in application code (`knowledge_service.py`), but the ASGI server / reverse proxy layer lacks an early-rejection `client_max_body_size` threshold.
- **Security Impact**: Large multi-gigabyte POST requests could consume memory or worker threads before reaching the application validation logic.
- **Remediation**: Add Starlette middleware or Nginx/Cloudflare rule enforcing a 15MB global request payload cap.
- **Required Test**: Integration test asserting HTTP 413 Payload Too Large on oversized HTTP request bodies.

---

## 3. Initial Security Finding Classification Summary

| Finding ID | Title                                     | Severity | Current Status             |
| :--------- | :---------------------------------------- | :------- | :------------------------- |
| **SEC-01** | Daraja M-Pesa Callback IP Allowlisting    | HIGH     | PARTIALLY IMPLEMENTED      |
| **SEC-02** | Legacy Server Code Pruning & Deprecation  | MEDIUM   | PARTIALLY IMPLEMENTED      |
| **SEC-03** | Web Push Endpoint SSRF Protection         | MEDIUM   | IMPLEMENTED BUT UNVERIFIED |
| **SEC-04** | Automated CI Secret & Dependency Auditing | HIGH     | NOT IMPLEMENTED            |
| **SEC-05** | Reverse Proxy Request Size Hardening      | LOW      | PARTIALLY IMPLEMENTED      |
