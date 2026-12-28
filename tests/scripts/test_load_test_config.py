from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest

CONFIG_PATH = Path(__file__).resolve().parents[2] / "tests" / "load" / "config.py"
SPEC = importlib.util.spec_from_file_location("gilani_load_config", CONFIG_PATH)
assert SPEC is not None and SPEC.loader is not None
load_config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(load_config)


class LoadTestConfigurationTests(unittest.TestCase):
    def write_tokens(self, directory: str, tokens: list[str], mode: int = 0o600) -> Path:
        path = Path(directory) / "synthetic-jwts.txt"
        path.write_text("\n".join(tokens) + "\n", encoding="utf-8")
        path.chmod(mode)
        return path

    def test_loads_unique_synthetic_jwts_from_private_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_tokens(directory, ["header.one.signature", "header.two.signature"])
            self.assertEqual(
                load_config.load_synthetic_tokens(str(path)),
                ("header.one.signature", "header.two.signature"),
            )

    def test_rejects_token_file_with_group_or_other_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_tokens(directory, ["header.one.signature"], 0o644)
            with self.assertRaisesRegex(
                load_config.LoadTestConfigurationError, "must not grant group or other access"
            ):
                load_config.load_synthetic_tokens(str(path))

    def test_rejects_token_file_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = self.write_tokens(directory, ["header.one.signature"])
            link = Path(directory) / "tokens-link.txt"
            link.symlink_to(target)
            with self.assertRaisesRegex(
                load_config.LoadTestConfigurationError, "not a symlink"
            ):
                load_config.load_synthetic_tokens(str(link))

    def test_rejects_empty_jwt_segments(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_tokens(directory, ["header..signature"])
            with self.assertRaisesRegex(
                load_config.LoadTestConfigurationError, "valid-shaped JWT"
            ):
                load_config.load_synthetic_tokens(str(path))

    def test_rejects_duplicate_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_tokens(
                directory, ["header.one.signature", "header.one.signature"]
            )
            with self.assertRaisesRegex(
                load_config.LoadTestConfigurationError, "duplicate JWTs"
            ):
                load_config.load_synthetic_tokens(str(path))

    def test_rejects_malformed_jwt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_tokens(directory, ["not-a-jwt"])
            with self.assertRaisesRegex(
                load_config.LoadTestConfigurationError, "valid-shaped JWT"
            ):
                load_config.load_synthetic_tokens(str(path))

    def test_requires_exact_https_staging_origin(self) -> None:
        self.assertEqual(
            load_config.validate_staging_origin(
                "https://staging-api.example.test/",
                "https://staging-api.example.test",
            ),
            "https://staging-api.example.test",
        )
        with self.assertRaisesRegex(
            load_config.LoadTestConfigurationError, "exactly match"
        ):
            load_config.validate_staging_origin(
                "https://staging-api.example.test",
                "https://other-api.example.test",
            )

    def test_rejects_production_origin_even_when_allowlisted(self) -> None:
        with self.assertRaisesRegex(
            load_config.LoadTestConfigurationError, "against production"
        ):
            load_config.validate_staging_origin(
                "https://gilaniai.site",
                "https://gilaniai.site",
            )

    def test_rejects_production_host_with_trailing_dns_dot(self) -> None:
        with self.assertRaisesRegex(
            load_config.LoadTestConfigurationError, "against production"
        ):
            load_config.validate_staging_origin(
                "https://gilaniai.site.",
                "https://gilaniai.site.",
            )

    def test_rejects_http_origin_and_origin_with_path(self) -> None:
        with self.assertRaises(load_config.LoadTestConfigurationError):
            load_config.validate_staging_origin(
                "http://staging-api.example.test",
                "http://staging-api.example.test",
            )
        with self.assertRaises(load_config.LoadTestConfigurationError):
            load_config.validate_staging_origin(
                "https://staging-api.example.test/api",
                "https://staging-api.example.test/api",
            )

    def test_requires_expected_users_to_match_locust_user_count(self) -> None:
        self.assertEqual(load_config.validate_user_count("1000", 1000, 1000), 1000)
        with self.assertRaisesRegex(
            load_config.LoadTestConfigurationError, "must equal the Locust"
        ):
            load_config.validate_user_count("1000", 500, 1000)

    def test_requires_one_token_per_virtual_user(self) -> None:
        with self.assertRaisesRegex(
            load_config.LoadTestConfigurationError, "at least one unique token"
        ):
            load_config.validate_user_count("1000", 1000, 999)

    def test_rejects_invalid_user_count(self) -> None:
        for value in ("0", "-1", "one thousand"):
            with self.subTest(value=value):
                with self.assertRaises(load_config.LoadTestConfigurationError):
                    load_config.validate_user_count(value, 1, 1)

    def test_token_assignment_is_bounded(self) -> None:
        tokens = ("header.one.signature",)
        self.assertEqual(load_config.token_for_user(tokens, 0), tokens[0])
        with self.assertRaises(load_config.LoadTestConfigurationError):
            load_config.token_for_user(tokens, 1)


if __name__ == "__main__":
    unittest.main()
