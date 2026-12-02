"""Retention: installer backups, run folders and check logs keep only the newest few entries."""

import importlib.util
import os
import subprocess
import sys
import unittest

from devskills.runs import prune_check_logs, start_run
from tests._support import REPO_ROOT, init_git_repo, make_temp_dir, write

INSTALLER = REPO_ROOT / "agent-skills.py"
installer_spec = importlib.util.spec_from_file_location("agent_skills_installer_retention", INSTALLER)
installer_module = importlib.util.module_from_spec(installer_spec)
installer_spec.loader.exec_module(installer_module)

OLD_BACKUP_STAMPS = [f"2020010{day}T000000000000Z" for day in range(1, 6)]


class InstallerBackupRetentionTest(unittest.TestCase):
    def setUp(self):
        self.target = make_temp_dir(self) / "skills"
        self.backups = make_temp_dir(self)

    def installer(self, *args, keep=None):
        env = dict(os.environ, DEVSKILLS_BACKUP_DIR=str(self.backups), DEVSKILLS_VENV=str(self.backups / "no-venv-here"))
        env.pop("DEVSKILLS_BACKUP_KEEP", None)
        if keep is not None:
            env["DEVSKILLS_BACKUP_KEEP"] = str(keep)
        return subprocess.run([sys.executable, str(INSTALLER), *args, "--target-dir", str(self.target)],
                              capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

    def target_backup_dir(self):
        slug = installer_module.re.sub(r"[^A-Za-z0-9]+", "_", str(self.target)).strip("_")[-80:]
        return self.backups / slug

    def seed_old_backups(self):
        for stamp in OLD_BACKUP_STAMPS:
            write(self.target_backup_dir(), f"{stamp}/test-safely/SKILL.md", f"old {stamp}")
        write(self.target_backup_dir(), "keep-me/notes.txt", "not a backup stamp")

    def test_forced_update_keeps_three_newest_backups(self):
        self.assertEqual(self.installer("install", "--skills", "test-safely").returncode, 0)
        self.seed_old_backups()

        completed = self.installer("update", "--skills", "test-safely", "--force")

        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        remaining = sorted(path.name for path in self.target_backup_dir().iterdir())
        stamps = [name for name in remaining if name != "keep-me"]
        self.assertEqual(len(stamps), 3, remaining)
        self.assertEqual(stamps[:2], OLD_BACKUP_STAMPS[-2:], "the two newest older backups stay")
        self.assertNotIn(stamps[2], OLD_BACKUP_STAMPS, "the backup this update just wrote stays")
        self.assertIn("keep-me", remaining, "folders that are not backup stamps are never removed")
        self.assertIn("removed 3 old backup(s)", completed.stdout)

    def test_an_update_also_prunes_targets_that_were_not_updated(self):
        # A target updated less often (e.g. ~/.agents/skills) used to keep every backup it ever had.
        other = self.backups / "Users_someone_other_skills"
        for stamp in OLD_BACKUP_STAMPS:
            write(other, f"{stamp}/test-safely/SKILL.md", f"old {stamp}")
        self.assertEqual(self.installer("install", "--skills", "test-safely").returncode, 0)

        completed = self.installer("update", "--skills", "test-safely", "--force")

        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(sorted(path.name for path in other.iterdir()), OLD_BACKUP_STAMPS[-3:])

    def test_keep_count_comes_from_environment(self):
        self.assertEqual(self.installer("install", "--skills", "test-safely").returncode, 0)
        self.seed_old_backups()

        completed = self.installer("update", "--skills", "test-safely", "--force", keep=2)

        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        stamps = [path.name for path in self.target_backup_dir().iterdir() if path.name != "keep-me"]
        self.assertEqual(len(stamps), 2, stamps)

    def test_dry_run_removes_nothing(self):
        self.assertEqual(self.installer("install", "--skills", "test-safely").returncode, 0)
        self.seed_old_backups()

        self.assertEqual(self.installer("update", "--skills", "test-safely", "--force", "--dry-run").returncode, 0)

        stamps = [path.name for path in self.target_backup_dir().iterdir() if path.name != "keep-me"]
        self.assertEqual(sorted(stamps), OLD_BACKUP_STAMPS)

    def test_rollback_still_restores_after_pruning(self):
        self.assertEqual(self.installer("install", "--skills", "test-safely").returncode, 0)
        installed = (self.target / "test-safely" / "SKILL.md").read_bytes()
        self.seed_old_backups()
        self.assertEqual(self.installer("update", "--skills", "test-safely", "--force").returncode, 0)

        self.assertEqual(self.installer("rollback").returncode, 0)

        self.assertEqual((self.target / "test-safely" / "SKILL.md").read_bytes(), installed)
        stamps = [path.name for path in self.target_backup_dir().iterdir() if path.name != "keep-me"]
        self.assertEqual(len(stamps), 3, "rollback's own backup is pruned to the same limit")

    def test_agent_rules_backups_keep_newest_per_file(self):
        rules_dir = self.backups / "agent-rules"
        for stamp in OLD_BACKUP_STAMPS:
            write(rules_dir, f"{stamp}-Users_me_claude_CLAUDE_md", stamp)
        write(rules_dir, f"{OLD_BACKUP_STAMPS[0]}-Users_me_codex_AGENTS_md", "codex")
        write(rules_dir, "hand-copied.md", "not a stamped backup")

        removed = installer_module.prune_agent_rules_backups(rules_dir, keep=3)

        self.assertEqual(len(removed), 2)
        remaining = sorted(path.name for path in rules_dir.iterdir())
        self.assertEqual(remaining, sorted([
            *(f"{stamp}-Users_me_claude_CLAUDE_md" for stamp in OLD_BACKUP_STAMPS[-3:]),
            f"{OLD_BACKUP_STAMPS[0]}-Users_me_codex_AGENTS_md",
            "hand-copied.md",
        ]))


class ProjectStateRetentionTest(unittest.TestCase):
    def setUp(self):
        self.repo = make_temp_dir(self)
        init_git_repo(self.repo)
        self.runs = self.repo / ".devskills" / "runs"

    def test_start_run_keeps_three_newest_runs(self):
        old_runs = [f"2020010{day}-000000-abcd" for day in range(1, 6)]
        for run_id in old_runs:
            write(self.runs, f"{run_id}/run.json", "{}")
        write(self.runs, "custom-run/run.json", "{}")

        metadata = start_run(self.repo, None, None)

        remaining = sorted(path.name for path in self.runs.iterdir())
        self.assertIn(metadata["run_id"], remaining, "the run just started is never removed")
        self.assertIn("custom-run", remaining, "runs with a hand-picked id are never removed")
        self.assertEqual(sorted(set(remaining) - {"custom-run", metadata["run_id"]}), old_runs[-2:])

    def test_check_logs_keep_three_newest_per_check(self):
        logs = self.repo / ".devskills" / "logs"
        unit_logs = [f"tests.unit-2020010{day}-000000" for day in range(1, 6)]
        lint_logs = [f"lint-2020010{day}-000000" for day in range(1, 3)]
        for name in [*unit_logs, *lint_logs]:
            write(logs, f"{name}/attempt1.stdout.log", "output")
        write(logs, "notes/readme.txt", "not a check log")

        prune_check_logs(logs, keep=3)

        remaining = sorted(path.name for path in logs.iterdir())
        self.assertEqual(remaining, sorted([*unit_logs[-3:], *lint_logs, "notes"]))


if __name__ == "__main__":
    unittest.main()
