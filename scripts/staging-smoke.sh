#!/usr/bin/env bash
set -Eeuo pipefail

fail() {
  printf 'FAIL: %s\n' "$1" >&2
  exit 1
}

: "${GILANI_STAGING_CONFIRM:?Set GILANI_STAGING_CONFIRM=STAGING to run staging smoke checks}"
: "${GILANI_STAGING_API_ORIGIN:?Set GILANI_STAGING_API_ORIGIN to the isolated staging API origin}"
: "${GILANI_STAGING_ALLOWED_ORIGIN:?Set GILANI_STAGING_ALLOWED_ORIGIN to the exact approved staging origin}"
: "${GILANI_STAGING_STUDENT_TOKEN:?Set a synthetic staging student JWT}"
: "${GILANI_STAGING_TEACHER_TOKEN:?Set a synthetic staging teacher JWT}"
: "${GILANI_STAGING_ADMIN_TOKEN:?Set a synthetic staging admin JWT}"

[[ "$GILANI_STAGING_CONFIRM" == "STAGING" ]] || fail "Explicit STAGING confirmation is required."

api_origin="${GILANI_STAGING_API_ORIGIN%/}"
allowed_origin="${GILANI_STAGING_ALLOWED_ORIGIN%/}"

[[ "$api_origin" == "$allowed_origin" ]] || fail "API origin does not match the approved staging origin."
[[ "$api_origin" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || fail "API origin must be an HTTPS origin without a path, query, or credentials."

api_host="${api_origin#https://}"
api_host="${api_host%%:*}"
case "$api_host" in
  gilaniai.site|www.gilaniai.site|api.gilaniai.site|gilaniai.vercel.app)
    fail "Refusing to run against a known production GilaniAI domain."
    ;;
esac

for command in curl jq mktemp chmod; do
  command -v "$command" >/dev/null 2>&1 || fail "Required command not found: $command"
done

tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilani-staging-smoke.XXXXXX")"
chmod 700 "$tmp_dir"
trap 'rm -rf "$tmp_dir"' EXIT

request() {
  local label="$1"
  local path="$2"
  local token="$3"
  local expected_status="$4"
  local response_file="$tmp_dir/response.json"
  local header_file="$tmp_dir/authorization.header"
  local status_code

  if [[ -n "$token" ]]; then
    printf 'Authorization: Bearer %s\n' "$token" > "$header_file"
    chmod 600 "$header_file"
    status_code="$(
      curl --proto '=https' --tlsv1.2 \
        --connect-timeout 5 --max-time 30 \
        --silent --show-error \
        --header "@$header_file" \
        --header "Accept: application/json" \
        --output "$response_file" \
        --write-out '%{http_code}' \
        "$api_origin$path"
    )"
    rm -f "$header_file"
  else
    status_code="$(
      curl --proto '=https' --tlsv1.2 \
        --connect-timeout 5 --max-time 30 \
        --silent --show-error \
        --header "Accept: application/json" \
        --output "$response_file" \
        --write-out '%{http_code}' \
        "$api_origin$path"
    )"
  fi

  if [[ "$status_code" != "$expected_status" ]]; then
    fail "$label expected HTTP $expected_status but received HTTP $status_code."
  fi
  if [[ "$status_code" == "200" ]]; then
    jq -e . "$response_file" >/dev/null || fail "$label returned invalid JSON."
  fi

  printf 'PASS: %s (HTTP %s)\n' "$label" "$status_code"
}

assert_role() {
  local label="$1"
  local token="$2"
  local expected_role="$3"
  local response_file="$tmp_dir/response.json"
  local header_file="$tmp_dir/authorization.header"

  printf 'Authorization: Bearer %s\n' "$token" > "$header_file"
  chmod 600 "$header_file"
  local status_code
  status_code="$(
    curl --proto '=https' --tlsv1.2 \
      --connect-timeout 5 --max-time 30 \
      --silent --show-error \
      --header "@$header_file" \
      --header "Accept: application/json" \
      --output "$response_file" \
      --write-out '%{http_code}' \
      "$api_origin/v1/me"
  )"
  rm -f "$header_file"

  [[ "$status_code" == "200" ]] || fail "$label /v1/me expected HTTP 200 but received HTTP $status_code."
  jq -e --arg role "$expected_role" '.roles | index($role) != null' "$response_file" >/dev/null \
    || fail "$label token does not resolve to the expected $expected_role role."
  printf 'PASS: %s role resolution\n' "$label"
}

request "API liveness" "/health/live" "" "200"
request "API readiness" "/readyz" "" "200"
jq -e '.status == "ready" and .checks.database == "ok" and .checks.redis == "ok"' \
  "$tmp_dir/response.json" >/dev/null || fail "Readiness did not report healthy PostgreSQL and Redis."
printf 'PASS: PostgreSQL and Redis readiness\n'

request "Public plan catalogue" "/v1/payments/plans" "" "200"

assert_role "Student" "$GILANI_STAGING_STUDENT_TOKEN" "student"
request "Student threads" "/v1/threads?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student notes" "/v1/notes?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student quizzes" "/v1/quizzes?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student study plans" "/v1/study-plans?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student notifications" "/v1/notifications?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student wallet" "/v1/payments/wallet" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student settings" "/v1/settings" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student teacher relationships" "/v1/student/teacher-assignments?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"
request "Student verified schools" "/v1/student/schools?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "200"

assert_role "Teacher" "$GILANI_STAGING_TEACHER_TOKEN" "teacher"
request "Teacher assignments" "/v1/teacher/assignments?limit=1" "$GILANI_STAGING_TEACHER_TOKEN" "200"
request "Teacher assigned learners" "/v1/teacher/learners?limit=1" "$GILANI_STAGING_TEACHER_TOKEN" "200"

assert_role "Admin" "$GILANI_STAGING_ADMIN_TOKEN" "admin"
request "Admin platform statistics" "/v1/admin/stats" "$GILANI_STAGING_ADMIN_TOKEN" "200"
request "Admin user directory" "/v1/admin/users?limit=1" "$GILANI_STAGING_ADMIN_TOKEN" "200"
request "Admin audit log" "/v1/admin/audit-logs?limit=1" "$GILANI_STAGING_ADMIN_TOKEN" "200"
request "Admin notification health" "/v1/admin/notification-health" "$GILANI_STAGING_ADMIN_TOKEN" "200"

request "Student cannot read teacher assignments" "/v1/teacher/assignments?limit=1" "$GILANI_STAGING_STUDENT_TOKEN" "403"
request "Student cannot read admin statistics" "/v1/admin/stats" "$GILANI_STAGING_STUDENT_TOKEN" "403"
request "Teacher cannot read admin statistics" "/v1/admin/stats" "$GILANI_STAGING_TEACHER_TOKEN" "403"
request "Teacher cannot read student-only relationships" "/v1/student/teacher-assignments?limit=1" "$GILANI_STAGING_TEACHER_TOKEN" "403"

printf '\nAll staging role and readiness smoke checks passed. No learner-content or payment mutation requests were sent.\n'
