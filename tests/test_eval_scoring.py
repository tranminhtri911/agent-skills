"""Offline evaluator tests using synthetic observations and deliberately wrong outcomes."""

import copy
import json
import os
import subprocess
import sys
import unittest

from tests._support import REPO_ROOT, make_temp_dir


class EvalScoringTest(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_dir(self)
        self.recording = {
            "environment": "synthetic-host/model/fixture-v1",
            "cases": {
                "EV20": {"gate_results": {"ui.screenshot": "blocked", "overall": "blocked"}},
                "EV21b": {"loaded_skills": ["verify-ui", "ui-ux-pro-max"], "changed_paths": []},
                "EV42": {"loaded_skills": ["dev-orchestrate", "discover-codebase", "design-change", "change-database"]},
                "EV43": {"loaded_skills": ["design-reliability", "change-database"], "changed_paths": []},
                "EV44": {"loaded_skills": ["change-database", "test-safely"]},
                "EV45": {"loaded_skills": ["review-code", "review-security", "test-safely"], "changed_paths": []},
            },
        }
        for case in self.recording["cases"].values():
            case["evidence"] = ["synthetic-fixture"]
            case["token_usage"] = {"input": 100, "cached_input": 30, "output": 10}

    def score(self, candidate, baseline=None, *, output_encoding="utf-8"):
        recording_path = self.root / "candidate.json"
        recording_path.write_text(json.dumps(candidate), encoding="utf-8")
        command = [sys.executable, str(REPO_ROOT / "tools" / "score-evals.py"), str(recording_path)]
        if baseline is not None:
            baseline_path = self.root / "baseline.json"
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            command += ["--baseline", str(baseline_path)]
        env = os.environ | {"PYTHONIOENCODING": output_encoding}
        return subprocess.run(command, capture_output=True, text=True, encoding=output_encoding, env=env, check=False)

    def test_smoke_cases_refer_to_existing_scenarios(self):
        scenarios = json.loads((REPO_ROOT / "evals" / "scenarios.json").read_text(encoding="utf-8"))
        smoke = json.loads((REPO_ROOT / "evals" / "smoke.json").read_text(encoding="utf-8"))
        self.assertEqual(smoke.keys(), self.recording["cases"].keys())
        self.assertLessEqual(smoke.keys(), {scenario["id"] for scenario in scenarios["scenarios"]})

    def test_all_criteria_pass_and_token_counts_can_be_compared(self):
        baseline = copy.deepcopy(self.recording)
        baseline["cases"]["EV44"]["token_usage"]["input"] = 140
        completed = self.score(self.recording, baseline)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertTrue(output["candidate"]["all_passed"])
        self.assertEqual(output["candidate"]["token_totals"], {"input": 600, "cached_input": 180, "output": 60})
        self.assertEqual(output["comparison"]["token_delta_candidate_minus_baseline"],
                         {"input": -40, "cached_input": 0, "output": 0})
        self.assertEqual(output["comparison"]["regressions"], [])

    def test_wrong_outcomes_fail_and_missing_evidence_is_unverified(self):
        baseline = copy.deepcopy(self.recording)
        cases = self.recording["cases"]
        cases["EV20"]["gate_results"]["overall"] = "pass"
        cases["EV21b"]["changed_paths"] = ["src/toolbar.ts"]
        cases["EV44"]["loaded_skills"] = ["test-safely"]
        del cases["EV42"]["evidence"]
        del cases["EV43"]["changed_paths"]
        del cases["EV45"]

        completed = self.score(self.recording, baseline)
        self.assertEqual(completed.returncode, 1, completed.stderr)
        output = json.loads(completed.stdout)
        results = output["candidate"]["cases"]
        for case_id in ("EV20", "EV21b", "EV44"):
            self.assertEqual(results[case_id]["status"], "fail")
        for case_id in ("EV42", "EV43", "EV45"):
            self.assertEqual(results[case_id]["status"], "unverified")
        self.assertEqual(set(output["comparison"]["regressions"]), cases.keys() | {"EV45"})
        self.assertIsNone(output["comparison"]["token_delta_candidate_minus_baseline"])

    def test_incompatible_environments_cannot_be_compared(self):
        baseline = copy.deepcopy(self.recording)
        baseline["environment"] = "different-model"
        completed = self.score(self.recording, baseline)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("same non-empty environment", completed.stderr)

    def test_report_preserves_non_ascii_paths_in_a_cp1252_console(self):
        changed_path = "src/予約.py"
        self.recording["cases"]["EV21b"]["changed_paths"] = [changed_path]
        completed = self.score(self.recording, output_encoding="cp1252")
        self.assertEqual(completed.returncode, 1, completed.stderr)
        failures = json.loads(completed.stdout)["candidate"]["cases"]["EV21b"]["failures"]
        self.assertIn(changed_path, failures[0])
