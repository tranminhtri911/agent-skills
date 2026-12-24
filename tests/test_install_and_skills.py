"""Installer lifecycle (install/status/update/rollback/uninstall/guard) and skill package validity."""

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import devskills
from devskills.skillcheck import FrontmatterError, parse_frontmatter, validate_skill
from tests._support import REPO_ROOT, fake_executable, home_env, make_temp_dir, run_cli, write

INSTALLER = REPO_ROOT / "agent-skills.py"
SKILL_NAMES = sorted(path.parent.name for path in (REPO_ROOT / "skills").glob("*/SKILL.md"))


class SkillPackageTest(unittest.TestCase):
    def test_all_skills_validate(self):
        completed = run_cli("validate-skills", str(REPO_ROOT / "skills"))
        self.assertEqual(completed.returncode, 0, completed.stdout)
        self.assertEqual(len(SKILL_NAMES), 21)

    def test_shims_match_the_canonical_copy(self):
        canonical = (REPO_ROOT / "tools" / "ds_shim.py").read_bytes()
        for name in SKILL_NAMES:
            self.assertEqual((REPO_ROOT / "skills" / name / "scripts" / "ds.py").read_bytes(), canonical,
                             f"{name}: run `python3 agent-skills.py sync`")

    def test_shim_runs_from_the_source_tree(self):
        shim = REPO_ROOT / "skills" / "dev-orchestrate" / "scripts" / "ds.py"
        completed = subprocess.run([sys.executable, str(shim), "--version"], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(completed.stdout.strip(), f"devskills {devskills.__version__}", completed.stderr)

    def test_frontmatter_parser(self):
        fields, body, _ = parse_frontmatter('---\nname: x\ndescription: "Use when: quoted"\nmetadata:\n  version: "1"\n---\nBody\n')
        self.assertEqual(fields, {"name": "x", "description": "Use when: quoted", "metadata": {"version": "1"}})
        self.assertEqual(body, "Body\n")
        folded, _, _ = parse_frontmatter("---\nname: x\ndescription: >\n  Use when a\n  b\n---\n")
        self.assertEqual(folded["description"], "Use when a b")
        with self.assertRaises(FrontmatterError):
            parse_frontmatter("---\nname: x\ndescription: Use when: unquoted colon\n---\n")

    def test_validator_reports_problems(self):
        root = make_temp_dir(self)
        write(root, "Bad_Skill/SKILL.md", "---\nname: Bad_Skill\ndescription: Does things\nhooks: x\n---\n"
                                         "Run `ds.py no-such-command` and read [ref](references/missing.md).\n")
        rules = {finding.rule_id for finding in validate_skill(root / "Bad_Skill", {"inspect"})}
        self.assertTrue({"SKILL-NAME", "SKILL-DESCRIPTION-TRIGGER", "SKILL-NONPORTABLE-KEY", "SKILL-UNKNOWN-COMMAND",
                         "SKILL-BROKEN-LINK", "SKILL-SCRIPT-MISSING"} <= rules, rules)

    def test_validator_reports_a_reference_that_no_document_links_to(self):
        root = make_temp_dir(self)
        write(root, "good-skill/SKILL.md", "---\nname: good-skill\ndescription: Use when testing\n---\n"
                                          "Read [first](references/first.md).\n")
        write(root, "good-skill/references/first.md", "Then [second](second.md#part).\n")
        write(root, "good-skill/references/second.md", "# Part\n")
        write(root, "good-skill/references/lost.md", "Only [first](first.md) is linked from here.\n")
        findings = validate_skill(root / "good-skill", {"inspect"})
        self.assertEqual([(finding.rule_id, os.path.basename(finding.path)) for finding in findings],
                         [("SKILL-ORPHAN-REFERENCE", "lost.md")])


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.target = make_temp_dir(self) / "skills"
        self.backups = make_temp_dir(self)

    def installer(self, *args):
        env = dict(os.environ, DEVSKILLS_BACKUP_DIR=str(self.backups), DEVSKILLS_VENV=str(self.backups / "no-venv-here"))
        return subprocess.run([sys.executable, str(INSTALLER), *args, "--target-dir", str(self.target)],
                              capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

    def test_skill_agents_are_installed_beside_the_skills_and_removed(self):
        """e2e-evidence ships the e2e-runner subagent; a Claude target gets it in `.claude/agents/` (E2E-016)."""
        project = make_temp_dir(self)
        home = make_temp_dir(self)
        env = home_env(home, DEVSKILLS_BACKUP_DIR=str(self.backups), DEVSKILLS_VENV=str(self.backups / "no-venv-here"))

        def run(*args):
            return subprocess.run([sys.executable, str(INSTALLER), *args, "--target", "claude-project",
                                   "--project", str(project), "--skills", "e2e-evidence"],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

        agent = project / ".claude" / "agents" / "e2e-runner.md"
        agent.parent.mkdir(parents=True)
        agent.write_text("---\nname: e2e-runner\n---\nmine\n", encoding="utf-8")
        foreign = run("install")
        self.assertEqual(foreign.returncode, 1, foreign.stdout)
        self.assertIn("skip agent e2e-runner", foreign.stdout)
        self.assertEqual(agent.read_text(encoding="utf-8"), "---\nname: e2e-runner\n---\nmine\n", "a user's agent is kept")

        forced = run("install", "--force")
        self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
        self.assertTrue(list((self.backups / "agents").glob("*-e2e-runner.md")), "the user's file is backed up")
        text = agent.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: e2e-runner\n"), "frontmatter stays first")
        self.assertIn("<!-- devskills:agent", text)
        self.assertNotIn("${CLAUDE_SKILL_DIR}", text, "agent files do not expand the placeholder")
        self.assertIn((project / ".claude" / "skills" / "e2e-evidence").resolve().as_posix() + "/scripts/ds.py", text)
        self.assertIn("agent: up to date", run("update").stdout)

        self.assertEqual(run("uninstall").returncode, 0)
        self.assertFalse(agent.exists())

    def test_target_dir_installs_no_agents(self):
        completed = self.installer("install", "--skills", "e2e-evidence")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertNotIn("agent:", completed.stdout)
        self.assertFalse((self.target.parent / "agents").exists())

    def test_default_install_creates_no_venv(self):
        completed = self.installer("install", "--skills", "test-safely")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertNotIn("venv:", completed.stdout)
        recorded = (self.target / "test-safely" / "scripts" / "_runtime" / "PYTHON").read_text(encoding="utf-8").strip()
        self.assertEqual(recorded, sys.executable, "without --with-venv the installing interpreter is used")
        self.assertFalse((self.backups / "no-venv-here").exists())

    def test_update_restores_original_if_staged_skill_cannot_be_promoted(self):
        name = "test-safely"
        self.assertEqual(self.installer("install", "--skills", name).returncode, 0)
        destination = self.target / name
        previous_files = installer_module.tree_hashes(destination)
        move_into_place = installer_module.move_into_place

        def fail_promotion(source, target, *args):
            if source.name != "previous" and target == destination:
                raise PermissionError("simulated locked destination")
            move_into_place(source, target, *args)

        with patch.object(installer_module, "BACKUP_ROOT", self.backups), patch.object(
            installer_module, "move_into_place", side_effect=fail_promotion
        ), patch("sys.stderr") as stderr:
            code = installer_module.main(["update", "--target-dir", str(self.target), "--skills", name, "--force"])

        self.assertEqual(code, 2)
        self.assertIn("previous installation was restored", str(stderr.write.call_args_list))
        self.assertEqual(installer_module.tree_hashes(destination), previous_files)
        self.assertEqual(list(self.target.glob(".*.staging-*")), [])
        backup, = self.backups.rglob(f"{name}/SKILL.md")
        self.assertEqual(backup.read_bytes(), (destination / "SKILL.md").read_bytes())

    def test_update_keeps_original_and_backup_if_automatic_restore_also_fails(self):
        name = "test-safely"
        self.assertEqual(self.installer("install", "--skills", name).returncode, 0)
        destination = self.target / name
        previous_files = installer_module.tree_hashes(destination)
        move_into_place = installer_module.move_into_place

        def fail_writes_to_destination(source, target, *args):
            if target == destination:
                raise PermissionError("simulated locked destination")
            move_into_place(source, target, *args)

        with patch.object(installer_module, "BACKUP_ROOT", self.backups), patch.object(
            installer_module, "move_into_place", side_effect=fail_writes_to_destination
        ), patch("sys.stderr") as stderr:
            code = installer_module.main(["update", "--target-dir", str(self.target), "--skills", name, "--force"])

        self.assertEqual(code, 2)
        self.assertIn("Restore failed", str(stderr.write.call_args_list))
        original, = self.target.glob(".*.staging-*/previous")
        self.assertEqual(installer_module.tree_hashes(original), previous_files)
        self.assertEqual(self.installer("rollback").returncode, 0)
        self.assertEqual(installer_module.tree_hashes(destination), previous_files)

    def test_shared_skill_name_warning_does_not_modify_previous_install(self):
        home = make_temp_dir(self)
        shared = write(home, ".agents/skills/test-safely/SKILL.md", "previous shared install")
        env = home_env(home, DEVSKILLS_BACKUP_DIR=str(self.backups))

        def run(*args):
            return subprocess.run([sys.executable, str(INSTALLER), *args, "--target", "codex", "--skills", "test-safely"],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=30)

        listing = run("install", "--dry-run")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("same skill names", listing.stdout)
        self.assertFalse((home / ".codex").exists())
        self.assertNotIn("same skill names", run("status").stdout)

        self.assertEqual(run("install").returncode, 0)
        self.assertIn("same skill names", run("status").stdout)
        self.assertEqual(shared.read_text(encoding="utf-8"), "previous shared install")

    def test_optional_venv_is_created_once_and_used_by_the_shim(self):
        venv = make_temp_dir(self) / "skills-venv"
        first = self.installer("install", "--skills", "dev-orchestrate", "--with-venv", str(venv), "--extras", "none")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("venv: creating", first.stdout)
        venv_python = venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"
        recorded = (self.target / "dev-orchestrate" / "scripts" / "_runtime" / "PYTHON").read_text(encoding="utf-8").strip()
        self.assertEqual(recorded, str(venv_python))
        doctor = subprocess.run([sys.executable, str(self.target / "dev-orchestrate" / "scripts" / "ds.py"), "doctor", "--json"],
                                capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(json.loads(doctor.stdout)["python"]["executable"], str(venv_python),
                         "ds.py relaunches itself with the skills' venv whatever interpreter started it")
        again = self.installer("update", "--skills", "dev-orchestrate", "--with-venv", str(venv), "--extras", "none")
        self.assertIn("venv: using existing", again.stdout)
        self.assertIn("up to date", again.stdout)
        plain_update = self.installer("update", "--skills", "dev-orchestrate")
        self.assertIn("up to date", plain_update.stdout, "an update without --with-venv keeps the recorded venv")
        self.assertEqual(self.installer("status", "--skills", "dev-orchestrate").returncode, 0, "status reuses the recorded venv")
        removed = self.installer("uninstall", "--remove-venv", "--venv", str(venv))
        self.assertEqual(removed.returncode, 0, removed.stdout)
        self.assertFalse(venv.exists())
        self.assertEqual(self.installer("install", "--with-venv", str(venv), "--extras", "nonsense").returncode, 2)

    def test_help_lists_every_command_with_examples(self):
        overview = subprocess.run([sys.executable, str(INSTALLER), "help"], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(overview.returncode, 0, overview.stderr)
        for command in ("install", "update", "status", "rollback", "uninstall", "guard", "sync"):
            self.assertIn(f"  {command}", overview.stdout)
        install_help = subprocess.run([sys.executable, str(INSTALLER), "help", "install"], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(install_help.returncode, 0)
        self.assertIn("--with-ui-ux-pro-max", install_help.stdout)
        self.assertIn("examples:", install_help.stdout)
        self.assertNotIn("\n  --dry-run\n", install_help.stdout, "every option has a description")

    def test_optional_tools_install_latest_without_sudo(self):
        project = make_temp_dir(self)
        fake_bin = make_temp_dir(self)
        log = fake_bin / "calls.log"
        # Fake npm/npx/codegraph record their argv; npx "installs" the skill into the project like uipro does.
        record = ("import os, sys\n"
                  "with open(os.environ['LOG'], 'a', encoding='utf-8') as log:\n"
                  "    log.write(' '.join([NAME] + sys.argv[1:]) + SUFFIX + '\\n')\n")
        fake_executable(fake_bin, "npm", record.replace("NAME", "'npm'").replace("SUFFIX", "''"))
        fake_executable(fake_bin, "npx", record.replace("NAME", "'npx'").replace("SUFFIX", "' (cwd %s)' % os.getcwd()")
                        + "os.makedirs('.claude/skills/ui-ux-pro-max', exist_ok=True)\n"
                          "open('.claude/skills/ui-ux-pro-max/SKILL.md', 'w', encoding='utf-8').write('# ui\\n')\n")
        fake_executable(fake_bin, "codegraph", "print('codegraph 9.9.9')\n")
        env = dict(os.environ, DEVSKILLS_BACKUP_DIR=str(self.backups), LOG=str(log),
                   PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}")

        def run(*args):
            return subprocess.run([sys.executable, str(INSTALLER), *args, "--target", "claude-project", "--project", str(project)],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

        dry = run("install", "--skills", "verify-ui", "--dry-run", "--with-codegraph", "--with-ui-ux-pro-max", "--ui-ux-version", "1.2.3")
        self.assertIn("--registry=https://registry.npmjs.org ui-ux-pro-max-cli@1.2.3 init --ai claude", dry.stdout)
        self.assertFalse(log.exists(), "a dry run calls nothing")
        first = run("install", "--skills", "verify-ui", "--with-codegraph", "--with-ui-ux-pro-max", "--ui-ux-version", "1.2.3")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        calls = log.read_text(encoding="utf-8")
        self.assertIn("npm install -g @colbymchenry/codegraph@latest", calls)
        self.assertIn(f"npx -y --registry=https://registry.npmjs.org ui-ux-pro-max-cli@1.2.3 init --ai claude (cwd {project.resolve()})", calls)
        self.assertNotIn("sudo", calls + first.stdout)
        self.assertNotIn("--global", calls, "a project target installs into the project")
        skill = project / ".claude" / "skills" / "ui-ux-pro-max" / "SKILL.md"
        self.assertTrue(skill.is_file())
        self.assertIn("codegraph 9.9.9", first.stdout)
        skill.write_text("# edited by hand\n", encoding="utf-8")
        run("update", "--skills", "verify-ui", "--force", "--with-ui-ux-pro-max", "--ui-ux-version", "1.2.3")
        backups = list(self.backups.rglob("ui-ux-pro-max/SKILL.md"))
        self.assertEqual([path.read_text(encoding="utf-8") for path in backups], ["# edited by hand\n"], "the previous copy is backed up first")
        status = run("status", "--skills", "verify-ui")
        self.assertIn("ui-ux-pro-max (UI design reference, opt-in): installed", status.stdout)
        unsupported = self.installer("install", "--skills", "verify-ui", "--with-ui-ux-pro-max", "--ui-ux-version", "1.2.3")
        self.assertEqual(unsupported.returncode, 1)
        self.assertIn("no uipro mapping for --target-dir", unsupported.stdout)

        # Optional tools never run during default installation/update.
        log.unlink()
        default = run("update", "--skills", "verify-ui")
        self.assertEqual(default.returncode, 0, default.stdout + default.stderr)
        self.assertFalse(log.exists())
        self.assertEqual(run("update", "--skills", "verify-ui", "--without-ui-ux-pro-max").returncode, 0)
        self.assertFalse(log.exists(), "--without-ui-ux-pro-max calls nothing")
        skipped = self.installer("install", "--skills", "verify-ui")
        self.assertEqual(skipped.returncode, 0, skipped.stdout + skipped.stderr)
        self.assertNotIn("npx -y", skipped.stdout)

    def test_agent_rules_are_written_updated_and_removed(self):
        project = make_temp_dir(self)
        claude_md = project / "CLAUDE.md"
        hand_copy = "# Development skills (devskills)\nold hand-pasted wording\n"
        claude_md.write_text("# Team rules\nKeep PRs small.\n\n" + hand_copy + "\n# Other\nMore rules.\n", encoding="utf-8")
        env = dict(os.environ, DEVSKILLS_BACKUP_DIR=str(self.backups))

        def run(*args):
            extra = ["--without-ui-ux-pro-max"] if args[0] in ("install", "update") else []
            return subprocess.run([sys.executable, str(INSTALLER), *args, "--target", "claude-project",
                                   "--project", str(project), *extra],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

        rules = (REPO_ROOT / "tools" / "agent-rules.md").read_text(encoding="utf-8").strip()
        launcher = installer_module.windows_python_launcher(sys.executable)
        if launcher:
            rules = installer_module.render_python_launcher(rules, launcher)  # Windows shows `py -3`
        dry = run("install", "--skills", "dev-orchestrate", "--with-skill-gate", "--dry-run")
        self.assertIn("agent rules: update in", dry.stdout)
        self.assertIn("old hand-pasted wording", claude_md.read_text(encoding="utf-8"), "a dry run writes nothing")

        first = run("install", "--skills", "dev-orchestrate", "--with-skill-gate")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        text = claude_md.read_text(encoding="utf-8")
        self.assertEqual(text.count("devskills:agent-rules begin"), 1)
        self.assertIn(rules, text)
        self.assertNotIn("old hand-pasted wording", text, "the hand copy is replaced, not duplicated")
        self.assertIn("# Team rules\nKeep PRs small.", text)
        self.assertIn("# Other\nMore rules.", text, "sections after the rule are kept")
        self.assertTrue(list((self.backups / "agent-rules").glob("*CLAUDE_md")), "the previous file is backed up")

        again = run("update", "--skills", "dev-orchestrate", "--with-skill-gate")
        self.assertIn("agent rules: up to date", again.stdout)
        self.assertEqual(claude_md.read_text(encoding="utf-8"), text, "a second run changes nothing")
        self.assertIn("agent rules (always-loaded, makes agents use dev-orchestrate): up-to-date",
                      run("status", "--skills", "dev-orchestrate").stdout)

        removed = run("uninstall", "--skills", "dev-orchestrate")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        text = claude_md.read_text(encoding="utf-8")
        self.assertNotIn("devskills", text)
        self.assertEqual(text, "# Team rules\nKeep PRs small.\n\n# Other\nMore rules.\n")

        other = make_temp_dir(self)
        for args in (("install", "--skills", "verify-ui"), ("install", "--skills", "dev-orchestrate", "--without-agent-rules")):
            completed = subprocess.run([sys.executable, str(INSTALLER), *args, "--target", "claude-project",
                                        "--project", str(other), "--without-ui-ux-pro-max"],
                                       capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertFalse((other / "CLAUDE.md").exists(), f"{args}: no rule without dev-orchestrate or when opted out")

    def test_skill_gate_is_installed_with_the_skills_and_removed_by_uninstall(self):
        home = make_temp_dir(self)
        claude_dir = home / ".claude"
        other_hook = {"type": "command", "command": "graphify hook-guard search", "timeout": 5}
        write(home, ".claude/settings.json", json.dumps({
            "model": "sonnet", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [other_hook]}]}}))
        env = home_env(home, DEVSKILLS_BACKUP_DIR=str(self.backups))

        def run(*args, target="claude-user"):
            extra = ["--without-ui-ux-pro-max"] if args[0] in ("install", "update") else []
            return subprocess.run([sys.executable, str(INSTALLER), *args, "--target", target, *extra],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

        def gate_commands(data):
            return [hook["command"] for groups in data.get("hooks", {}).values() for group in groups
                    for hook in group["hooks"] if "skill-gate.py" in hook["command"]]

        settings_path = claude_dir / "settings.json"
        before = settings_path.read_text(encoding="utf-8")
        dry = run("install", "--skills", "dev-orchestrate", "--with-skill-gate", "--dry-run")
        self.assertIn("skill gate:", dry.stdout)
        self.assertEqual(settings_path.read_text(encoding="utf-8"), before, "a dry run writes nothing")
        self.assertFalse((claude_dir / "hooks").exists())

        first = run("install", "--skills", "dev-orchestrate", "--with-skill-gate")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertEqual(len(gate_commands(data)), 14,
                         "prompt, gate, read, skill, agent-start, agent-diff, subagent, compact and stop hooks, plus 5 handoff hooks")
        self.assertIn(other_hook, data["hooks"]["PreToolUse"][0]["hooks"], "existing hooks are kept")
        self.assertEqual(data["model"], "sonnet")
        self.assertTrue((claude_dir / "hooks" / "skill-gate.py").is_file())
        self.assertEqual((claude_dir / "CLAUDE.md").read_text(encoding="utf-8").count("skill-gate:begin"), 1)
        self.assertEqual(len(list(claude_dir.glob("settings.json.skill-gate-backup-*"))), 1)

        installed = settings_path.read_text(encoding="utf-8")
        again = run("update", "--skills", "dev-orchestrate", "--with-skill-gate")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(settings_path.read_text(encoding="utf-8"), installed, "a second run adds no duplicate hooks")
        self.assertEqual((claude_dir / "CLAUDE.md").read_text(encoding="utf-8").count("skill-gate:begin"), 1)
        self.assertEqual(len(list(claude_dir.glob("settings.json.skill-gate-backup-*"))), 1,
                         "a re-run does not overwrite the original backup")

        removed = run("uninstall", "--skills", "dev-orchestrate")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertEqual(gate_commands(data), [])
        self.assertEqual(data["hooks"]["PreToolUse"], [{"matcher": "Bash", "hooks": [other_hook]}])
        self.assertFalse((claude_dir / "hooks" / "skill-gate.py").exists())
        self.assertNotIn("skill-gate", (claude_dir / "CLAUDE.md").read_text(encoding="utf-8"))

        for args, target in ((("install", "--skills", "dev-orchestrate", "--without-skill-gate"), "claude-user"),
                             (("install", "--skills", "verify-ui"), "claude-user")):
            completed = run(*args, target=target)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertEqual(gate_commands(json.loads(settings_path.read_text(encoding="utf-8"))), [],
                             f"{args}: no gate when opted out or without dev-orchestrate")

        project = make_temp_dir(self)
        completed = subprocess.run([sys.executable, str(INSTALLER), "install", "--skills", "dev-orchestrate",
                                    "--target", "claude-project", "--project", str(project), "--without-ui-ux-pro-max"],
                                   capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(gate_commands(json.loads(settings_path.read_text(encoding="utf-8"))), [], "project installs never touch user hooks")

    def test_codex_gets_the_style_hook_by_default_next_to_its_existing_hooks(self):
        home = make_temp_dir(self)
        other_hook = {"type": "command", "command": "graphify hook-check"}
        hooks_path = write(home, ".codex/hooks.json", json.dumps({
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [other_hook]}]}}))
        env = home_env(home, DEVSKILLS_BACKUP_DIR=str(self.backups))

        def run(*args):
            extra = ["--without-ui-ux-pro-max"] if args[0] in ("install", "update") else []
            return subprocess.run([sys.executable, str(INSTALLER), *args, "--target", "codex", *extra],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

        def gate_groups():
            data = json.loads(hooks_path.read_text(encoding="utf-8"))
            return [(group.get("matcher"), hook["command"]) for groups in data["hooks"].values() for group in groups
                    for hook in group["hooks"] if "skill-gate.py" in hook["command"]]

        before = hooks_path.read_text(encoding="utf-8")
        dry = run("install", "--skills", "dev-orchestrate", "--dry-run")
        self.assertIn("skill gate:", dry.stdout)
        self.assertEqual(hooks_path.read_text(encoding="utf-8"), before, "a dry run writes nothing")

        first = run("install", "--skills", "dev-orchestrate")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        groups = gate_groups()
        self.assertEqual(len(groups), 4, "the style hint on apply_patch plus 3 handoff hooks (HANDOFF-001)")
        self.assertEqual(groups[0][0], "^apply_patch$")
        self.assertTrue(groups[0][1].endswith(" codex-style"), groups[0][1])
        self.assertEqual(sorted(command.rsplit(" ", 1)[1] for _, command in groups[1:]),
                         ["handoff-prompt", "handoff-save", "handoff-start"])
        self.assertIn(other_hook, json.loads(hooks_path.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["hooks"])
        self.assertTrue((home / ".codex" / "hooks" / "skill-gate.py").is_file())
        self.assertFalse((home / ".claude").exists(), "Codex installs never touch Claude settings")
        self.assertIn("/hooks", first.stdout, "Codex asks the user to trust a new hook")

        run("update", "--skills", "dev-orchestrate")
        self.assertEqual(len(gate_groups()), 4, "installing or updating again does not duplicate the hooks")

        removed = run("uninstall", "--skills", "dev-orchestrate")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual(gate_groups(), [])
        self.assertIn(other_hook, json.loads(hooks_path.read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]["hooks"])

        opted_out = run("install", "--skills", "dev-orchestrate", "--without-skill-gate")
        self.assertEqual(opted_out.returncode, 0, opted_out.stdout + opted_out.stderr)
        self.assertEqual(gate_groups(), [], "--without-skill-gate leaves the hooks alone")

    def test_claude_gets_the_gate_by_default_and_can_opt_out(self):
        home = make_temp_dir(self)
        env = home_env(home, DEVSKILLS_BACKUP_DIR=str(self.backups))

        def run(*extra):
            return subprocess.run([sys.executable, str(INSTALLER), "install", "--skills", "dev-orchestrate",
                                   "--target", "claude-user", "--without-ui-ux-pro-max", *extra],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)

        opted_out = run("--without-skill-gate")
        self.assertEqual(opted_out.returncode, 0, opted_out.stdout + opted_out.stderr)
        self.assertFalse((home / ".claude" / "hooks").exists())
        plain = run()
        self.assertEqual(plain.returncode, 0, plain.stdout + plain.stderr)
        self.assertTrue((home / ".claude" / "hooks" / "skill-gate.py").is_file(), "no flag needed any more")
        self.assertIn("skill-gate.py", (home / ".claude" / "settings.json").read_text(encoding="utf-8"))

    def test_skill_gate_refuses_invalid_settings_without_changing_anything(self):
        home = make_temp_dir(self)
        broken = write(home, ".claude/settings.json", "{not json")
        env = home_env(home, DEVSKILLS_BACKUP_DIR=str(self.backups))
        completed = subprocess.run([sys.executable, str(INSTALLER), "install", "--skills", "dev-orchestrate",
                                    "--target", "claude-user", "--with-skill-gate", "--without-ui-ux-pro-max"],
                                   capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=300)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("not valid JSON", completed.stdout)
        self.assertEqual(broken.read_text(encoding="utf-8"), "{not json")
        self.assertFalse((home / ".claude" / "hooks").exists())

    def test_rules_command_targets_a_chosen_project(self):
        project = make_temp_dir(self)
        (project / "AGENTS.md").write_text("# Repo guide\nUse pnpm.\n", encoding="utf-8")
        env = dict(os.environ, DEVSKILLS_BACKUP_DIR=str(self.backups))

        def rules(*args):
            return subprocess.run([sys.executable, str(INSTALLER), "rules", "--project", str(project), *args],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=60)

        self.assertEqual(rules("--file", "agents").returncode, 0)
        self.assertFalse((project / "CLAUDE.md").exists(), "--file agents writes AGENTS.md only")
        agents = (project / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(agents.startswith("# Repo guide\nUse pnpm.\n\n<!-- devskills:agent-rules begin"))
        both = rules()
        self.assertIn("agent rules: up to date", both.stdout)
        self.assertIn("agent rules: add to", both.stdout)
        self.assertIn("devskills:agent-rules begin", (project / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertEqual(rules("--remove").returncode, 0)
        self.assertEqual((project / "AGENTS.md").read_text(encoding="utf-8"), "# Repo guide\nUse pnpm.\n")
        self.assertNotIn("devskills", (project / "CLAUDE.md").read_text(encoding="utf-8"))
        missing = subprocess.run([sys.executable, str(INSTALLER), "rules", "--project", str(project / "nope")],
                                 capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=60)
        self.assertNotEqual(missing.returncode, 0)

    def test_install_status_update_rollback_uninstall(self):
        installed = self.installer("install")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.assertIn("21 skill(s) valid", installed.stdout)
        skill = self.target / "dev-orchestrate"
        self.assertTrue((skill / "scripts" / "_runtime" / "devskills" / "cli.py").is_file())
        manifest = json.loads((skill / "scripts" / "_runtime" / "MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], devskills.__version__)
        self.assertIn("${CLAUDE_SKILL_DIR}", (skill / "SKILL.md").read_text(encoding="utf-8"), "Claude-style install keeps placeholders")
        version = subprocess.run([sys.executable, "-I", str(skill / "scripts" / "ds.py"), "--version"], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(version.stdout.strip(), f"devskills {devskills.__version__}", "the vendored runtime works in isolated mode")
        doctor = subprocess.run([sys.executable, str(skill / "scripts" / "ds.py"), "doctor", "--json"], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(json.loads(doctor.stdout)["runtime"]["integrity"], "ok")

        self.assertEqual(self.installer("status").returncode, 0)
        edited = skill / "SKILL.md"
        edited.write_text(edited.read_text(encoding="utf-8") + "\nlocal note\n", encoding="utf-8")
        status = self.installer("status")
        self.assertIn("local edit", status.stdout)
        refused = self.installer("update", "--skills", "dev-orchestrate")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("edited by hand", refused.stdout)
        self.assertIn("local note", edited.read_text(encoding="utf-8"), "manual edits are never overwritten without --force")

        forced = self.installer("update", "--skills", "dev-orchestrate", "--force")
        self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
        self.assertNotIn("local note", edited.read_text(encoding="utf-8"))
        rollback = self.installer("rollback")
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("local note", edited.read_text(encoding="utf-8"), "rollback restores the backed-up version")

        removed = self.installer("uninstall", "--skills", "verify-ui")
        self.assertEqual(removed.returncode, 0)
        self.assertFalse((self.target / "verify-ui").exists())
        self.assertIn("missing    verify-ui", self.installer("status").stdout)

    def test_foreign_skill_is_protected(self):
        write(self.target, "verify-ui/SKILL.md", "---\nname: verify-ui\ndescription: Use when mine\n---\nmine\n")
        completed = self.installer("install", "--skills", "verify-ui")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("not installed by devskills", completed.stdout)
        self.assertIn("mine", (self.target / "verify-ui" / "SKILL.md").read_text(encoding="utf-8"))
        forced = self.installer("install", "--skills", "verify-ui", "--force")
        self.assertEqual(forced.returncode, 0, forced.stdout)
        backups = list(self.backups.rglob("verify-ui/SKILL.md"))
        self.assertTrue(backups and "mine" in backups[0].read_text(encoding="utf-8"))

    def test_rendered_paths_for_other_hosts(self):
        completed = self.installer("install", "--skills", "test-safely", "--render-paths")
        self.assertEqual(completed.returncode, 0, completed.stdout)
        text = (self.target / "test-safely" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("${CLAUDE_SKILL_DIR}", text)
        self.assertIn((self.target / "test-safely").as_posix(), text, "forward slashes survive every shell")

    def test_guard_removes_legacy_settings_and_preserves_other_hooks(self):
        settings = make_temp_dir(self) / "settings.json"
        other_hook = {"type": "command", "command": "check-project-policy", "timeout": 5}
        settings.write_text(json.dumps({
            "hooks": {"PreToolUse": [
                {"matcher": "Bash", "hooks": [
                    {"type": "command", "command": 'python3 "/skills/ds.py" guard --mode strict'}, other_hook]},
                {"matcher": "Read", "hooks": [other_hook]},
                {"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 ds.py guard"}]},
            ], "PostToolUse": [{"matcher": "Write", "hooks": [other_hook]}]},
            "permissions": {"allow": ["Bash(npm test)"],
                            "ask": ["Bash(make deploy)", "Bash(rm -rf *)", "Bash(* migrate:fresh*)", "Bash(git clean *)"]},
            "model": "x",
        }))
        removed = self.installer("guard", "--settings", str(settings), "--remove")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        data = json.loads(settings.read_text(encoding="utf-8"))
        self.assertEqual(data["hooks"]["PreToolUse"], [
            {"matcher": "Bash", "hooks": [other_hook]}, {"matcher": "Read", "hooks": [other_hook]},
        ])
        self.assertEqual(data["hooks"]["PostToolUse"], [{"matcher": "Write", "hooks": [other_hook]}])
        self.assertEqual(data["permissions"]["allow"], ["Bash(npm test)"])
        self.assertEqual(data["permissions"]["ask"], ["Bash(make deploy)"])
        self.assertEqual(data["model"], "x")
        self.assertEqual(len(list(settings.parent.glob("settings.json.devskills-backup-*"))), 1)
        original = settings.read_bytes()
        for arguments in [[], ["--remove"], ["--mode", "strict"], ["--mode", "ask", "--no-ask-rules"]]:
            completed = self.installer("guard", "--settings", str(settings), *arguments)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertEqual(settings.read_bytes(), original)
        self.assertEqual(len(list(settings.parent.glob("settings.json.devskills-backup-*"))), 1)

    def test_guard_does_not_create_missing_settings(self):
        settings = make_temp_dir(self) / "missing" / "settings.json"
        for arguments in [[], ["--remove"], ["--mode", "strict"]]:
            completed = self.installer("guard", "--settings", str(settings), *arguments)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertFalse(settings.parent.exists())

    def test_guard_dry_run_does_not_change_settings(self):
        settings = make_temp_dir(self) / "settings.json"
        settings.write_text(json.dumps({"permissions": {"ask": ["Bash(rm -rf *)"]}}), encoding="utf-8")
        original = settings.read_bytes()
        completed = self.installer("guard", "--settings", str(settings), "--dry-run")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(settings.read_bytes(), original)
        self.assertFalse(list(settings.parent.glob("*.devskills-backup-*")))

    def test_guard_removes_empty_managed_sections(self):
        settings = make_temp_dir(self) / "settings.json"
        settings.write_text(json.dumps({
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command", "command": "python3 ds.py guard"}]}]},
            "permissions": {"ask": ["Bash(rm -rf *)"]}, "model": "x",
        }))
        completed = self.installer("guard", "--settings", str(settings))
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), {"model": "x"})

    def test_guard_refuses_invalid_settings(self):
        settings = make_temp_dir(self) / "settings.json"
        settings.write_text("{ broken", encoding="utf-8")
        completed = self.installer("guard", "--settings", str(settings))
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(settings.read_text(encoding="utf-8"), "{ broken")


installer_spec = importlib.util.spec_from_file_location("agent_skills_installer", INSTALLER)
installer_module = importlib.util.module_from_spec(installer_spec)
installer_spec.loader.exec_module(installer_module)


class WindowsInstallTest(unittest.TestCase):
    """Installed skill text and managed files must work for a Windows user."""

    def test_skill_commands_use_the_windows_python_launcher(self):
        text = ('`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`\n'
                "Run `python3 .knowledge/build.py --check`; install python3.11 or newer; see python3-docs.\n")
        rendered = installer_module.render_python_launcher(text, "py -3")
        self.assertIn('`DS` = `py -3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`', rendered)
        self.assertIn("`py -3 .knowledge/build.py --check`", rendered)
        self.assertIn("python3.11 or newer", rendered, "version names are not commands")
        self.assertIn("python3-docs", rendered)

    def test_agent_rules_keep_the_files_line_endings(self):
        project = make_temp_dir(self)
        (project / "CLAUDE.md").write_bytes(b"# Team rules\r\nKeep PRs small.\r\n")
        env = dict(os.environ, DEVSKILLS_BACKUP_DIR=str(make_temp_dir(self)))
        completed = subprocess.run([sys.executable, str(INSTALLER), "rules", "--project", str(project), "--file", "claude"],
                                   capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        data = (project / "CLAUDE.md").read_bytes()
        self.assertIn(b"devskills:agent-rules begin", data)
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), "a CRLF file stays CRLF")

    def test_settings_with_a_bom_are_accepted_by_the_gate_installer(self):
        claude_dir = make_temp_dir(self)
        (claude_dir / "settings.json").write_text("\ufeff" + json.dumps({"model": "x"}), encoding="utf-8")
        gate_spec = importlib.util.spec_from_file_location("gate_install", REPO_ROOT / "tools" / "skill-gate" / "install.py")
        gate_install = importlib.util.module_from_spec(gate_spec)
        gate_spec.loader.exec_module(gate_install)
        gate_install.apply(install=True, claude_dir=str(claude_dir), log=lambda *_: None)
        settings = json.loads((claude_dir / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["model"], "x")
        self.assertIn("UserPromptSubmit", settings["hooks"])


class SuiteVersionTest(unittest.TestCase):
    """Every released change bumps one suite version (1.0.0 -> 1.0.1); all copies of it must agree."""

    def test_package_runtime_skills_and_changelog_share_one_version(self):
        version = devskills.__version__
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{version}"', pyproject, "pyproject.toml and src/devskills/__init__.py differ")
        for skill_md in sorted((REPO_ROOT / "skills").glob("*/SKILL.md")):
            fields, _, _ = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            self.assertEqual(fields["metadata"]["version"], version, f"{skill_md.parent.name}: metadata.version")
        changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, rf"(?m)^## {version.replace('.', '[.]')}\b", "CHANGELOG.md needs a section for this version")


if __name__ == "__main__":
    unittest.main()
