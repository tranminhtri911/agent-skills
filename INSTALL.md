# Installing devskills

## 1. Pre-install checks

```bash
# Python >= 3.11
python3 --version
# Run repository tests
python3 -m unittest discover -s tests -t .
# Preview installation without writing files
python3 agent-skills.py install --dry-run
# List commands and flags
python3 agent-skills.py help
python3 agent-skills.py help install
```

## Windows (PowerShell)

Supported natively (Windows 10/11, Python ≥ 3.11 from python.org or `winget install Python.Python.3.13`; Git for Windows). Use the `py` launcher wherever this guide says `python3`:

```powershell
py -3 --version                                   # Python >= 3.11
py -3 -m unittest discover -s tests -t .          # repository tests
py -3 agent-skills.py install                     # skills, agent rules and skill gate into $HOME\.claude
py -3 agent-skills.py status
py -3 "$HOME\.claude\skills\dev-orchestrate\scripts\ds.py" doctor
```

What differs on Windows:

- **Commands in skills.** The installer writes `py -3` (or the installing `python.exe` when the launcher is missing) into the installed SKILL.md files, the agent rules and the hook commands in `settings.json`, quoted for cmd.exe, PowerShell and Git Bash alike.
- **Line endings.** The repository's `.gitattributes` keeps LF; knowledge-index hashes ignore CRLF, so a `core.autocrlf=true` checkout does not make `.knowledge` STALE.
- **Environment variables.** `$env:SKILL_GATE = 'off'` disables the gate for one shell; `$env:DEVSKILLS_PYTHON = 'C:\Python313\python.exe'` pins the interpreter; `$env:PYTHONPATH = 'src'` replaces `PYTHONPATH=src`.
- **`install --link`** creates symlinks and needs Developer Mode (Settings → System → For developers) or an elevated shell; a normal install needs neither.
- **Test isolation.** `run-tests --profile unit_offline` uses the Python socket guard (partial); profiles that need OS network isolation (`integration_isolated`, `performance_isolated`, `provider_sandbox`) report `blocked` on Windows instead of running unisolated — use WSL2 or Docker with `--network none` for them. `TZ=UTC` is not honoured by Windows; the runner records that instead of claiming a fixed time zone.
- **Child processes** run in a Job Object, so a timeout or exit also stops their children (servers, workers).
- **Optional tools.** Playwright: `py -3 -m pip install playwright; py -3 -m playwright install chromium`. CodeGraph and ui-ux-pro-max install through `npm`/`npx` as on other systems.

## 2. Installation

```bash
# Install 21 skills, the routing rule and the skill gate; no third-party UI tool by default
python3 agent-skills.py install
# Opt into an exact reviewed UI CLI release (replace X.Y.Z)
python3 agent-skills.py install --with-ui-ux-pro-max --ui-ux-version X.Y.Z
# Include the latest CodeGraph
python3 agent-skills.py install --with-codegraph
# Install selected skills
python3 agent-skills.py install --skills dev-orchestrate,discover-codebase,test-safely
# Project installation (commit .claude/skills for the team)
python3 agent-skills.py install --target claude-project --project /path/to/project
# Codex (choose one target)
python3 agent-skills.py install --target codex
# Shared agent directory (alternative for Codex and other agents)
python3 agent-skills.py install --target agents
# Development: symlink to this repository
python3 agent-skills.py install --link
# If ~/.claude/skills was just created, run this in Claude Code
/reload-skills
```

Choose one user skills directory for devskills when Codex can see both `~/.codex/skills` and `~/.agents/skills`. Installing the same names in both can expose different versions and routing rules in one session. `status`, `install` and `update` flag matching names in both directories. To inspect an earlier installation before consolidating, run `python3 agent-skills.py uninstall --target agents --dry-run` (or `--target codex` if keeping the shared install). Uninstall backs up copies managed by devskills; the shared install can also serve other agents that use it.

### Make agents actually use the skills

Skills load only when the agent decides a description matches. Tasks that arrive as pasted tickets, feasibility questions, specs or reviews often never trigger `dev-orchestrate`, and then no domain skill is routed. So `install` and `update` also write a short always-loaded rule ([tools/agent-rules.md](tools/agent-rules.md)) between `devskills:agent-rules` markers; later updates replace only that block, `uninstall` removes it, and the previous file is backed up under `~/.devskills/backups/agent-rules/`.

| Target | Rule written to | Read by |
| --- | --- | --- |
| `claude-user` (default) | `~/.claude/CLAUDE.md` | Claude Code, every project |
| `claude-project` | `<project>/CLAUDE.md` | Claude Code in that project |
| `codex` | `~/.codex/AGENTS.md` | Codex, every project |
| `agents`, `--target-dir` | nothing — use `rules` below | — |

```bash
# Skip it
python3 agent-skills.py install --without-agent-rules
# Add it to a chosen project: CLAUDE.md (Claude Code) and AGENTS.md (Codex, Copilot, Cursor…)
python3 agent-skills.py rules --project ~/work/shop
python3 agent-skills.py rules --project ~/work/shop --file agents   # or --file claude
python3 agent-skills.py rules --project ~/work/shop --remove
```

## 3. Optional features (screenshots, image comparison, PDF)

```bash
# Dedicated virtualenv (~/.devskills/venv): Playwright + Chromium, Pillow, pypdf
python3 agent-skills.py install --with-venv
# Playwright only
python3 agent-skills.py install --with-venv --extras ui
# Without a virtualenv: install into the installer's Python environment
python3 -m pip install "playwright==1.64.1" && python3 -m playwright install chromium
python3 -m pip install "pillow==13.0.0" "pypdf==6.21.3"
```

## Skill gate (force skills to be loaded at the right time)

Claude only loads skills when it chooses to. The skill gate makes that mandatory with Claude Code hooks:
a PreToolUse hook denies code edits and test, database or commit commands until the applicable skills are loaded. The hook routes from the current request and the action being taken. Explicit continuations such as `ok làm đi` reuse the prior request. UserPromptSubmit, SubagentStart and post-compaction hooks remind the assistant about routing. A Stop hook checks required skills and the final "Skills applied" list. It also blocks once a final reply whose closing lines ask the user to choose in prose (2–4 answers, or yes/no on delete, overwrite, commit, push or run) when the turn called no question tool (OPS-016). It never blocks for `superpowers:test-driven-development` or `superpowers:verification-before-completion`: those are only suggested when the request starts. Every dialog the gate asks for ends with the option `Không làm gì nữa`. For inferred skills outside the confirmed scope, use one `Skipped skill: <skill>[, <skill>] — <reason>` line. A sentence that says why a skill was not loaded is not read as a claim. Required safety skills and PreToolUse checks still apply. A turn that changed no code (no code edit, no test, DB or commit command, no delegated work) is not asked at Stop for the skills that only govern changing code: write-maintainable-code, code-style, review-code, test-safely, test-driven-development and verification-before-completion.

Read hints cut the context that every later call re-sends. They are one line of advice and never block:
- `sed -n` pages over 200 lines, `cat` of a file over 40 KB, a whole `git diff`/`git show` without `--stat` or a path, and the first `grep -r`/`rg`/`sed -n` in a project with a `.codegraph/` index (PreToolUse on Bash);
- a whole read of a file over 40 KB, a saved tool output, or the third whole read of the same file over 15 KB (PreToolUse on Read).
- At most 3 hints of each kind per session; the per-session file counts keep the newest 200 files.

A second subagent for one request (or a brief marked `batch N/M`) is denied until the user picked the plan in a dialog that compares it with one agent (DLG-006). A typed prompt that already chose (`chạy song song`, `1 agent`) and later batches after a `<task-notification>` pass.

A subagent launched with `model: haiku` or `sonnet` whose brief names DB, secret, auth or money work (migration, secret, keychain, password, permission, payment…) gets a one-line MODEL HINT: R2/R3 work runs on the session's own model, launched without a `model` override (DLG-002, SPEC-011). It never blocks.

One Read is denied on purpose (E2E-018): an E2E evidence image that is not the one to judge (a `raw/` original, or an older run's step image or `ai/` copy, in a task folder with `checklist.json`). The deny names the framed `<case>/output/` image, or `DS evidence prepare --case <case folder>`, which moves older step images into `output/`. A second Read of the same file passes.

A subagent is reviewed by its diff only: before an Agent/Task call the gate records the repository state, and when the agent finishes (PostToolUse in the foreground, its `<task-notification>` in the background) one `SUBAGENT DIFF:` line names the files it changed and the `git diff` to review. The line asks for review by risk (R0/R1 `git diff --stat` plus Verify, R2/R3 the full diff), and a result over 4k characters gets a `SUBAGENT RESULT` size line. Nothing is added when it changed nothing; the session state keeps the newest 10 snapshots. A subagent is denied dev-orchestrate, delegate-subagent and the planning skills (PreToolUse on Skill): the main thread already routed and delegated the work. Its code edits still need the main request's safety skills (change-database, review-security, design-api, implement-backend, design-reliability), which its SubagentStart note names.

`python3 tools/gate-misses.py [--since YYYY-MM-DD] [--project <name>]` routes your own past prompts again with the current gate and lists skills it still requires that Claude skipped, plus the Stop blocks it would still raise. It reads `~/.claude/projects` only and writes nothing; use it to find the next keyword fix and routing test.

It is installed by default with `install` and `update` for the Claude targets and for `--target codex` (the old `--with-skill-gate` flag is still accepted and does nothing extra). Opt out with `--without-skill-gate`:

```bash
python3 agent-skills.py install                                   # skills + rule + gate in ~/.claude
python3 agent-skills.py install --target claude-project           # gate in this project's .claude/settings.json
python3 agent-skills.py install --without-skill-gate              # skills and rule only
python3 tools/skill-gate/install.py --project /path/to/project --dry-run
python3 tools/skill-gate/install.py --project /path/to/project --uninstall
```

Uninstall removes the selected target's gate. Hook execution/state is independent of the host's dangerous-command approval policy.

**Codex.** `install --target codex` adds one hook to `~/.codex/hooks.json` (your existing hooks are kept, a backup is written) and copies the script to `~/.codex/hooks/`. It runs before `apply_patch` and adds the matching `code-style` references as context; it never blocks, because Codex has no Skill tool to prove a skill was loaded. Codex runs a new hook only after you trust it: open `/hooks` in Codex once.

Existing hooks in `~/.claude/settings.json` are kept; the first install writes a `settings.json.skill-gate-backup-*` copy.

Then open `/hooks` once or restart Claude Code. Debug escape hatch: `SKILL_GATE=off` or `touch ~/.claude/state/skill-gate/disabled`. Re-run the installer after editing `tools/skill-gate/skill-gate.py`.

### Handoff of unfinished work (HANDOFF-001)

The same hook script keeps **one short file per project**, `.devskills/handoff.md`, so a session stopped by a usage limit, crash or closed window can be resumed without re-reading everything:

- Written by hooks, no model tokens: the user's request (UserPromptSubmit), then Stop, PreCompact and SessionEnd.
- Holds key points only (about 30–45 lines): status, the last 3 requests, up to 10 uncommitted paths, loaded skills, the last reply's key lines. Never code blocks, logs or file contents.
- **Status** is `open` while there are uncommitted or unpushed changes, otherwise `done`.
- The file is created when missing and replaced on every write. All branches share it; `Branch:` names the last one. `.devskills/` ignores itself, so it never shows in `git status`.
- Nothing is read or written when `.devskills` is a link or the repository has committed its own `handoff.md`.
- A new session in a project with `open` work gets a short `HANDOFF:` note (SessionStart) with the branch and file path; the agent reads the file only when the user continues that work.
- Codex gets the same hooks in `~/.codex/hooks.json`; trust them once in `/hooks`.
- `DEVSKILLS_HANDOFF=off` turns it off. `SKILL_GATE=off` does not.

### Automatic knowledge index refresh

The same SessionStart hook keeps a project's `.knowledge` index usable:

- Runs `python3 .knowledge/build.py --check` (hashes only, about 0.1 s).
- **STALE**: rebuilds in a detached process; the session starts at once and no model tokens are spent.
- The session gets one `KNOWLEDGE:` line with the log path.
- Runs `build.py` only when it equals the generator installed in your home (`~/.claude`, `~/.codex`, `~/.agents` skills), with `python -P`; a cloned repository's own `build.py` is never run.
- An older or edited `build.py` is skipped with a note; `DS knowledge build --refresh-script` updates your own project's copy once.
- Looks only at the project folder (or the session folder outside git).
- Lock and log in `~/.devskills/knowledge-refresh/` (newest 20 logs); one rebuild at a time, a lock older than 31 minutes is treated as abandoned.
- A failed rebuild is named in the next session's note by its exit code only.
- A project in git with documents but no `.knowledge/` gets one, built the same way by the installed skill. It ignores itself in git; run `DS knowledge init --force` to make it committable.
- An index with a link inside `.knowledge/`, or a `config.json` entry that points outside the project, is not refreshed; linked documents from outside are never indexed automatically.
- An existing `.knowledge/` without `build.py`, even an empty one, is left alone because it may have come with a cloned repository; run `DS knowledge init` in your own project.
- `DEVSKILLS_KNOWLEDGE_AUTO=off` turns both off. `SKILL_GATE=off` and `DEVSKILLS_HANDOFF=off` do not.

### Project brief

- A project without `docs/project-brief.md` gets a `BRIEF:` note at the first code edit of a session; the agent writes the file before its final report, and does not commit it unless asked. A review or a question never gets the note.
- `DEVSKILLS_BRIEF_AUTO=off` turns the note off.

### Which folder is the project

`.devskills/`, `.knowledge/` and the brief go to the project of the session folder:

- Normally the git top-level, also when the session is in a monorepo package.
- A git repository that only holds projects (not inside another repository; no README, guide, manifest or `docs/` of its own; a direct child with its own `.git`) is a **workspace**. There, the project is the outermost folder with such a file, for example `pet/aws`.
- A session opened in the workspace itself uses the project whose code it edits; until then it writes nothing.
- `ds.py` commands run in the workspace itself stop with a message; run them inside a project or pass `--repo <project>`.

## 4. Remove the legacy guard

The automatic approval guard is retired. **Cloud access still requires an agent warning and explicit user approval (OPS-011)** before any connection or use of a profile, secret/access key, token, service account, SSO session or ambient credentials, including read-only, identity/login/connection checks and remote plans/dry runs on every environment. The agent must show exact actions, account/profile, environment, target and risks/costs, then wait for approval covering those actions. This covers CLI, SDK, scripts, Terraform and MCP; available credentials or a general request to inspect/test never grant access. The always-loaded rule and skills carry this requirement; the retired guard does not enforce it or create a native approval dialog.

**Every non-local database connection or operation requires a warning and explicit approval (OPS-012)**, including SELECT, schema/plan inspection, health checks, backups, writes, migrations and maintenance, on cloud or non-cloud dev/STG/production or other remote/shared servers. Show exact commands/queries, server/environment, database, purpose and risks, and wait for approval covering those actions and targets. Existing credentials/sessions, localhost tunnels and general inspect/test requests do not grant access; do not connect to identify an unknown target before approval. This is also carried by the always-loaded rule and skills, without a native approval dialog.

Local data processing, confirmed local DB work, builds, tests and cleanup within the requested task do not require per-command confirmation. For remote operations outside cloud and database access, dangerous commands need approval for the same target and effect; read-only inspection does not trigger that dangerous-command rule. Existing stricter user restrictions still apply. See [authorization rules](skills/dev-orchestrate/references/dangerous-operations.md).

The installed always-loaded rule also requires **interactive confirmation (OPS-013)** when the host exposes a suitable tool: short icon/action/environment title, exact commands/queries and targets, purpose/risks, refusal first and scoped approval second. On the current Codex surface this uses `request_user_input_async`; an asynchronous tool return or preselected choice is not approval. Native command dialogs remain controlled by session policy (`approval_policy=never` does not produce a native command approval request). The installer does not change that policy or add an interception hook. If the interactive tool is unavailable, the agent reports that limitation and waits for consent in chat. See [approval-dialog.md](skills/dev-orchestrate/references/approval-dialog.md).

```bash
# Preview cleanup without changing settings
python3 agent-skills.py guard --remove --dry-run
# Remove devskills hooks and blanket ask rules from user settings (backed up first)
python3 agent-skills.py guard --remove
# Clean project settings, if the guard was installed there
python3 agent-skills.py guard --remove --target claude-project --project /path/to/project
python3 agent-skills.py guard --remove --target claude-project --project /path/to/project --local
```

Unrelated hooks, permissions and settings are preserved. `guard` without `--remove` also performs cleanup; it never enables a hook. New installations do not need this step.

## 5. Post-install checks

```bash
# Installed skills, local edits, backups, virtualenv, CodeGraph, ui-ux-pro-max
python3 agent-skills.py status
# Verification capabilities available on this machine
python3 ~/.claude/skills/dev-orchestrate/scripts/ds.py doctor
```

## 6. Optional project configuration (`.devskills.toml`)

```toml
[code]
# Multiline comments: block (/* */) | line | off
multiline_comment_style = "off"
# Flag literals matching existing domain enums/constants
hardcoded_values = true
# Minimum severity that fails a gate
fail_on = "high"

[database]
# auto | postgresql | mysql | sqlite | sqlserver | oracle | generic
engine = "postgresql"
# discouraged | forbidden | allowed
foreign_key_policy = "allowed"

[change]
# Protected paths require approval (footprint fails otherwise)
protected_paths = ["app/Services/Booking/BookingAmountCalculator.php", "billing/**"]

[integrations]
# auto | on | off
codegraph = "auto"
```

## 7. Daily workflow

```bash
# DS = python3 ~/.claude/skills/dev-orchestrate/scripts/ds.py
# Typical workflow and command explanations
DS help
DS help check-infra
# Start an evidence run
DS run start --label "add order cancel"
# Context map and project conventions (bases, enums, patterns)
DS inspect --feature order cancel --run <id>
# Risk and required-check roster
DS risk --run <id>
DS roster init --run <id> --risk R2
# Project-native lint/typecheck/build/Terraform checks (primary evidence)
DS native-checks --execute --run <id>
# Safe tests
DS preflight --run <id>
DS run-tests --run <id> --junit r.xml -- python -m pytest -q --junitxml=r.xml
# Supporting checks
DS check-code --run <id>
DS check-sql --run <id>
DS check-infra --run <id>
DS scan-secrets --run <id>
# Breaking API changes and existing-code impact
DS api-diff --spec docs/openapi.json --base-ref main --run <id>
DS api-examples --spec docs/openapi.json --file docs/api-examples.json --run <id>
DS footprint --base main --scope 'app/Services/Booking/**' --run <id>
# UI
DS screenshot --url http://127.0.0.1:3000/orders --viewport mobile --viewport desktop --run <id>
# Acceptance criteria linked to evidence, then final report
DS trace --run <id> --file acceptance.json
DS report --run <id> --summary-file summary.md
```

`trace` matches exact testcases (file/module, class, name, parameter ID), never aggregate pass counts. Rerun legacy records lacking testcase identities. Unexecuted/skipped tests remain `unverified`. Any unparseable JUnit file blocks the runner.

For maintenance/update/refactor, capture passing characterization tests in a separate baseline run **before editing**, then run the same tests in the implementation run. Tag unchanged-behavior criteria `preservation`/`refactor` and link `preservation.baseline_run`, `baseline_check`, and `baseline_state` (copy `details.source_state` from the baseline test record). `trace` rejects current-only proof, missing/mismatched snapshots, changed baseline test sources, stale current checks and skipped/unexecuted cases. An intentionally failing bugfix test uses a separate `regression` criterion. Schema, workflow and scope limits: [refactoring-workflow.md](skills/write-maintainable-code/references/refactoring-workflow.md#5-prove-it).

## 8. Updates / rollback

API-011 automation needs the optional `contracts` extra: `python3 -m pip install -e '.[contracts]' -c requirements-lock.txt`, or select it with `agent-skills.py install --with-venv --extras contracts` (combine with other desired extras explicitly). The core/default extras remain unchanged. The API/API-spec roster requires `api.examples`; missing schema support blocks. [Manifest, static fixture and exact limits](skills/design-api/references/automatic-examples.md). For local evidence the API test writes a redacted exchange under the current run, then `DS run-tests --capture <path> --junit <report> --run <id> -- <test command>` hashes that fresh output. `api-examples` requires matching capture/hash, exact passing current-run test identity and fresh local source state. It never executes the sample commands; review actual export scope and semantics separately.

```bash
# Identify outdated versions and manually edited files
python3 agent-skills.py status
# Update skills with backups; optional tools are unchanged
python3 agent-skills.py update
# Also update CodeGraph to latest
python3 agent-skills.py update --with-codegraph
# Replace local edits, keeping backups
python3 agent-skills.py update --force
# Restore the latest or a selected backup
python3 agent-skills.py rollback
python3 agent-skills.py rollback --backup 20261028T101500123456Z
```

Old backups are removed automatically:

- `install`, `update`, `rollback` and `uninstall` keep the newest **3** backups per target under `~/.devskills/backups/`.
- Agent-rules backups keep the newest **3** per rules file (`CLAUDE.md`, `AGENTS.md`).
- `DEVSKILLS_BACKUP_KEEP=5` keeps more; folders not named like a backup timestamp are never touched.
- In each project, `DS run start` keeps the newest **3** generated runs in `.devskills/runs/`.
- `DS run-tests` without `--run` keeps the newest **3** log folders per check id in `.devskills/logs/`.
- `DEVSKILLS_STATE_KEEP=5` keeps more, for example when a preservation baseline run must outlive several later runs.
- Runs started with a hand-picked id are never removed.
- Every install or update also prunes the backups of the other targets (for example `~/.agents/skills`) to the same count.
- Each project has **one** handoff file, `.devskills/handoff.md`, replaced on every write. Versions before 1.0.45 used `~/.devskills/handoff/`; nothing reads that folder any more, so delete it.
- Skill-gate session state keeps the newest **20** files in `~/.claude/state/skill-gate/`, pruned when a session starts; `SKILL_GATE_STATE_KEEP=50` keeps more.
- Project task artifacts are not pruned silently: `ds.py closeout` lists old versions, artifacts unchanged for **7** days and caches, and deletes only what the user picks. A session-start note asks for it only when `.devskills/` and evidence folders pass **500 MB**. `DEVSKILLS_CLOSEOUT_AT_MB=1000` changes the limit, `0` turns it off; `DEVSKILLS_CLOSEOUT_AFTER_DAYS=7` also asks for a run, check log or E2E task folder unchanged for 7 days (off by default).

### Sharing a release ZIP

Do not zip the working folder by hand (Finder/Explorer adds `__MACOSX/` and includes `.git/`, `.devskills/`, caches and logs). Build from the source allowlist, then check it:

```bash
python3 tools/package-release.py /tmp/agent-skills.zip
unzip -l /tmp/agent-skills.zip   # review docs/ before sharing outside the team
```

## 9. Uninstall

```bash
# Remove the guard
python3 agent-skills.py guard --remove
# Remove skills with backups; keep ui-ux-pro-max
python3 agent-skills.py uninstall
# Remove one skill
python3 agent-skills.py uninstall --skills verify-ui
# Also remove the virtualenv
python3 agent-skills.py uninstall --remove-venv
```

## 10. Troubleshooting

```bash
# Skills do not activate
/reload-skills
DS validate-skills ~/.claude/skills
# Python is too old
export DEVSKILLS_PYTHON=/path/to/python3.14
# Screenshots are BLOCKED
python3 agent-skills.py update --with-venv --extras ui
# Preflight blocks an .env file the tests do not load
DS preflight --dotenv-not-loaded .env --reason "tests use .env.testing"
# Tests require an explicitly approved provider sandbox host
DS run-tests --profile provider_sandbox --allow-host sandbox.provider.example -- <test command>
# Update reports "edited by hand"
python3 agent-skills.py update --force
# Terraform validate is BLOCKED before init (downloads providers, does not access state)
terraform init -backend=false
```
