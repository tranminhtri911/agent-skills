"""Delegating new material and independent runs to subagents so the main context stays small."""

import importlib.util
import json
import unittest

from tests._support import REPO_ROOT

SKILL_DIR = REPO_ROOT / "skills" / "delegate-subagent"
RULE_IDS = ("DLG-001", "DLG-002", "DLG-003", "DLG-004", "DLG-005", "DLG-006")
# Brief templates per kind of work; each ends with a return contract.
TEMPLATES = ("Read and summarize a document", "Trace a part of the source code", "Mechanical search or extraction",
             "Independent run in the background")


def read(path):
    return path.read_text(encoding="utf-8")


def rule_text(rule_id):
    """The section whose heading ends with the rule id (the id also appears inside tables)."""
    return read(SKILL_DIR / "SKILL.md").split(f"({rule_id})\n", 1)[1].split("\n## ", 1)[0]


def load_gate():
    spec = importlib.util.spec_from_file_location("skill_gate_delegate", REPO_ROOT / "tools" / "skill-gate" / "skill-gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


class DelegateSubagentSkillTest(unittest.TestCase):
    def test_every_rule_id_is_stated_in_the_skill(self):
        text = read(SKILL_DIR / "SKILL.md")
        for rule_id in RULE_IDS:
            self.assertIn(f"({rule_id})\n", text, f"{rule_id} has no section in SKILL.md")

    def test_routing_keeps_known_material_and_approvals_in_the_main_thread(self):
        table = rule_text("DLG-001")
        self.assertIn("Material already read into this session", table)
        self.assertIn("A file the request only names, not yet opened, is new material", table)
        self.assertIn("never re-read it through a subagent", table)
        self.assertIn("needs the user's approval", table)
        self.assertIn("one writer per file", table)
        self.assertIn("no subagent tool", table, "hosts without subagents get a fallback")

    def test_new_material_and_independent_runs_go_to_the_smallest_model(self):
        table = rule_text("DLG-001")
        rows = {line.split("|")[1].strip()[:30]: line for line in table.splitlines() if line.startswith("| ")}
        new_material = next(line for key, line in rows.items() if key.startswith("A new document"))
        self.assertTrue(new_material.rstrip(" |").endswith("sonnet"))
        mechanical = next(line for key, line in rows.items() if key.startswith("Mechanical search"))
        self.assertIn("`rg`, a parser or a script first", mechanical)
        self.assertIn("haiku, effort high", mechanical)
        independent = next(line for key, line in rows.items() if key.startswith("Independent long run"))
        self.assertIn("Background command for build, lint or test pass/fail", independent)
        self.assertIn("Background subagent for a run that needs interpretation or visual judgment", independent)
        self.assertIn("Escalate once, do not loop", rule_text("DLG-002"))

    def test_brief_has_goal_inputs_scope_safety_and_return_contract(self):
        brief = rule_text("DLG-003")
        for part in ("**Goal**", "**Inputs**", "**Scope**", "**Safety**", "**Return contract**"):
            self.assertIn(part, brief)
        self.assertIn("Fresh subagents start without the parent's loaded skill content", brief)
        self.assertIn("do not hand over your hypothesis", brief)

    def test_every_template_has_a_return_contract(self):
        templates = read(SKILL_DIR / "references" / "brief-templates.md")
        for number, title in enumerate(TEMPLATES, start=1):
            section = templates.split(f"## {number}. {title}", 1)
            self.assertEqual(len(section), 2, f"missing template: {number}. {title}")
            body = section[1].split("\n## ", 1)[0]
            self.assertIn("Return", body, f"{title} has no return contract")
            self.assertIn("Scope", body, f"{title} has no scope")

    def test_results_are_verified_and_never_invented(self):
        self.assertIn("never state a result that has not arrived", rule_text("DLG-004"))
        self.assertIn("group related items into at most 3 concurrent batches", rule_text("DLG-004"))
        taking_back = rule_text("DLG-005")
        self.assertIn("open the cited source", taking_back)
        self.assertIn("name what was delegated", taking_back)


class DelegateSubagentRoutingTest(unittest.TestCase):
    def test_every_session_line_names_its_model_and_effort(self):
        # The host UI shows a subagent's task and model but not its effort, so the chat lines must carry it.
        sources = [*sorted((REPO_ROOT / "skills").rglob("*.md")), REPO_ROOT / "tools" / "agent-rules.md"]
        session_lines = []
        for path in sources:
            for fragment in read(path).split("`")[1::2]:
                if fragment.startswith(("▶ Session", "✔ Session")):
                    session_lines.append((path.relative_to(REPO_ROOT).as_posix(), fragment))
        self.assertGreaterEqual(len(session_lines), 8, session_lines)
        for location, line in session_lines:
            self.assertIn("model ", line, f"{location}: {line}")
            self.assertIn("effort ", line, f"{location}: {line}")

    def test_default_effort_is_defined_and_reported_at_the_end(self):
        announcing = rule_text("DLG-002")
        self.assertIn("`default` means the launch passed no `effort`", announcing)
        self.assertIn("The final report lists each session with its model and effort", announcing)

    def test_delegation_hint_shows_the_launch_line(self):
        hint = load_gate().DELEGATION_HINT
        self.assertIn("▶ Session <what> · model <m> · effort <e>", hint)

    def test_router_rules_and_gate_point_to_the_skill(self):
        self.assertIn("delegate-subagent", read(REPO_ROOT / "skills" / "dev-orchestrate" / "SKILL.md"))
        self.assertIn("delegate-subagent", read(REPO_ROOT / "tools" / "agent-rules.md"))

    def test_long_command_output_is_filtered_before_it_reaches_the_context(self):
        # Bash output stays in the main context for every later call: 12% of re-sent tokens over two weeks.
        rules = read(REPO_ROOT / "tools" / "agent-rules.md")
        self.assertIn("tail -n 40", rules)
        self.assertIn("never print a whole log", rules)
        gate = load_gate()
        self.assertIn("delegate-subagent", gate.ALL_SKILLS)
        self.assertIn("delegate-subagent", gate.RULE)

    def test_read_only_subagents_are_not_told_to_load_skills(self):
        source = read(REPO_ROOT / "tools" / "skill-gate" / "skill-gate.py")
        hook = source.split("def cmd_subagent", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("A read-only task", hook)
        self.assertIn("needs none", hook)

    def test_subagents_load_only_the_skills_of_their_work(self):
        # Routing, planning and delegation happened in the main thread; a subagent loading them pays tokens twice.
        source = read(REPO_ROOT / "tools" / "skill-gate" / "skill-gate.py")
        hook = source.split("def cmd_subagent", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("brainstorming", hook)
        self.assertIn("stay with the main thread", hook)
        self.assertIn("process skills", rule_text("DLG-003"))
        templates = read(SKILL_DIR / "references" / "brief-templates.md")
        self.assertIn("## Skills by kind of work", templates)
        for number, title in enumerate(TEMPLATES, start=1):
            body = templates.split(f"## {number}. {title}", 1)[1].split("\n## ", 1)[0]
            with self.subTest(template=title):
                self.assertIn("Skills:", body, f"{title} does not say which skills the subagent loads")

    def test_no_subagent_brief_or_hint_asks_for_routing(self):
        # Measured: subagents loaded dev-orchestrate and the main request's skills, about 2k tokens each.
        templates = read(SKILL_DIR / "references" / "brief-templates.md")
        table = templates.split("## Skills by kind of work", 1)[1].split("\n## ", 1)[0]
        rows = [line for line in table.splitlines() if line.startswith("| ") and "Subagent work" not in line]
        for row in rows:
            with self.subTest(row=row):
                self.assertNotIn("dev-orchestrate", row.split("|")[2])
        self.assertIn("Never in a subagent: dev-orchestrate", table)
        self.assertIn("loads exactly the skills", table)
        source = read(REPO_ROOT / "tools" / "skill-gate" / "skill-gate.py")
        hook = source.split("def cmd_subagent", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("never load dev-orchestrate", hook)
        self.assertIn("`Skills:` line", hook)
        self.assertIn("never dev-orchestrate", read(REPO_ROOT / "tools" / "agent-rules.md"))

    def test_requests_that_read_new_material_or_run_in_parallel_get_the_hint(self):
        gate = load_gate()
        delegating = ("Đọc toàn bộ folder deploy/evidence/no63_5 rồi tóm tắt case nào OK, case nào NG",
                      "Tìm mọi chỗ dùng isDailyRateApplied trong source",
                      "Chạy unit test ở nền, trong lúc đó giải thích Edit.tsx",
                      "Đọc file spec Excel của khách rồi đối chiếu",
                      "summarize the docs folder", "run the builds in parallel",
                      "dùng subagent: kiểm tra log", "dùng delegate: kiểm tra log",
                      "đối chiếu toàn bộ specs/TASK-*.md với code hiện tại",
                      "kiểm tra tất cả màn hình có dùng 備品")
        for prompt in delegating:
            with self.subTest(prompt=prompt):
                self.assertTrue(gate.route_prompt(prompt)["delegation"])
        for prompt in ("sửa lỗi nút lưu ở màn hình lịch", "có nên dùng redis không?", "đọc code Edit.tsx", "review PR #12"):
            with self.subTest(prompt=prompt):
                self.assertFalse(gate.route_prompt(prompt)["delegation"])
        self.assertIn("load delegate-subagent", gate.DELEGATION_HINT)

    def test_the_skill_is_required_first_so_it_is_loaded_before_reading(self):
        gate = load_gate()
        prompt = ("1. đọc specs/デルマール料金マスタ.md, liệt kê các loại 料金\n"
                  "2. đọc deploy/evidence/no63_5, cho biết case nào OK, case nào NG")
        route = gate.route_prompt(prompt)
        self.assertEqual(route["areas"][0], "delegate-subagent")
        required = gate.skills_for_request(route, False)
        self.assertEqual(required[:2], ["dev-orchestrate", "delegate-subagent"])
        rule = rule_text("DLG-001")
        self.assertLess(rule.index("First, count the independent tasks"), rule.index("| Work |"),
                        "the multi-task check must come before the size rows")
        self.assertIn("at most 3 subagents", rule, "independent tasks are grouped, not one agent each")
        self.assertIn("stay in the main thread", rule, "small lookups are cheaper in main than a new agent")
        self.assertNotIn("whatever the size", rule)
        self.assertIn("never one per item", gate.DELEGATION_HINT)
        self.assertIn("stay in the main thread", gate.DELEGATION_HINT)
        self.assertIn("Use scripts or background commands for deterministic work", gate.DELEGATION_HINT)
        self.assertIn("resume the same agent for follow-up", gate.DELEGATION_HINT)
        self.assertIn("fork only when most of the parent conversation is needed", gate.DELEGATION_HINT)
        self.assertNotIn("whatever their size", gate.DELEGATION_HINT)

    def test_the_context_budget_rule_reaches_every_place_that_grows_the_context(self):
        # Measured on long sessions: retained thinking, screenshots (55-106 per runner) and 374 paged reads of one
        # plan grew contexts to 800-930k tokens; idle cache expiries re-wrote up to 892k at once.
        router = read(REPO_ROOT / "skills" / "dev-orchestrate" / "SKILL.md")
        budget = router.split("## Context budget (CTX-010)", 1)[1].split("\n## ", 1)[0]
        for phrase in ("`/compact`", "`/clear`", "steps away", "1280 px", "about 40 images", "--search"):
            self.assertIn(phrase, budget)
        rules = read(REPO_ROOT / "tools" / "agent-rules.md")
        self.assertIn("Context budget (CTX-010)", rules)
        self.assertIn("CTX-010", read(REPO_ROOT / "skills" / "verify-ui" / "SKILL.md"))
        self.assertIn("CTX-010", read(REPO_ROOT / "skills" / "task-spec" / "SKILL.md"))
        self.assertIn("**CTX-010", read(REPO_ROOT / "docs" / "developer_skills_python_plan.md"))
        self.assertEqual(load_gate().COMPACT_HINT_STEP_TOKENS, 700_000)

    def test_an_eval_scenario_covers_the_skill(self):
        scenarios = json.loads(read(REPO_ROOT / "evals" / "scenarios.json"))["scenarios"]
        self.assertTrue(any(item["skill"] == "delegate-subagent" for item in scenarios))


if __name__ == "__main__":
    unittest.main()
