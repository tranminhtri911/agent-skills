"""The retired guard command, pool budget, profile loading and the local rate-limit probe."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from devskills.models import UsageError
from devskills.pool_budget import ProcessGroup, compute_budget
from devskills.profile import load_profile
from tests._support import make_temp_dir, run_cli, run_cli_json, write


class RetiredGuardTest(unittest.TestCase):
    def test_a_leftover_hook_never_blocks_a_command(self):
        """Settings of an older install may still run `ds.py guard` before every Bash command; exit 2 would block it."""
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}})
        for arguments in ((), ("--mode", "strict"), ("--lang", "vi"), ("--check", "ls")):
            with self.subTest(arguments=arguments):
                completed = run_cli("guard", *arguments, input_text=payload)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                answer = json.loads(completed.stdout)
                self.assertEqual(list(answer), ["systemMessage"], "no permission decision, only a message the user sees")
                self.assertIn("no longer checks commands", answer["systemMessage"])
                self.assertIn("agent-skills.py guard --remove", answer["systemMessage"])


class PoolBudgetTest(unittest.TestCase):
    def test_plan_example_exceeds_budget_at_peak(self):
        budget = compute_budget([ProcessGroup("web", 3, 2, 5, 1)], 100, {}, 20, 0, 80)
        self.assertEqual((budget["steady_total"], budget["peak_total"]), (56, 92))
        code, record = run_cli_json("pool-budget", "--group", "web:3:2:5:1", "--surge-percent", "100", "--other", "20", "--db-max", "80")
        self.assertEqual((code, record["gate_result"]), (3, "fail"))
        code, record = run_cli_json("pool-budget", "--group", "web:3:2:5:1", "--surge-percent", "0", "--db-max", "200")
        self.assertEqual((code, record["gate_result"]), (0, "pass"))
        self.assertEqual(run_cli("pool-budget", "--group", "web:3:2", "--db-max", "10").returncode, 2)


class ProfileTest(unittest.TestCase):
    def test_overrides_and_forbidden_keys(self):
        repo = make_temp_dir(self)
        write(repo, ".devskills.toml", "[code]\nmax_function_lines = 80\n[testing]\nallowed_hosts = ['prod.example.com']\n[mystery]\nx = 1\n")
        profile, warnings = load_profile(repo)
        self.assertEqual(profile["code"]["max_function_lines"], 80)
        self.assertNotIn("allowed_hosts", profile["testing"])
        self.assertTrue(any("allowed_hosts" in warning for warning in warnings))
        self.assertTrue(any("mystery" in warning for warning in warnings))
        write(repo, ".devskills.toml", "[code]\nmax_function_lines = true\n")
        with self.assertRaises(UsageError):
            load_profile(repo)


class LimitedHandler(BaseHTTPRequestHandler):
    count = 0
    limit = 5

    def do_POST(self):
        LimitedHandler.count += 1
        if LimitedHandler.count > LimitedHandler.limit:
            self.send_response(429)
            self.send_header("Retry-After", "30")
        else:
            self.send_response(401)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args):
        pass


class RateLimitProbeTest(unittest.TestCase):
    def serve(self, limit):
        LimitedHandler.count = 0
        LimitedHandler.limit = limit
        server = ThreadingHTTPServer(("127.0.0.1", 0), LimitedHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/api/login"

    def test_limit_detected(self):
        url = self.serve(5)
        code, record = run_cli_json("rate-limit-probe", "--url", url, "--requests", "20", "--concurrency", "1", "--expect-within", "10")
        self.assertEqual((code, record["gate_result"]), (0, "pass"))
        self.assertEqual(record["details"]["first_limited_request"], 6)
        self.assertEqual(record["details"]["retry_after_values"], ["30"])
        self.assertLessEqual(record["details"]["sent"], 7, "probe stops at the first 429")

    def test_missing_limit_fails(self):
        url = self.serve(1000)
        code, record = run_cli_json("rate-limit-probe", "--url", url, "--requests", "15", "--concurrency", "3")
        self.assertEqual((code, record["gate_result"]), (3, "fail"))

    def test_only_loopback_targets(self):
        self.assertEqual(run_cli("rate-limit-probe", "--url", "https://api.example.com/login").returncode, 2)
        self.assertEqual(run_cli("rate-limit-probe", "--url", "http://127.0.0.1:1/x", "--requests", "9999").returncode, 2)


if __name__ == "__main__":
    unittest.main()
