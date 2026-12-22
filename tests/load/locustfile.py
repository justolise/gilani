"""Staging-only authenticated SSE load test for GilaniAI.

Each virtual user creates one thread and sends one chat turn. Supply a pool of
synthetic student JWTs; do not use real learner accounts or production tokens.
"""
from __future__ import annotations

import json
import os
from itertools import count
from pathlib import Path
import time
from urllib.parse import urlparse

from locust import HttpUser, between, events, task
from locust.exception import StopUser

TOKEN_FILE = os.getenv("GILANI_LOAD_TEST_TOKENS_FILE", "")
try:
    TOKENS = [value.strip() for value in Path(TOKEN_FILE).read_text(encoding="utf-8").splitlines() if value.strip()]
except OSError:
    TOKENS = []
TOKEN_SEQUENCE = count()
CONFIRMATION = "STAGING"


class GilaniChatUser(HttpUser):
    wait_time = between(0, 1)

    def on_start(self) -> None:
        if os.getenv("GILANI_LOAD_TEST_CONFIRM") != CONFIRMATION:
            self.environment.runner.quit()
            raise StopUser("Set GILANI_LOAD_TEST_CONFIRM=STAGING to enable this test.")

        configured_host = (self.environment.host or "").rstrip("/")
        allowed_host = os.getenv("GILANI_LOAD_TEST_ALLOWED_HOST", "").rstrip("/")
        parsed = urlparse(configured_host)
        if (
            not configured_host
            or configured_host != allowed_host
            or parsed.scheme != "https"
            or not parsed.hostname
        ):
            self.environment.runner.quit()
            raise StopUser(
                "The --host value must exactly match GILANI_LOAD_TEST_ALLOWED_HOST "
                "and use HTTPS. Set it to the staging API origin only."
            )

        expected_users = int(os.getenv("GILANI_LOAD_TEST_EXPECTED_USERS", "1000"))
        if expected_users < 1 or len(TOKENS) < expected_users:
            self.environment.runner.quit()
            raise StopUser(
                "Provide at least GILANI_LOAD_TEST_EXPECTED_USERS unique synthetic JWTs "
                "in GILANI_LOAD_TEST_TOKENS_FILE."
            )

        token_index = next(TOKEN_SEQUENCE)
        if token_index >= len(TOKENS):
            self.environment.runner.quit()
            raise StopUser("The synthetic JWT token pool was exhausted.")

        self.headers = {
            "Authorization": f"Bearer {TOKENS[token_index]}",
            "Accept": "application/json",
        }
        with self.client.post(
            "/v1/threads",
            json={
                "title": "Automated staging load test",
                "subject": "Mathematics",
                "curriculum": "KCSE",
            },
            headers=self.headers,
            name="/v1/threads [load setup]",
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"Thread creation returned HTTP {response.status_code}")
                raise StopUser("Could not create a staging test thread.")
            try:
                self.thread_id = response.json()["id"]
            except (ValueError, KeyError, TypeError) as exc:
                response.failure("Thread creation response did not contain an id")
                raise StopUser("Invalid thread creation response.") from exc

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
                        line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else raw_line
                        total_response_bytes += len(raw_line) if isinstance(raw_line, bytes) else len(line.encode("utf-8"))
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
                    if done_seen:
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
