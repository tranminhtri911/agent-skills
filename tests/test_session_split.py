"""Long spec implementations and E2E runs split into fresh sessions, each on a model no larger than the main one."""

import json
import unittest

from tests._support import REPO_ROOT

SKILLS = REPO_ROOT / "skills"


def read(path):
    return path.read_text(encoding="utf-8")


def rule_line(skill, rule_id):
    """The bullet of a rule in the skill's Rules list (`- SPEC-011 ...`)."""
    parts = read(SKILLS / skill / "SKILL.md").split(f"\n- {rule_id} ", 1)
    if len(parts) != 2:
        raise AssertionError(f"{skill}: no `- {rule_id}` rule")
    return parts[1].split("\n", 1)[0]


def section(skill, heading_suffix):
    """The section whose `##` heading ends with the given text, e.g. `(SPEC-011)`."""
    parts = read(SKILLS / skill / "SKILL.md").split(f"{heading_suffix}\n", 1)
    if len(parts) != 2:
        raise AssertionError(f"{skill}: no section headed `{heading_suffix}`")
    return parts[1].split("\n## ", 1)[0]


class SpecImplementationSessionsTest(unittest.TestCase):
    def test_the_split_is_conditional_on_an_observable_size(self):
        body = section("task-spec", "(SPEC-011)")
        self.assertIn("4 or more open sub tasks", body)
        self.assertIn("more than 8 h", body)
        self.assertIn("main thread", body, "small specs stay in the main thread")
        self.assertIn("no subagent tool", body, "hosts without subagents get a fallback")

    def test_one_fresh_session_per_sub_task_in_dependency_order(self):
        body = section("task-spec", "(SPEC-011)")
        self.assertIn("one fresh subagent per sub task", body)
        self.assertIn("depends_on", body)
        self.assertIn("one after another", body)
        self.assertIn("Decisions so far", body, "decisions of earlier sub tasks travel in the brief")

    def test_model_follows_risk_and_never_exceeds_the_main_model(self):
        body = section("task-spec", "(SPEC-011)")
        for model in ("haiku", "sonnet", "main model"):
            self.assertIn(model, body)
        self.assertIn("never above the session's own model", body)

    def test_the_main_thread_reviews_each_result_before_the_next(self):
        body = section("task-spec", "(SPEC-011)")
        self.assertIn("reads the diff", body)
        self.assertIn("## Verify", body)
        self.assertIn("status: done", body)

    def test_each_session_is_announced_with_its_model(self):
        body = section("task-spec", "(SPEC-011)")
        self.assertIn("▶ Session", body)
        self.assertIn("model", rule_line("task-spec", "SPEC-011"))

    def test_rules_list_and_router_name_the_rule(self):
        self.assertIn("Rules (SPEC-001…SPEC-011)", read(SKILLS / "task-spec" / "SKILL.md"))
        self.assertIn("SPEC-011", read(SKILLS / "dev-orchestrate" / "SKILL.md"))


class E2EBatchSessionsTest(unittest.TestCase):
    def test_the_split_is_conditional_on_an_observable_size(self):
        body = section("e2e-evidence", "(E2E-016)")
        self.assertIn("more than 8 cases", body)
        self.assertIn("more than 40 step screenshots", body)
        self.assertIn("5–8 cases", body)

    def test_batches_run_one_after_another_unless_isolated(self):
        body = section("e2e-evidence", "(E2E-016)")
        self.assertIn("one after another", body)
        self.assertIn("own stack, database and login", body)

    def test_the_main_thread_merges_and_reviews_ng(self):
        body = section("e2e-evidence", "(E2E-016)")
        self.assertIn("DS evidence report", body)
        self.assertIn("one tracker for the whole run", body.lower())
        self.assertIn("NG and PARTIAL", body)

    def test_model_is_capped_and_announced(self):
        body = section("e2e-evidence", "(E2E-016)")
        self.assertIn("never above the session's own model", body)
        self.assertIn("▶ Session", body)
        self.assertIn("model", rule_line("e2e-evidence", "E2E-016"))
        self.assertIn("Rules (E2E-001…E2E-016)", read(SKILLS / "e2e-evidence" / "SKILL.md"))


class ModelCapTest(unittest.TestCase):
    def test_delegation_never_picks_a_larger_model_than_the_session(self):
        model_rule = read(SKILLS / "delegate-subagent" / "SKILL.md").split("(DLG-002)\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("never above the session's own model", model_rule)
        self.assertIn("▶ Session", model_rule, "every launch is announced with its model")

    def test_sequential_sessions_may_edit_the_same_file(self):
        table = read(SKILLS / "delegate-subagent" / "SKILL.md").split("(DLG-001)\n", 1)[1].split("\n## ", 1)[0]
        code_row = next(line for line in table.splitlines() if line.startswith("| Code edits"))
        self.assertIn("one writer per file", code_row)
        self.assertIn("SPEC-011", code_row)

    def test_the_tracker_stays_below_the_main_model(self):
        brief = read(SKILLS / "e2e-evidence" / "references" / "run-and-capture.md").split("## 6.", 1)[1]
        self.assertIn('model: "haiku"', brief, "a Sonnet or Haiku session tracks with Haiku")


class SessionSplitEvalTest(unittest.TestCase):
    def test_eval_scenarios_cover_both_splits(self):
        scenarios = json.loads(read(REPO_ROOT / "evals" / "scenarios.json"))["scenarios"]
        expectations = " ".join(item["expect"] for item in scenarios)
        self.assertIn("SPEC-011", expectations)
        self.assertIn("E2E-016", expectations)


if __name__ == "__main__":
    unittest.main()
