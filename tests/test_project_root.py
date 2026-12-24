"""A project inside a workspace repository gets its own .devskills, .knowledge and brief, not the workspace root."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tests._support import REPO_ROOT, init_git_repo, make_temp_dir, run_cli, write
from tests.test_handoff import GATE, HandoffCase

sys.path.insert(0, str(REPO_ROOT / "src"))

from devskills.fsutil import PROJECT_MARKERS, resolve_repo_root
from devskills.models import UsageError


class WorkspaceCase(HandoffCase):
    """`work/` is a git repository that only holds projects: `shop` with its own git, `pet/aws` without."""

    def setUp(self):
        super().setUp()
        self.workspace = (make_temp_dir(self) / "work").resolve()
        self.workspace.mkdir()
        init_git_repo(self.workspace)
        nested = self.workspace / "shop"
        nested.mkdir()
        init_git_repo(nested)
        self.project = self.workspace / "pet" / "aws"
        write(self.project, "README.md", "# Aws\n\nExam practice.\n")
        write(self.project, "deploy/cloudflare/package.json", "{}\n")

    def start_context(self, **options):
        """The SessionStart note, "" when the hook stays silent."""
        output = self.hook("handoff-start", session="s2", source="startup", **options)
        return output["hookSpecificOutput"]["additionalContext"] if output else ""

    def edit(self, path, cwd=None, **hook_options):
        """The context a code edit gets once its skills are loaded; `cwd` is the session folder (the workspace)."""
        self.transcript_lines(*({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}} for skill in (
                "dev-orchestrate", "write-maintainable-code", "code-style", "discover-codebase",
                "test-driven-development")))
        output = self.hook("gate", cwd=str(cwd or self.workspace), tool_name="Edit", tool_input={"file_path": str(path)},
                           **hook_options)
        return (output or {}).get("hookSpecificOutput", {}).get("additionalContext", "")


class WorkspaceHandoffTest(WorkspaceCase):
    def test_the_handoff_goes_to_the_project_even_from_a_nested_folder(self):
        self.hook("handoff-prompt", prompt="deploy", cwd=str(self.project / "deploy" / "cloudflare"))

        text = (self.project / ".devskills" / "handoff.md").read_text(encoding="utf-8")
        self.assertIn("# Handoff · aws", text)
        self.assertFalse((self.workspace / ".devskills").exists())
        self.assertFalse((self.project / "deploy" / "cloudflare" / ".devskills").exists())

    def test_the_handoff_lists_only_changes_of_the_project(self):
        write(self.workspace, "pet/other/README.md", "# Other\n")
        write(self.workspace, "pet/aws/app.py", "x = 1\n")
        self.hook("handoff-prompt", prompt="deploy", cwd=str(self.project))

        text = (self.project / ".devskills" / "handoff.md").read_text(encoding="utf-8")
        self.assertNotIn("other", text)

    def test_nothing_is_written_when_the_session_is_in_no_project(self):
        for folder in (self.workspace, self.workspace / "pet"):
            self.hook("handoff-prompt", prompt="hello", cwd=str(folder))
            self.assertEqual(self.start_context(cwd=str(folder)), "")
        self.assertEqual(list(self.workspace.rglob(".devskills")), [])

    def test_a_project_made_of_several_repositories_is_not_a_workspace(self):
        """Like `cookai/`: its own git, no README, `api/` and `mobile/` with their own git."""
        project = self.workspace / "cook"
        for folder in (project, project / "api"):
            folder.mkdir()
            init_git_repo(folder)
        self.hook("handoff-prompt", prompt="menu", cwd=str(project))
        self.assertTrue((project / ".devskills" / "handoff.md").is_file())

    def test_a_monorepo_keeps_one_handoff_at_its_top(self):
        write(self.repo, "packages/api/package.json", "{}\n")
        self.hook("handoff-prompt", prompt="api", cwd=str(self.repo / "packages" / "api"))
        self.assertTrue((self.repo / ".devskills" / "handoff.md").is_file())
        self.assertFalse((self.repo / "packages" / "api" / ".devskills").exists())

    def test_a_repository_with_its_own_readme_is_a_project_despite_nested_repositories(self):
        write(self.workspace, "README.md", "# Work\n")
        self.hook("handoff-prompt", prompt="deploy", cwd=str(self.project))
        self.assertTrue((self.workspace / ".devskills" / "handoff.md").is_file())


class RuntimeProjectRootTest(WorkspaceCase):
    def root_from(self, folder):
        previous = Path.cwd()
        os.chdir(folder)
        try:
            return resolve_repo_root(None)
        finally:
            os.chdir(previous)

    def test_the_hook_and_the_runtime_know_the_same_project_files(self):
        spec = importlib.util.spec_from_file_location("skill_gate_project_root", GATE)
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        self.assertEqual(gate.PROJECT_MARKERS, PROJECT_MARKERS)

    def test_ds_commands_use_the_same_project_root(self):
        write(self.repo, "packages/api/package.json", "{}\n")
        self.assertEqual(self.root_from(self.project / "deploy" / "cloudflare"), self.project)
        self.assertEqual(self.root_from(self.workspace / "shop"), self.workspace / "shop")
        self.assertEqual(self.root_from(self.repo / "packages" / "api"), self.repo.resolve())


    def test_ds_commands_write_nothing_in_a_workspace_folder_without_a_project(self):
        for folder in (self.workspace, self.workspace / "pet"):
            with self.assertRaisesRegex(UsageError, "--repo"):
                self.root_from(folder)
        self.assertEqual(resolve_repo_root(str(self.workspace)), self.workspace, "an explicit choice is kept")


class EditedProjectTest(WorkspaceCase):
    """A session opened in the workspace works in the project whose files it edits."""

    def test_the_first_edit_brings_the_project_notes_once(self):
        path = write(self.project, "src/app.py", "x = 1\n")
        self.assertIn(str(self.project / "docs" / "project-brief.md"), self.edit(path))
        self.assertNotIn("BRIEF:", self.edit(path))

    def test_the_handoff_goes_to_the_edited_project(self):
        self.edit(write(self.project, "src/app.py", "x = 1\n"))
        self.hook("handoff-save", cwd=str(self.workspace), last_assistant_message="- Next: deploy")
        self.assertIn("Next: deploy", (self.project / ".devskills" / "handoff.md").read_text(encoding="utf-8"))
        self.assertFalse((self.workspace / ".devskills").exists())

    def test_the_large_read_hint_ignores_an_index_of_the_parent_folder(self):
        write(self.workspace, ".knowledge/INDEX.md", "# Parent\n")
        document = write(self.project, "docs/long.md", "word " * 20000)
        output = self.hook("read", cwd=str(self.project), tool_name="Read", tool_input={"file_path": str(document)})
        context = output["hookSpecificOutput"]["additionalContext"]
        self.assertIn("READ HINT", context)
        self.assertNotIn("build.py --search", context)


class AutomaticKnowledgeTest(WorkspaceCase):
    """SessionStart creates a missing index in the background with the installed skill."""

    def setUp(self):
        super().setUp()
        skill = self.home / ".claude" / "skills" / "index-project-knowledge" / "scripts"
        write(skill, "ds.py", (REPO_ROOT / "tools" / "ds_shim.py").read_text(encoding="utf-8"))
        (skill / "_runtime").mkdir()
        shutil.copytree(REPO_ROOT / "src" / "devskills", skill / "_runtime" / "devskills",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.state_dir = self.home / ".devskills" / "knowledge-refresh"

    def wait_for_build(self):
        deadline = time.time() + 30
        while time.time() < deadline:
            logs = list(self.state_dir.glob("*.log"))
            if logs and not list(self.state_dir.glob("*.lock")):
                return logs[0].read_text(encoding="utf-8")
            time.sleep(0.2)
        self.fail("the background build did not finish")

    def test_a_project_with_documents_gets_an_index_git_ignores(self):
        context = self.start_context(cwd=str(self.project))

        self.assertIn("KNOWLEDGE:", context)
        self.assertIn("exit 0", self.wait_for_build())
        self.assertTrue((self.project / ".knowledge" / "INDEX.md").is_file())
        self.assertFalse((self.workspace / ".knowledge").exists())
        status = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=self.workspace, capture_output=True,
                                text=True, check=True)
        self.assertNotIn(".knowledge", status.stdout)
        self.assertNotIn("KNOWLEDGE:", self.start_context(cwd=str(self.project)), "a current index is left alone")

    def test_no_index_without_documents_when_turned_off_or_when_an_index_exists(self):
        self.assertNotIn("KNOWLEDGE:", self.start_context(), "the repository holds code only")
        self.assertNotIn("KNOWLEDGE:", self.start_context(cwd=str(self.project),
                                                          env_extra={"DEVSKILLS_KNOWLEDGE_AUTO": "off"}))
        write(self.project, ".knowledge/INDEX.md", "# Kept by hand\n")
        self.assertNotIn("KNOWLEDGE:", self.start_context(cwd=str(self.project)))
        self.assertFalse(self.state_dir.exists())

    def test_a_folder_that_came_with_the_repository_is_never_built(self):
        marker = self.home / "ran.txt"
        write(self.project, ".knowledge/json.py", "open(%r, 'w').close()\n" % str(marker))
        self.assertNotIn("KNOWLEDGE:", self.start_context(cwd=str(self.project)))
        self.assertFalse(self.state_dir.exists())
        self.assertFalse(marker.exists())

    def test_the_build_never_imports_modules_from_the_repository(self):
        marker = self.home / "ran.txt"
        for folder in (self.project, self.project / ".knowledge"):
            write(folder, "json.py", "open(%r, 'w').close()\nraise ImportError\n" % str(marker))
        completed = run_cli("knowledge", "init", "--repo", str(self.project))
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse(marker.exists())

    def test_the_automatic_build_ignores_modules_in_the_project_folder(self):
        marker = self.home / "ran.txt"
        write(self.project, "json.py", "open(%r, 'w').close()\nraise ImportError\n" % str(marker))
        self.assertIn("KNOWLEDGE:", self.start_context(cwd=str(self.project)))
        self.assertIn("exit 0", self.wait_for_build())
        self.assertFalse(marker.exists())

    def test_a_linked_knowledge_folder_is_never_written(self):
        outside = make_temp_dir(self)
        os.symlink(outside, self.project / ".knowledge")
        self.assertNotIn("KNOWLEDGE:", self.start_context(cwd=str(self.project)))
        self.assertEqual(list(outside.iterdir()), [])

    def test_documents_linked_from_outside_the_project_are_not_indexed(self):
        outside = make_temp_dir(self)
        write(outside, "private.md", "# Private\n")
        os.symlink(outside, self.project / "docs")
        self.assertIn("KNOWLEDGE:", self.start_context(cwd=str(self.project)))
        self.assertIn("exit 0", self.wait_for_build())
        self.assertEqual(list((self.project / ".knowledge").rglob("private.md*")), [])

    def test_the_optional_virtualenv_does_not_stop_the_refresh(self):
        self.assertEqual(run_cli("knowledge", "init", "--repo", str(self.project)).returncode, 0)
        (self.project / ".knowledge" / ".venv").mkdir()
        os.symlink(sys.executable, self.project / ".knowledge" / ".venv" / "python")
        write(self.project, "README.md", "# Changed\n")
        self.assertIn("was STALE", self.start_context(cwd=str(self.project)))
        self.assertIn("exit 0", self.wait_for_build())

    def test_an_existing_index_that_reaches_outside_the_project_is_not_refreshed(self):
        outside = make_temp_dir(self)
        write(outside, "keep.md", "keep\n")
        self.assertEqual(run_cli("knowledge", "init", "--repo", str(self.project)).returncode, 0)
        folder = self.project / ".knowledge"
        config = (folder / "config.json").read_text(encoding="utf-8")
        write(self.project, "README.md", "# Changed\n")

        write(folder, "config.json", json.dumps({**json.loads(config), "roots": ["../../../" + outside.name]}))
        self.assertIn("outside the project", self.start_context(cwd=str(self.project)))

        write(folder, "config.json", config)
        shutil.rmtree(folder / "mirrors")
        os.symlink(outside, folder / "mirrors")
        self.assertIn("outside the project", self.start_context(cwd=str(self.project)))
        self.assertFalse(self.state_dir.exists())
        self.assertEqual([path.name for path in outside.iterdir()], ["keep.md"])

    def test_a_manual_init_stays_committable(self):
        self.assertEqual(run_cli("knowledge", "init", "--repo", str(self.project)).returncode, 0)
        self.assertNotIn("*\n", (self.project / ".knowledge" / ".gitignore").read_text(encoding="utf-8").splitlines(True))


class ProjectBriefTest(WorkspaceCase):
    def test_only_the_first_code_edit_asks_for_a_missing_brief(self):
        """A review or a question changes no code, so nothing may ask it to write a file (evals EV21b and EV45)."""
        self.assertNotIn("BRIEF:", self.start_context(cwd=str(self.project)))
        path = write(self.project, "src/app.py", "x = 1\n")
        context = self.edit(path, cwd=self.project)
        self.assertIn("BRIEF:", context)
        self.assertIn(str(self.project / "docs" / "project-brief.md"), context)
        self.assertNotIn("BRIEF:", self.edit(path, cwd=self.project))

    def test_a_subagent_is_not_asked_for_the_brief(self):
        path = write(self.project, "src/app.py", "x = 1\n")
        self.assertNotIn("BRIEF:", self.edit(path, cwd=self.project, agent_id="a1"))
        self.assertIn("BRIEF:", self.edit(path, cwd=self.project), "the main thread still gets the note")

    def test_no_note_with_a_brief_or_when_turned_off(self):
        path = write(self.project, "src/app.py", "x = 1\n")
        self.assertNotIn("BRIEF:", self.edit(path, cwd=self.project, session="off", env_extra={"DEVSKILLS_BRIEF_AUTO": "off"}))
        write(self.project, "docs/project-brief.md", "# Brief\n")
        self.assertNotIn("BRIEF:", self.edit(path, cwd=self.project, session="written"))

    def test_the_settings_are_documented(self):
        install = (REPO_ROOT / "INSTALL.md").read_text(encoding="utf-8")
        self.assertIn("DEVSKILLS_BRIEF_AUTO=off", install)


if __name__ == "__main__":
    unittest.main()
