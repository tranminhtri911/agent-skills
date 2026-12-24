"""`ds.py evidence`: task folder + .gitignore, checklist validation/rendering, case results and reports."""

from __future__ import annotations

import base64
import copy
import importlib.util
import json
import re
import shutil
import subprocess
import threading
import time
import unittest
from pathlib import Path

from devskills import evidence, evidence_images
from devskills.png import RgbaImage, encode_png
from tests._support import REPO_ROOT, commit_all, init_git_repo, make_temp_dir, run_cli, run_cli_json, write

EXAMPLE = json.loads((REPO_ROOT / "skills/e2e-evidence/assets/checklist.example.json").read_text(encoding="utf-8"))
PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360f8cfc0f01f0005000201a35d1d7b0000000049454e44ae426082")


def summary(case_id: str, result: str, body: str) -> str:
    return f"---\ncase: {case_id}\nresult: {result}\nsteps_passed: 1\nsteps_total: 1\n---\n{body}\n"


class ChecklistValidationTest(unittest.TestCase):
    def test_example_is_valid(self):
        self.assertEqual(evidence.validate_checklist(EXAMPLE), [])

    def test_case_id_needs_task_prefix_and_translations(self):
        data = copy.deepcopy(EXAMPLE)
        data["cases"][0]["id"] = "TC01"
        data["cases"][1]["title"] = {"vi": "chỉ tiếng Việt"}
        data["cases"][1]["steps"][0]["action"] = "TODO"
        problems = "\n".join(evidence.validate_checklist(data))
        self.assertIn("task prefix 'demo42-'", problems)
        self.assertIn("title.en: missing translation", problems)
        self.assertIn("still contains TODO", problems)

    def test_case_without_expected_result_is_rejected(self):
        data = copy.deepcopy(EXAMPLE)
        for step in data["cases"][1]["steps"]:
            step.pop("expected", None)
            step.pop("expected_block", None)
        self.assertTrue(any("no step states an expected result" in item for item in evidence.validate_checklist(data)))

    def test_heading_does_not_repeat_the_task_id(self):
        self.assertEqual(evidence.heading_html("no63_5", "No63_5 — memo"), "No63_5 — memo")
        self.assertIn("demo42 — ", evidence.heading_html("demo42", EXAMPLE["title"]))

    def test_pages_split_by_page_size(self):
        self.assertEqual(evidence.case_pages(list(range(23)), 10), [1] * 10 + [2] * 10 + [3] * 3)


class EvidenceCommandTest(unittest.TestCase):
    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)

    def init_and_render(self, data=None) -> None:
        self.assertEqual(run_cli("evidence", "init", "--task", "demo42", cwd=self.repo).returncode, 0)
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(data or EXAMPLE, ensure_ascii=False))
        completed = run_cli("evidence", "checklist", "--task", "demo42", cwd=self.repo)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_init_adds_gitignore_once_and_uses_existing_root(self):
        (self.repo / "deploy/evidence").mkdir(parents=True)
        run_cli("evidence", "init", "--task", "t1", cwd=self.repo)
        run_cli("evidence", "init", "--task", "t2", cwd=self.repo)
        gitignore = (self.repo / ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(gitignore.count("/deploy/evidence/"), 1)
        self.assertTrue((self.repo / "deploy/evidence/t2").is_dir())

    def test_checklist_renders_three_languages_menu_and_case_folders(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        page = (task_dir / "checklist.html").read_text(encoding="utf-8")
        for marker in ('data-set-lang="ja"', 'class="side"', 'data-step="demo42-TC01-s2"', 'data-result="demo42-TC02"',
                       "<pre>・DEMO Projector(1,100円)×1", 'id="pageTotals"', '<span class="ja">'):
            self.assertIn(marker, page)
        self.assertTrue((task_dir / "demo42-TC01_create-allday-qty3").is_dir())
        self.assertTrue((task_dir / "demo42-TC02_short-time-no-allday").is_dir())

    def test_invalid_checklist_is_a_usage_error(self):
        data = copy.deepcopy(EXAMPLE)
        data["cases"][0]["slug"] = "Bad Slug"
        run_cli("evidence", "init", "--task", "demo42", cwd=self.repo)
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(data))
        completed = run_cli("evidence", "checklist", "--task", "demo42", cwd=self.repo)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("slug", completed.stderr)

    def test_report_without_summaries_is_blocked(self):
        self.init_and_render()
        code, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        self.assertEqual(code, 4)
        self.assertEqual(payload["details"]["totals"]["NOT_RUN"], 2)
        self.assertTrue((self.repo / "evidence/demo42/report.html").is_file())
        self.assertFalse((self.repo / "evidence/demo42/checklist_report.html").exists())
        self.assertFalse((self.repo / "evidence/report.html").exists())

    def test_all_ok_passes_and_report_shows_images(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        for folder, case_id in (("demo42-TC01_create-allday-qty3", "demo42-TC01"),
                                ("demo42-TC02_short-time-no-allday", "demo42-TC02")):
            write(task_dir, f"{folder}/step01_memo-lines.png", PNG_1PX)
            write(task_dir, f"{folder}/summary_{case_id}.md", summary(case_id, "OK", "| 1 | `step01_memo-lines.png` | PASS |"))
        code, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["details"]["totals"]["OK"], 2)
        report = (task_dir / "report.html").read_text(encoding="utf-8")
        self.assertIn('data-img="demo42-TC01_create-allday-qty3/step01_memo-lines.png"', report)
        self.assertIn("r-ok", report)

    def test_ng_fails_and_ok_without_image_is_downgraded(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        write(task_dir, "demo42-TC01_create-allday-qty3/summary_demo42-TC01.md", summary("demo42-TC01", "OK", "no image"))
        write(task_dir, "demo42-TC02_short-time-no-allday/step01_memo.png", PNG_1PX)
        write(task_dir, "demo42-TC02_short-time-no-allday/summary_demo42-TC02.md",
              summary("demo42-TC02", "NG", "`step01_memo.png` shows (1,100円)×1"))
        code, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        self.assertEqual(code, 3)
        rules = {finding["rule_id"] for finding in payload["findings"]}
        self.assertIn("EVIDENCE-OK-WITHOUT-IMAGES", rules)
        self.assertEqual(payload["details"]["totals"]["PARTIAL"], 1)
        self.assertEqual(payload["details"]["totals"]["NG"], 1)

    def test_unnamed_and_missing_images_are_reported(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        folder = "demo42-TC01_create-allday-qty3"
        write(task_dir, f"{folder}/Screenshot 2026-11-18.png", PNG_1PX)
        write(task_dir, f"{folder}/summary_demo42-TC01.md", summary("demo42-TC01", "PARTIAL", "`step02_missing.png`"))
        _, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        rules = {finding["rule_id"] for finding in payload["findings"]}
        self.assertTrue({"EVIDENCE-IMAGE-NAME", "EVIDENCE-IMAGE-MISSING", "EVIDENCE-IMAGE-UNREFERENCED"} <= rules)

    def test_task_id_with_underscore_matches_its_case_folders(self):
        data = copy.deepcopy(EXAMPLE)
        data["task"] = "no63_5"
        for number, case in enumerate(data["cases"], start=1):
            case["id"] = f"no63_5-TC{number:02d}"
        self.assertEqual(run_cli("evidence", "init", "--task", "no63_5", cwd=self.repo).returncode, 0)
        write(self.repo, "evidence/no63_5/checklist.json", json.dumps(data, ensure_ascii=False))
        self.assertEqual(run_cli("evidence", "checklist", "--task", "no63_5", cwd=self.repo).returncode, 0)
        task_dir = self.repo / "evidence/no63_5"
        write(task_dir, "no63_5-TC01_create-allday-qty3/step01_a.png", PNG_1PX)
        write(task_dir, "no63_5-TC01_create-allday-qty3/summary_no63_5-TC01.md",
              summary("no63_5-TC01", "NG", "`step01_a.png` differs"))
        _, payload = run_cli_json("evidence", "report", "--task", "no63_5", cwd=self.repo)
        self.assertEqual(payload["details"]["totals"]["NG"], 1)
        self.assertNotIn("EVIDENCE-FOLDER-UNKNOWN", {finding["rule_id"] for finding in payload["findings"]})
        self.assertIn("differs", (task_dir / "report.html").read_text(encoding="utf-8"))


    def test_report_lists_every_case_with_reason_and_shows_each_step(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        tc01 = "demo42-TC01_create-allday-qty3"
        for name in ("step01_room-a.png", "step02_memo-lines.png", "step03_pdf.png", "extra_detail.png"):
            write(task_dir, f"{tc01}/{name}", PNG_1PX)
        write(task_dir, f"{tc01}/summary_demo42-TC01.md", (
            "---\ncase: demo42-TC01\nresult: NG\nsteps_passed: 2\nsteps_total: 3\n---\n# demo42-TC01\n\n## Steps\n\n"
            "| Step | Checklist action | Image | What the image shows | Result |\n|---|---|---|---|---|\n"
            "| 1 | open form | `step01_room-a.png` | all-day label | PASS |\n"
            "| 2 | add projector | `step02_memo-lines.png` | (1,100円)×1 / (550円)×2 | PASS |\n"
            "| 3 | save, PDF | `step03_pdf.png` | PDF shows 3,300 instead of 2,200 | **NG** |\n\n"
            "## Notes\n\n- `extra_detail.png` shows the detail screen.\n\n## Conclusion\n\n2 / 3 PASS. Result: NG.\n"))
        write(task_dir, "TC9_old-manual-run/summary.md", "old manual notes")
        code, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        self.assertEqual(code, 3)
        self.assertEqual(payload["details"]["totals"]["cases"], 2, "a folder outside the checklist is not a case")
        report = (task_dir / "report.html").read_text(encoding="utf-8")
        overview = report.split('rp-overview', 1)[1].split("</table>", 1)[0]
        self.assertIn("Step 03 NG: PDF shows 3,300 instead of 2,200", overview)
        self.assertLess(overview.index("demo42-TC01"), overview.index("demo42-TC02"), "NG is listed before NOT RUN")
        self.assertIn('href="demo42-TC01_create-allday-qty3/summary_demo42-TC01.md"', overview)
        step3 = report.split('<span class="snum">Step 03</span>', 1)[1].split("</section>", 1)[0]
        self.assertIn('data-img="demo42-TC01_create-allday-qty3/step03_pdf.png"', step3)
        self.assertIn("2,200", step3, "the expected result of the checklist step is shown")
        self.assertIn('<input type="checkbox" disabled checked aria-label="step"><span class="snum">Step 01</span>', report)
        other_images = report.split('<h4 class="rp-h">', 2)[-1]
        self.assertIn('data-img="demo42-TC01_create-allday-qty3/extra_detail.png"', other_images,
                      "screenshots of no step are shown under other screenshots")
        self.assertIn('class="verdict-pill r-ng"', report)
        self.assertIn("TC9_old-manual-run/", report)

    def test_each_case_lists_the_framed_values_to_check(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        tc01 = "demo42-TC01_create-allday-qty3"
        for name in ("step01_room-a.png", "step02-03_memo-and-detail.png"):
            write(task_dir, f"{tc01}/{name}", PNG_1PX)
        write(task_dir, f"{tc01}/summary_demo42-TC01.md", (
            "---\ncase: demo42-TC01\nresult: NG\nsteps_passed: 1\nsteps_total: 3\n---\n## Steps\n\n"
            "| Step | Checklist action | Image | What the image shows | Result |\n|---|---|---|---|---|\n"
            "| 1 | open form | `step01_room-a.png` | 08:00 - 20:00 | PASS |\n"
            "| 2-3 | add projector, save | `step02-03_memo-and-detail.png` | 1: 備品 (1,100円)×1 / 2: 合計 = **3,300円** | NG |\n"))
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (task_dir / "report.html").read_text(encoding="utf-8")
        case = report.split('id="case-demo42-TC01"', 1)[1].split("</details>", 1)[0]
        values = case.split('<table class="grid-table rp-values">', 1)[1].split("</table>", 1)[0]
        rows = re.findall(r'<tr class="s-[a-z_]+">(.*?)</tr>', values)
        self.assertEqual(len(rows), 3, "one row per framed value; a summary row for steps 2-3 is listed once")
        self.assertIn("01", rows[0])
        self.assertIn("08:00 - 20:00", rows[0], "a time is a value, not frame number 08")
        self.assertIn('<span class="ftag-none">', rows[0])
        self.assertIn("02-03", rows[1])
        self.assertIn('<span class="ftag">1</span>', rows[1])
        self.assertIn("備品 (1,100円)×1", rows[1])
        self.assertIn('<span class="ftag">2</span>', rows[2])
        self.assertIn("<b>3,300円</b>", rows[2])
        self.assertIn('class="pill r-ng"', rows[2])
        self.assertLess(case.index("rp-values"), case.index('class="rp-steps"'), "shown before the step cards")

    def test_the_red_frames_are_explained_once_before_the_cases(self):
        self.init_and_render()
        task_dir = self.repo / "evidence/demo42"
        write(task_dir, "demo42-TC01_create-allday-qty3/step01_room-a.png", PNG_1PX)
        write(task_dir, "demo42-TC02_short-time-no-allday/step01_room-b.png", PNG_1PX)
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (task_dir / "report.html").read_text(encoding="utf-8")
        self.assertEqual(report.count('<table class="grid-table frame-legend">'), 1, "the same for every case: shown once")
        legend = report.split('<table class="grid-table frame-legend">', 1)[1].split("</table>", 1)[0]
        self.assertEqual(re.findall(r'<span class="fswatch (\w+)"', legend), ["area", "title", "value"])
        self.assertLess(report.index("frame-legend"), report.index('id="case-demo42-TC01"'), "before the case details")

    def test_a_report_without_screenshots_has_no_frame_legend(self):
        self.init_and_render()
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (self.repo / "evidence/demo42/report.html").read_text(encoding="utf-8")
        self.assertNotIn('class="grid-table frame-legend"', report)

    def test_moved_task_folder_keeps_matching_cases_by_id(self):
        self.init_and_render()
        moved = self.repo / "evidence/demo42_copy"
        (self.repo / "evidence/demo42").rename(moved)
        write(moved, "demo42-TC02_short-time-no-allday/step01_memo.png", PNG_1PX)
        write(moved, "demo42-TC02_short-time-no-allday/summary_demo42-TC02.md",
              summary("demo42-TC02", "OK", "| Step | Image | What the image shows | Result |\n|---|---|---|---|\n"
                                           "| 1 | `step01_memo.png` | (550円)×3 | PASS |"))
        _, payload = run_cli_json("evidence", "report", "--task", "demo42_copy", cwd=self.repo)
        self.assertEqual(payload["details"]["totals"]["OK"], 1)
        self.assertEqual(payload["details"]["totals"]["NOT_RUN"], 1)


class ProgressCommandTest(unittest.TestCase):
    """`evidence progress`: a cheap snapshot a tracker relays while the run is still going (E2E-011)."""

    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        self.assertEqual(run_cli("evidence", "init", "--task", "demo42", cwd=self.repo).returncode, 0)
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(EXAMPLE, ensure_ascii=False))
        self.assertEqual(run_cli("evidence", "checklist", "--task", "demo42", cwd=self.repo).returncode, 0)
        self.task_dir = self.repo / "evidence/demo42"

    def test_snapshot_counts_done_running_and_pending_cases_and_shows_the_last_log_lines(self):
        tc01 = "demo42-TC01_create-allday-qty3"
        write(self.task_dir, f"{tc01}/step01_room-a.png", PNG_1PX)
        write(self.task_dir, f"{tc01}/step02_memo-lines.png", PNG_1PX)
        write(self.task_dir, "progress.md", "- 10:40 | demo42-TC01 | start\n- 10:41 | demo42-TC01 | step 01 | PASS\n"
                                            "- 10:42 | demo42-TC01 | step 02 | NG | memo shows ×2, expected ×3\n")
        code, payload = run_cli_json("evidence", "progress", "--task", "demo42", cwd=self.repo)
        self.assertEqual(code, 0, "progress is not a verdict and never fails the caller")
        details = payload["details"]
        self.assertEqual(details["state"], "running")
        self.assertEqual((details["done"], details["total"]), (0, 2))
        cases = {case["id"]: case for case in details["cases"]}
        self.assertEqual(cases["demo42-TC01"]["state"], "RUNNING")
        self.assertEqual((cases["demo42-TC01"]["steps_shot"], cases["demo42-TC01"]["steps_total"]), (2, 3))
        self.assertEqual(cases["demo42-TC02"]["state"], "PENDING")
        self.assertEqual(details["last_log"][-1], "- 10:42 | demo42-TC01 | step 02 | NG | memo shows ×2, expected ×3")

        text = run_cli("evidence", "progress", "--task", "demo42", cwd=self.repo).stdout
        self.assertIn("demo42: 0/2 case(s) done", text)
        self.assertIn("RUNNING  demo42-TC01  steps with screenshots 2/3", text)

    def test_finished_cases_take_the_summary_result_and_the_run_completes(self):
        for folder, case_id, result in (("demo42-TC01_create-allday-qty3", "demo42-TC01", "OK"),
                                        ("demo42-TC02_short-time-no-allday", "demo42-TC02", "NG")):
            write(self.task_dir, f"{folder}/step01_memo.png", PNG_1PX)
            write(self.task_dir, f"{folder}/summary_{case_id}.md", summary(case_id, result, "`step01_memo.png`"))
        _, payload = run_cli_json("evidence", "progress", "--task", "demo42", cwd=self.repo)
        details = payload["details"]
        self.assertEqual(details["state"], "complete")
        self.assertEqual(details["counts"]["NG"], 1)
        self.assertEqual([case["state"] for case in details["cases"]], ["OK", "NG"])

    def test_wait_returns_early_when_evidence_changes_and_reports_no_change_after_the_timeout(self):
        fingerprint = evidence.progress_fingerprint(self.task_dir)
        self.assertFalse(evidence.wait_for_progress_change(self.task_dir, fingerprint, timeout_seconds=0.3,
                                                           poll_seconds=0.05))
        writer = threading.Timer(0.2, lambda: write(self.task_dir, "progress.md", "- 10:50 | demo42-TC02 | start\n"))
        writer.start()
        started = time.monotonic()
        changed = evidence.wait_for_progress_change(self.task_dir, fingerprint, timeout_seconds=10, poll_seconds=0.05)
        writer.join()
        self.assertTrue(changed)
        self.assertLess(time.monotonic() - started, 5)

    def test_wait_is_bounded(self):
        completed = run_cli("evidence", "progress", "--task", "demo42", "--wait", "9999", cwd=self.repo)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("--wait", completed.stderr)


HAS_PILLOW = importlib.util.find_spec("PIL") is not None


def wide_png(width: int = 1600, height: int = 4) -> bytes:
    """A synthetic screenshot wider than the report's image width."""
    return encode_png(RgbaImage(width, height, bytearray([40, 90, 200, 255] * width * height)))


def inline_scripts(page: str) -> list[str]:
    return re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL)


class LabelsAndFiltersTest(unittest.TestCase):
    """Screens, kind and tags label each case (E2E-012); checklist and report filter by them and by result."""

    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        self.assertEqual(run_cli("evidence", "init", "--task", "demo42", cwd=self.repo).returncode, 0)
        self.task_dir = self.repo / "evidence/demo42"

    def render(self, data=None) -> tuple[int, dict]:
        write(self.task_dir, "checklist.json", json.dumps(data or EXAMPLE, ensure_ascii=False))
        return run_cli_json("evidence", "checklist", "--task", "demo42", cwd=self.repo)

    def test_labels_are_validated(self):
        data = copy.deepcopy(EXAMPLE)
        data["cases"][0]["screens"] = "案件登録"
        data["cases"][0]["kind"] = "happy"
        data["cases"][1]["tags"] = [""]
        data["cases"][1]["steps"][0]["screen"] = "案件一覧"
        problems = "\n".join(evidence.validate_checklist(data))
        self.assertIn("demo42-TC01.screens: must be a list", problems)
        self.assertIn("demo42-TC01.kind: one of main", problems)
        self.assertIn("demo42-TC02.tags[0]: required", problems)
        self.assertIn("steps[0].screen: '案件一覧' is not in the case's screens", problems)

    def test_system_language_is_validated(self):
        self.assertEqual(EXAMPLE.get("system_language"), "ja")
        data = copy.deepcopy(EXAMPLE)
        data["system_language"] = "fr"
        self.assertIn("system_language: one of vi, en, ja", "\n".join(evidence.validate_checklist(data)))

    def test_notes_and_rules_may_be_lists(self):
        data = copy.deepcopy(EXAMPLE)
        data["rules"] = ["1st unit = all-day price", "2nd unit onward = normal price"]
        self.assertEqual(evidence.validate_checklist(data), [])
        code, _ = self.render(data)
        self.assertEqual(code, 0)
        page = (self.task_dir / "checklist.html").read_text(encoding="utf-8")
        self.assertIn("<li>2nd unit onward = normal price</li>", page)
        self.assertIn('<li><span class="vi">Dùng lại booking này cho TC02.</span>', page)

    def test_checklist_shows_labels_and_filters_by_every_label_result_and_progress(self):
        code, payload = self.render()
        self.assertEqual(code, 0, payload)
        page = (self.task_dir / "checklist.html").read_text(encoding="utf-8")
        for marker in ('data-filter="screen" data-value="案件詳細"', 'data-filter="kind" data-value="branch"',
                       'data-filter="tag" data-value="ST01"', 'data-filter="result" data-value="NG"',
                       'data-filter="result" data-value="untested"', 'data-filter="progress" data-value="none"',
                       'id="filterCount"', 'id="filterClear"', '<span class="stag">案件詳細<span class="vi tr">',
                       '<details class="fdrop" data-drop="screen">', 'data-option-search="screen"',
                       '<input type="checkbox" class="fcheck" data-filter="tag" data-value="memo">',
                       'data-filter-summary="kind"'):
            self.assertIn(marker, page)
        data = json.loads(re.search(r'id="checklist-data">(.*?)</script>', page, flags=re.DOTALL).group(1))
        self.assertEqual(data["cases"][0]["screens"], ["案件登録", "案件詳細", "見積書PDF"])
        self.assertEqual(data["cases"][1]["kind"], "branch")

    def test_screen_names_show_their_translation_beside_the_original(self):
        self.render()
        page = (self.task_dir / "checklist.html").read_text(encoding="utf-8")
        translated = '案件詳細<span class="vi tr"> (Chi tiết đặt phòng)</span>'
        self.assertIn(f'<span class="stag">{translated}</span>', page, "step label")
        self.assertIn(f'<span class="ftext">{translated}</span>', page, "filter option")
        self.assertIn('data-option-text="案件詳細 chi tiết đặt phòng"', page, "the search box finds both")
        self.assertNotIn('<span class="ja tr">', page, "the original language needs no translation")
        self.assertNotIn('<span class="en tr">', page, "only the Vietnamese page shows a translation")

    def test_screen_without_vietnamese_name_is_a_warning(self):
        data = copy.deepcopy(EXAMPLE)
        del data["screen_names"]["見積書PDF"]["vi"]
        data["screen_names"]["案件一覧"] = "not an object"
        self.assertIn("screen_names.案件一覧: must be {vi, en}", "\n".join(evidence.validate_checklist(data)))
        del data["screen_names"]["案件一覧"]
        _, payload = self.render(data)
        messages = [finding["message"] for finding in payload["findings"] if finding["rule_id"] == "EVIDENCE-SCREEN-NO-VI"]
        self.assertEqual(len(messages), 1, payload["findings"])
        self.assertIn("見積書PDF", messages[0])

    def test_case_without_screens_is_a_warning(self):
        data = copy.deepcopy(EXAMPLE)
        del data["cases"][1]["screens"]
        for step in data["cases"][1]["steps"]:
            step.pop("screen", None)
        code, payload = self.render(data)
        self.assertEqual(code, 0)
        self.assertEqual(payload["gate_result"], "warn")
        self.assertIn("EVIDENCE-CASE-NO-SCREEN", {finding["rule_id"] for finding in payload["findings"]})

    def test_report_filters_by_result_and_labels(self):
        self.render()
        write(self.task_dir, "demo42-TC01_create-allday-qty3/step01_room.png", PNG_1PX)
        write(self.task_dir, "demo42-TC01_create-allday-qty3/summary_demo42-TC01.md",
              summary("demo42-TC01", "NG", "`step01_room.png` differs"))
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (self.task_dir / "report.html").read_text(encoding="utf-8")
        for marker in ('data-filter="result" data-value="NG"', 'data-filter="result" data-value="NOT_RUN"',
                       'data-filter="screen" data-value="見積書PDF"', 'data-filter="kind" data-value="main"',
                       'data-filter="tag" data-value="memo"', '<tr class="row" data-case="demo42-TC01"'):
            self.assertIn(marker, report)

    def test_pages_use_the_full_width_and_their_scripts_parse(self):
        self.render()
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        for name in ("checklist.html", "report.html"):
            page = (self.task_dir / name).read_text(encoding="utf-8")
            self.assertNotIn("max-width:1240px", page)
            self.assertNotIn("max-width:1120px", page)
            for script in inline_scripts(page):
                checked = subprocess.run(["node", "--check", "--input-type=commonjs"], input=script, capture_output=True,
                                         text=True, encoding="utf-8", check=False)
                self.assertEqual(checked.returncode, 0, f"{name}: {checked.stderr}")


class ReportImagesTest(unittest.TestCase):
    """report.html carries its screenshots inline (base64), resized when Pillow is available."""

    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        run_cli("evidence", "init", "--task", "demo42", cwd=self.repo)
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(EXAMPLE, ensure_ascii=False))
        run_cli("evidence", "checklist", "--task", "demo42", cwd=self.repo)
        self.task_dir = self.repo / "evidence/demo42"

    def test_report_embeds_each_image_once_and_links_no_image_file(self):
        folder = "demo42-TC01_create-allday-qty3"
        write(self.task_dir, f"{folder}/step02-03_memo-and-detail.png", wide_png())
        write(self.task_dir, f"{folder}/summary_demo42-TC01.md",
              summary("demo42-TC01", "OK", "`step02-03_memo-and-detail.png`"))
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (self.task_dir / "report.html").read_text(encoding="utf-8")
        self.assertNotIn(f'src="{folder}/', report)
        self.assertNotIn(f'href="{folder}/step02-03', report)
        self.assertEqual(report.count(f'data-img="{folder}/step02-03_memo-and-detail.png"'), 2, "shown under steps 2 and 3")
        images = json.loads(re.search(r'id="evidence-images">(.*?)</script>', report, flags=re.DOTALL).group(1))
        self.assertEqual(list(images), [f"{folder}/step02-03_memo-and-detail.png"])
        self.assertTrue(images[f"{folder}/step02-03_memo-and-detail.png"].startswith("data:image/"))

    def test_report_shows_the_framed_images_of_output_and_a_testers_screenshots_once_each(self):
        folder = "demo42-TC01_create-allday-qty3"
        write(self.task_dir, f"{folder}/output/step02-03_memo-and-detail.png", wide_png())
        write(self.task_dir, f"{folder}/raw/step02-03_memo-and-detail.png", wide_png())
        write(self.task_dir, f"{folder}/IMG_0012.png", wide_png())
        write(self.task_dir, f"{folder}/summary_demo42-TC01.md",
              summary("demo42-TC01", "OK", "`step02-03_memo-and-detail.png` / `IMG_0012.png`"))
        _, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (self.task_dir / "report.html").read_text(encoding="utf-8")
        images = json.loads(re.search(r'id="evidence-images">(.*?)</script>', report, flags=re.DOTALL).group(1))
        self.assertEqual(sorted(images), [f"{folder}/IMG_0012.png", f"{folder}/step02-03_memo-and-detail.png"],
                         "the framed image from output/, the tester's screenshot where it is, never raw/")
        rule_ids = {finding["rule_id"] for finding in payload["findings"]}
        self.assertNotIn("EVIDENCE-RAW-MISSING", rule_ids, "the raw original of output/<name> is <case>/raw/<name>")
        self.assertNotIn("EVIDENCE-IMAGE-MISSING", rule_ids)

    def test_step_screenshots_are_shown_whole_not_cropped_to_their_top(self):
        """The red frames sit anywhere on the screen: a thumbnail cropped to its top hides them."""
        from devskills.evidence_templates import REPORT_STYLE
        thumbnail_rule = re.search(r"\.shots img\{([^}]*)\}", REPORT_STYLE).group(1)
        self.assertNotIn("object-fit:cover", thumbnail_rule)
        self.assertIn("height:auto", thumbnail_rule)
        self.assertIn("max-width:100%", thumbnail_rule, "never wider than its own pixels or the card")
        grid_rule = re.search(r"\.shots\{([^}]*)\}", REPORT_STYLE).group(1)
        self.assertIn("grid-template-columns:1fr", grid_rule, "one screenshot per row, wide enough to read its text")
        self.assertNotIn("transition", thumbnail_rule, "no motion on screenshots")
        self.assertNotRegex(REPORT_STYLE, r"\.shot[^{]*:hover img\{[^}]*transform", "no zoom on hover")

    def test_without_pillow_the_original_bytes_are_embedded(self):
        path = self.task_dir / "wide.png"
        path.write_bytes(wide_png())
        embedded = evidence_images.embed_image(path, max_width=1280, use_pillow=False)
        self.assertFalse(embedded.resized)
        self.assertTrue(embedded.data_uri.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(embedded.data_uri.split(",", 1)[1]), wide_png())

    @unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
    def test_a_desktop_capture_keeps_its_size_and_every_pixel(self):
        """Small text must stay as sharp as in the screenshot: no resize at 1440 px, lossless encoding."""
        import io

        from PIL import Image
        capture = Image.new("RGB", (1440, 900), "white")
        for x in range(0, 1440, 3):
            capture.putpixel((x, 450), (225, 29, 72))  # one-pixel red dots: lossy encoding smears them
        path = self.task_dir / "step01_desktop.png"
        capture.save(path)
        embedded = evidence_images.embed_image(path)
        self.assertFalse(embedded.resized)
        with Image.open(io.BytesIO(base64.b64decode(embedded.data_uri.split(",", 1)[1]))) as shown:
            self.assertEqual(shown.size, (1440, 900))
            self.assertEqual(shown.convert("RGB").tobytes(), capture.tobytes(), "lossless: every pixel kept")

    @unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
    def test_a_retina_capture_keeps_its_size_and_a_wider_one_is_scaled_to_2880(self):
        """1440 px at device scale 2 is 2880 px: kept, so it stays sharp on a Retina screen."""
        retina = self.task_dir / "retina.png"
        retina.write_bytes(wide_png(width=2880))
        self.assertFalse(evidence_images.embed_image(retina).resized)
        wider = self.task_dir / "wider.png"
        wider.write_bytes(wide_png(width=3840))
        self.assertTrue(evidence_images.embed_image(wider).resized)
        self.assertEqual(evidence_images.DEFAULT_MAX_WIDTH, 2880)

    @unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
    def test_with_pillow_wide_images_are_shrunk_to_the_maximum_width(self):
        import io

        from PIL import Image
        path = self.task_dir / "wide.png"
        path.write_bytes(wide_png())
        embedded = evidence_images.embed_image(path, max_width=1280)
        self.assertTrue(embedded.resized)
        with Image.open(io.BytesIO(base64.b64decode(embedded.data_uri.split(",", 1)[1]))) as image:
            self.assertEqual(image.width, 1280)
        self.assertLess(embedded.embedded_bytes, len(wide_png()) * 2)


def chromium_available() -> bool:
    """Playwright for Python with its Chromium installed: needed to draw frames on screenshots."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            return Path(playwright.chromium.executable_path).is_file()
    except Exception:  # noqa: BLE001 - any failure means the browser cannot be used here
        return False


HAS_CHROMIUM = chromium_available()


@unittest.skipUnless(HAS_CHROMIUM, "Playwright for Python with Chromium is not installed")
class FrameScreenshotTest(unittest.TestCase):
    """A developer's screenshots are framed by `evidence frame`: labels in the system's language, Vietnamese beside."""

    TARGETS = [
        {"kind": "area", "rect": [10, 10, 300, 120], "label": {"ja": "手順3 · 見積書PDFの合計", "vi": "Bước 3 · Tổng tiền trên PDF"}},
        {"kind": "value", "rect": [40, 40, 120, 24], "label": {"ja": "合計 = 3,300円", "vi": "Tổng tiền"}},
    ]

    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        self.case_dir = self.repo / "evidence/demo42/demo42-TC01_create-allday-qty3"
        write(self.case_dir, "Screenshot 2026-12-01 at 10.00.00.png", encode_png(RgbaImage(400, 200, bytearray([255] * 400 * 200 * 4))))

    def frame(self, targets, out="step03_pdf-total.png"):
        targets_file = self.repo / "targets.json"
        targets_file.write_text(json.dumps(targets, ensure_ascii=False), encoding="utf-8")
        return run_cli_json("evidence", "frame", "--image", str(self.case_dir / "Screenshot 2026-12-01 at 10.00.00.png"),
                            "--output", str(self.case_dir / out), "--targets", str(targets_file),
                            "--system-language", "ja", cwd=self.repo)

    def test_frames_the_image_and_keeps_the_original_in_raw(self):
        code, payload = self.frame(self.TARGETS)
        self.assertEqual(code, 0, payload)
        framed = self.case_dir / "output/step03_pdf-total.png"
        self.assertTrue(framed.is_file(), "the framed image goes to output/, the folder the report and the model use")
        self.assertFalse((self.case_dir / "step03_pdf-total.png").exists())
        self.assertEqual(png_size(framed.read_bytes()), (400, 200), "the framed image keeps the original size")
        self.assertTrue((self.case_dir / "raw/step03_pdf-total.png").is_file(), "the unframed original, by step name")
        self.assertFalse((self.case_dir / "Screenshot 2026-12-01 at 10.00.00.png").exists())
        self.assertEqual(payload["details"]["drawn"], [
            {"index": 0, "found": True, "kind": "area", "text": "手順3 · 見積書PDFの合計 (Bước 3 · Tổng tiền trên PDF)"},
            {"index": 1, "found": True, "kind": "value", "text": "1  合計 = 3,300円 (Tổng tiền)"}])

    def test_a_label_not_in_the_systems_language_is_a_medium_finding(self):
        _code, payload = self.frame([
            {"kind": "area", "rect": [10, 10, 300, 120], "label": {"vi": "Bước 3 · Tổng tiền trên PDF"}},
            {"kind": "value", "rect": [40, 40, 120, 24], "label": "Tổng tiền = 3,300円"},
            {"kind": "value", "rect": [40, 80, 120, 24], "label": {"ja": "合計 = 3,300円", "vi": "Tổng tiền"}}])
        findings = [finding for finding in payload["findings"] if finding["rule_id"] == "EVIDENCE-FRAME-WRONG-LANGUAGE"]
        self.assertEqual([finding["severity"] for finding in findings], ["medium"])
        self.assertIn("label(s) 0, 1", findings[0]["message"])

    def test_language_check_of_the_system_language_part(self):
        from devskills.evidence_frame import language_problem
        self.assertIsNone(language_problem("合計 = 3,300円", "ja"))
        self.assertIsNotNone(language_problem("Tổng tiền = 3,300円", "ja"))
        self.assertIsNotNone(language_problem("Total = 3,300", "ja"), "no Japanese at all")
        self.assertIsNone(language_problem("Total = 3,300", "en"))
        self.assertIsNotNone(language_problem("Tổng tiền", "en"))
        self.assertIsNone(language_problem("Tổng tiền", "vi"))

    def test_a_retake_replaces_the_original_of_the_step(self):
        self.frame(self.TARGETS)
        retake = encode_png(RgbaImage(400, 200, bytearray([0, 0, 0, 255] * 400 * 200)))
        write(self.case_dir, "Screenshot 2026-12-01 at 10.00.00.png", retake)
        code, payload = self.frame(self.TARGETS)
        self.assertEqual(code, 0, payload)
        self.assertEqual((self.case_dir / "raw/step03_pdf-total.png").read_bytes(), retake)

    def test_an_output_path_inside_output_keeps_the_original_in_the_cases_raw(self):
        code, payload = self.frame(self.TARGETS, out="output/step03_pdf-total.png")
        self.assertEqual(code, 0, payload)
        self.assertTrue((self.case_dir / "output/step03_pdf-total.png").is_file())
        self.assertTrue((self.case_dir / "raw/step03_pdf-total.png").is_file())
        self.assertFalse((self.case_dir / "output/raw").exists())

    def test_a_label_without_vietnamese_is_a_warning_on_a_developer_screenshot(self):
        code, payload = self.frame([self.TARGETS[0], {"kind": "value", "rect": [40, 40, 120, 24], "label": "合計 = 3,300円"}])
        self.assertEqual(code, 0)
        self.assertEqual(payload["gate_result"], "warn")
        self.assertIn("EVIDENCE-FRAME-NO-VI", {finding["rule_id"] for finding in payload["findings"]})

    def test_the_system_language_comes_from_the_checklist(self):
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(EXAMPLE | {"system_language": "en"}, ensure_ascii=False))
        targets_file = self.repo / "targets.json"
        targets_file.write_text(json.dumps([{"kind": "area", "rect": [10, 10, 300, 120],
                                             "label": {"en": "Step 3 · PDF total", "vi": "Bước 3 · Tổng PDF"}}]),
                                encoding="utf-8")
        _, payload = run_cli_json("evidence", "frame", "--image",
                                  str(self.case_dir / "Screenshot 2026-12-01 at 10.00.00.png"), "--output",
                                  str(self.case_dir / "step03_pdf-total.png"), "--targets", str(targets_file), cwd=self.repo)
        self.assertEqual(payload["details"]["drawn"][0]["text"], "Step 3 · PDF total (Bước 3 · Tổng PDF)")

    def test_a_frame_without_an_area_caption_is_a_warning(self):
        code, payload = self.frame([{"kind": "value", "rect": [40, 40, 120, 24], "label": {"ja": "合計 = 3,300円", "vi": "Tổng tiền"}}])
        self.assertEqual(code, 0)
        self.assertEqual(payload["gate_result"], "warn")
        self.assertIn("EVIDENCE-FRAME-NO-CAPTION", {finding["rule_id"] for finding in payload["findings"]})

    def test_the_output_must_be_named_by_step(self):
        targets_file = self.repo / "targets.json"
        targets_file.write_text(json.dumps(self.TARGETS, ensure_ascii=False), encoding="utf-8")
        completed = run_cli("evidence", "frame", "--image", str(self.case_dir / "Screenshot 2026-12-01 at 10.00.00.png"),
                            "--output", str(self.case_dir / "final.png"), "--targets", str(targets_file),
                            "--system-language", "ja", cwd=self.repo)
        self.assertEqual(completed.returncode, 2)
        self.assertIn("name it by step", completed.stderr)
        self.assertTrue((self.case_dir / "Screenshot 2026-12-01 at 10.00.00.png").is_file(), "nothing moved on a usage error")


def png_size(data: bytes) -> tuple[int, int]:
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class PrepareForReviewTest(unittest.TestCase):
    """`evidence prepare`: checks the framed images of <case>/output/ against raw/; output/ is what the report and
    the model use, whole and at its captured size."""

    def setUp(self):
        from PIL import Image, ImageDraw
        self.Image, self.ImageDraw = Image, ImageDraw
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        self.case_dir = self.repo / "evidence/demo42/demo42-TC01_create-allday-qty3"
        (self.case_dir / "raw").mkdir(parents=True)
        (self.case_dir / "output").mkdir()

    def capture(self, name: str, frame_box: tuple[int, int, int, int] | None, size=(2880, 1800),
                folder: str = "output") -> Path:
        """A 2x capture: the raw original in raw/, the same screen with a red frame in output/ (or `folder`)."""
        screen = self.Image.new("RGB", size, "white")
        draw = self.ImageDraw.Draw(screen)
        for row in range(0, size[1], 40):
            draw.text((60, row), f"line {row}: 合計 3,300円", fill="black")
        screen.save(self.case_dir / "raw" / name)
        framed = screen.copy()
        if frame_box:
            self.ImageDraw.Draw(framed).rectangle(frame_box, outline=(225, 29, 72), width=6)
        framed_path = self.case_dir / folder / name if folder else self.case_dir / name
        framed.save(framed_path)
        return framed_path

    def prepare(self, image: Path) -> tuple[int, dict]:
        return run_cli_json("evidence", "prepare", "--image", str(image), cwd=self.repo)

    def prepare_case(self) -> tuple[int, dict]:
        return run_cli_json("evidence", "prepare", "--case", str(self.case_dir), cwd=self.repo)

    def size_of(self, path: Path) -> tuple[int, int]:
        with self.Image.open(path) as image:
            return image.size

    def test_the_framed_image_stays_whole_at_its_captured_size_with_no_second_copy(self):
        image = self.capture("step02_memo-lines.png", (1000, 600, 1400, 700))
        before = image.read_bytes()
        code, payload = self.prepare(image)
        self.assertEqual(code, 0, payload)
        self.assertEqual(image.read_bytes(), before, "never cut, resized or re-encoded")
        self.assertEqual(sorted(path.name for path in self.case_dir.iterdir()), ["output", "raw"])
        self.assertEqual(payload["details"]["image"], str(image))
        self.assertAlmostEqual(payload["details"]["tokens"], 1_530, delta=20)

    def test_the_raw_original_is_stored_as_lossless_webp_with_every_pixel(self):
        image = self.capture("step02_memo-lines.png", (1000, 600, 1400, 700))
        with self.Image.open(self.case_dir / "raw/step02_memo-lines.png") as raw:
            original_pixels = raw.convert("RGB").tobytes()
        self.prepare(image)
        self.assertFalse((self.case_dir / "raw/step02_memo-lines.png").exists())
        with self.Image.open(self.case_dir / "raw/step02_memo-lines.webp") as stored:
            self.assertEqual(stored.convert("RGB").tobytes(), original_pixels, "lossless: the same image, smaller file")
        code, payload = self.prepare(image)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["findings"], [], "a second run compares the frames with the WebP original")

    def test_without_its_raw_original_the_step_is_reported(self):
        image = self.capture("step05_total.png", (1000, 600, 1400, 700))
        (self.case_dir / "raw/step05_total.png").unlink()
        _code, payload = self.prepare(image)
        self.assertIn("EVIDENCE-RAW-MISSING", {finding["rule_id"] for finding in payload["findings"]})
        self.assertTrue(image.is_file())

    def test_a_step_image_without_frames_is_reported(self):
        _code, payload = self.prepare(self.capture("step06_list.png", None))
        self.assertIn("EVIDENCE-PREPARE-NO-FRAMES", {finding["rule_id"] for finding in payload["findings"]})

    def test_case_moves_older_step_images_into_output_and_drops_the_ai_copies(self):
        self.capture("step02_memo-lines.png", (1000, 600, 1400, 700), folder="")
        (self.case_dir / "ai").mkdir()
        self.Image.new("RGB", (1280, 800), "white").save(self.case_dir / "ai/step02_memo-lines.png")
        tester_shot = self.case_dir / "IMG_0012.jpg"
        self.Image.new("RGB", (2880, 1800), "white").save(tester_shot, quality=95)
        self.Image.new("RGB", (1280, 800), "white").save(self.case_dir / "ai/IMG_0012.jpg")
        tester_bytes = tester_shot.read_bytes()
        code, payload = self.prepare_case()
        self.assertEqual(code, 0, payload)
        self.assertEqual(sorted(path.name for path in (self.case_dir / "output").iterdir()), ["step02_memo-lines.png"])
        self.assertEqual(self.size_of(self.case_dir / "output/step02_memo-lines.png"), (2880, 1800))
        self.assertFalse((self.case_dir / "step02_memo-lines.png").exists())
        self.assertFalse((self.case_dir / "ai").exists(), "ai/ held only copies of the case's images")
        self.assertEqual(tester_shot.read_bytes(), tester_bytes, "a tester's screenshot is never moved or copied")
        self.assertEqual(payload["findings"], [])
        self.assertEqual([item["image"] for item in payload["details"]["images"]],
                         [str(self.case_dir / "output/step02_memo-lines.png")])

    def test_an_ai_folder_with_a_file_that_is_no_copy_is_kept(self):
        self.capture("step02_memo-lines.png", (1000, 600, 1400, 700))
        (self.case_dir / "ai").mkdir()
        write(self.case_dir, "ai/notes.txt", "kept")
        self.prepare_case()
        self.assertTrue((self.case_dir / "ai/notes.txt").is_file())

    def test_images_in_raw_are_not_prepared(self):
        self.capture("step02_memo-lines.png", (1000, 600, 1400, 700))
        completed = run_cli("evidence", "prepare", "--image", str(self.case_dir / "raw/step02_memo-lines.png"),
                            cwd=self.repo)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("not one in raw/", completed.stderr)
        self.assertFalse((self.case_dir / "raw/output").exists())

    def test_the_report_embeds_output_and_never_raw(self):
        self.prepare(self.capture("step02_memo-lines.png", (1000, 600, 1400, 700)))
        run_cli("evidence", "init", "--task", "demo42", cwd=self.repo)
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(EXAMPLE, ensure_ascii=False))
        run_cli("evidence", "checklist", "--task", "demo42", cwd=self.repo)
        run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        report = (self.repo / "evidence/demo42/report.html").read_text(encoding="utf-8")
        images = json.loads(re.search(r'id="evidence-images">(.*?)</script>', report, flags=re.DOTALL).group(1))
        self.assertEqual(list(images), ["demo42-TC01_create-allday-qty3/step02_memo-lines.png"])


class SummaryWritingTest(unittest.TestCase):
    """Summary sections are lists, one fact per line (E2E-013)."""

    def test_the_example_checklist_is_written_as_lists(self):
        self.assertEqual([finding.message for finding in evidence.checklist_findings(EXAMPLE)], [])

    def test_a_paragraph_with_two_sentences_or_over_100_characters_is_flagged(self):
        self.assertTrue(evidence.is_wall_of_text("Synthetic example. Khi phòng áp dụng giá cả ngày, thiết bị tính khác."))
        self.assertTrue(evidence.is_wall_of_text("cái đầu theo giá cả ngày; từ cái thứ hai theo giá thường"))
        self.assertTrue(evidence.is_wall_of_text("x" * 101))
        self.assertFalse(evidence.is_wall_of_text("Memo (incl. tax) = 3,600 × 1.10 = 3,960"))
        data = copy.deepcopy(EXAMPLE)
        data["summary"] = "Synthetic example. Khi phòng áp dụng giá cả ngày thì thiết bị tính giá khác."
        messages = [finding.message for finding in evidence.checklist_findings(data)]
        self.assertTrue(any(message.startswith("summary:") for message in messages), messages)

    def test_a_summary_list_renders_as_bullets(self):
        data = copy.deepcopy(EXAMPLE)
        data["summary"] = ["Phòng cả ngày: cái đầu theo giá cả ngày", "Từ cái thứ hai: giá thường"]
        self.assertEqual(evidence.validate_checklist(data), [])
        page = evidence.render_checklist(data)
        self.assertIn('<ul class="lead lead-list"><li>Phòng cả ngày: cái đầu theo giá cả ngày</li>', page)

    def test_long_prose_line_outside_tables_is_flagged(self):
        repo = make_temp_dir(self)
        init_git_repo(repo)
        write(repo, "README.md", "demo\n")
        commit_all(repo)
        run_cli("evidence", "init", "--task", "demo42", cwd=repo)
        write(repo, "evidence/demo42/checklist.json", json.dumps(EXAMPLE, ensure_ascii=False))
        run_cli("evidence", "checklist", "--task", "demo42", cwd=repo)
        task_dir = repo / "evidence/demo42"
        long_line = "Memo, detail and PDF were all checked and " * 6
        write(task_dir, "demo42-TC02_short-time-no-allday/step01_memo.png", PNG_1PX)
        write(task_dir, "demo42-TC02_short-time-no-allday/summary_demo42-TC02.md",
              summary("demo42-TC02", "OK", f"`step01_memo.png`\n\n## Notes\n\n- short bullet\n\n## Conclusion\n\n{long_line}\n"))
        _, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=repo)
        prose = [finding for finding in payload["findings"] if finding["rule_id"] == "EVIDENCE-SUMMARY-PROSE"]
        self.assertEqual(len(prose), 1, payload["findings"])
        self.assertIn("Conclusion", prose[0]["message"])


class RawOriginalTest(unittest.TestCase):
    """Every framed step image keeps its unframed original in <case>/raw/ under the same name."""

    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "demo\n")
        commit_all(self.repo)
        run_cli("evidence", "init", "--task", "demo42", cwd=self.repo)
        write(self.repo, "evidence/demo42/checklist.json", json.dumps(EXAMPLE, ensure_ascii=False))
        run_cli("evidence", "checklist", "--task", "demo42", cwd=self.repo)
        self.case_dir = self.repo / "evidence/demo42/demo42-TC01_create-allday-qty3"

    def raw_findings(self) -> list[dict]:
        _, payload = run_cli_json("evidence", "report", "--task", "demo42", cwd=self.repo)
        return [finding for finding in payload["findings"] if finding["rule_id"] == "EVIDENCE-RAW-MISSING"]

    def test_a_step_image_without_its_original_is_reported(self):
        write(self.case_dir, "step01_room-a.png", PNG_1PX)
        findings = self.raw_findings()
        self.assertEqual([finding["severity"] for finding in findings], ["low"])
        self.assertIn("raw/step01_room-a.png", findings[0]["message"])

    def test_a_step_image_with_its_original_and_a_testers_screenshot_are_not_reported(self):
        write(self.case_dir, "step01_room-a.png", PNG_1PX)
        write(self.case_dir, "raw/step01_room-a.png", PNG_1PX)
        write(self.case_dir, "Screenshot 2026-12-01 at 10.00.00.png", PNG_1PX)
        self.assertEqual(self.raw_findings(), [])


class CaseValuesTest(unittest.TestCase):
    """The "Values to check" table of a case, from the summary's "What the image shows" cells."""

    def test_same_text_on_steps_far_apart_stays_two_rows(self):
        entry = {"steps": {2: {"status": "PASS", "observed": ["1: 合計 = 2,200円"]},
                           5: {"status": "PASS", "observed": ["1: 合計 = 2,200円"]}}}
        table = evidence._case_values_html(entry, range(1, 6))
        steps = re.findall(r'<td class="snum">([^<]+)</td>', table)
        self.assertEqual(steps, ["02", "05"])


class StepTableTest(unittest.TestCase):
    def test_ranges_continuations_and_worst_status(self):
        steps = evidence.parse_step_table(
            "| Step | Checklist action | Image | What the image shows | Result |\n|---|---|---|---|---|\n"
            "| 2-3 | both | `step02-03_form.png` | form | PASS |\n| 3 | memo | `step03b_memo.png` | wrong | **NG** |\n"
            "| 4 | pdf | `step04a_pdf.png` | top | PASS |\n| (tiếp) | pdf | | no total visible | NO EVIDENCE |\n")
        self.assertEqual(steps[2]["status"], "PASS")
        self.assertEqual(steps[3]["status"], "NG")
        self.assertEqual(steps[3]["images"], ["step02-03_form.png", "step03b_memo.png"])
        self.assertEqual(steps[4]["status"], "NO_EVIDENCE", "a continuation row belongs to the previous step")
        self.assertEqual(steps[4]["observed"], ["top", "no total visible"])


class HighlightAssetTest(unittest.TestCase):
    """The red-frame helper the skill injects before each step screenshot (E2E-004)."""

    ASSET = REPO_ROOT / "skills/e2e-evidence/assets/highlight.js"

    def test_asset_exposes_draw_and_clear_and_the_skill_points_to_it(self):
        source = self.ASSET.read_text(encoding="utf-8")
        for name in ("global.e2eHighlight = e2eHighlight", "global.e2eClearHighlight = e2eClearHighlight"):
            self.assertIn(name, source)
        for kind in ("'area'", "'title'"):
            self.assertIn(kind, source, "area and title frames are drawn differently from values")
        self.assertIn("pointer-events:none", source, "the overlay must not intercept clicks of the next step")
        skill = (REPO_ROOT / "skills/e2e-evidence/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("(assets/highlight.js)", skill)
        capture = (REPO_ROOT / "skills/e2e-evidence/references/run-and-capture.md").read_text(encoding="utf-8")
        self.assertIn("e2eHighlight", capture)
        self.assertIn("raw/", capture, "a given screenshot keeps its original next to the framed copy")

    @unittest.skipUnless(HAS_CHROMIUM, "Playwright for Python with Chromium is not installed")
    def test_a_label_not_in_the_systems_language_gets_a_warning(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.set_content('<div id="total" style="margin:40px">合計 3,300円</div>')
            page.add_script_tag(path=str(self.ASSET))
            results = page.evaluate("""() => window.e2eHighlight([
                {kind: 'area', selector: '#total', label: 'Bước 3 · Tổng tiền'},
                {kind: 'value', selector: '#total', label: 'Tổng tiền = 3,300円'},
                {kind: 'value', selector: '#total', label: '合計 = 3,300円'}], {language: 'ja'})""")
            browser.close()
        self.assertTrue(results[0].get("languageWarning"), "a Vietnamese caption on a Japanese system")
        self.assertTrue(results[1].get("languageWarning"), "円 alone does not make a Vietnamese label Japanese")
        self.assertNotIn("languageWarning", results[2])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_asset_is_valid_javascript(self):
        completed = subprocess.run(["node", "--check", str(self.ASSET)], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)


# Stands in for the `playwright` package: records what the sample does, and that drawing frames scrolls the page.
PLAYWRIGHT_STUB = """
const fs = require('fs');
const calls = [];
let framed = false;
let position = 'top';
global.window = {
  e2eHighlight(targets, options = {}) {
    framed = true;
    if (options.scroll !== false) {
      position = JSON.stringify(targets[0]);
    }
    calls.push({ call: 'highlight', targets, options });
    return targets.map((target, index) => ({ index, found: true }));
  },
  e2eClearHighlight() { framed = false; },
};
const page = {
  on() {},
  async goto() { framed = false; position = 'top'; },
  async fill() {},
  async waitForTimeout() {},
  async addScriptTag() {},
  async evaluate(run, argument) { return run(argument); },
  async screenshot({ path }) { calls.push({ call: 'screenshot', path, framed, position }); },
};
const browser = {
  async newPage(options) { calls.push({ call: 'newPage', options }); return page; },
  async close() { fs.writeFileSync('calls.json', JSON.stringify(calls)); },
};
module.exports = { chromium: { async launch() { return browser; } } };
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class CaptureSampleTest(unittest.TestCase):
    """The capture script agents copy from run-and-capture.md follows E2E-004, E2E-017 and E2E-018 itself."""

    def setUp(self):
        self.folder = make_temp_dir(self)
        document = (REPO_ROOT / "skills/e2e-evidence/references/run-and-capture.md").read_text(encoding="utf-8")
        script = re.search(r"```js\n(// capture\.cjs.*?)```", document, re.DOTALL).group(1)
        script = script.replace("/abs/path/<root>/<task>", (self.folder / "task").as_posix())
        (self.folder / "task").mkdir()
        write(self.folder, "node_modules/playwright/index.js", PLAYWRIGHT_STUB)
        (self.folder / "capture.cjs").write_text(script, encoding="utf-8")
        completed = subprocess.run(["node", "capture.cjs"], cwd=self.folder, capture_output=True, text=True,
                                   encoding="utf-8", check=False, timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.calls = json.loads((self.folder / "calls.json").read_text(encoding="utf-8"))

    def images(self, folder_name):
        """The recorded screenshots saved in one folder of the case, by file name."""
        shots = [call for call in self.calls if call["call"] == "screenshot"]
        return {Path(shot["path"]).name: shot for shot in shots if Path(shot["path"]).parent.name == folder_name}

    def test_every_step_has_a_raw_original_of_the_same_view_and_a_framed_image(self):
        framed_images, originals = self.images("output"), self.images("raw")
        self.assertEqual(len(framed_images), 2)
        self.assertEqual(sorted(originals), sorted(framed_images))
        for name, image in framed_images.items():
            self.assertTrue(image["framed"], f"{name}: the step image has no frames")
            self.assertFalse(originals[name]["framed"], f"{name}: the raw original is drawn on")
            self.assertEqual(originals[name]["position"], image["position"], f"{name}: the page scrolled in between")

    def test_the_page_and_the_labels_follow_the_capture_rules(self):
        page_options = next(call["options"] for call in self.calls if call["call"] == "newPage")
        self.assertEqual(page_options["viewport"], {"width": 1440, "height": 900})
        self.assertEqual(page_options.get("deviceScaleFactor"), 2)
        for call in self.calls:
            if call["call"] == "highlight":
                self.assertEqual(call["options"].get("language"), "ja")
                self.assertTrue([target for target in call["targets"] if target.get("kind") == "area" and target.get("label")],
                                "an area frame carries the caption of the step")

    def test_the_log_has_a_block_per_step(self):
        log = (self.folder / "task/output.log").read_text(encoding="utf-8")
        for step in ("01", "02"):
            self.assertIn(f"  Step {step} start ", log)
            self.assertIn(f"  Step {step} end ", log)
        self.assertEqual(log.count(" SHOT "), 2)


class StepImageFolderTest(unittest.TestCase):
    """Step images live in output/ and raw/ of the case (E2E-018); no document sends them to the case folder itself."""

    def test_no_document_saves_a_step_image_straight_into_the_case_folder(self):
        skill = REPO_ROOT / "skills/e2e-evidence"
        documents = [skill / "SKILL.md", *skill.glob("references/*.md"), *skill.glob("agents/*.md"), *skill.glob("assets/*.js")]
        for document in documents:
            text = document.read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"<case(?: dir| folder)?>/step\w+", text), [], document.name)
            self.assertNotIn("straight into the case folder", text, document.name)


class MarkdownTest(unittest.TestCase):
    def test_tables_lists_and_escaping(self):
        rendered = evidence.markdown_html("# T\n\n| a | b |\n|---|---|\n| `x` | <b>y</b> |\n\n- one\n- **two**\n")
        self.assertIn("<table class=\"md\"><tr><th>a</th><th>b</th></tr><tr><td><code>x</code></td>", rendered)
        self.assertIn("&lt;b&gt;y&lt;/b&gt;", rendered)
        self.assertIn("<li><b>two</b></li>", rendered)

    def test_nested_lists_follow_indentation_and_split_by_type(self):
        rendered = evidence.markdown_html("- a\n  - a1\n  - a2\n- b\n1. x\n   - x1\n2. y")
        self.assertEqual(rendered, "<ul><li>a<ul><li>a1</li><li>a2</li></ul></li><li>b</li></ul>"
                                   "<ol><li>x<ul><li>x1</li></ul></li><li>y</li></ol>")

    def test_callouts_and_check_items_highlight_what_matters(self):
        rendered = evidence.markdown_html("> **NG**: PDF shows 2,200円\n> expected 3,300円\n\n- [x] memo checked\n- [ ] PDF")
        self.assertIn('<blockquote class="callout"><p><b>NG</b>: PDF shows 2,200円</p><p>expected 3,300円</p></blockquote>',
                      rendered)
        self.assertIn('<li class="check done"><input type="checkbox" disabled checked aria-label="done"> memo checked</li>',
                      rendered)
        self.assertIn('<li class="check"><input type="checkbox" disabled aria-label="open"> PDF</li>', rendered)


if __name__ == "__main__":
    unittest.main()
