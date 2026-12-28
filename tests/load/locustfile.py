"""Staging-only authenticated SSE load test for GilaniAI.

Each virtual user creates one thread, sends one chat turn, and deletes the
synthetic thread. Use unique synthetic student JWTs; never use production data.
"""
from __future__ import annotations

import json
import os
import re
import time
from itertools import count
from pathlib import Path
from urllib.parse import urlparse

from locust import HttpUser, between, events, task
from locust.exception import StopUser

TOKEN_FILE = os.getenv("GILANI_LOAD_TEST_TOKENS_FILE", "")
try:
    TOKENS = [
        value.strip()
        for value in Path(TOKEN_FILE).read_text(encoding="utf-8").splitlines()
        if value.strip()
    ]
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
        hostname = parsed.hostname or ""
        safe_origin = (
            bool(configured_host)
            and configured_host == allowed_host
            and parsed.scheme == "https"
            and bool(hostname)
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
            and parsed.username is None
            and parsed.password is None
            and re.search(r"(^|[.-])(staging|stage|preview)([.-]|$)", hostname) is not None
        )
        if not safe_origin:
            self.environment.runner.quit()
            raise StopUser(
                "The --host value must exactly match the HTTPS staging allowlist "
                "and contain a staging, stage, or preview hostname label."
            )

        try:
            expected_users = int(os.getenv("GILANI_LOAD_TEST_EXPECTED_USERS", "1000"))
        except ValueError as exc:
            self.environment.runner.quit()
            raise StopUser("GILANI_LOAD_TEST_EXPECTED_USERS must be a positive integer.") from exc

        if (
            expected_users < 1
            or len(TOKENS) < expected_users
            or len(set(TOKENS)) < expected_users
        ):
            self.environment.runner.quit()
            raise StopUser(
                "Provide at least GILANI_LOAD_TEST_EXPECTED_USERS unique synthetic JWTs "
                "in GILANI_LOAD_TEST_TOKENS_FILE."
            )

        token_index = next(TOKEN_SEQUENCE)
        if token_index >= expected_users:
            self.environment.runner.quit()
            raise StopUser(
                "The synthetic JWT pool was exhausted. Set the expected user count "
                "to the number of available unique tokens."
            )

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

        try:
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
                        elif not done_seen:
                            response.failure("Stream ended without the terminal [DONE] event")
                        else:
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
        finally:
            try:
                with self.client.delete(
                    f"/v1/threads/{self.thread_id}",
                    headers=self.headers,
                    name="/v1/threads/[thread_id] [load cleanup]",
                    catch_response=True,
                ) as cleanup:
                    if cleanup.status_code != 204:
                        cleanup.failure(
                            f"Thread cleanup returned HTTP {cleanup.status_code}"
                        )
            finally:
                self.stop(True)
