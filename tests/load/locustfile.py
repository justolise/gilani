"""Staging-only authenticated SSE load test for GilaniAI.

Each virtual user uses one unique synthetic student JWT, creates one thread,
sends one chat turn, and deletes its test thread when the user stops.
"""

from __future__ import annotations

import json
import logging
import os
from itertools import count
from pathlib import Path
import time

from locust import HttpUser, between, events, task
from locust.exception import StopUser
from locust.runners import LocalRunner

from config import (
    LoadTestConfigurationError,
    load_synthetic_tokens,
    token_for_user,
    validate_staging_origin,
    validate_user_count,
)

logger = logging.getLogger(__name__)
TOKEN_FILE = os.getenv("GILANI_LOAD_TEST_TOKENS_FILE", "")
TOKEN_SEQUENCE = count()

try:
    TOKENS = load_synthetic_tokens(TOKEN_FILE)
    TOKEN_LOAD_ERROR: str | None = None
except LoadTestConfigurationError as exc:
    TOKENS = ()
    TOKEN_LOAD_ERROR = str(exc)


class GilaniChatUser(HttpUser):
    wait_time = between(0, 1)

    def _abort_run(self, message: str) -> None:
        self.environment.runner.quit()
        raise StopUser(message)

    def on_start(self) -> None:
        if os.getenv("GILANI_LOAD_TEST_CONFIRM") != "STAGING":
            self._abort_run("Set GILANI_LOAD_TEST_CONFIRM=STAGING to enable this test.")

        if not isinstance(self.environment.runner, LocalRunner):
            self._abort_run("Run this harness with a single-process Locust runner.")

        if TOKEN_LOAD_ERROR:
            self._abort_run(TOKEN_LOAD_ERROR)

        try:
            configured_host = self.environment.host or ""
            allowed_host = os.getenv("GILANI_LOAD_TEST_ALLOWED_HOST", "")
            validate_staging_origin(configured_host, allowed_host)

            expected_users = os.getenv("GILANI_LOAD_TEST_EXPECTED_USERS", "1000")
            options = getattr(self.environment, "parsed_options", None)
            actual_users = getattr(options, "num_users", None) or int(expected_users)
            validate_user_count(expected_users, actual_users, len(TOKENS))
            token_index = next(TOKEN_SEQUENCE)
            token = token_for_user(TOKENS, token_index)
        except (LoadTestConfigurationError, ValueError) as exc:
            self._abort_run(str(exc))

        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }

        with self.client.get(
            "/v1/me",
            headers=self.headers,
            name="/v1/me [load identity check]",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"Student identity check returned HTTP {response.status_code}")
                self._abort_run("A synthetic load-test token could not authenticate.")
            try:
                roles = response.json().get("roles", [])
            except (ValueError, AttributeError):
                response.failure("Identity response did not contain a roles array")
                self._abort_run("Invalid identity response for a synthetic load-test token.")
            if not isinstance(roles, list) or "student" not in roles:
                response.failure("Load-test token is not assigned the student role")
                self._abort_run("Only synthetic student JWTs may be used for the load test.")

        with self.client.post(
            "/v1/threads",
            json={
                "title": f"Automated staging load test {token_index + 1}",
                "subject": "Mathematics",
                "curriculum": "KCSE",
            },
            headers=self.headers,
            name="/v1/threads [load setup]",
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"Thread creation returned HTTP {response.status_code}")
                self._abort_run("Could not create a staging test thread.")
            try:
                self.thread_id = str(response.json()["id"])
            except (ValueError, KeyError, TypeError) as exc:
                response.failure("Thread creation response did not contain an id")
                self._abort_run("Invalid thread creation response.")

    def on_stop(self) -> None:
        thread_id = getattr(self, "thread_id", None)
        if not thread_id:
            return

        try:
            with self.client.delete(
                f"/v1/threads/{thread_id}",
                headers=self.headers,
                name="/v1/threads/[thread_id] [load cleanup]",
                catch_response=True,
            ) as response:
                if response.status_code not in (204, 404):
                    response.failure(f"Thread cleanup returned HTTP {response.status_code}")
        except Exception:
            logger.warning("Could not clean up a synthetic load-test thread.")

    @task
    def stream_one_chat_turn(self) -> None:
        started = time.perf_counter()
        first_text_delta_seen = False
        done_seen = False
        total_response_bytes = 0
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "This is a controlled staging performance test. "
                        "Reply with one short sentence confirming you received the message."
                    ),
                }
            ],
            "is_retry": False,
        }

        with self.client.post(
            f"/v1/chat/{self.thread_id}/message",
            json=payload,
            headers={**self.headers, "Accept": "text/event-stream"},
            name="/v1/chat/[thread_id]/message [SSE]",
            stream=True,
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"Chat stream returned HTTP {response.status_code}")
            else:
                try:
                    for raw_line in response.iter_lines():
                        if not raw_line:
                            continue
                        line = (
                            raw_line.decode("utf-8", errors="replace")
                            if isinstance(raw_line, bytes)
                            else raw_line
                        )
                        total_response_bytes += (
                            len(raw_line)
                            if isinstance(raw_line, bytes)
                            else len(line.encode("utf-8"))
                        )
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            done_seen = True
                            break
                        if first_text_delta_seen:
                            continue
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if event.get("type") == "text-delta" and event.get("textDelta"):
                            first_text_delta_seen = True
                            events.request.fire(
                                request_type="SSE",
                                name="chat time to first text delta",
                                response_time=(time.perf_counter() - started) * 1000,
                                response_length=len(data),
                                response=response,
                                context={},
                                exception=None,
                            )

                    if not first_text_delta_seen:
                        response.failure("Stream completed without a text-delta event")
                    if not done_seen:
                        response.failure("Stream ended without the [DONE] event")
                    if first_text_delta_seen and done_seen:
                        events.request.fire(
                            request_type="SSE",
                            name="chat total stream delivery",
                            response_time=(time.perf_counter() - started) * 1000,
                            response_length=total_response_bytes,
                            response=response,
                            context={},
                            exception=None,
                        )
                except Exception as exc:
                    response.failure(f"Could not consume SSE response: {exc}")

        self.stop(True)
