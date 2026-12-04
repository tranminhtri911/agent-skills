"""`ds.py spec`: require.md, plan validation (diagrams, nesting, readability), sub tasks, pages with embedded data."""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import unittest

from devskills import flow_diagram, spec
from tests._support import REPO_ROOT, commit_all, init_git_repo, make_temp_dir, run_cli, run_cli_json, write

PLAN = json.loads((REPO_ROOT / "skills/task-spec/assets/plan.example.json").read_text(encoding="utf-8"))
CHECKLIST = (REPO_ROOT / "skills/e2e-evidence/assets/checklist.example.json").read_text(encoding="utf-8")
SUBTASK = (REPO_ROOT / "skills/task-spec/assets/subtask.example.md").read_text(encoding="utf-8")


def block(plan, block_id):
    return next(item for item in plan["blocks"] if item["id"] == block_id)


class PlanValidationTest(unittest.TestCase):
    def test_example_is_valid(self):
        self.assertEqual(spec.validate_plan(PLAN, "demo42"), [])

    def test_cyclic_dependencies_are_rejected(self):
        for first_dependency in ("task01", "task02"):
            with self.subTest(dependency=first_dependency):
                plan = copy.deepcopy(PLAN)
                plan["subtasks"][0]["depends_on"] = [first_dependency]
                problems = "\n".join(spec.validate_plan(plan, "demo42"))
                self.assertIn("subtasks.depends_on: cycle", problems)
                self.assertIn("task01 ->", problems)

    def test_subtask_scope_metadata_is_optional_and_validated_when_present(self):
        plan = copy.deepcopy(PLAN)
        plan["subtasks"][0].pop("risk")
        plan["subtasks"][0].pop("files")
        self.assertEqual(spec.validate_plan(plan, "demo42"), [])
        plan["subtasks"][0].update(risk="R2", files=["src/pricing.py"])
        self.assertEqual(spec.validate_plan(plan, "demo42"), [])
        plan["subtasks"][0].update(risk="unknown", files=["../pricing.py", "/tmp/a", "src/*.py"])
        problems = "\n".join(spec.validate_plan(plan, "demo42"))
        self.assertIn("subtasks[0].risk", problems)
        self.assertIn("subtasks[0].files", problems)

    def test_missing_block_bad_subtask_and_unknown_dependency(self):
        plan = copy.deepcopy(PLAN)
        plan["blocks"] = [item for item in plan["blocks"] if item["id"] != "deploy"]
        plan["subtasks"][0]["id"] = "T1"
        plan["subtasks"][1]["depends_on"] = ["task99"]
        plan["subtasks"][2]["estimate_hours"] = 0
        problems = "\n".join(spec.validate_plan(plan, "demo42"))
        for expected in ("`deploy` is missing", "subtasks[0].id", "subtasks[1].depends_on", "subtasks[2].estimate_hours"):
            self.assertIn(expected, problems)

    def test_flow_blocks_need_a_diagram_and_not_applicable_needs_a_reason(self):
        plan = copy.deepcopy(PLAN)
        del block(plan, "target_flow")["items"][0]["diagram"]
        deploy = block(plan, "deploy")
        deploy.clear()
        deploy.update({"id": "deploy", "not_applicable": "Không có bước riêng: release thường."})
        problems = "\n".join(spec.validate_plan(plan, "demo42"))
        self.assertIn("target_flow: a flow needs at least one diagram", problems)
        self.assertNotIn("deploy", problems)

    def test_nested_items_and_confirm_status(self):
        plan = copy.deepcopy(PLAN)
        block(plan, "changes")["items"][0]["items"][0]["items"] = [{"title": "x", "items": [{"title": "y", "body": "z"}]}]
        block(plan, "confirm")["items"][0]["status"] = "maybe"
        problems = "\n".join(spec.validate_plan(plan, "demo42"))
        self.assertIn("at most 3 levels", problems)
        self.assertIn("status: one of open, answered, n/a", problems)

    def test_bad_diagram_edge(self):
        plan = copy.deepcopy(PLAN)
        block(plan, "current_flow")["items"][0]["diagram"]["edges"].append({"from": "form", "to": "nowhere"})
        self.assertIn("from/to must be node ids", "\n".join(spec.validate_plan(plan, "demo42")))


class ReadabilityTest(unittest.TestCase):
    def test_long_line_and_cell_fail_long_item_warns(self):
        self.assertEqual(spec.readability_findings("- short\n- facts", "x"), [])
        long_line = spec.readability_findings("a" * 230, "x")
        self.assertEqual([(finding.rule_id, finding.severity) for finding in long_line], [("SPEC-LONG-LINE", "high")])
        cell = spec.readability_findings("| a | b |\n|---|---|\n| " + "c" * 150 + " | d |", "x")
        self.assertEqual(cell[0].rule_id, "SPEC-LONG-LINE")
        code = spec.readability_findings("```\n" + "x" * 300 + "\n```", "x")
        self.assertEqual(code, [], "code blocks keep exact long values")
        many = spec.readability_findings("\n".join(f"- line {number}" for number in range(25)), "x")
        self.assertEqual([(finding.rule_id, finding.severity) for finding in many], [("SPEC-ITEM-TOO-LONG", "medium")])


class FlowDiagramTest(unittest.TestCase):
    def test_layers_loop_and_unique_marker(self):
        diagram = {"nodes": [{"id": "a", "label": "Start", "kind": "start"},
                             {"id": "b", "label": "Check?", "kind": "decision"},
                             {"id": "c", "label": "Saved", "kind": "data", "state": "new"}],
                   "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c", "label": "yes"},
                             {"from": "b", "to": "a", "label": "retry"}]}
        self.assertEqual(flow_diagram.validate_diagram(diagram, "d"), [])
        svg = flow_diagram.render_diagram(diagram, "flow")
        self.assertIn('class="edge back"', svg, "an edge to an earlier node is drawn as a loop")
        self.assertIn("polygon", svg, "decisions are drawn as a hexagon")
        self.assertIn("s-new", svg)
        marker = svg.split('marker id="', 1)[1].split('"', 1)[0]
        self.assertIn(f"url(#{marker})", svg)
        self.assertIn("<li><b>Start</b>", svg, "the flow is also given as text")

    def test_labels_in_three_languages_draw_one_text_per_language(self):
        diagram = {"nodes": [{"id": "a", "label": {"vi": "Mở 編集", "en": "Open 編集", "ja": "編集を開く"}, "kind": "start"},
                             {"id": "b", "label": "buildMemo()"}],
                   "edges": [{"from": "a", "to": "b", "label": {"vi": "đổi giờ", "en": "time changed", "ja": "時間変更"}}]}
        self.assertEqual(flow_diagram.validate_diagram(diagram, "d"), [])
        svg = flow_diagram.render_diagram(diagram, "t")
        self.assertIn('<text class="label vi"', svg)
        self.assertIn('<text class="label ja"', svg)
        self.assertIn('<g class="edge-text en">', svg)
        self.assertIn("buildMemo()", svg)
        self.assertIn('<span class="ja">編集を開く</span>', svg, "the text version follows the language too")
        diagram["nodes"][0]["label"] = {"vi": "Mở"}
        self.assertIn("d.nodes[0].label: text or {vi, en, ja}", flow_diagram.validate_diagram(diagram, "d"))

    def test_wrap_counts_wide_characters(self):
        expected = ["案件登録案件登録", "案件登録案件登録", "案件登録"]
        self.assertEqual(flow_diagram.wrap_label("案件登録" * 5, 16), expected)


class SpecCommandTest(unittest.TestCase):
    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        self.task_dir = self.repo / "specs/demo42"
        self.scratch = make_temp_dir(self)
        self.plan_file = self.scratch / "plan.json"
        self.checklist_file = self.scratch / "checklist.json"
        self.plan_file.write_text(json.dumps(PLAN, ensure_ascii=False), encoding="utf-8")
        self.checklist_file.write_text(CHECKLIST, encoding="utf-8")

    def prepare(self, with_all_subtasks: bool = True) -> None:
        self.assertEqual(run_cli("spec", "init", "--task", "demo42", cwd=self.repo).returncode, 0)
        with (self.task_dir / "require.md").open("a", encoding="utf-8") as require:
            require.write("\nKhách hàng: giá cả ngày phải hiện trong memo lịch.\n")
        for subtask in PLAN["subtasks"] if with_all_subtasks else PLAN["subtasks"][:2]:
            write(self.task_dir, f"sub_tasks/{spec.subtask_file_name(subtask)}", SUBTASK)

    def build(self, *extra: str):
        return run_cli_json("spec", "build", "--task", "demo42", *extra, cwd=self.repo)

    def test_init_writes_a_short_template_without_overwriting(self):
        code, payload = run_cli_json("spec", "init", "--task", "demo42", cwd=self.repo)
        self.assertEqual(code, 0)
        self.assertEqual(payload["gate_result"], "warn", "an empty require.md is reported")
        template = (self.task_dir / "require.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(template.splitlines()), 6)
        (self.task_dir / "require.md").write_text("my requirement\n", encoding="utf-8")
        run_cli("spec", "init", "--task", "demo42", cwd=self.repo)
        self.assertEqual((self.task_dir / "require.md").read_text(encoding="utf-8"), "my requirement\n")

    def test_build_writes_pages_without_json_files_and_rebuilds_from_embedded_data(self):
        self.prepare()
        code, payload = self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        self.assertEqual(code, 0, payload)
        self.assertEqual(sorted(path.name for path in self.task_dir.iterdir()),
                         ["checklist.html", "plan.html", "require.md", "sub_tasks"])
        page = (self.task_dir / "plan.html").read_text(encoding="utf-8")
        for marker in ('id="case-overview"', 'id="case-target_flow"', '<svg class="flow"', 'class="node k-decision s-new"',
                       'class="item depth-2"', 'href="sub_tasks/task01_memo-allday-lines.md"', 'class="stat"',
                       'class="pill st-open"', 'href="checklist.html"', 'id="plan-source"', 'data-section-title="12"'):
            self.assertIn(marker, page)
        self.assertLess(page.index('id="case-target_flow"'), page.index('id="case-subtasks"'))
        code, _ = self.build()
        self.assertEqual(code, 0, "a rebuild without --plan/--checklist uses the data embedded in the pages")
        source = run_cli("spec", "source", "--task", "demo42", "--part", "checklist", cwd=self.repo)
        self.assertEqual(json.loads(source.stdout)["cases"][0]["id"], "demo42-TC01")
        plan_out = self.scratch / "again.json"
        run_cli("spec", "source", "--task", "demo42", "--out", str(plan_out), cwd=self.repo)
        self.assertEqual(json.loads(plan_out.read_text(encoding="utf-8")), PLAN)

    def test_cycle_is_rejected_before_writing_html(self):
        self.prepare()
        plan = copy.deepcopy(PLAN)
        plan["subtasks"][0]["depends_on"] = ["task02"]
        self.plan_file.write_text(json.dumps(plan), encoding="utf-8")
        result = run_cli("spec", "build", "--task", "demo42", "--plan", str(self.plan_file),
                         "--checklist", str(self.checklist_file), cwd=self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("subtasks.depends_on: cycle", result.stderr)
        self.assertFalse((self.task_dir / "plan.html").exists())

    def test_build_rejects_completed_subtask_with_open_prerequisite(self):
        self.prepare()
        plan = copy.deepcopy(PLAN)
        plan["subtasks"][1]["status"] = "done"
        self.plan_file.write_text(json.dumps(plan), encoding="utf-8")
        result = run_cli("spec", "build", "--task", "demo42", "--plan", str(self.plan_file),
                         "--checklist", str(self.checklist_file), cwd=self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("task02 is done with open dependencies: task01", result.stderr)
        self.assertFalse((self.task_dir / "plan.html").exists())
        plan["subtasks"][0]["status"] = "done"
        self.assertEqual(spec.validate_plan(plan, "demo42"), [])

    def test_groups_rechecks_required_inputs_and_checklist(self):
        self.prepare()
        require = self.task_dir / "require.md"
        original = require.read_text(encoding="utf-8")
        require.write_text("# Demo\n\nNguồn:\n", encoding="utf-8")
        code, report = self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        self.assertEqual(code, 3, report)
        self.assertTrue((self.task_dir / "plan.html").exists())
        result = run_cli("spec", "groups", "--task", "demo42", cwd=self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("require.md has no requirement", result.stderr)

        require.write_text(original, encoding="utf-8")
        (self.task_dir / "checklist.html").unlink()
        result = run_cli("spec", "groups", "--task", "demo42", cwd=self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no checklist", result.stderr)

    def test_groups_serialize_symlink_and_hard_link_aliases(self):
        self.prepare()
        plan = copy.deepcopy(PLAN)
        real = write(self.repo, "src/memo.py", "value = 1\n")
        try:
            (self.repo / "alias").symlink_to(real.parent, target_is_directory=True)
            os.link(real, self.repo / "linked.py")
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"File aliases are unavailable: {error}")
        for task, files in zip(plan["subtasks"], (["src/memo.py"], ["alias/memo.py"], ["linked.py"]), strict=True):
            task.update(risk="R1", files=files, estimate_hours=4, depends_on=[])
        self.plan_file.write_text(json.dumps(plan), encoding="utf-8")
        code, report = self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        self.assertEqual(code, 0, report)
        result = run_cli("spec", "groups", "--task", "demo42", cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([[group["tasks"] for group in wave] for wave in json.loads(result.stdout)["waves"]],
                         [[["task01"]], [["task02"]], [["task03"]]])

    def test_groups_combine_related_tasks_and_serialize_conflicts_and_legacy_scope(self):
        self.prepare()
        plan = copy.deepcopy(PLAN)
        first, second, third = plan["subtasks"]
        first.update(risk="R0", files=["src/memo.py"])
        second.update(risk="R1", files=["src/form.py"])
        third.update(risk="R2", files=["tests/test_memo.py"])
        extra_tasks = [
            ("task04", "shared-file", "R0", ["src/MEMO.py"]),
            ("task05", "unrelated", "R0", ["utils/dates.py"]),
            ("task06", "legacy", None, None),
        ]
        for task_id, slug, risk, files in extra_tasks:
            task = {"id": task_id, "slug": slug, "title": first["title"], "estimate_hours": 4}
            if risk:
                task.update(risk=risk, files=files)
            plan["subtasks"].append(task)
            write(self.task_dir, f"sub_tasks/{spec.subtask_file_name(task)}", SUBTASK)
        self.plan_file.write_text(json.dumps(plan), encoding="utf-8")
        code, report = self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        self.assertEqual(code, 0, report)
        result = run_cli("spec", "groups", "--task", "demo42", "--decisions", "decisions.md", cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        preview = json.loads(result.stdout)
        waves = preview["waves"]
        self.assertEqual([[group["tasks"] for group in wave] for wave in waves], [
            [["task01", "task02"], ["task05"]],
            [["task03"], ["task04"]],
            [["task06"]],
        ])
        first_brief = waves[0][0]
        self.assertEqual(first_brief["model"], "sonnet")
        self.assertEqual(first_brief["hours"], 5)
        self.assertEqual(first_brief["decisions_file"], str(self.repo / "decisions.md"))
        self.assertIn("Verify", first_brief["verify"])
        self.assertIn("before writing the code", first_brief["verify"], "the brief asks for the red step")
        self.assertIn("no red step", first_brief["verify"])
        self.assertIn("task01", first_brief["verify_steps"])
        self.assertTrue(first_brief["verify_steps"]["task01"]["text"])
        self.assertEqual(waves[1][0]["model"], "main")
        self.assertEqual(waves[2][0]["runner"], "main")
        self.assertTrue(waves[2][0]["needs_scope_review"])
        result = run_cli("spec", "groups", "--task", "demo42", "--main-only", cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        preview = json.loads(result.stdout)
        self.assertEqual(len(preview["waves"]), 1)
        self.assertEqual(preview["waves"][0][0]["runner"], "main")

    def test_plan_is_full_width_with_foldable_menu_groups_and_valid_scripts(self):
        self.prepare()
        self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        page = (self.task_dir / "plan.html").read_text(encoding="utf-8")
        self.assertNotIn("max-width:1120px", page)
        self.assertNotIn('class="stepper"', page, "the sections are listed in the left menu, not in one long row")
        self.assertEqual(page.count("<nav class=\"pager\" data-pager>"), 2, "a page switcher above and below the section")
        self.assertIn('<li data-page="6" class="has-sub"><button type="button" class="mtoggle" data-toggle-sub="6"', page)
        for script in re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL):
            checked = subprocess.run(["node", "--check", "--input-type=commonjs"], input=script, capture_output=True,
                                     text=True, encoding="utf-8", check=False)
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_plan_filters_by_block_tag_question_status_owner_and_subtask_status(self):
        self.prepare()
        self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        page = (self.task_dir / "plan.html").read_text(encoding="utf-8")
        for marker in ('<details class="fdrop" data-drop="block">', 'data-filter="block" data-value="risks"',
                       'data-filter="tag" data-value="api"', 'data-filter="status" data-value="answered"',
                       'data-filter="owner" data-value="PO"', 'data-filter="subtask" data-value="done"',
                       'data-filter="subtask" data-value="todo"', 'data-option-search="tag"'):
            self.assertIn(marker, page)
        self.assertIn('data-filterable data-f-tag="frontend"', page, "items carry their own values")
        self.assertIn('data-filterable data-f-tag="api"', page, "child items too")
        self.assertIn('data-f-status="open" data-f-owner="PO"', page)
        self.assertRegex(page, r'<tr data-filterable data-f-subtask="(todo|done)">')
        data = json.loads(re.search(r'id="checklist-data">(.*?)</script>', page, flags=re.DOTALL).group(1))
        changes = next(case for case in data["cases"] if case["id"] == "changes")
        self.assertEqual((changes["block"], sorted(changes["tag"])), (["changes"], ["api", "frontend"]))

    def test_the_plan_offers_vi_en_ja_like_the_checklist(self):
        self.prepare()
        self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        page = (self.task_dir / "plan.html").read_text(encoding="utf-8")
        for code in ("vi", "en", "ja"):
            self.assertIn(f'data-set-lang="{code}"', page)

    def test_texts_without_translations_are_reported(self):
        plan = copy.deepcopy(PLAN)
        plan["blocks"][0]["items"][0]["title"] = "Mục tiêu"
        plan["blocks"][0]["items"][0]["body"] = "- Dòng ◆備品 ghi giá cả ngày"
        findings = [finding for finding in spec.language_findings(plan) if finding.rule_id == "SPEC-LANG"]
        self.assertEqual(len(findings), 1)
        self.assertIn("plan overview.1", findings[0].message)
        self.assertNotIn("buildMemo.ts", findings[0].message, "a file path needs no translation")

    def test_the_example_plan_is_translated(self):
        self.assertEqual([finding.message for finding in spec.language_findings(PLAN)], [])

    def test_the_example_plan_is_written_as_lists(self):
        prose = [finding.message for finding in spec._plan_readability(PLAN) if finding.rule_id == "SPEC-PROSE"]
        self.assertEqual(prose, [])

    def test_a_paragraph_in_a_body_or_the_summary_is_flagged(self):
        plan = copy.deepcopy(PLAN)
        plan["summary"] = "Synthetic example. Khi phòng áp dụng giá cả ngày thì thiết bị tính giá khác."
        plan["blocks"][0]["items"][0]["body"] = "Dòng thiết bị ghi giá cả ngày; từ cái thứ hai ghi giá thường."
        rules = [(finding.rule_id, finding.path) for finding in spec._plan_readability(plan)]
        self.assertIn(("SPEC-PROSE", "plan summary"), rules)
        self.assertIn(("SPEC-PROSE", "plan overview.1"), rules)

    def test_missing_subtask_section_requirement_and_long_line_fail(self):
        self.prepare(with_all_subtasks=False)
        write(self.task_dir, "sub_tasks/task02_form-pass-estimate.md", "# task02\n\n## Overview\n\n" + "x" * 230 + "\n")
        (self.task_dir / "require.md").write_text("# demo42\n\nNguồn:\n\n<!-- paste here -->\n", encoding="utf-8")
        code, payload = self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        self.assertEqual(code, 3)
        rules = {finding["rule_id"] for finding in payload["findings"]}
        self.assertTrue({"SPEC-SUBTASK-MISSING", "SPEC-SUBTASK-SECTION", "SPEC-REQUIRE-EMPTY", "SPEC-LONG-LINE"} <= rules)
        self.assertTrue((self.task_dir / "plan.html").is_file(), "the page is still written so the plan can be read")

    def test_stray_json_in_the_folder_is_reported(self):
        self.prepare()
        write(self.task_dir, "plan.json", "{}")
        _, payload = self.build("--plan", str(self.plan_file), "--checklist", str(self.checklist_file))
        self.assertIn("SPEC-STRAY-JSON", {finding["rule_id"] for finding in payload["findings"]})

    def test_invalid_plan_and_missing_plan_are_usage_errors(self):
        self.prepare()
        completed = run_cli("spec", "build", "--task", "demo42", cwd=self.repo)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("no plan", completed.stderr)
        plan = copy.deepcopy(PLAN)
        plan["schema"] = "other"
        self.plan_file.write_text(json.dumps(plan), encoding="utf-8")
        completed = run_cli("spec", "build", "--task", "demo42", "--plan", str(self.plan_file), cwd=self.repo)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("schema must be", completed.stderr)

    def test_existing_docs_specs_root_is_used(self):
        (self.repo / "docs/specs").mkdir(parents=True)
        run_cli("spec", "init", "--task", "t1", cwd=self.repo)
        self.assertTrue((self.repo / "docs/specs/t1/require.md").is_file())


if __name__ == "__main__":
    unittest.main()
