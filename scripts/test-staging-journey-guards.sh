#!/usr/bin/env bash
set -Eeuo pipefail

script_dir="$(cd "$(dirname "$0")" && pwd)"
journey_script="$script_dir/staging-journey-smoke.sh"

expect_refusal() {
  local expected="$1"
  shift
  local output

  if output="$("$@" bash "$journey_script" 2>&1)"; then
    echo "Expected staging journey script to refuse unsafe configuration." >&2
    exit 1
  fi

  if [[ "$output" != *"$expected"* ]]; then
    printf 'Expected refusal containing: %s\nActual output: %s\n' "$expected" "$output" >&2
    exit 1
  fi
}

expect_refusal "Explicit STAGING confirmation is required." env \
  GILANI_STAGING_CONFIRM=PRODUCTION \
  GILANI_STAGING_API_ORIGIN=https://staging-api.example.test \
  GILANI_STAGING_ALLOWED_ORIGIN=https://staging-api.example.test \
  GILANI_STAGING_TEACHER_TOKEN=synthetic-teacher-token \
  GILANI_STAGING_STUDENT_TOKEN=synthetic-student-token \
  GILANI_STAGING_STUDENT_EMAIL=student@example.test

expect_refusal "API origin does not match the approved staging origin." env \
  GILANI_STAGING_CONFIRM=STAGING \
  GILANI_STAGING_API_ORIGIN=https://staging-api.example.test \
  GILANI_STAGING_ALLOWED_ORIGIN=https://different-api.example.test \
  GILANI_STAGING_TEACHER_TOKEN=synthetic-teacher-token \
  GILANI_STAGING_STUDENT_TOKEN=synthetic-student-token \
  GILANI_STAGING_STUDENT_EMAIL=student@example.test

expect_refusal "API hostname must contain a staging, stage, or preview label." env \
  GILANI_STAGING_CONFIRM=STAGING \
  GILANI_STAGING_API_ORIGIN=https://gilaniai.site \
  GILANI_STAGING_ALLOWED_ORIGIN=https://gilaniai.site \
  GILANI_STAGING_TEACHER_TOKEN=synthetic-teacher-token \
  GILANI_STAGING_STUDENT_TOKEN=synthetic-student-token \
  GILANI_STAGING_STUDENT_EMAIL=student@example.test

printf 'PASS: staging journey script refuses unsafe environments and origins.\n'
