#!/usr/bin/env bash
# ==============================================================================
# GilaniAI API — Comprehensive Local curl Test Suite
#
# Tests EVERY implemented REST endpoint against a live local instance:
#   1. GET    /healthz                                 (Liveness)
#   2. GET    /readyz                                  (Readiness — DB & Redis checks)
#   3. GET    /api/v1/health                           (Backward compatibility)
#   4. GET    /v1/me                                   (Current user profile via JWT)
#   5. PATCH  /v1/me                                   (Update profile fields)
#   6. GET    /v1/threads                              (List study threads)
#   7. POST   /v1/threads                              (Create study thread)
#   8. GET    /v1/threads/{id}                         (Get single thread)
#   9. PATCH  /v1/threads/{id}                         (Update/rename thread)
#  10. GET    /v1/threads/{id}/messages                (List thread messages)
#  11. POST   /v1/chat/{id}/message                    (SSE streaming response)
#  12. POST   /v1/threads/{id}/escalate                (Escalate thread for teacher review)
#  13. POST   /v1/notes/upload                         (Upload document for background ingestion)
#  14. GET    /v1/notes                                (List notes)
#  15. GET    /v1/notes/{id}                           (Get note status)
#  16. DELETE /v1/threads/{id}                         (Delete thread)
#  17. Auth validation: 401 Unauthorized check
# ==============================================================================

set -eo pipefail

BASE_URL="${API_BASE_URL:-http://127.0.0.1:8000}"
GREEN='\033[0;32m'
RED='\033[0;31m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

pass_count=0
fail_count=0

assert_status() {
  local label="$1"
  local expected="$2"
  local actual="$3"
  local body="$4"

  if [ "$actual" -eq "$expected" ]; then
    echo -e "  [${GREEN}PASS${NC}] ${label} -> HTTP ${actual}"
    pass_count=$((pass_count + 1))
  else
    echo -e "  [${RED}FAIL${NC}] ${label} -> Expected HTTP ${expected}, got ${actual}"
    echo -e "         Body: ${body:0:300}"
    fail_count=$((fail_count + 1))
  fi
}

echo -e "\n${CYAN}======================================================================${NC}"
echo -e "${CYAN} GilaniAI Beta — Local REST API curl Verification Suite ${NC}"
echo -e "${CYAN} Target: ${BASE_URL} ${NC}"
echo -e "${CYAN}======================================================================${NC}\n"

# ── 1. Mint Local Auth Token ──────────────────────────────────────────────────
echo -e "${YELLOW}Step 0: Generating valid HMAC Bearer JWT from apps/api/.env settings...${NC}"
TOKEN=$(cd "$(dirname "$0")/../apps/api" && uv run python -c "
import os, jwt, datetime, uuid
from api.core.config import settings

issuer = settings.auth_issuer or 'gilani-local'
audience = settings.auth_audience or 'gilani-api'
secret = settings.auth_jwt_secret or 'local-dev-jwt-secret-do-not-use-in-production-32chars'

token = jwt.encode(
    {
        'iss': issuer,
        'aud': audience,
        'sub': str(uuid.uuid4()),
        'email': 'tester@gilaniai.local',
        'email_verified': True,
        'roles': ['student'],
        'exp': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2),
    },
    secret,
    algorithm='HS256',
)
print(token)
")

AUTH_HEADER="Authorization: Bearer ${TOKEN}"
echo -e "Token generated: ${TOKEN:0:20}...${TOKEN: -10}\n"

# ── 2. Health & Readiness Endpoints ───────────────────────────────────────────
echo -e "${YELLOW}Section 1: Health & Diagnostics Endpoints${NC}"

# GET /healthz
resp=$(curl -s -w "\n%{http_code}" "${BASE_URL}/healthz")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /healthz (Liveness)" 200 "$code" "$body"

# GET /readyz
resp=$(curl -s -w "\n%{http_code}" "${BASE_URL}/readyz")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /readyz (Readiness: DB & Redis)" 200 "$code" "$body"

# GET /api/v1/health (Phase 1 backwards compatibility)
resp=$(curl -s -w "\n%{http_code}" "${BASE_URL}/api/v1/health")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /api/v1/health (Phase 1 compat)" 200 "$code" "$body"

# ── 3. Auth Enforcement (401 Check) ───────────────────────────────────────────
echo -e "\n${YELLOW}Section 2: Authentication Enforcement${NC}"
resp=$(curl -s -w "\n%{http_code}" "${BASE_URL}/v1/me")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /v1/me without token -> 401" 401 "$code" "$body"

# ── 4. Identity Domain: /v1/me ────────────────────────────────────────────────
echo -e "\n${YELLOW}Section 3: Identity Domain (/v1/me)${NC}"

# GET /v1/me (Auto-provisions user record on first visit)
resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/me")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /v1/me (Auto-provision & fetch profile)" 200 "$code" "$body"

# PATCH /v1/me
resp=$(curl -s -w "\n%{http_code}" -X PATCH \
  -H "${AUTH_HEADER}" \
  -H "Content-Type: application/json" \
  -d '{"display_name": "Curl Tester", "curriculum": "cambridge", "grade_level": "Grade 11"}' \
  "${BASE_URL}/v1/me")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "PATCH /v1/me (Update profile)" 200 "$code" "$body"

# ── 5. Learning Domain: Threads CRUD ──────────────────────────────────────────
echo -e "\n${YELLOW}Section 4: Learning Domain (Threads & Messages CRUD)${NC}"

# POST /v1/threads
resp=$(curl -s -w "\n%{http_code}" -X POST \
  -H "${AUTH_HEADER}" \
  -H "Content-Type: application/json" \
  -d '{"title": "Physics Optics Study", "curriculum": "cambridge", "subject": "Physics"}' \
  "${BASE_URL}/v1/threads")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "POST /v1/threads (Create thread)" 201 "$code" "$body"
THREAD_ID=$(echo "$body" | grep -o '"id":"[^"]*' | head -n1 | cut -d'"' -f4 || echo "")

if [ -n "$THREAD_ID" ]; then
  # GET /v1/threads
  resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/threads")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "GET /v1/threads (List threads)" 200 "$code" "$body"

  # GET /v1/threads/{id}
  resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/threads/${THREAD_ID}")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "GET /v1/threads/${THREAD_ID} (Get thread)" 200 "$code" "$body"

  # PATCH /v1/threads/{id}
  resp=$(curl -s -w "\n%{http_code}" -X PATCH \
    -H "${AUTH_HEADER}" \
    -H "Content-Type: application/json" \
    -d '{"title": "Physics Advanced Optics"}' \
    "${BASE_URL}/v1/threads/${THREAD_ID}")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "PATCH /v1/threads/${THREAD_ID} (Rename thread)" 200 "$code" "$body"

  # GET /v1/threads/{id}/messages
  resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/threads/${THREAD_ID}/messages")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "GET /v1/threads/${THREAD_ID}/messages (List messages)" 200 "$code" "$body"

  # POST /v1/threads/{id}/escalate
  resp=$(curl -s -w "\n%{http_code}" -X POST \
    -H "${AUTH_HEADER}" \
    -H "Content-Type: application/json" \
    -d '{"reason": "Need teacher assistance on refraction concept"}' \
    "${BASE_URL}/v1/threads/${THREAD_ID}/escalate")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "POST /v1/threads/${THREAD_ID}/escalate (Escalate thread)" 201 "$code" "$body"

  # POST /v1/chat/{id}/message (SSE Chat Stream)
  echo -e "\n${YELLOW}Section 5: AI Chat Streaming (/v1/chat/{id}/message)${NC}"
  resp=$(curl -s -N -w "\n%{http_code}" -X POST \
    -H "${AUTH_HEADER}" \
    -H "Content-Type: application/json" \
    -d '{"messages": [{"role": "user", "content": "Explain Snell'\''s law in 2 sentences."}]}' \
    "${BASE_URL}/v1/chat/${THREAD_ID}/message")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "POST /v1/chat/${THREAD_ID}/message (SSE stream)" 200 "$code" "$body"
fi

# ── 6. Knowledge Domain: Notes API ────────────────────────────────────────────
echo -e "\n${YELLOW}Section 6: Knowledge Domain (Notes Upload & Retrieval)${NC}"

# Create a temporary test document
TMP_NOTE=$(mktemp /tmp/gilani_test_note_XXXXXX.txt)
echo "Snell's law describes the relationship between the angles of incidence and refraction when light passes between two isotropic media." > "$TMP_NOTE"

# POST /v1/notes/upload (HTTP 202 Accepted)
resp=$(curl -s -w "\n%{http_code}" -X POST \
  -H "${AUTH_HEADER}" \
  -F "file=@${TMP_NOTE};type=text/plain" \
  "${BASE_URL}/v1/notes/upload")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "POST /v1/notes/upload (Upload document)" 202 "$code" "$body"
NOTE_ID=$(echo "$body" | grep -o '"note_id":"[^"]*' | head -n1 | cut -d'"' -f4 || echo "")
rm -f "$TMP_NOTE"

# GET /v1/notes
resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/notes")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /v1/notes (List notes)" 200 "$code" "$body"

if [ -n "$NOTE_ID" ]; then
  # GET /v1/notes/{id}
  resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/notes/${NOTE_ID}")
  code=$(echo "$resp" | tail -n1)
  body=$(echo "$resp" | head -n -1)
  assert_status "GET /v1/notes/${NOTE_ID} (Get single note)" 200 "$code" "$body"
fi

# ── 7. Phase 6 Domain: Quizzes & Study Plans ──────────────────────────────────
echo -e "\n${YELLOW}Section 7: Phase 6 Domain (Quizzes, Study Plans & Escalations)${NC}"

# GET /v1/quizzes/options
resp=$(curl -s -w "\n%{http_code}" "${BASE_URL}/v1/quizzes/options")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /v1/quizzes/options (Quiz options)" 200 "$code" "$body"

# GET /v1/quizzes
resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/quizzes")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /v1/quizzes (List quizzes)" 200 "$code" "$body"

# GET /v1/study-plans
resp=$(curl -s -w "\n%{http_code}" -H "${AUTH_HEADER}" "${BASE_URL}/v1/study-plans")
code=$(echo "$resp" | tail -n1)
body=$(echo "$resp" | head -n -1)
assert_status "GET /v1/study-plans (List study plans)" 200 "$code" "$body"

# ── 8. Cleanup: Delete Thread ─────────────────────────────────────────────────
if [ -n "$THREAD_ID" ]; then
  echo -e "\n${YELLOW}Section 8: Cleanup${NC}"
  resp=$(curl -s -w "\n%{http_code}" -X DELETE \
    -H "${AUTH_HEADER}" \
    "${BASE_URL}/v1/threads/${THREAD_ID}")
  code=$(echo "$resp" | tail -n1)
  assert_status "DELETE /v1/threads/${THREAD_ID} (Cleanup)" 204 "$code" ""
fi

# ── Summary ───────────────────────────────────────────────────────────────────
echo -e "\n${CYAN}======================================================================${NC}"
echo -e " Tests Completed: Total: $((pass_count + fail_count)) | ${GREEN}Passed: ${pass_count}${NC} | ${RED}Failed: ${fail_count}${NC}"
echo -e "${CYAN}======================================================================${NC}\n"

if [ "$fail_count" -gt 0 ]; then
  exit 1
fi
