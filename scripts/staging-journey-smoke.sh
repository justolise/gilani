#!/usr/bin/env bash
set -Eeuo pipefail

fail() {
  printf 'FAIL: %s\n' "$1" >&2
  exit 1
}

: "${GILANI_STAGING_CONFIRM:?Set GILANI_STAGING_CONFIRM=STAGING}"
: "${GILANI_STAGING_API_ORIGIN:?Set the isolated staging API origin}"
: "${GILANI_STAGING_ALLOWED_ORIGIN:?Set the exact approved staging API origin}"
: "${GILANI_STAGING_TEACHER_TOKEN:?Set a synthetic verified independent-teacher JWT}"
: "${GILANI_STAGING_STUDENT_TOKEN:?Set a synthetic verified student JWT}"
: "${GILANI_STAGING_STUDENT_EMAIL:?Set the synthetic student's verified account email}"

[[ "$GILANI_STAGING_CONFIRM" == "STAGING" ]] || fail "Explicit STAGING confirmation is required."

api_origin="${GILANI_STAGING_API_ORIGIN%/}"
allowed_origin="${GILANI_STAGING_ALLOWED_ORIGIN%/}"
[[ "$api_origin" == "$allowed_origin" ]] || fail "API origin does not match the approved staging origin."
[[ "$api_origin" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || fail "API origin must be an HTTPS origin without a path, query, or credentials."

api_host="${api_origin#https://}"
api_host="${api_host%%:*}"
[[ "$api_host" =~ (^|[.-])(staging|stage|preview)([.-]|$) ]] \
  || fail "API hostname must contain a staging, stage, or preview label."
[[ "$GILANI_STAGING_STUDENT_EMAIL" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] \
  || fail "GILANI_STAGING_STUDENT_EMAIL must be a valid email address."

for command in curl jq mktemp chmod; do
  command -v "$command" >/dev/null 2>&1 || fail "Required command not found: $command"
done

tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/gilani-staging-journey.XXXXXX")"
chmod 700 "$tmp_dir"
assignment_id=""

cleanup() {
  if [[ -z "${assignment_id:-}" || -z "${api_origin:-}" || -z "${GILANI_STAGING_TEACHER_TOKEN:-}" || ! -d "${tmp_dir:-}" ]]; then
    return
  fi
  local header_file="$tmp_dir/cleanup.header"
  printf 'Authorization: Bearer %s\n' "$GILANI_STAGING_TEACHER_TOKEN" > "$header_file"
  chmod 600 "$header_file"
  curl --proto '=https' --tlsv1.2 \
    --connect-timeout 5 --max-time 15 \
    --silent --show-error \
    --request POST \
    --header "@$header_file" \
    --header "Accept: application/json" \
    --output /dev/null \
    "$api_origin/v1/teacher/assignments/$assignment_id/revoke" || true
}

trap 'cleanup; rm -rf "$tmp_dir"' EXIT

request() {
  local method="$1"
  local label="$2"
  local path="$3"
  local token="$4"
  local expected_status="$5"
  local payload_file="${6:-}"
  local response_file="$tmp_dir/response.json"
  local header_file="$tmp_dir/authorization.header"
  local status_code

  printf 'Authorization: Bearer %s\n' "$token" > "$header_file"
  chmod 600 "$header_file"

  if [[ -n "$payload_file" ]]; then
    status_code="$(
      curl --proto '=https' --tlsv1.2 \
        --connect-timeout 5 --max-time 30 \
        --silent --show-error \
        --request "$method" \
        --header "@$header_file" \
        --header "Accept: application/json" \
        --header "Content-Type: application/json" \
        --data-binary "@$payload_file" \
        --output "$response_file" \
        --write-out '%{http_code}' \
        "$api_origin$path"
    )"
  else
    status_code="$(
      curl --proto '=https' --tlsv1.2 \
        --connect-timeout 5 --max-time 30 \
        --silent --show-error \
        --request "$method" \
        --header "@$header_file" \
        --header "Accept: application/json" \
        --output "$response_file" \
        --write-out '%{http_code}' \
        "$api_origin$path"
    )"
  fi

  rm -f "$header_file"
  [[ "$status_code" == "$expected_status" ]] \
    || fail "$label expected HTTP $expected_status but received HTTP $status_code."
  if [[ "$status_code" == "200" || "$status_code" == "201" ]]; then
    jq -e . "$response_file" >/dev/null || fail "$label returned invalid JSON."
  fi
  printf 'PASS: %s (HTTP %s)\n' "$label" "$status_code"
}

teacher_token="$GILANI_STAGING_TEACHER_TOKEN"
student_token="$GILANI_STAGING_STUDENT_TOKEN"
student_email="${GILANI_STAGING_STUDENT_EMAIL,,}"

request GET "Student token resolves to the configured synthetic student" \
  "/v1/me" "$student_token" 200
jq -e --arg email "$student_email" \
  '.email != null and (.email | ascii_downcase) == $email and (.roles | index("student") != null)' \
  "$tmp_dir/response.json" >/dev/null \
  || fail "Student JWT does not resolve to the configured student account and role."

request GET "Teacher token has the teacher role" \
  "/v1/me" "$teacher_token" 200
jq -e '.roles | index("teacher") != null' "$tmp_dir/response.json" >/dev/null \
  || fail "Teacher JWT does not resolve to an account with the teacher role."

jq -n --arg email "$student_email" '{student_email: $email}' > "$tmp_dir/create-assignment.json"
chmod 600 "$tmp_dir/create-assignment.json"

request POST "Teacher requests student relationship" \
  "/v1/teacher/assignments" "$teacher_token" 201 "$tmp_dir/create-assignment.json"
assignment_id="$(jq -er '.id' "$tmp_dir/response.json")"
[[ "$(jq -r '.status' "$tmp_dir/response.json")" == "pending" ]] \
  || fail "New teacher relationship was not created as pending."

request GET "Student sees pending teacher request" \
  "/v1/student/teacher-assignments?status=pending&limit=100" "$student_token" 200
jq -e --arg id "$assignment_id" \
  '.items | any(.id == $id and .status == "pending")' \
  "$tmp_dir/response.json" >/dev/null \
  || fail "The student did not receive the expected pending relationship."

jq -n '{status: "active"}' > "$tmp_dir/accept-assignment.json"
chmod 600 "$tmp_dir/accept-assignment.json"
request PATCH "Student accepts teacher relationship" \
  "/v1/student/teacher-assignments/$assignment_id" "$student_token" 200 "$tmp_dir/accept-assignment.json"
[[ "$(jq -r '.status' "$tmp_dir/response.json")" == "active" ]] \
  || fail "Student acceptance did not activate the relationship."

request GET "Teacher sees accepted learner" \
  "/v1/teacher/learners?limit=100" "$teacher_token" 200
jq -e --arg id "$assignment_id" \
  '.items | any(.id == $id and .status == "active")' \
  "$tmp_dir/response.json" >/dev/null \
  || fail "Teacher learner directory does not contain the accepted relationship."

student_id="$(jq -er --arg id "$assignment_id" '.items[] | select(.id == $id) | .student_id' "$tmp_dir/response.json")"
request GET "Teacher reads assigned learner aggregate progress" \
  "/v1/teacher/learners/$student_id/progress" "$teacher_token" 200
jq -e --arg student_id "$student_id" \
  '.student_id == $student_id and .quiz_attempts >= 0 and .study_tasks_completed >= 0' \
  "$tmp_dir/response.json" >/dev/null \
  || fail "Teacher progress response did not match the assigned learner."

request POST "Student ends teacher relationship" \
  "/v1/student/teacher-assignments/$assignment_id/end" "$student_token" 200
[[ "$(jq -r '.status' "$tmp_dir/response.json")" == "revoked" ]] \
  || fail "Student relationship revocation was not persisted."

request GET "Revoked teacher cannot read learner progress" \
  "/v1/teacher/learners/$student_id/progress" "$teacher_token" 404

request GET "Student cannot list teacher learner directory" \
  "/v1/teacher/learners?limit=1" "$student_token" 403
request GET "Teacher cannot list student relationship requests" \
  "/v1/student/teacher-assignments?limit=1" "$teacher_token" 403

printf '\nCross-role staging journey passed. The synthetic relationship was revoked.\n'
