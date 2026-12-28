#!/usr/bin/env bash
set -Eeuo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
smoke_script="$script_dir/staging-smoke.sh"

expect_refusal() {
  local expected="$1"
  shift
  local output

  if output="$("$@" bash "$smoke_script" 2>&1)"; then
    echo "Expected staging smoke script to refuse unsafe configuration." >&2
    exit 1
  fi

  if [[ "$output" != *"$expected"* ]]; then
    printf 'Expected refusal containing: %s\nActual output: %s\n' "$expected" "$output" >&2
    exit 1
  fi
}

expect_refusal   "Refusing to run against a known production GilaniAI domain."   env \
  GILANI_STAGING_CONFIRM=STAGING \
  GILANI_STAGING_API_ORIGIN=https://gilaniai.site \
  GILANI_STAGING_ALLOWED_ORIGIN=https://gilaniai.site \
  GILANI_STAGING_STUDENT_TOKEN=synthetic-student-token \
  GILANI_STAGING_TEACHER_TOKEN=synthetic-teacher-token \
  GILANI_STAGING_ADMIN_TOKEN=synthetic-admin-token

expect_refusal   "API origin does not match the approved staging origin."   env \
  GILANI_STAGING_CONFIRM=STAGING \
  GILANI_STAGING_API_ORIGIN=https://staging-api.example.test \
  GILANI_STAGING_ALLOWED_ORIGIN=https://different-api.example.test \
  GILANI_STAGING_STUDENT_TOKEN=synthetic-student-token \
  GILANI_STAGING_TEACHER_TOKEN=synthetic-teacher-token \
  GILANI_STAGING_ADMIN_TOKEN=synthetic-admin-token

printf 'PASS: staging smoke script refuses production and non-allowlisted origins.\n'
