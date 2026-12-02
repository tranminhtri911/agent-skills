"""Closeout (CLOSE-001): list old versions and caches, delete only what the user picked."""

import os
import unittest

from tests._support import commit_all, init_git_repo, make_temp_dir, run_cli, run_cli_json, write

BASE_TIME = 1_700_000_000


def write_aged(root, relative, age_order, content="x"):
    """Write a file whose mtime grows with `age_order`, so the newest version is known."""
    path = write(root, relative, content)
    timestamp = BASE_TIME + age_order
    os.utime(path, (timestamp, timestamp))
    return path


class CloseoutTest(unittest.TestCase):
    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        write(self.repo, "README.md", "fixture")
        commit_all(self.repo)

    def closeout(self, *args):
        code, payload = run_cli_json("closeout", "--repo", str(self.repo), *args)
        self.assertEqual(code, 0, payload)
        return payload

    def paths_of(self, payload, category=None):
        return sorted(item["path"] for item in payload["candidates"] if category in (None, item["category"]))

    def test_listing_keeps_the_newest_version_and_deletes_nothing(self):
        evidence = self.repo / "evidence"
        write_aged(evidence, "step01-20260101-100000.png", 1)
        write_aged(evidence, "step01-20260102-100000.png", 2)
        write_aged(evidence, "step01-20260103-100000.png", 3)
        write_aged(evidence, "plan.html", 1)
        write_aged(evidence, "plan_v2.html", 2)
        write_aged(evidence, "single-20260101-100000.png", 1)

        payload = self.closeout("--path", str(evidence))

        self.assertEqual(self.paths_of(payload, "old_versions"), [
            "evidence/plan.html", "evidence/step01-20260101-100000.png", "evidence/step01-20260102-100000.png"])
        kept = {item["path"]: item["kept"] for item in payload["candidates"]}
        self.assertEqual(kept["evidence/plan.html"], "plan_v2.html")
        self.assertTrue((evidence / "step01-20260101-100000.png").exists(), "a listing never deletes")
        self.assertIn("why", payload["categories"]["old_versions"])

    def test_newest_comes_from_the_name_not_the_modification_time(self):
        evidence = self.repo / "evidence"
        write_aged(evidence, "shot-20260102-100000.png", 1)
        write_aged(evidence, "shot-20260101-100000.png", 2)
        write_aged(evidence, "plan_v10.html", 1)
        write_aged(evidence, "plan_v9.html", 2)
        write_aged(evidence, "plan.html", 3)

        payload = self.closeout("--older-than-days", "0")

        kept = {item["path"]: item["kept"] for item in payload["candidates"]}
        self.assertEqual(kept, {"evidence/shot-20260101-100000.png": "shot-20260102-100000.png",
                                "evidence/plan_v9.html": "plan_v10.html",
                                "evidence/plan.html": "plan_v10.html"},
                         "a later date or higher number wins even when touched earlier; the plain name is the oldest")

    def test_runs_and_logs_keep_newest_and_hand_named_entries_stay(self):
        runs = self.repo / ".devskills" / "runs"
        logs = self.repo / ".devskills" / "logs"
        write_aged(runs, "20260101-000000-aaaa/run.json", 1)
        write_aged(runs, "20260102-000000-bbbb/run.json", 2)
        write_aged(runs, "baseline/run.json", 0)
        write_aged(logs, "tests.unit-20260101-000000/out.log", 1)
        write_aged(logs, "tests.unit-20260102-000000/out.log", 2)
        os.utime(runs / "20260101-000000-aaaa", (BASE_TIME + 1, BASE_TIME + 1))
        os.utime(runs / "20260102-000000-bbbb", (BASE_TIME + 2, BASE_TIME + 2))
        os.utime(logs / "tests.unit-20260101-000000", (BASE_TIME + 1, BASE_TIME + 1))
        os.utime(logs / "tests.unit-20260102-000000", (BASE_TIME + 2, BASE_TIME + 2))

        payload = self.closeout()

        self.assertEqual(self.paths_of(payload, "old_runs"), [".devskills/runs/20260101-000000-aaaa"])
        self.assertEqual(self.paths_of(payload, "old_logs"), [".devskills/logs/tests.unit-20260101-000000"])

    def test_tracked_files_and_shared_caches_are_never_candidates(self):
        write_aged(self.repo, "docs/report_v1.md", 1)
        write_aged(self.repo, "docs/report_v2.md", 2)
        write(self.repo, "pkg/__pycache__/mod.cpython-311.pyc", "bytecode")
        write(self.repo, "node_modules/lib/__pycache__/x.pyc", "bytecode")
        commit_all(self.repo, "track docs")
        write(self.repo, "pkg/sub/__pycache__/other.pyc", "bytecode")

        payload = self.closeout("--path", str(self.repo / "docs"))

        self.assertEqual(self.paths_of(payload, "old_versions"), [], "tracked versions belong to git")
        self.assertEqual(self.paths_of(payload, "cache"), ["pkg/sub/__pycache__"])

    def test_delete_removes_only_the_picked_ids(self):
        evidence = self.repo / "evidence"
        write_aged(evidence, "shot-20260101-100000.png", 1)
        write_aged(evidence, "shot-20260102-100000.png", 2)
        write(self.repo, "pkg/__pycache__/mod.pyc", "bytecode")
        listing = self.closeout("--path", str(evidence))
        picked = [item["id"] for item in listing["candidates"] if item["category"] == "old_versions"]

        result = self.closeout("--path", str(evidence), "--delete", *picked)

        self.assertEqual([item["path"] for item in result["removed"]], ["evidence/shot-20260101-100000.png"])
        self.assertFalse((evidence / "shot-20260101-100000.png").exists())
        self.assertTrue((evidence / "shot-20260102-100000.png").exists(), "the newest version stays")
        self.assertTrue((self.repo / "pkg" / "__pycache__").exists(), "caches not picked stay")

    def test_artifacts_unchanged_for_days_are_stale_and_recent_ones_stay(self):
        old_time = BASE_TIME
        evidence = self.repo / "evidence"
        old_task = write(evidence, "no61/case1/step01_open.png", "image")
        write(evidence, "no62/case1/step01_open.png", "image")
        old_run = write(self.repo, ".devskills/runs/20200101-000000-aaaa/run.json", "{}")
        write(self.repo, ".devskills/runs/baseline/run.json", "{}")
        for path in (old_task, old_task.parent, old_task.parent.parent, old_run, old_run.parent):
            os.utime(path, (old_time, old_time))
        baseline = self.repo / ".devskills" / "runs" / "baseline"
        for path in (baseline / "run.json", baseline):
            os.utime(path, (old_time, old_time))

        payload = self.closeout()

        self.assertEqual(self.paths_of(payload, "stale"), [".devskills/runs/20200101-000000-aaaa", "evidence/no61"])
        self.assertEqual(self.paths_of(self.closeout("--older-than-days", "0"), "stale"), [], "0 turns age off")

    def test_dialog_lists_paths_and_sizes_with_keep_everything_first(self):
        evidence = self.repo / "evidence"
        write_aged(evidence, "shot-20260101-100000.png", 1, "x" * 4096)
        write_aged(evidence, "shot-20260102-100000.png", 2)
        write(self.repo, "pkg/__pycache__/mod.pyc", "bytecode")

        payload = self.closeout()
        dialog = payload["dialog"]

        self.assertEqual(dialog["options"][0]["ids"], [], "keep everything comes first and deletes nothing")
        labels = [option["label"] for option in dialog["options"][1:]]
        self.assertTrue(labels[0].startswith("Older versions of the same file · 4.0 KB"), labels)
        self.assertIn("largest evidence/shot-20260101-100000.png (4.0 KB)", dialog["options"][1]["description"])
        self.assertNotIn("\n", dialog["question"], "the question field renders as one line: title and question only")
        self.assertTrue(dialog["question"].startswith("🧹 Dọn dẹp · local"))
        self.assertTrue(all(line.startswith("- ") for line in dialog["summary"]), "details go to the reply as a list")
        self.assertIn("Can be freed", dialog["summary"][0])
        self.assertTrue(dialog["multiSelect"])
        self.assertEqual(sum(len(option["ids"]) for option in dialog["options"]), len(payload["candidates"]))
        self.assertTrue(all(line.startswith("- [ ] ") for line in payload["checklist"]))

    def test_more_categories_than_options_are_merged_so_every_id_stays_pickable(self):
        evidence = self.repo / "evidence"
        write_aged(evidence, "a-20260101-100000.png", 1)
        write_aged(evidence, "a-20260102-100000.png", 2)
        write_aged(self.repo, ".devskills/logs/tests.unit-20260101-000000/out.log", 1)
        write_aged(self.repo, ".devskills/logs/tests.unit-20260102-000000/out.log", 2)
        write_aged(self.repo, ".devskills/runs/20260101-000000-aaaa/run.json", 1)
        write_aged(self.repo, ".devskills/runs/20260102-000000-bbbb/run.json", 2)
        write(self.repo, "pkg/__pycache__/mod.pyc", "bytecode")

        dialog = self.closeout("--older-than-days", "0")["dialog"]

        self.assertEqual(len(dialog["options"]), 4, "AskUserQuestion shows at most 4 options")
        self.assertTrue(dialog["options"][-1]["label"].startswith("Other: "))

    def test_unknown_id_is_a_usage_error(self):
        completed = run_cli("closeout", "--repo", str(self.repo), "--delete", "ffffff")
        self.assertEqual(completed.returncode, 2, completed.stderr)


if __name__ == "__main__":
    unittest.main()
