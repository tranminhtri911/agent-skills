"""Secret detection/redaction and environment preflight classification."""

import os
import unittest
from pathlib import Path
from unittest import mock

from devskills import fsutil
from devskills.preflight import classify_host, compose_service_names, evaluate_environment, parse_dotenv
from devskills.secrets_scan import redact_text, scan_text
from tests._support import fake_secret, make_temp_dir, run_cli, write


PRODUCTION_URL = "DATABASE_URL=postgres://u:p@prod-db.example.com/app\n"  # devskills:allow-secret fake fixture credential for preflight tests


class ReadTextLimitedTest(unittest.TestCase):
    """Windows editors and PowerShell write BOMs and UTF-16; neither may hide a key from the safety checks."""

    def read(self, data: bytes):
        directory = make_temp_dir(self)
        path = write(directory, "sample.env", data)
        return fsutil.read_text_limited(path)

    def test_utf8_bom_is_stripped(self):
        self.assertEqual(self.read(b"\xef\xbb\xbfDATABASE_URL=x\n"), "DATABASE_URL=x\n")

    def test_utf16_with_bom_is_decoded_not_skipped_as_binary(self):
        text = "DATABASE_URL=x\r\nAPP_ENV=production\r\n"
        self.assertEqual(self.read(text.encode("utf-16")), text, "UTF-16LE as written by PowerShell 5.1 Out-File")
        self.assertEqual(self.read(b"\xfe\xff" + text.encode("utf-16-be")), text)

    def test_real_binary_content_is_still_skipped(self):
        self.assertIsNone(self.read(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"))
        self.assertIsNone(self.read(b"\xff\xfe\x00\x00A\x00\x00\x00"), "a UTF-32 file is not mistaken for UTF-16")

    def test_invalid_bytes_are_replaced_not_fatal(self):
        self.assertEqual(self.read(b"key=\xe9\n"), "key=\ufffd\n")


class AtomicWriteRetryTest(unittest.TestCase):
    """Windows refuses os.replace while an antivirus scanner or indexer holds the target open."""

    def setUp(self):
        self.directory = make_temp_dir(self)
        self.target = self.directory / "report.json"
        self.real_replace = os.replace

    def leftovers(self):
        return [path.name for path in self.directory.iterdir() if path.name != "report.json"]

    def test_replace_is_retried_when_the_target_is_briefly_locked(self):
        attempts = []

        def locked_twice(source, destination):
            attempts.append(source)
            if len(attempts) < 3:
                raise PermissionError(13, "The process cannot access the file (simulated lock)")
            return self.real_replace(source, destination)

        with mock.patch.object(fsutil, "_REPLACE_ATTEMPTS", 5), mock.patch.object(fsutil.time, "sleep") as sleep, \
                mock.patch.object(fsutil.os, "replace", locked_twice):
            fsutil.atomic_write_text(self.target, "done")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "done")
        self.assertEqual(len(attempts), 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(self.leftovers(), [])

    def test_a_permanently_locked_target_raises_and_leaves_no_temp_file(self):
        with mock.patch.object(fsutil, "_REPLACE_ATTEMPTS", 3), mock.patch.object(fsutil.time, "sleep"), \
                mock.patch.object(fsutil.os, "replace", side_effect=PermissionError(13, "locked")) as replace:
            with self.assertRaises(PermissionError):
                fsutil.atomic_write_text(self.target, "never")
        self.assertEqual(replace.call_count, 3)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.leftovers(), [])

    def test_without_the_windows_retry_a_permission_error_surfaces_immediately(self):
        with mock.patch.object(fsutil, "_REPLACE_ATTEMPTS", 1), mock.patch.object(fsutil.time, "sleep") as sleep, \
                mock.patch.object(fsutil.os, "replace", side_effect=PermissionError(13, "locked")) as replace:
            with self.assertRaises(PermissionError):
                fsutil.atomic_write_text(self.target, "never")
        self.assertEqual(replace.call_count, 1)
        sleep.assert_not_called()

    def test_retry_count_is_five_on_windows_and_one_elsewhere(self):
        self.assertEqual(fsutil._REPLACE_ATTEMPTS, 5 if os.name == "nt" else 1)


class SecretScanTest(unittest.TestCase):
    def test_detects_and_redacts(self):
        live_key = fake_secret("sk_" + "live_")
        aws_key = "AKIA" + "ABCDEFGHIJKLMNOP"
        text = (f"STRIPE_KEY = '{live_key}'\n"
                f"aws_id = '{aws_key}'\n"
                "-----BEGIN RSA " + "PRIVATE KEY-----\n"
                "DATABASE_URL=postgres://app:" + "S3cretPassw0rd" + "@db.example.com/app\n"
                "LOCAL_URL=postgres://app:" + "localpass1" + "@localhost/app\n"
                "password = 'changeme'\n")
        findings, suppressed = scan_text(text, "config.py")
        rules = {(finding.rule_id, finding.severity) for finding in findings}
        self.assertIn(("SECRET-STRIPE-LIVE-KEY", "critical"), rules)
        self.assertIn(("SECRET-AWS-ACCESS-KEY", "high"), rules)
        self.assertIn(("SECRET-PRIVATE-KEY", "critical"), rules)
        self.assertIn(("SECRET-URL-CREDENTIALS", "high"), rules)
        self.assertIn(("SECRET-URL-CREDENTIALS", "low"), rules)
        self.assertFalse(any("changeme" in finding.message for finding in findings), "placeholders are not findings")
        for finding in findings:
            self.assertNotIn(live_key, finding.message)
        self.assertEqual(suppressed, [])

    def test_allow_marker_needs_reason(self):
        token = fake_secret("ghp_", 36)
        with_reason = f"token = '{token}'  # devskills:allow-secret revoked fixture token\n"
        without_reason = f"token = '{token}'  # devskills:allow-secret\n"
        self.assertEqual(len(scan_text(with_reason, "a.py")[1]), 1)
        self.assertEqual(len(scan_text(without_reason, "a.py")[0]), 1)

    def test_redact_text_hides_values(self):
        key = fake_secret("sk_" + "live_")
        redacted = redact_text(f"error calling provider with {key}")
        self.assertNotIn(key, redacted)
        self.assertIn("chars]", redacted)

    def test_cli_reports_tracked_env_file_without_reading_it(self):
        from tests._support import commit_all, init_git_repo

        repo = make_temp_dir(self)
        init_git_repo(repo)
        write(repo, ".env", "SECRET_MARKER_VALUE=do-not-read\n")
        commit_all(repo)
        completed = run_cli("scan-secrets", "--repo", str(repo), "--all", "--json")
        self.assertEqual(completed.returncode, 3)
        self.assertIn("SECRET-TRACKED-SECRET-FILE", completed.stdout)
        self.assertNotIn("do-not-read", completed.stdout)


class WindowsEncodedFilesTest(unittest.TestCase):
    """A `.env` or config written by Notepad or PowerShell 5.1 must be judged like any other file."""

    def preflight(self, data: bytes):
        repo = make_temp_dir(self)
        write(repo, ".env", data)
        return run_cli("preflight", "--repo", str(repo))

    def test_preflight_blocks_a_production_url_in_a_utf8_bom_env_file(self):
        completed = self.preflight(b"\xef\xbb\xbf" + PRODUCTION_URL.encode())
        self.assertEqual(completed.returncode, 4, completed.stdout + completed.stderr)
        self.assertIn("DATABASE_URL", completed.stdout, "the first key keeps its name, not a BOM-prefixed one")

    def test_preflight_blocks_a_production_url_in_a_utf16_env_file(self):
        completed = self.preflight(PRODUCTION_URL.replace("\n", "\r\n").encode("utf-16"))
        self.assertEqual(completed.returncode, 4, completed.stdout + completed.stderr)

    def test_scan_secrets_finds_a_key_in_a_utf16_file(self):
        repo = make_temp_dir(self)
        live_key = fake_secret("sk_" + "live_")
        write(repo, "settings.ini", f"STRIPE_KEY = '{live_key}'\r\n".encode("utf-16"))
        completed = run_cli("scan-secrets", "--repo", str(repo), "--all", "--json")
        self.assertEqual(completed.returncode, 3, completed.stdout + completed.stderr)
        self.assertIn("SECRET-STRIPE-LIVE-KEY", completed.stdout)
        self.assertNotIn(live_key, completed.stdout)


class PreflightTest(unittest.TestCase):
    def test_host_classification(self):
        self.assertEqual(classify_host("localhost", set(), set()), "local")
        self.assertEqual(classify_host("127.0.0.1", set(), set()), "local")
        self.assertEqual(classify_host("db", set(), {"db"}), "compose")
        self.assertEqual(classify_host("db", set(), set()), "remote", "a bare name outside compose may resolve via DNS search domains")
        self.assertEqual(classify_host("10.0.0.5", set(), set()), "remote")
        self.assertEqual(classify_host("10.0.0.5", {"10.0.0.5"}, set()), "allowed")
        self.assertEqual(classify_host("prod-db.internal", {"prod-db.internal"}, set()), "production")
        self.assertEqual(classify_host("api.sandbox.test", set(), set()), "local")

    def test_environment_decisions(self):
        variables = {
            "STRIPE_SECRET_KEY": fake_secret("sk_" + "live_"),
            "APP_ENV": "production",
            "DATABASE_URL": "postgresql://u:p@orders-db.example.com:5432/orders",  # devskills:allow-secret fake fixture credential for preflight tests
            "REDIS_URL": "redis://localhost:6379/0",
            "SENDGRID_API_KEY": "SG.fake",
            "AWS_ACCESS_KEY_ID": "AKIA-fake",
        }
        decision = evaluate_environment([(".env.test", variables)], set(), set())
        rules = {finding.rule_id for finding in decision.findings}
        self.assertTrue(decision.blocked)
        self.assertTrue({"SAFE-005-LIVE-KEY", "SAFE-001-PRODUCTION-ENV", "SAFE-002-REMOTE-TARGET",
                         "SAFE-005-PROVIDER-CREDENTIAL", "SAFE-005-CLOUD-CREDENTIAL"} <= rules)
        self.assertFalse(any("REDIS_URL" in (finding.path or "") for finding in decision.findings))
        for finding in decision.findings:
            self.assertNotIn("u:p@", finding.message, "credentials inside URLs are never printed")

    def test_safe_environment_passes(self):
        decision = evaluate_environment([(".env.test", {"DATABASE_URL": "postgres://u:p@localhost/test", "APP_ENV": "test"})], set(), set())  # devskills:allow-secret fake fixture credential for preflight tests
        self.assertFalse(decision.blocked)

    def test_parse_dotenv_and_compose_services(self):
        parsed = parse_dotenv("# c\nexport A=1\nB=\"two words\"\nC='x' \nD=value # trailing\n")
        self.assertEqual(parsed, {"A": "1", "B": "two words", "C": "x", "D": "value"})
        repo = make_temp_dir(self)
        write(repo, "docker-compose.yml", "services:\n  db:\n    image: postgres:16\n  cache:\n    image: redis:7\nvolumes:\n  data: {}\n")
        self.assertEqual(compose_service_names(repo), {"db", "cache"})

    def test_cli_blocks_and_requires_reason_for_ignored_files(self):
        repo = make_temp_dir(self)
        write(repo, ".env", "DATABASE_URL=postgres://u:p@prod-db.example.com/app\n")  # devskills:allow-secret fake fixture credential for preflight tests
        blocked = run_cli("preflight", "--repo", str(repo))
        self.assertEqual(blocked.returncode, 4, blocked.stdout)
        missing_reason = run_cli("preflight", "--repo", str(repo), "--dotenv-not-loaded", ".env")
        self.assertEqual(missing_reason.returncode, 2)
        allowed = run_cli("preflight", "--repo", str(repo), "--dotenv-not-loaded", ".env", "--reason", "tests use .env.testing only")
        self.assertIn(allowed.returncode, (0,), allowed.stdout)


if __name__ == "__main__":
    unittest.main()
