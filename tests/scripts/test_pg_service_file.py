from __future__ import annotations

import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

HELPER = Path(__file__).resolve().parents[2] / "scripts" / "write-pg-service-file.py"


class PostgreSQLServiceFileTests(unittest.TestCase):
    def clean_environment(self) -> dict[str, str]:
        environment = os.environ.copy()
        for name in (
            "GILANI_PG_SERVICE_DATABASE_URL",
            "GILANI_PG_SERVICE_ALLOW_LOCAL_INSECURE",
            "GILANI_PG_SERVICE_EXPECTED_HOST",
            "GILANI_PG_SERVICE_EXPECTED_PORT",
            "GILANI_PG_SERVICE_EXPECTED_DATABASE",
        ):
            environment.pop(name, None)
        return environment

    def run_helper(self, database_uri: str, output_path: Path) -> subprocess.CompletedProcess[str]:
        environment = self.clean_environment()
        environment["SCHEMA_SNAPSHOT_DATABASE_URL"] = database_uri
        return subprocess.run(
            [sys.executable, str(HELPER), str(output_path)],
            check=False,
            capture_output=True,
            text=True,
            env=environment,
        )

    def test_writes_private_service_file_without_printing_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "private" / "pg_service.conf"
            result = self.run_helper(
                "postgresql://snapshot%40reader:p%40ss%3Aword@db.example.test:5432/"
                "gilani?sslmode=verify-full&application_name=schema-snapshot",
                output_path,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            service_config = output_path.read_text(encoding="utf-8")
            self.assertIn("[gilani_private]", service_config)
            self.assertIn('host = "db.example.test"', service_config)
            self.assertIn('port = "5432"', service_config)
            self.assertIn('dbname = "gilani"', service_config)
            self.assertIn('user = "snapshot@reader"', service_config)
            self.assertIn('password = "p@ss:word"', service_config)
            self.assertIn('sslmode = "verify-full"', service_config)
            self.assertNotIn("p@ss:word", result.stdout + result.stderr)
            self.assertEqual(stat.S_IMODE(output_path.stat().st_mode), 0o600)

    def test_accepts_generic_private_database_uri_environment_variable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            environment = self.clean_environment()
            environment["GILANI_PG_SERVICE_DATABASE_URL"] = (
                "postgresql://backup_user:secret@backup.example.test/gilani"
            )
            result = subprocess.run(
                [sys.executable, str(HELPER), str(output_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('host = "backup.example.test"', output_path.read_text(encoding="utf-8"))

    def test_defaults_to_tls_required_when_sslmode_is_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            result = self.run_helper(
                "postgres://snapshot_user:secret@db.example.test/gilani",
                output_path,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('sslmode = "require"', output_path.read_text(encoding="utf-8"))

    def test_rejects_insecure_tls_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            result = self.run_helper(
                "postgresql://snapshot_user:secret@db.example.test/gilani?sslmode=disable",
                output_path,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("TLS is required", result.stderr)
            self.assertFalse(output_path.exists())

    def test_allows_explicit_insecure_tls_only_for_loopback_restore_drills(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            environment = self.clean_environment()
            environment["SCHEMA_SNAPSHOT_DATABASE_URL"] = (
                "postgresql://restore_user:secret@localhost/gilani_restore?sslmode=disable"
            )
            environment["GILANI_PG_SERVICE_ALLOW_LOCAL_INSECURE"] = "1"
            result = subprocess.run(
                [sys.executable, str(HELPER), str(output_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('sslmode = "disable"', output_path.read_text(encoding="utf-8"))

    def test_refuses_insecure_tls_for_remote_hosts_even_with_local_override(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            environment = self.clean_environment()
            environment["SCHEMA_SNAPSHOT_DATABASE_URL"] = (
                "postgresql://restore_user:secret@db.example.test/gilani_restore?sslmode=disable"
            )
            environment["GILANI_PG_SERVICE_ALLOW_LOCAL_INSECURE"] = "1"
            result = subprocess.run(
                [sys.executable, str(HELPER), str(output_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("TLS is required", result.stderr)
            self.assertFalse(output_path.exists())

    def test_rejects_unsupported_connection_options(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            result = self.run_helper(
                "postgresql://snapshot_user:secret@db.example.test/gilani?options=-c%20role=postgres",
                output_path,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unsupported PostgreSQL connection option", result.stderr)
            self.assertFalse(output_path.exists())

    def test_rejects_uri_without_database_name(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            result = self.run_helper(
                "postgresql://snapshot_user:secret@db.example.test",
                output_path,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("must include a database name", result.stderr)
            self.assertFalse(output_path.exists())

    def test_refuses_restore_target_host_outside_allowlist(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            environment = self.clean_environment()
            environment["SCHEMA_SNAPSHOT_DATABASE_URL"] = (
                "postgresql://restore_user:secret@db.example.test/gilani_restore"
            )
            environment["GILANI_PG_SERVICE_EXPECTED_HOST"] = "restore-staging.example.test"
            result = subprocess.run(
                [sys.executable, str(HELPER), str(output_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not match the approved restore target", result.stderr)
            self.assertFalse(output_path.exists())

    def test_refuses_restore_port_outside_allowlist(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            environment = self.clean_environment()
            environment["SCHEMA_SNAPSHOT_DATABASE_URL"] = (
                "postgresql://restore_user:secret@restore-staging.example.test:5433/gilani_restore"
            )
            environment["GILANI_PG_SERVICE_EXPECTED_HOST"] = "restore-staging.example.test"
            environment["GILANI_PG_SERVICE_EXPECTED_PORT"] = "5432"
            result = subprocess.run(
                [sys.executable, str(HELPER), str(output_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("port does not match the approved restore target", result.stderr)
            self.assertFalse(output_path.exists())

    def test_refuses_restore_database_outside_allowlist(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            environment = self.clean_environment()
            environment["SCHEMA_SNAPSHOT_DATABASE_URL"] = (
                "postgresql://restore_user:secret@restore-staging.example.test/gilani_restore"
            )
            environment["GILANI_PG_SERVICE_EXPECTED_HOST"] = "restore-staging.example.test"
            environment["GILANI_PG_SERVICE_EXPECTED_DATABASE"] = "gilani_restore_disposable"
            result = subprocess.run(
                [sys.executable, str(HELPER), str(output_path)],
                check=False,
                capture_output=True,
                text=True,
                env=environment,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not match the approved restore target", result.stderr)
            self.assertFalse(output_path.exists())

    def test_refuses_to_overwrite_existing_service_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "pg_service.conf"
            output_path.write_text("preserve this file", encoding="utf-8")
            result = self.run_helper(
                "postgresql://snapshot_user:secret@db.example.test/gilani",
                output_path,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output_path.read_text(encoding="utf-8"), "preserve this file")


if __name__ == "__main__":
    unittest.main()
