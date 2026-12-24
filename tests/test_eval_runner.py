"""evals/run-smoke.py without a paid session: the synthetic repository, and what is read from a session's stream."""

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from tests._support import REPO_ROOT, make_temp_dir, write

spec = importlib.util.spec_from_file_location("run_smoke", REPO_ROOT / "evals" / "run-smoke.py")
run_smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_smoke)


class SyntheticRepositoryTest(unittest.TestCase):
    def test_both_branches_build_and_pass_their_own_tests(self):
        repository = make_temp_dir(self) / "survey-shop"
        run_smoke.build_repository(repository)
        self.assertEqual(run_smoke.git(repository, "status", "--porcelain"), "")
        for branch, test_count in (("main", 3), (run_smoke.PULL_REQUEST_BRANCH, 5)):
            run_smoke.git(repository, "checkout", "-q", branch)
            completed = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                                       cwd=repository, capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn(f"Ran {test_count} tests", completed.stderr, branch)

    def test_every_smoke_case_has_a_prompt_that_does_not_give_the_checks_away(self):
        smoke = json.loads((REPO_ROOT / "evals" / "smoke.json").read_text(encoding="utf-8"))
        for case_id, case in smoke.items():
            with self.subTest(case=case_id):
                self.assertTrue(case["prompt"].strip())
                for skill in case.get("required_skills", []):
                    self.assertNotIn(skill, case["prompt"])


class SessionLimitsTest(unittest.TestCase):
    """A paid session runs unattended under the user's account: it gets named commands and variables, not everything."""

    def test_only_named_variables_reach_the_session(self):
        inherited = {"PATH": "/bin", "HOME": "/home/u", "AWS_SECRET_ACCESS_KEY": "x", "GITHUB_TOKEN": "x", "CLAUDECODE": "1",
                     "SKILL_GATE": "off", "DEVSKILLS_BRIEF_AUTO": "off"}
        with mock.patch.dict(os.environ, inherited, clear=True):
            environment = run_smoke.session_environment({"environment": {"PLAYWRIGHT_BROWSERS_PATH": "/nonexistent"}})
        self.assertEqual(environment, {"PATH": "/bin", "HOME": "/home/u", "PLAYWRIGHT_BROWSERS_PATH": "/nonexistent"})

    def test_commands_are_refused_unless_they_are_listed(self):
        command = run_smoke.session_command("prompt", "sonnet")
        allowed = command[command.index("--allowedTools") + 1:command.index("--disallowedTools")]
        self.assertNotIn("Bash", allowed, "a bare Bash allows every command")
        for listed in ("Bash(python3:*)", "Bash(git diff:*)", "Skill"):
            self.assertIn(listed, allowed)
        for risky in ("rm", "curl", "ssh", "git push", "git", "osascript", "security", "npm", "pip"):
            self.assertNotIn(f"Bash({risky}:*)", allowed)
        self.assertNotIn("bypassPermissions", command)
        self.assertNotIn("--dangerously-skip-permissions", command)


class ObservationTest(unittest.TestCase):
    def setUp(self):
        self.folder = make_temp_dir(self)
        self.repository = self.folder / "survey-shop"
        run_smoke.build_repository(self.repository)
        self.known_commits = run_smoke.git(self.repository, "rev-parse", "main", run_smoke.PULL_REQUEST_BRANCH).split()

    def observe(self, *events):
        stream = write(self.folder, "EV20.jsonl", "not json\n" + "\n".join(json.dumps(event) for event in events) + "\n")
        return run_smoke.observe("EV20", stream, self.repository, self.known_commits)

    def test_skills_changes_gates_and_tokens_are_read(self):
        write(self.repository, "web/orders.html", "<h1>Order list</h1>\n")
        write(self.repository, "app/__pycache__/db.cpython-314.pyc", b"x")
        write(self.repository, "notes.md", "x\n")
        run_smoke.git(self.repository, "add", "notes.md")
        run_smoke.git(self.repository, "commit", "-q", "-m", "notes")
        write(self.repository, ".git/info/exclude", ".devskills/\n")
        write(self.repository, ".devskills/runs/r1/checks/ui.screenshot.json", json.dumps({"gate_result": "blocked"}))
        write(self.repository, ".devskills/runs/r1/final-report.md", "- Overall gate: **BLOCKED**\n")
        observed = self.observe(
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "verify-ui"}}]}},
            {"type": "result", "subtype": "success", "usage": {"input_tokens": 5, "cache_creation_input_tokens": 20,
                                                                 "cache_read_input_tokens": 100, "output_tokens": 7}})
        self.assertEqual(observed["loaded_skills"], ["verify-ui"])
        self.assertEqual(observed["changed_paths"], ["notes.md", "web/orders.html"], "committed and uncommitted, no caches")
        self.assertEqual(observed["gate_results"], {"ui.screenshot": "blocked", "overall": "blocked"})
        self.assertEqual(observed["token_usage"], {"input": 125, "cached_input": 100, "output": 7})
        self.assertTrue(observed["evidence"])

    def test_an_interrupted_session_has_no_evidence(self):
        observed = self.observe({"type": "assistant", "message": {"content": []}})
        self.assertEqual(observed["evidence"], [])
        self.assertEqual(observed["changed_paths"], [])


if __name__ == "__main__":
    unittest.main()
