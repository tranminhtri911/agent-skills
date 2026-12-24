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


def implementation_guidance() -> str:
    return read(SKILLS / "task-spec" / "references" / "implement-from-plan.md")


class SpecImplementationSessionsTest(unittest.TestCase):
    def test_the_split_is_conditional_on_an_observable_size(self):
        body = implementation_guidance()
        self.assertIn("4 or more open sub tasks", body)
        self.assertIn("more than 8 h", body)
        self.assertIn("main thread", body, "small specs stay in the main thread")
        self.assertIn("no subagent tool", body, "hosts without subagents get a fallback")

    def test_one_fresh_session_per_group_in_dependency_order(self):
        body = implementation_guidance()
        self.assertIn("one fresh subagent per session group", body)
        self.assertIn("depends_on", body)
        self.assertIn("one after another", body)
        self.assertIn("Decisions so far", body, "decisions of earlier sub tasks travel in the brief")

    def test_small_sub_tasks_are_grouped_and_risky_or_large_ones_run_alone(self):
        body = implementation_guidance()
        self.assertIn("4–8 h", body, "a group is sized so session start-up does not outweigh the work")
        self.assertIn("share Files", body)
        self.assertIn("R2/R3 or of 4 h or more runs in its own session", body)

    def test_model_follows_risk_and_never_exceeds_the_main_model(self):
        body = implementation_guidance()
        for model in ("haiku", "sonnet", "main model"):
            self.assertIn(model, body)
        self.assertIn("never above the session's own model", body)
        self.assertIn("highest risk", body, "a group runs on the model of its riskiest sub task")

    def test_the_main_thread_reviews_each_result_before_the_next(self):
        body = implementation_guidance()
        self.assertIn("## Verify", body)
        self.assertIn("status: done", body)

    def test_review_depth_follows_risk_to_keep_the_main_context_small(self):
        body = implementation_guidance()
        self.assertIn("git diff --stat", body, "R0/R1 sessions are reviewed by stat and test results")
        self.assertIn("full diff", body, "R2/R3 sessions are read in full")

    def test_an_incomplete_group_reruns_only_its_unfinished_sub_tasks(self):
        body = implementation_guidance()
        self.assertIn("unfinished sub tasks", body)

    def test_independent_groups_may_run_in_parallel_with_a_cap(self):
        body = implementation_guidance()
        self.assertIn("up to 3 at the same time", body)
        self.assertIn("share no file", body)

    def test_each_session_is_announced_with_its_model(self):
        body = implementation_guidance()
        self.assertIn("▶ Session", body)
        self.assertIn("model selection", section("task-spec", "(SPEC-011)"))

    def test_rules_list_and_router_name_the_rule(self):
        self.assertIn("Rules (SPEC-001…SPEC-012)", read(SKILLS / "task-spec" / "SKILL.md"))
        self.assertIn("SPEC-011", read(SKILLS / "dev-orchestrate" / "SKILL.md"))


class PlanOnSessionModelTest(unittest.TestCase):
    """Writing a plan or spec is design work: every step of it runs on the session's own model."""

    def test_every_planning_step_runs_on_the_session_model(self):
        body = section("task-spec", "(SPEC-012)")
        self.assertIn("session's own model", body)
        for step in ("require.md", "current_flow", "sub task", "checklist", "translation"):
            self.assertIn(step, body)

    def test_a_planning_subagent_inherits_the_session_model(self):
        body = section("task-spec", "(SPEC-012)")
        self.assertIn("without a `model` override", body)
        self.assertIn("never haiku or sonnet", body)
        self.assertIn("main thread", body, "design decisions stay in the main thread")

    def test_several_specs_are_grouped_into_few_subagents(self):
        body = section("task-spec", "(SPEC-012)")
        self.assertIn("at most 3 subagents", body)
        self.assertNotIn("a subagent may write one spec", body)

    def test_launches_are_announced_with_the_session_model(self):
        body = section("task-spec", "(SPEC-012)")
        self.assertIn("▶ Session", body)
        self.assertIn("model main", body)

    def test_the_old_hand_off_to_a_smaller_model_is_gone(self):
        text = read(SKILLS / "task-spec" / "SKILL.md")
        self.assertNotIn("give it to a smaller model", text)
        self.assertIn("session's own model", rule_line("task-spec", "SPEC-012"))

    def test_delegation_router_and_agent_rules_name_the_exception(self):
        model_rule = read(SKILLS / "delegate-subagent" / "SKILL.md").split("(DLG-002)\n", 1)[1].split("\n## ", 1)[0]
        main_line = next(line for line in model_rule.splitlines() if line.startswith("- **main model**"))
        self.assertIn("SPEC-012", main_line)
        self.assertIn("SPEC-012", read(SKILLS / "dev-orchestrate" / "SKILL.md"))
        self.assertIn("SPEC-012", read(REPO_ROOT / "tools" / "agent-rules.md"))

    def test_eval_scenario_covers_plans_on_the_session_model(self):
        scenarios = json.loads(read(REPO_ROOT / "evals" / "scenarios.json"))["scenarios"]
        self.assertIn("SPEC-012", " ".join(item["expect"] for item in scenarios))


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


class E2EOnePassJudgingTest(unittest.TestCase):
    """Fewer calls, same evidence: a case is judged in one pass and a batch runs in the lean e2e-runner agent."""

    runner = SKILLS / "e2e-evidence" / "agents" / "e2e-runner.md"

    def test_a_case_is_judged_in_one_message_without_dropping_checks(self):
        rule = section("e2e-evidence", "(E2E-019)")
        self.assertIn("one message", rule)
        self.assertIn("Judge each image as E2E-005 says", rule)
        self.assertIn("nothing is cropped or skipped", rule)
        verify = read(SKILLS / "e2e-evidence" / "references" / "step-evidence.md")
        self.assertIn("in one message", verify)

    def test_batches_launch_the_runner_agent_with_a_fallback(self):
        body = section("e2e-evidence", "(E2E-016)")
        self.assertIn("`subagent_type: e2e-runner`", body)
        self.assertIn("`Skills: none`", body)
        self.assertIn("general-purpose runner loads e2e-evidence", body)

    def test_the_runner_agent_keeps_the_accuracy_rules(self):
        text = read(self.runner)
        self.assertIn("name: e2e-runner", text)
        tools = next(line for line in text.splitlines() if line.startswith("tools:"))
        self.assertNotIn("mcp__", tools, "no MCP tools: their listing is re-sent every call")
        self.assertIn("Skill", tools, "the project's suite runs through test-safely")
        for needed in ("never crop an image, never open `raw/`", "every amount recomputed by you",
                       "no screenshot means no evidence, never a pass", "NG, even when the app raised no error",
                       "approval quoted in the brief", "never read `.env`", "do not run `DS evidence report`",
                       "`[<case-id>] stopped <ISO UTC> · <duration> ·", "secrets as `***`"):
            self.assertIn(needed, text)


class E2EOutputLogTest(unittest.TestCase):
    def test_every_action_goes_to_output_log_one_block_per_case(self):
        rule = section("e2e-evidence", "## Action log per case (E2E-017)")
        self.assertIn("`<task>/output.log`", rule)
        self.assertIn("One block per case run", rule)
        self.assertIn("Secrets are masked", rule)

    def test_the_block_format_has_start_end_and_stop_lines(self):
        body = section("e2e-evidence", "## Action log per case (E2E-017)")
        self.assertIn("No second log", body)
        self.assertIn("start line and an end line", body)
        self.assertIn("A rerun appends a new case block", body)
        self.assertIn("(references/output-log.md)", body)
        example = read(SKILLS / "e2e-evidence" / "references" / "output-log.md")
        for line in ("==== setup start", "==== setup end", "==== run 4 start", "==== run 4 end",
                     "[no75_1_stg-TC01] start", "[no75_1_stg-TC01] end OK", "  Step 01 start", "  Step 01 end",
                     "  Judge ", "Observed :", '"password":"***"', "] stopped "):
            self.assertIn(line, example)
        runner = read(SKILLS / "e2e-evidence" / "agents" / "e2e-runner.md")
        self.assertIn("`references/output-log.md`", runner, "the runner does not load SKILL.md, so it needs the file itself")
        self.assertNotIn("SKILL.md E2E-017", runner)

    def test_runners_and_scripts_write_the_log(self):
        self.assertIn("case blocks to `output.log` (E2E-017)", section("e2e-evidence", "(E2E-016)"))
        capture = read(SKILLS / "e2e-evidence" / "references" / "run-and-capture.md")
        for helper in ("const log = (kind, detail)", "const stepStart", "const stepEnd", "page.on('response'"):
            self.assertIn(helper, capture)
        self.assertIn("in the E2E-017 shape", capture)

    def test_the_model_and_the_report_use_the_whole_framed_image_in_output(self):
        rule = section("e2e-evidence", "## One framed image per step (E2E-018)")
        self.assertIn("`<case>/output/`", rule)
        self.assertIn("never cropped or resized", rule)
        self.assertIn("never `raw/`", rule)
        self.assertIn("DS evidence prepare", rule)
        self.assertNotIn("1280", read(SKILLS / "e2e-evidence" / "SKILL.md"), "no resized copy any more")
        self.assertIn("E2E evidence: the framed `output/` image", read(SKILLS / "dev-orchestrate" / "SKILL.md"))
        self.assertIn("Rules (E2E-001…E2E-019)", read(SKILLS / "e2e-evidence" / "SKILL.md"))

    def test_every_rule_id_is_stated_in_a_section_or_in_the_list(self):
        for skill, prefix, last in (("e2e-evidence", "E2E", 19), ("task-spec", "SPEC", 12)):
            text = read(SKILLS / skill / "SKILL.md")
            for number in range(1, last + 1):
                rule_id = f"{prefix}-{number:03d}"
                with self.subTest(rule=rule_id):
                    self.assertRegex(text, rf"\([^()\n]*{rule_id}[^()\n]*\)|\n- {rule_id} ")

    def test_every_screenshot_is_the_whole_screen_and_is_never_cropped(self):
        """Not only E2E evidence: a crop hides what surrounds the value, so no rule may ask for one."""
        budget = read(SKILLS / "dev-orchestrate" / "SKILL.md").split("## Context budget (CTX-010)", 1)[1].split("\n## ", 1)[0]
        plan = read(REPO_ROOT / "docs" / "developer_skills_python_plan.md")
        plan_rule = next(line for line in plan.splitlines() if line.startswith("- **CTX-010"))
        for text in (budget, read(REPO_ROOT / "tools" / "agent-rules.md"), plan_rule, read(SKILLS / "verify-ui" / "SKILL.md")):
            self.assertIn("whole screen", text)
            self.assertIn("never cropped or resized", text)
            self.assertNotIn("1280 px", text)
        self.assertNotIn("Capture the element or region", read(SKILLS / "verify-ui" / "SKILL.md"))
        self.assertNotIn("Capture viewport/element", plan)
        for reference in sorted((SKILLS / "e2e-evidence" / "references").glob("*.md")):
            self.assertNotIn("capture the element", read(reference).lower(), reference.name)

    def test_eval_scenario_covers_the_output_log(self):
        scenarios = json.loads(read(REPO_ROOT / "evals" / "scenarios.json"))["scenarios"]
        self.assertIn("E2E-017", " ".join(item["expect"] for item in scenarios))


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

    def test_code_edits_pick_the_model_by_risk_and_the_main_thread_reviews_the_diff(self):
        # The user's choice (12/2026): R0/R1 edits with a complete brief run on haiku/sonnet; R2/R3 and unclear work
        # stay on the session's model; quality is kept by the main thread's diff review on the session's model.
        text = read(SKILLS / "delegate-subagent" / "SKILL.md")
        table = text.split("(DLG-001)\n", 1)[1].split("\n## ", 1)[0]
        code_row = next(line for line in table.splitlines() if line.startswith("| Code edits"))
        self.assertIn("R1 sonnet with a complete brief", code_row)
        self.assertIn("session's own model", code_row)
        self.assertIn("without a `model` override", code_row)
        model_rule = text.split("(DLG-002)\n", 1)[1].split("\n## ", 1)[0]
        code_line = next(line for line in model_rule.splitlines() if line.startswith("- **Code edits**"))
        for phrase in ("R0 mechanical → haiku", "R1 local logic → sonnet, only with a complete brief", "R2/R3",
                       "never above the session's model", "`SUBAGENT DIFF`", "SPEC-011"):
            self.assertIn(phrase, code_line)
        rules = read(REPO_ROOT / "tools" / "agent-rules.md")
        self.assertIn("Code edits by risk", rules)
        self.assertIn("SPEC-011", rules)

    def test_main_model_means_no_model_override(self):
        """`main model` is inherited, never named: naming `opus` on a Sonnet session would exceed the user's choice."""
        model_rule = read(SKILLS / "delegate-subagent" / "SKILL.md").split("(DLG-002)\n", 1)[1].split("\n## ", 1)[0]
        main_line = next(line for line in model_rule.splitlines() if line.startswith("- **main model**"))
        self.assertIn("never a model name", main_line)
        r2_line = next(line for line in implementation_guidance().splitlines() if line.startswith("- R2/R3"))
        self.assertIn("no `model` override", r2_line)
        e2e_model = next(line for line in section("e2e-evidence", "(E2E-016)").splitlines() if line.startswith("- **Model**"))
        self.assertIn("no `model` override", e2e_model)

    def test_the_tracker_rule_does_not_contradict_haiku_sessions(self):
        brief = read(SKILLS / "e2e-evidence" / "references" / "run-and-capture.md").split("## 6.", 1)[1]
        self.assertNotIn("never matches or exceeds", brief)

    def test_the_tracker_is_a_haiku_fallback_for_direct_updates(self):
        brief = read(SKILLS / "e2e-evidence" / "references" / "run-and-capture.md").split("## 6.", 1)[1]
        self.assertIn("If the runner cannot relay updates", brief)
        self.assertIn('model: "haiku"', brief)
        self.assertNotIn('model: "sonnet"', brief)


class SessionSplitEvalTest(unittest.TestCase):
    def test_eval_scenarios_cover_both_splits(self):
        scenarios = json.loads(read(REPO_ROOT / "evals" / "scenarios.json"))["scenarios"]
        expectations = " ".join(item["expect"] for item in scenarios)
        self.assertIn("SPEC-011", expectations)
        self.assertIn("E2E-016", expectations)


if __name__ == "__main__":
    unittest.main()
