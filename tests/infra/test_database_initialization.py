"""Database initializer diagnostics must never expose captured secret material."""

import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("database_initialization", ROOT / "scripts/deploy/initialize_database.py")
database = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(database)


class DatabaseInitializationTest(unittest.TestCase):
    def setUp(self):
        self.argv = ["initialize_database.py", "--db-host", "example.ap-northeast-2.rds.amazonaws.com",
                     "--master-secret-arn", "synthetic-master-reference", "--app-secret-arn", "synthetic-app-reference",
                     "--ca-file", "synthetic-ca.pem", "--hostaddr", "127.0.0.1", "--port", "15432",
                     "--confirm-initialize"]
        self.master = {"username": "event_admin", "password": "synthetic-master-password"}
        self.app = {"DB_USERNAME": "event_app", "DB_PASSWORD": "synthetic-app-password"}

    def run_main(self, result):
        output = io.StringIO()
        with patch.object(database.sys, "argv", self.argv), patch.object(database.Path, "is_file", return_value=True), \
                patch.object(database, "get_secret", side_effect=[self.master, self.app]), \
                patch.object(database.subprocess, "run", return_value=result) as command, \
                contextlib.redirect_stderr(output), contextlib.redirect_stdout(io.StringIO()):
            status = database.main()
        return status, output.getvalue(), command

    def test_privilege_failure_reports_sqlstate_without_raw_statement(self):
        private = "ERROR:  42501: permission denied\nSTATEMENT: ALTER ROLE event_app PASSWORD 'synthetic-app-password'\n"
        status, diagnostic, _ = self.run_main(subprocess.CompletedProcess([], 3, "", private))
        self.assertEqual(status, 1)
        self.assertEqual(diagnostic, "DB_INIT_ERROR stage=psql category=insufficient_privilege sqlstate=42501\n")
        self.assertNotIn(self.app["DB_PASSWORD"], diagnostic)
        self.assertNotIn("STATEMENT", diagnostic)

    def test_certificate_failure_does_not_disclose_hostname_or_path(self):
        raw = 'connection to server at "private-synthetic-host" failed: SSL error: certificate verify failed at C:/private/ca.pem'
        status, diagnostic, _ = self.run_main(subprocess.CompletedProcess([], 2, "", raw))
        self.assertEqual(status, 1)
        self.assertIn("category=tls_verification_failed", diagnostic)
        self.assertNotIn("private-synthetic-host", diagnostic)
        self.assertNotIn("C:/private", diagnostic)

    def test_unsafe_role_is_reported_as_guard_failure(self):
        status, diagnostic, _ = self.run_main(subprocess.CompletedProcess([], 3, "", "ERROR:  42501: APP_ROLE_PRIVILEGES_UNSAFE"))
        self.assertEqual(status, 1)
        self.assertIn("category=unsafe_app_role", diagnostic)

    def test_password_stays_in_child_environment_and_not_sql_or_arguments(self):
        status, diagnostic, command = self.run_main(subprocess.CompletedProcess([], 0, "", ""))
        self.assertEqual(status, 0)
        self.assertEqual(diagnostic, "")
        arguments = command.call_args.args[0]
        parameters = command.call_args.kwargs
        self.assertNotIn(self.app["DB_PASSWORD"], parameters["input"])
        self.assertNotIn(self.master["password"], " ".join(arguments))
        self.assertEqual(parameters["env"]["PGSSLMODE"], "verify-full")
        self.assertEqual(parameters["env"]["PGHOSTADDR"], "127.0.0.1")
        self.assertEqual(parameters["env"]["EVENT_INIT_PASSWORD"], self.app["DB_PASSWORD"])


if __name__ == "__main__":
    unittest.main()
