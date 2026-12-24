#!/usr/bin/env python3
"""Install / remove the skill gate for Claude Code (user scope, idempotent).

Opt in with `python3 agent-skills.py install --with-skill-gate`
(`uninstall` removes it). This script does only the gate:

    python3 tools/skill-gate/install.py            # install or update
    python3 tools/skill-gate/install.py --dry-run  # show what would change
    python3 tools/skill-gate/install.py --uninstall

Does three things, each reversible:
  1. copies skill-gate.py to ~/.claude/hooks/skill-gate.py
  2. merges hooks into ~/.claude/settings.json (existing hooks are kept; a timestamped backup is written)
  3. maintains one marked block in ~/.claude/CLAUDE.md

For Codex (`agent-skills.py install --target codex`) apply_codex() copies the script to ~/.codex/hooks/ and merges
a PreToolUse hook on apply_patch plus the handoff hooks into ~/.codex/hooks.json. It only adds style context and
the handoff; Codex has no Skill tool to enforce loading, so nothing is blocked there.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MARKER = "skill-gate.py"
BEGIN, END = "<!-- skill-gate:begin -->", "<!-- skill-gate:end -->"

BLOCK = f"""{BEGIN}
# Skill gate (enforced by hooks; source: agent-skills/tools/skill-gate)
- Route skills by **what the work touches** (the request, the code it changes, the commands it runs). Use the **Skill tool** once per skill per session. A fresh subagent loads skills for its own work when required.
- Order for development work, combining devskills and superpowers: `dev-orchestrate` (routing) -> the superpowers process skill (`systematic-debugging` for a bug, `brainstorming` for a new feature, `writing-plans` for a multi-step plan, `test-driven-development` while implementing) -> **every** devskills domain skill the work touches -> `verification-before-completion` + `review-code` before handover. Where both cover a step, apply both: superpowers says how to work, devskills says which rules the change must meet.
- Re-check the routing each time the work reaches a new area (data, screen, endpoint, external call, auth, test, command).
- Before the first code edit print one line: `Skills: <names actually loaded>`. When delegating to a subagent, name the skills it must load in its prompt.
- End with `Skills applied` listing ONLY skills actually loaded, each with a rule ID. Never list a skill you did not load.
- Hooks enforce this: code edits and test / database / commit commands are denied until their skills are loaded; finishing a request whose skills were never loaded is blocked once (load them, or say in one line why one does not apply). Disable only for debugging: `SKILL_GATE=off`.
{END}
"""


def hook_command(hook_path, windows=os.name == "nt", py_launcher=None, executable=None):
    """Command line that runs the hook with Python 3 on this OS.

    POSIX: `python3 '<path>'`. Windows has no `python3` on python.org installs and cmd.exe treats single
    quotes literally, so it uses the `py -3` launcher (or the installing interpreter) and double quotes;
    forward slashes work for Python and every Windows shell.
    """
    if not windows:
        return "python3 " + shlex.quote(hook_path)
    launcher = shutil.which("py") if py_launcher is None else py_launcher  # "" = no launcher
    script = '"%s"' % hook_path.replace("\\", "/")
    if launcher:
        return "py -3 " + script
    return '"%s" %s' % ((executable or sys.executable).replace("\\", "/"), script)


def hook_entries(hook_path):
    """The hook groups to merge into settings.json; every command carries MARKER so it can be found again."""
    base = hook_command(hook_path)

    def cmd(sub, timeout=15):
        return {"type": "command", "command": f"{base} {sub}", "timeout": timeout}

    # handoff-* keep <project>/.devskills/handoff.md current without model tokens; they run even when the gate is off.
    return {
        "UserPromptSubmit": [{"hooks": [cmd("prompt"), cmd("handoff-prompt")]}],
        "PreToolUse": [{"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell", "hooks": [cmd("gate", 30)]},
                       {"matcher": "Read", "hooks": [cmd("read", 10)]},
                       {"matcher": "Agent|Task", "hooks": [cmd("agent-start")]},
                       {"matcher": "Skill", "hooks": [cmd("skill")]}],
        "PostToolUse": [{"matcher": "Agent|Task", "hooks": [cmd("agent-diff")]}],
        "SubagentStart": [{"hooks": [cmd("subagent")]}],
        "SessionStart": [{"matcher": "compact", "hooks": [cmd("compact")]}, {"hooks": [cmd("handoff-start")]}],
        "Stop": [{"hooks": [cmd("stop", 30), cmd("handoff-save")]}],
        "PreCompact": [{"hooks": [cmd("handoff-save")]}],
        "SessionEnd": [{"hooks": [cmd("handoff-save")]}],
    }


def strip_ours(groups):
    out = []
    for group in groups:
        hooks = [h for h in group.get("hooks", []) if MARKER not in h.get("command", "")]
        if hooks:
            out.append(dict(group, hooks=hooks))
    return out


def codex_hook_entries(hook_path):
    """Codex hooks: style context before apply_patch runs, and the handoff of unfinished work."""
    base = hook_command(hook_path)
    style = {"type": "command", "command": base + " codex-style", "timeout": 30, "statusMessage": "Looking up code style"}

    def handoff(sub):
        return {"hooks": [{"type": "command", "command": f"{base} {sub}", "timeout": 15}]}

    return {
        "PreToolUse": [{"matcher": "^apply_patch$", "hooks": [style]}],
        "UserPromptSubmit": [handoff("handoff-prompt")],
        "Stop": [handoff("handoff-save")],
        "SessionStart": [handoff("handoff-start")],
    }


def merge_settings(data, install, hook_path, entries=None):
    hooks = data.setdefault("hooks", {})
    for event in list(hooks):
        hooks[event] = strip_ours(hooks[event])
        if not hooks[event]:
            del hooks[event]
    if install:
        for event, groups in (entries or hook_entries(hook_path)).items():
            hooks.setdefault(event, []).extend(groups)
    if not hooks:
        del data["hooks"]
    return data


def merge_claude_md(text, install):
    text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", "", text, flags=re.DOTALL).rstrip("\n")
    if install:
        text += "\n\n" + BLOCK
    return text.rstrip("\n") + "\n"


def uses_windows_line_endings(path):
    """Whether an existing file uses CRLF, so that rewriting it keeps its line endings."""
    if not os.path.isfile(path):
        return False
    with open(path, "rb") as fh:
        return b"\r\n" in fh.read()


def write(path, content, dry_run, log):
    if dry_run:
        log(f"  skill gate: would write {path}  (dry run)")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    newline = "\r\n" if uses_windows_line_endings(path) else "\n"
    with open(path, "w", encoding="utf-8", newline=newline) as fh:
        fh.write(content)


def apply(install=True, dry_run=False, claude_dir=None, log=print):
    """Install (or remove) the skill gate under `claude_dir` (default ~/.claude).

    Raises RuntimeError when settings.json is not valid JSON; nothing is changed in that case.
    Running it again on an installed gate only refreshes the copied hook and rewrites identical content.
    """
    claude_dir = claude_dir or os.path.expanduser("~/.claude")
    hook_dst = os.path.join(claude_dir, "hooks", "skill-gate.py")
    settings_path = os.path.join(claude_dir, "settings.json")
    claude_md = os.path.join(claude_dir, "CLAUDE.md")

    try:
        with open(settings_path, encoding="utf-8-sig") as fh:
            raw = fh.read()
        settings = json.loads(raw)
    except FileNotFoundError:
        raw, settings = "", {}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{settings_path} is not valid JSON ({exc}); fix it first, nothing changed") from exc

    # One backup per install: skipped when the gate is already in the file (a re-run would only copy itself).
    if raw and MARKER not in raw and not dry_run:
        backup = f"{settings_path}.skill-gate-backup-{time.strftime('%Y%m%dT%H%M%S')}"
        shutil.copy2(settings_path, backup)
        log(f"  skill gate: backup {backup}")

    if install:
        if dry_run:
            log(f"  skill gate: would copy skill-gate.py -> {hook_dst}  (dry run)")
        else:
            os.makedirs(os.path.dirname(hook_dst), exist_ok=True)
            shutil.copy2(os.path.join(HERE, "skill-gate.py"), hook_dst)
            os.chmod(hook_dst, 0o755)
    elif os.path.exists(hook_dst) and not dry_run:
        os.remove(hook_dst)

    updated = json.dumps(merge_settings(settings, install, hook_dst), indent=2, ensure_ascii=False) + "\n"
    if updated != raw or install:
        write(settings_path, updated, dry_run, log)

    md = ""
    if os.path.exists(claude_md):
        with open(claude_md, encoding="utf-8-sig") as fh:
            md = fh.read()
    new_md = merge_claude_md(md, install)
    if new_md != md:
        write(claude_md, new_md, dry_run, log)

    state = "installed" if install else "removed"
    log(f"  skill gate: {state}{'  (dry run)' if dry_run else ''}")
    if install and not dry_run:
        log("    open /hooks once (or restart Claude Code) so running sessions reload the hooks; "
            "escape hatch: SKILL_GATE=off")


def apply_codex(install=True, dry_run=False, codex_dir=None, log=print):
    """Install (or remove) the Codex style hook under `codex_dir` (default ~/.codex); idempotent.

    Raises RuntimeError when hooks.json is not valid JSON; nothing is changed in that case. Codex runs a new or
    changed hook only after the user has trusted it in /hooks, so this never writes a trust record itself.
    """
    codex_dir = codex_dir or os.path.expanduser("~/.codex")
    hook_dst = os.path.join(codex_dir, "hooks", "skill-gate.py")
    hooks_path = os.path.join(codex_dir, "hooks.json")

    try:
        with open(hooks_path, encoding="utf-8-sig") as fh:
            raw = fh.read()
        data = json.loads(raw)
    except FileNotFoundError:
        raw, data = "", {}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{hooks_path} is not valid JSON ({exc}); fix it first, nothing changed") from exc

    if raw and MARKER not in raw and install and not dry_run:
        backup = f"{hooks_path}.skill-gate-backup-{time.strftime('%Y%m%dT%H%M%S')}"
        shutil.copy2(hooks_path, backup)
        log(f"  skill gate (codex): backup {backup}")

    if install:
        if dry_run:
            log(f"  skill gate (codex): would copy skill-gate.py -> {hook_dst}  (dry run)")
        else:
            os.makedirs(os.path.dirname(hook_dst), exist_ok=True)
            shutil.copy2(os.path.join(HERE, "skill-gate.py"), hook_dst)
            os.chmod(hook_dst, 0o755)
    elif os.path.exists(hook_dst) and not dry_run:
        os.remove(hook_dst)

    updated = json.dumps(merge_settings(data, install, hook_dst, codex_hook_entries(hook_dst)),
                         indent=2, ensure_ascii=False) + "\n"
    # Uninstall with no hooks.json leaves the file absent instead of creating an empty one.
    has_hooks_file_or_installs = bool(raw) or install
    if has_hooks_file_or_installs and updated != raw:
        write(hooks_path, updated, dry_run, log)

    state = "installed" if install else "removed"
    log(f"  skill gate (codex): {state}{'  (dry run)' if dry_run else ''}")
    if install and not dry_run:
        log("    Codex runs a new or changed hook only after you trust it: open /hooks in Codex once; "
            "escape hatch: SKILL_GATE=off")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="project root; default is explicitly requested user scope")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    try:
        apply(install=not args.uninstall, dry_run=args.dry_run,
              claude_dir=os.path.join(os.path.abspath(args.project), ".claude") if args.project else None)
    except RuntimeError as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
