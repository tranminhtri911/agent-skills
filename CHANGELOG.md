# Changelog

Every committed change bumps the suite version by one patch step (1.0.0 → 1.0.1 → 1.0.2) in `pyproject.toml`, `src/devskills/__init__.py`, every `skills/*/SKILL.md` `metadata.version` and a section below; `SuiteVersionTest` fails when they disagree.

## 1.0.54 (2026-12-24)

Evaluation sessions get less access. 1.0.53 allowed every shell command except a list of prefixes, which a session could get around, and passed on all environment variables.

- `evals/run-smoke.py` allows only the commands it lists and refuses the rest, and passes only the variables it lists, so tokens and cloud credentials of the caller stay behind.
- Its documentation says that this limits mistakes and is no sandbox; 1.0.53 claimed that network commands were impossible.
- A recording counts the refused tool calls and names the limits it ran under.
- Skills change their version line only.

## 1.0.53 (2026-12-24)

First evaluation with real sessions: six smoke scenarios on Sonnet. Three passed; the other three changed files although they were asked for a review.

- Project brief: a session is asked for a missing `docs/project-brief.md` at its first code edit, no longer at its start. A review, a question or a subagent never gets the note.
- review-code: a review changes no file. It reports the findings with their proposed fix and changes code only when the request orders it. The scenario that had edited the code passes with this rule.
- `evals/run-smoke.py` runs the smoke scenarios as real sessions in copies of a synthetic survey shop (`evals/fixture`) and records skills, changed files, gates and tokens; `evals/recordings` keeps the results.
- Other skills change their version line only.

## 1.0.52 (2026-12-24)

The three longest skills are 19% shorter (6,787 to 5,500 words), and two weak points of 1.0.51 are closed.

- e2e-evidence, task-spec and delegate-subagent state each rule once: in the section or step that carries its ID, no longer a second time in the Rules list and a third time under "Common mistakes". No rule was dropped; points that stood only in a removed line moved into the step they belong to.
- Hooks recognize the suite's own repository by the path the installer recorded in the user's home. 1.0.51 looked at file names inside the repository, so a cloned one could have switched the hooks off. For an edit or read, the file decides, not the session folder.
- `ds.py guard`, run by a leftover hook, now tells the user that it no longer checks commands. 1.0.51 said so only on stderr, which the host hides.
- Other skills change their version line only.

## 1.0.51 (2026-12-24)

The suite no longer applies to itself, and a question no longer counts as an order to change code.

- Hooks do nothing in the suite's own repository: no gate, handoff, index or brief there. The hand-written rules of its index moved to README, "Developing the suite".
- Routing: a prompt that ends as a question ("… ko?", "… ?") is not code work, unless it carries an imperative marker, a polite "có thể … ko?" or an action verb that opens a clause. The areas it names still apply. Replayed on 2,285 past prompts, wrong code routes fall from 371 to 272.
- The retired approval guard is gone (820 lines). `ds.py guard` stays as a command that does nothing, so a leftover hook of an older install cannot block a command; `agent-skills.py guard --remove` still cleans the settings.
- The code is clean under ruff 0.17.3; `pyproject.toml` names each intentional exception and its reason.
- Skills change their version line only.

## 1.0.50 (2026-12-24)

Fewer wasted turns, and an E2E capture sample that follows its own rules. Measured on the user's sessions up to 2026-12-24: 88 of 91 Stop blocks for "unloaded" claims hit a reply that explained why a skill was not used; each block re-sent the whole context.

- Skill gate, Stop: a clause that says a skill was not used (`Skipped skill: …`, "không nạp … vì …") is no longer read as a claim, unless a rule ID follows the name. Replayed on the 91 blocked replies, only the 3 real claims are still blocked.
- One `Skipped skill: a, b — reason` line may name several skills. The reason is still required, and safety skills still cannot be skipped.
- Routing: `push` alone is git's, so "commit + push + install" no longer asks for design-reliability.
- e2e-evidence: the capture sample saves the unframed original and the framed image of the same view, at device scale 2, with a caption and the label language check. Before, it saved no original, and drawing the frames scrolled the page.
- e2e-evidence: every document sends step images to `output/` and `raw/`; Claude Code uses no tracker; the log example is in `references/output-log.md`, which the runner agent can open. SKILL.md is 270 words shorter.
- discover-codebase links `project-conventions.md`, which no document led to; `validate-skills` now reports such files (`SKILL-ORPHAN-REFERENCE`).
- Handoff: key lines no longer keep stray `**`.
- Documents: FLOW.md shows all 21 skills, README lists `style` and every `evidence` action, and the audit of 2026-11-17 is marked as history. Skills no longer point to sections of the plan, which is not installed with them.
- Other skills change their version line only.

## 1.0.49 (2026-12-22)

Security: opening a session in a cloned repository could run its code. 1.0.48 also built the index in a `.knowledge/` folder that held no index, and Python could import a module such as `json.py` from it.

- The session hook creates an index only when `.knowledge` does not exist at all.
- `ds.py knowledge` runs `build.py` with `python -P`, as the hook already did, so nothing is imported from the repository.
- An index with links, or whose `config.json` points outside the project, is not refreshed automatically; `knowledge init` skips documents linked from outside.
- Skills change their version line only.

## 1.0.48 (2026-12-22)

Project files are created in the project being worked on. Before, a project without its own git inside a parent repository (for example `Projects/pet/aws`) wrote them to that parent.

- Hooks and `ds.py` share one rule for the project folder: the git top-level, or the project folder inside a repository that only holds projects. Monorepos are unchanged.
- A session opened in such a parent uses the project whose code it edits, and writes nothing before that. `ds.py` commands run there stop and ask for a project.
- The large-read hint no longer points to a parent folder's index.
- The handoff counts and lists only the project's own changes.
- Session start creates a missing `.knowledge` index in the background when the project has documents; it ignores itself in git (`knowledge init --local-only`). `DEVSKILLS_KNOWLEDGE_AUTO=off` turns it off.
- Session start asks the agent for a missing `docs/project-brief.md`. `DEVSKILLS_BRIEF_AUTO=off` turns it off.
- Other skills change their version line only.

## 1.0.47 (2026-12-22)

Fewer interruptions at the end of a turn. Measured 2026-11-02 to 2026-12-22: 442 Stop blocks led to 52 skill loads, and 22 of 43 closeout dialogs deleted nothing.

- Skill gate, Stop: `superpowers:test-driven-development` and `superpowers:verification-before-completion` no longer block; they are still suggested when the request starts, and test-driven-development is still loaded before a code edit.
- Safety skills, `test-safely`, `review-code` and the PreToolUse checks are unchanged.
- OPS-016: choice dialogs end with `Không làm gì nữa` (do nothing more), which ends the turn; the gate asks for it in the Stop, `CONTEXT:` and DLG-006 messages.
- CLOSE-001: closeout is offered only when task artifacts pass 500 MB or the user asks. The 7-day trigger is off by default; `DEVSKILLS_CLOSEOUT_AFTER_DAYS=7` turns it on.
- Other skills change their version line only.

## 1.0.46 (2026-12-22)

Every screenshot shows the whole screen and is kept whole. Before, only E2E evidence was; other screenshots were captured by element and opened cropped, at most 1280 px.

- CTX-010 (dev-orchestrate, agent rules, plan): any screenshot is kept and opened as captured, never cropped or resized.
- verify-ui: no element or clip capture; content below the fold uses `--full-page` or a second whole-screen capture.
- e2e-evidence: a long form is scrolled and captured again as a whole screen, no longer by element.
- Context is saved by opening fewer images: each once, about 40 per context, text checked in the DOM.
- Other skills change their version line only.

## 1.0.45 (2026-12-22)

One handoff file per project, kept inside it. Before, `~/.devskills/handoff/` held one file per project branch, the newest 10 of all projects.

- HANDOFF-001: hooks write `<project>/.devskills/handoff.md`; the folder and its `.gitignore` are created when missing.
- All branches of a project share the file; a `Branch:` line replaces `Repo:`, and the `HANDOFF:` note names that branch.
- `DEVSKILLS_HANDOFF_KEEP` is gone: there is nothing left to prune.
- Nothing is read or written when `.devskills` is a link or the repository has committed its own `handoff.md`, so a cloned repository cannot redirect the write or put text into a session.
- `~/.devskills/handoff/` is no longer read; delete it.
- Other skills change their version line only.

## 1.0.44 (2026-12-18)

e2e-evidence: one framed image per step, kept whole. Before, each step had three copies: `raw/`, the framed step image (report) and a 1280 px copy in `ai/` (model).

- `<case>/output/<step>.png`: the framed image at its captured size (2x), never cropped or resized; the report embeds it and the model opens it (about 1,530 tokens instead of 1,370).
- `<case>/raw/`: the unframed original, as before.
- No `ai/` folder and no step image in the case folder any more.
- `DS evidence frame` saves the framed image in `output/`; `--output` in the case folder is placed in `output/`.
- `DS evidence prepare` no longer resizes or copies: it checks the frames against `raw/` and stores `raw/` as lossless WebP.
- `prepare --case` moves an older run's step images into `output/` and deletes their `ai/` copies; a file in `ai/` that is no copy keeps the folder.
- A tester's screenshots stay where they were given and are judged as they are; no copy.
- `DS evidence report` reads `output/` and the case folder (tester's screenshots, older runs), never `raw/`.
- Skill gate: Read of `output/` and of a tester's screenshot passes; `raw/`, an older step image or an `ai/` copy is denied once with the `output/` path or the prepare command.
- CTX-010 (dev-orchestrate, agent rules): E2E evidence images are opened whole, never cropped.
- Other skills change their version line only.

## 1.0.43 (2026-12-18)

Security fix for 1.0.42: the knowledge refresh no longer runs repository code unchecked.

- 1.0.42 ran any `.knowledge/build.py` it found, also in a cloned repository and in parent folders, at every session start.
- Now it runs only a `build.py` byte-equal to the installed generator, with `python -P`, at the git top-level only; the runner verifies it again before the build.
- Lock and log moved from `.knowledge/.cache/` to `~/.devskills/knowledge-refresh/`, so no repository symlink can redirect a write.
- The note carries only the parsed `exit <code>` of a failed run, never log text.
- Other skills change their version line only.

## 1.0.42 (2026-12-18)

The `.knowledge` index refreshes itself. Before, a changed document left the index STALE and `--search` blocked until someone ran `build.py`.

- Skill gate `handoff-start` (SessionStart, Claude Code and Codex): runs `build.py --check` in the project (about 0.1 s, hashes only).
- When it is STALE, a detached process rebuilds it; the hook returns at once and no model tokens are spent.
- One line `KNOWLEDGE:` tells the session a rebuild is running and where its log is.
- Repository code is never run unchecked: `build.py` runs only when its bytes equal the generator installed in `~/.claude`, `~/.codex` or `~/.agents` skills, with `python -P` (the `.knowledge` folder is not on `sys.path`).
- Only the git top-level (or the session folder outside git) is looked at, never parent folders.
- A different `build.py` (older version or edited) is not run; the note names `DS knowledge build --refresh-script` for your own project.
- Lock and log live in `~/.devskills/knowledge-refresh/` (newest 20 logs kept), never in the repository.
- One rebuild at a time; a lock older than 31 minutes counts as abandoned.
- A failed rebuild is named in the next session's note by its exit code only.
- Nothing happens in a project without `.knowledge/build.py`; the index is still created only on request.
- `DEVSKILLS_KNOWLEDGE_AUTO=off` turns it off; `SKILL_GATE=off` and `DEVSKILLS_HANDOFF=off` do not.
- index-project-knowledge: a `KNOWLEDGE:` note means wait for the rebuild instead of running `build.py` by hand.
- Other skills change their version line only.

## 1.0.41 (2026-12-04)

Subagent quality: the red step of TDD and the model for R2/R3 work. Measured the same day on 8 implementation subagents of one Rust project: 4 never ran a test red before its code, and a migration, a secret store and a secret binding ran on sonnet because the plan had no risk metadata.

- task-spec SPEC-011: the runner brief from `DS spec groups` and implement-from-plan.md ask each new unit test to run once before its code, and the session to return the failing test name and line, or `no red step` and why.
- Skill gate `agent-start`: a MODEL HINT (never a deny) when the main thread launches `model: haiku` or `sonnet` with a brief that names migration, transaction, secret, keychain, credential, password, authentication, authorization, permission, payment, refund, payout or billing work (Vietnamese words too). No hint without a model override, for opus, or for a subagent's own launch.
- Other skills change their version line only.

## 1.0.40 (2026-12-04)

e2e-evidence text rewritten shorter and plainer, same rules.

- Scope: e2e-evidence only (SKILL.md, 7 references, the `e2e-runner` agent); other skills change their version line only.
- SKILL.md about 26% fewer tokens (≈5.9k → ≈4.4k), all files together about 13% fewer.
- Paragraphs split into one-fact bullets; repeated detail between sections, references and the Rules list removed.
- Unchanged: rule IDs E2E-001…E2E-019, `EVIDENCE-*` codes, `DS` commands, file names, section anchors, the `output.log` example and the capture script.
- No code or behavior change.

## 1.0.39 (2026-12-04)

E2E progress at no token cost (E2E-011). Measured the same day: a 33-case STG E2E run started with `run_in_background` showed nothing until it ended.

- The user watches `<task>/progress.md` while the run goes: open in the editor (VS Code reloads it) or `tail -f`; no model call.
- The chat gets only what needs action: NG, stop, crash, through Monitor on `progress.md` (Claude Code); OK cases and passed steps never wake the main thread.
- `▶` line at launch, `✔` with the counts when the run's notification arrives.
- A Haiku tracker stays only for hosts without Monitor: in Claude Code its calls come on top of the main thread's.
- Scope: e2e-evidence only; no change to other skills, the always-loaded rules or the gate (version lines only).
- Eval EV68.

## 1.0.38 (2026-12-04)

E2E runners spend fewer tokens with the same evidence: a case is judged in one pass and a batch runs in a lean agent.

- Measured on three Sonnet runners (24–34 images each):
  - about 3 images per call, so 9–12 calls each;
  - every call re-sent about 45k tokens (34k base plus about 11k for the loaded skill);
  - the base, not the images, was the largest share.
- New rule E2E-019 in e2e-evidence:
  - capture every step of a case in one script run, then `evidence prepare --case`;
  - open every `ai/` image of the case in one message (groups of up to 8);
  - judge each image as E2E-005 says: same images, same 1280 px, nothing skipped;
  - write judge lines, progress lines and the summary together.
- New subagent `e2e-runner` (`skills/e2e-evidence/agents/e2e-runner.md`):
  - carries only the runner's rules instead of the whole skill;
  - tools Read, Write, Edit, Bash, Glob, Grep and Skill, no MCP tools;
  - E2E-016 launches each batch with `subagent_type: e2e-runner` and `Skills: none`; without it a general-purpose runner loads e2e-evidence as before.
- Installer: Claude targets get a skill's `agents/*.md` in `.claude/agents/` with real skill paths and a managed marker.
  - A user's file with the same name is kept unless `--force`, which backs it up.
  - `uninstall` removes only the managed copy; `--target-dir` installs no agents.
- Tests for the rule, the runner agent's accuracy rules and the installer.

## 1.0.37 (2026-12-04)

Ask before more than one subagent (DLG-006). Measured the same day: three E2E judge agents used 2.95M input tokens, and the user had not chosen between them and one agent.

- New rule DLG-006 in delegate-subagent, E2E-016 and the always-loaded rules:
  - before a plan with two or more subagents (or a `batch N/M` brief), one dialog `🤖 Subagent · <what>`;
  - one option per plan: the split and one agent (or the main thread);
  - every option shows agents × model, estimated input tokens, peak context and the main risk;
  - the cheaper plan first as (Recommended);
  - not asked for one subagent, inside a subagent, or when the prompt already chose (`chạy song song`, `1 agent`).
- Skill gate (PreToolUse Agent/Task) denies a second launch, or a `batch N/M` brief, until the request has a question-tool call; a `<task-notification>` does not reset the request, so later batches pass.
- Eval EV67 and gate tests for the deny, the batch brief, notifications, a prompt that chose and subagents.
- E2E-017 reshaped after the no75_1_stg run, where the steps and the operations sat in two files (`stg_teste2e.log`, `output.log`):
  - `output.log` is the only log: header, `==== setup`, `==== run N`, one `[<case-id>]` block per case run;
  - every block has a start line and an end line with the time and the duration (run, case, step);
  - a step holds Action, Expected and its operations (HTTP with status and payload, SHOT, CREATED ids);
  - the Judge part (result, Observed, Evidence) follows the steps, written right after judging (E2E-019);
  - the e2e-runner agent, the Playwright example (response listener, step start/end) and EV65 follow the new shape.

## 1.0.36 (2026-12-04)

Every action of an E2E run is logged in `output.log` (E2E-017); the model judges only resized images (E2E-018).

- New rule E2E-017 in e2e-evidence:
  - `<task>/output.log`, one block per case run with a start line and an end (or stopped) line;
  - every action is one line appended at once: browser, `shot`, `judge`, `cmd`, `api`, `db`, `data`, `deviation`, `error`, `stop`;
  - secrets written as `***`, blocks never interleave, a rerun appends a `run 2` block.
- Batch runners (E2E-016) write only their own case blocks.
- The Playwright example logs from the script with a `log()` helper; the runner brief carries the output.log line.
- Eval EV65 and tests for the rule, the block format and the runner brief.
- New rule E2E-018: the model opens only the resized copy in `<case>/ai/` (whole screen at 1280 px, about 1,370 tokens):
  - a missing or outdated copy is made with `DS evidence prepare` before the image is opened;
  - `evidence prepare --case <case folder>` makes every missing or older copy, a tester's screenshots included (resized only, no frame check);
  - JPEG and WebP copies are saved at quality 95.
- Skill gate: the first Read of an evidence image outside `ai/` is denied with the `ai/` path or the prepare command; a second Read passes for a host without Pillow.
- Eval EV66 and tests for `--case`, a tester's screenshots and the Read deny.

## 1.0.35 (2026-12-03)

Choice questions go in a dialog (OPS-016). Measured in the cookai session of 2026-12-03: 34 of 37 long replies ended with a choice asked in prose, and the question tool was never called.

- New rule OPS-016 in approval-dialog.md, dev-orchestrate and the always-loaded rules:
  - a question with 2–4 answers, or yes/no on delete, overwrite, commit, push or run, goes in the question tool;
  - approvals and risky actions: "no" first, never a recommendation;
  - how-to choices: the agent's pick first, labelled `(Recommended)`, one line why;
  - questions without options stay bullets.
- HANDOFF-001 no longer sends choice questions to the closing bullets.
- Stop hook blocks once when the reply's last 15 lines ask a choice in prose and the turn called no question tool:
  - Vietnamese with or without accents, English and Japanese markers;
  - quoted questions and code blocks are ignored;
  - a dialog from an earlier turn does not count.
- Eval EV64 checks the dialog, the option order and the bullet that stays.

## 1.0.34 (2026-12-02)

- A subagent's code edits also need the main request's safety skills (change-database, review-security, design-api, implement-backend, design-reliability):
  - a brief that forgets change-database can no longer edit a query or ORM file without it;
  - process and UI skills still come from the brief only, so a subagent stays at about 4 skill loads;
  - the SubagentStart note names those skills so the subagent loads them up front.

## 1.0.33 (2026-12-02)

Subagent token cost (measured since 2026-11-02: 126 subagents, 918M input tokens; sonnet 543M, session-model 339M).

- A subagent can no longer load dev-orchestrate, delegate-subagent, brainstorming or writing-plans (new PreToolUse hook on Skill, DLG-003):
  - measured: 30 of 32 implementer subagents loaded dev-orchestrate today, because the always-loaded rule starts with it;
  - the rule now reads "Main thread: start repository work with dev-orchestrate; a subagent never loads it";
  - domain skills say dev-orchestrate routes the whole task "in the main thread".
- Code edits pick the model by risk (DLG-002, the user's choice):
  - R0 mechanical → haiku; R1 local logic → sonnet, only with a complete brief (files, exact change, Verify command);
  - R2/R3 and unclear work → the session's model; the main thread reviews the diff on the session's model.
- `SUBAGENT DIFF` reviews by risk, as SPEC-011: R0/R1 `git diff --stat` plus Verify and tests, R2/R3 the full diff.
- `SUBAGENT RESULT` line when a subagent's result is over 4k characters (measured median 3.2k, p90 12.5k), at most 3 per session.
- "token" alone no longer routes to review-security; it needs an auth word nearby (login, đăng nhập, auth, JWT, session, refresh, API, cookie, CSRF).
- New eval scenario EV63.

## 1.0.32 (2026-12-02)

- The main thread reviews a subagent by its diff only (DLG-005, REV-009):
  - before an Agent/Task call the gate records the repository state (uncommitted files with size and mtime, HEAD);
  - when the agent finishes it adds one `SUBAGENT DIFF:` line: the files changed since then, the `git diff -- <files>` to run, new files to read, and `git diff <old>..<new>` when it committed;
  - foreground agents: PostToolUse on Agent/Task; background agents: their `<task-notification>` in the prompt hook;
  - the main thread's earlier uncommitted changes are not listed; no change, no repository or no tool_use_id adds nothing;
  - a resumed agent reports only its new changes; the session state keeps the newest 10 snapshots of at most 2,000 files.

## 1.0.31 (2026-12-02)

Token quota cut from the user's own behavior (72 sessions of auto-mobile-mcp, case-ms, mlp, iretoru; 6,704 calls, about 1.9B input tokens, average context 260-310k per call).

- Stop gate asks for code-change skills only when the turn changed code:
  - write-maintainable-code, code-style, review-code, test-safely, test-driven-development, verification-before-completion;
  - a change is a code edit, a test/DB/commit command or delegated work since the user's last prompt;
  - safety skills stay required; an unreadable transcript counts as changed.
  - On a month of transcripts: of 310 blocked turns, the current gate would still block 101 (about -67%); each block re-sent the whole context.
- Routing from the user's own wording:
  - LLM tokens are not auth: `token/context`, `token quota`, `agent token`, "tối ưu … token" with up to 5 words between;
  - research ("nghiên cứu …", "tìm hiểu …") asks for findings, not edits, unless an explicit action follows;
  - "… được nữa ko" is a question;
  - a clarification ("tóm lại …", "mục đích …", "… ở đây là …") continues the running request.
- Read hints (one line, never blocking, at most 3 per kind per session):
  - Bash: `sed -n` pages over 200 lines, `cat` of files over 40 KB, whole diffs, and once the CodeGraph index when a project has `.codegraph/`;
  - new PreToolUse hook on Read: whole reads over 40 KB, saved tool outputs, the third whole read of one file;
  - measured: `sed -n` pages were 5.1M characters (169 pages over 8k held 38%), 2,000+ line files were read whole 13-14 times, CodeGraph was called 6 times in 72 sessions.
- New `tools/gate-misses.py`: re-routes the user's past prompts with the current gate and lists skipped-but-required skills and remaining Stop blocks. Reads only.
- dev-orchestrate SKILL.md 12.7k -> 8.1k characters; details stay in its references. Measured: it stayed in context for about 59M tokens in a month, and compaction re-injects loaded skills.
- Reference files that agents open often (dangerous-operations, brief-templates) stay references: they are opened about once per load of their skill, so moving them into SKILL.md would only add to every load.

## 1.0.30 (2026-12-02)

- Closeout note at session start (CLOSE-001) needs either condition, not both:
  - `.devskills/` and evidence folders pass 500 MB (`DEVSKILLS_CLOSEOUT_AT_MB`, `0` = off);
  - a run, check log or E2E task folder is unchanged for 7 days (`DEVSKILLS_CLOSEOUT_AFTER_DAYS`, `0` = off).
  - Hand-named runs (a baseline) never age out, as in `ds.py closeout`.
- The note asks in a dialog first (OPS-015, "not now" first) instead of a line in the reply.
- Context hint (CTX-010) every 700k tokens (was 200k), as the user chose; `SKILL_GATE_COMPACT_AT` still overrides.
- `ds.py closeout` picks the newest version from the name, not the modification time:
  - latest date or highest number wins (`_v10` after `_v9`); the plain `name.ext` is the oldest;
  - families are split by kind (run id, date stamp, `_vN`); modification time only breaks ties.
- Dialog layout (OPS-013): the question field renders as one line, so it holds only the short title and question.
  - Details go as a `-` list, one fact per line, into the option previews or the reply right before the dialog.
  - `ds.py closeout` returns a one-line question, one-line option descriptions and a `summary` list for the reply.
  - The context hint and the agent rules ask for the same layout.

## 1.0.29 (2026-12-02)

- Closeout to free disk after finished tasks (CLOSE-001):
  - New `DS closeout` lists what tasks left behind and deletes nothing by default.
  - Older versions of any family with two or more versions, newest kept (`--keep`, default 1).
  - Families: evidence runs, check logs, `name-<stamp>.ext`, `name_v2.ext`, plus the plain `name.ext` when a newer version exists.
  - Artifacts unchanged for 7+ days: runs, check logs, E2E task folders (`--older-than-days`, `0` = off).
  - Regenerable caches: `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`.
  - The E2E evidence root is scanned automatically; `--path` adds other folders.
  - Never: git-tracked files, symlinks, paths outside the scanned roots, `node_modules`, `.venv`.
  - JSON carries a checklist (every path and size), totals per category and a ready dialog: "keep everything" first, largest category first, at most four options.
  - `--delete <ids>` removes only the picked ids and reports the MB freed.
- Session start: a `CLOSEOUT:` note when `.devskills/` and evidence folders pass 500 MB (`DEVSKILLS_CLOSEOUT_AT_MB`, `0` = off).
- dev-orchestrate: CLOSE-001 with its priority (long or large task, E2E, size note, other artifacts), step G7, `references/closeout.md`.
- Agent rules and the plan carry the same rule.
- Context hint (CTX-010) becomes a popup: at each 200k-token step Claude asks with the interactive question tool (`🧠 Context · <N>k tokens`: continue / I will run `/compact` / I will run `/clear`) and stops on compact or clear, since it cannot run either command.
- Decisions in a dialog (OPS-015): work beyond the request (`➕ Mở rộng phạm vi`, "only the request" first) and a real data-repair run on a local DB (`🛠️ Sửa dữ liệu · local`, dry-run first) are asked with the OPS-013 dialog instead of prose. Suggestions that change nothing now stay in the report.

## 1.0.28 (2026-12-02)

Token savings from measured sessions: subagents started at about 37k tokens and loaded 4–18 skills (about 2k each); main sessions ran to 800–930k tokens, and idle cache expiries re-wrote up to 892k at once.

- Subagents load only the skills of their own work (DLG-003):
  - The skill gate asks a subagent (payload with `agent_id`) only for the skills of its action: write-maintainable-code and code-style for edits, test-safely for tests, change-database for database commands. It no longer asks for dev-orchestrate, discover-codebase or the main request's areas.
  - Only the subagent's own Skill calls count; without its transcript the gate falls back to the session's skills.
  - The SubagentStart hint and the brief templates say: load exactly the brief's `Skills:` line, all in one message, never dev-orchestrate.
- Context budget (CTX-010) in dev-orchestrate, agent rules and the plan:
  - Offer `/compact` at about 150–200k tokens, `/clear` before an unrelated task, and one of them before the user steps away.
  - Long image-heavy chains run in fresh subagent batches.
  - Images: cropped, at most 1280 px, opened once, about 40 per context; verify-ui checks text from the DOM or accessibility snapshot.
  - Large plans and specs are searched with `.knowledge/build.py --search`; task-spec runners never page through the whole plan.
- The prompt hook offers compaction every 200k tokens (was 500k); `SKILL_GATE_COMPACT_AT` still overrides.

## 1.0.27 (2026-12-02)

- Handoff of unfinished work (HANDOFF-001):
  - Hooks keep one short file per project branch in `~/.devskills/handoff/`: requests, uncommitted paths, loaded skills and the last reply's key lines. No model tokens, no code blocks or logs.
  - Written on UserPromptSubmit, Stop, PreCompact and SessionEnd; Codex gets the prompt, Stop and SessionStart hooks.
  - A new session on a branch with open work gets a short `HANDOFF:` note with the file path.
  - Runs with `SKILL_GATE=off`; `DEVSKILLS_HANDOFF=off` turns it off.
- Retention everywhere the suite writes repeatedly:
  - Handoff files keep the newest 10 (`DEVSKILLS_HANDOFF_KEEP`).
  - Skill-gate session state keeps the newest 20 (`SKILL_GATE_STATE_KEEP`); it used to grow by one file per session.
  - Every install or update prunes the backups of all targets, not only the one updated.

## 1.0.26 (2026-12-02)

- Code lookup starts from the code graph (CTX-005) in the main thread and in subagents:
  - The always-loaded agent rule, dev-orchestrate and discover-codebase prefer one `codegraph_explore` (MCP, else the CLI) when a `.codegraph/` index exists; grep/Read confirm details and the exact lines before an edit.
  - The SubagentStart hint and the code-reading brief templates carry the same lookup line.
- Subagents load only the skills of what they touch:
  - Process skills (brainstorming, writing-plans, delegate-subagent) stay with the main thread.
  - Every brief template has a `Skills:` line, and a "Skills by kind of work" table lists them.
- discover-codebase procedure steps are numbered 1–9 without a gap.
- The Stop check reads only the last `Skills applied` section, so skill names mentioned earlier in the reply no longer block finishing and cost an extra turn.

## 1.0.25 (2026-12-02)

- Treat Claude log analysis and explicit read-only wording as inspection. Keep routing for actual edits, database work and authentication.
- Route a local-variable rename through the lightweight edit workflow and omit prompts for skills already loaded in the session.
- Accept explained skips at Stop for inferred skills outside the confirmed scope. Keep safety skills, action gates and accurate skill reporting enforced.

## 1.0.24 (2026-12-02)

- Reject cyclic dependencies and completed subtasks with open prerequisites.
- Preview session groups and runner briefs with `ds.py spec groups` after required spec checks pass. Resolve file aliases before scheduling.
- Accept structured subtask risk and file lists. Keep legacy subtasks with missing scope in the main thread for review.
- Narrow Claude routing for read-only audits and Markdown typos. Preserve conditional fixes and defer optional test skills until a test runs.
- Offer a context reminder at 500k tokens by default. Existing environment overrides still apply.
- Move detailed guidance from common skill entry points into phase-specific references.
- Remove the GitHub Actions test workflow. Local validation commands remain available.

## 1.0.23 (2026-12-02)

- Subagent session lines always carry the effort (the host shows a subagent's task and model, never its effort):
  - Launch `▶ Session <what> · model <m> · effort <e>` and return `✔ Session <what> · model <m> · effort <e> · <result>`, in delegate-subagent, e2e-evidence, task-spec and the agent rules.
  - `effort default` is defined as "no `effort` passed, the agent runs at its usual level".
  - The final report lists each session with its model and effort.
  - The skill gate's delegation hint shows both line formats.
  - A test fails when any `▶ Session` or `✔ Session` example lacks `model` or `effort`.

## 1.0.22 (2026-12-02)

- Automatic cleanup (measured: `~/.devskills/backups` had grown to 938 MB, 94 snapshots of about 23 MB each):
  - `install`, `update`, `rollback` and `uninstall` keep the newest 3 skill backups per target; `rollback` still restores the newest.
  - Agent-rules backups keep the newest 3 per rules file.
  - `run start` keeps the newest 3 generated runs in `<repo>/.devskills/runs/`; hand-picked run ids stay.
  - `run-tests` without `--run` keeps the newest 3 log folders per check id in `<repo>/.devskills/logs/`.
  - `DEVSKILLS_BACKUP_KEEP` and `DEVSKILLS_STATE_KEEP` change the counts; entries not named like a timestamp are never removed.
- Delegation (DLG-001..004), in delegate-subagent, dev-orchestrate, agent rules and the skill gate:
  - Deterministic work (literal search, build, lint, test pass/fail) runs as a script or a background command with filtered output, not in a subagent.
  - Subagents are for large new reads and independent work that needs judgment, grouped by material, at most 3 in parallel.
  - Start fresh for self-contained work, resume the same agent for follow-up, fork only when most of the conversation is needed.
- E2E-011: the runner or host reports each case, NG and stop directly when it can; otherwise one Haiku tracker at low effort relays `DS evidence progress`.

## 1.0.21 (2026-12-01)

- Agent rules: long command output is filtered (`tail -n 40`, `grep`, counts) or run in a subagent; Bash output was 12% of re-sent context.
- DLG-001: independent tasks no longer get one subagent each whatever their size: small lookups stay in the main thread, the rest are grouped by related material into at most 3 subagents (also in the skill gate's delegation hint).
- SPEC-012: several specs are grouped into at most 3 subagents, each writing its group one spec after another.
- SPEC-004: a sub task is one behaviour across the layers it needs, about 2–6 h; split above 8 h or mixed risk, merge under 2 h. SPEC-011: R2/R3 or 4 h+ sub tasks run in their own session.
- Skill gate, token cost (measured: calls above 400k tokens carried 58% of re-sent context over two weeks):
  - The prompt hook asks Claude to offer `/compact` or `/clear` once each time the context passes another 600k tokens; `SKILL_GATE_COMPACT_AT` changes the step, `0` turns it off; compaction resets it.
  - Missing skills are loaded all in one message: one Skill call per turn re-sent the whole context for each skill.
  - A question phrase before a `?` anywhere keeps the prompt a question ("... là sao nhỉ? subagent" was routed as work and blocked at Stop).

## 1.0.20 (2026-12-01)

- SPEC-011: a long spec runs one subagent per session group, not per sub task.
  - Adjacent sub tasks in `depends_on` order, same layer or shared Files, about 4–8 h per group.
  - R2/R3 or 3 h+ sub tasks run alone; a group runs on the model of its highest risk, never above the session's.
  - Review between sessions by risk: `git diff --stat` + Verify and unit tests for R0/R1, the full diff for R2/R3.
  - Up to 3 groups at the same time when none depends on another and their Files share no file.
  - An incomplete group escalates only its unfinished sub tasks.
- DLG-002: "main model" means a subagent launched without a `model` override, never a model name; SPEC-011 R2/R3 and E2E-016 money/permission cases say so.
- E2E-011 tracker: on a Haiku session the haiku tracker matches the main model; the old "never matches or exceeds" contradicted it.

## 1.0.19 (2026-12-01)

- SPEC-012: every step of writing a plan or spec runs on the session's own model, the one the user selected.
  - Reading, flows, sub task files, checklist and the vi/en/ja translation included; the old "give translation to a smaller model" is gone.
  - A subagent that writes a spec is launched without a `model` override and announced as `model main`; never haiku or sonnet.
  - Smaller models return only when implementing the finished plan (SPEC-011).
- DLG-001/DLG-002: code edits without a plan (fix, feature, refactor) run on the session's own model; haiku or sonnet write code only for the sub tasks of a finished plan, by risk (SPEC-011).

## 1.0.18 (2026-12-01)

- SPEC-011: implementing a spec with 4 or more open sub tasks (or more than 8 h) runs one fresh subagent per sub task in `depends_on` order; smaller specs stay in the main thread.
  - Model per sub task by risk: haiku for R0, sonnet for R1, the main model or main thread for R2/R3.
  - The brief carries `Decisions so far`; the main thread reads the diff, runs Verify and sets `status: done` between sessions.
- E2E-016: a run of more than 8 cases or 40 step screenshots goes in batches of 5–8 cases, one runner per batch, one after another unless each batch has an isolated stack.
  - One tracker for the whole run; the main thread reviews NG/PARTIAL steps and runs `evidence report` once.
- DLG-002: a subagent's model is never above the session's own model; a Sonnet or Haiku session tracks with haiku.
- Every subagent launch is announced in the chat: `▶ Session <what> · model <m> · effort <e>`, then `✔ Session … · <result>`.

## 1.0.17 (2026-12-01)

- `evidence prepare --image <step image>`: the only image the model opens, the whole framed screen at 1280 px in `<case>/ai/` (about 1,370 tokens, readable text, under the model's own downscale).
- It reports a step image without frames (`EVIDENCE-PREPARE-NO-FRAMES`) or without its raw original, and stores `raw/` as lossless WebP (about a third of the PNG, every pixel kept).
- E2E-005/E2E-015: open only `ai/` images, never the full step image or `raw/`; capture with `page.screenshot({ path })` so no image reaches the model before that.

## 1.0.16 (2026-12-01)

- E2E capture at device scale 2 (1440×900 → 2880 px); the report keeps captures up to 2880 px, lossless, so text stays sharp on Retina.
- Raw originals: every framed step image keeps its unframed original in `<case>/raw/` under the same name; `evidence frame` stores it by step name and a retake replaces it; the report flags `EVIDENCE-RAW-MISSING`.
- Frame labels in the system's language: `e2eHighlight(targets, { language })` returns `languageWarning`, `evidence frame` reports `EVIDENCE-FRAME-WRONG-LANGUAGE`.
- Report: the red-frame legend is a table with frame samples, shown once before the case details; no zoom animation on screenshots.
- Documents (docs, specs, plans, rules, checklists, reports) are desktop only: no mobile support or phone-width checks.

## 1.0.15 (2026-12-01)

- E2E report: screenshots are embedded as lossless WebP (PNG without WebP support) at their own size; only captures wider than 1920 px are scaled down. Small text and red frames stay as sharp as the capture (a 1440 px capture grows about 15%).

## 1.0.14 (2026-12-01)

- A failed skill promotion restores the previous installation and retains its backup.
- Knowledge search blocks on a stale index by default.
- `knowledge build --refresh-script` updates existing projects without resetting configuration or manual notes.
- Six smoke scenarios can score recorded agent observations offline and compare token usage with a baseline.
- E2E report: step screenshots are shown whole, one per row, up to their own size, instead of a thumbnail cropped to the top that hid the red frames.
- E2E report: every case opens with a "Values to check" table built from the summary's numbered `What the image shows` items (step, frame tag, screen value, result) and a legend of the frame kinds.

## 1.0.13 (2026-12-01)

- Screen names: only the Vietnamese page shows a translation beside the original (`案件詳細 (Chi tiết đặt phòng)`); the English and Japanese pages show the name alone, and the filter search matches the original and the Vietnamese name.
- Plans are written in vi/en/ja like the checklist, so `plan.html`'s language switch shows translated content: `spec build` reports Vietnamese-only texts (`SPEC-LANG`, warn) in titles, bodies, the summary, sub task titles and diagram labels; flow diagram node and edge labels accept `{vi, en, ja}` (one SVG text per language, the text version follows the language). The example plan is translated. A saved page language the page does not offer falls back to the page's own.

- Terms keep their original form: in every translation the product's terms (screens, fields, buttons, business concepts) stay in the system's language for comparison with the screens; Vietnamese text adds the Vietnamese in brackets at the first use (`終日料金 (giá cả ngày)`), English and Japanese keep the term alone (E2E-013, plan-format, agent rules). The example plan and checklist are rewritten this way.
- Frame labels use the system's language: new checklist field `system_language` (ja/en/vi). Screenshots of an automated run are labelled in it only; `evidence frame` (a developer's screenshots) takes `{<system language>: text, vi: text}` labels and draws `合計 = 3,300円 (Tổng tiền)`, warning on a label without Vietnamese (`EVIDENCE-FRAME-NO-VI`); `--system-language` overrides the checklist.

## 1.0.12 (2026-12-01)

- e2e-evidence labels (E2E-012): cases carry `screens` (and `screen` per step), `kind` (main, branch, switch, create_edit, unaffected, existing, output, error) and `tags`; `notes` and `rules` may be lists. `evidence checklist` validates them and warns on cases without screens (`EVIDENCE-CASE-NO-SCREEN`) and on free text over 200 characters (`EVIDENCE-TEXT-LONG`).
- Filters on `checklist.html` and `report.html`: one dropdown each for result (report: OK, NG, PARTIAL, BLOCKED, NOT RUN; checklist: OK, NG, untested from the ticks), tick progress (checklist), screen, kind and tag, each with a search box, several choices (OR inside a filter, AND across filters) and counts; the side search filters the cases too. While filtering, every matching case shows on one page; the overview table, menu and totals follow.
- Screen names stay as on screen; `screen_names` gives each a Vietnamese and English name, shown beside the original on the Vietnamese and English page (labels, step tags, filter options and the filter summary) and searchable in the filter; a non-Latin screen without a Vietnamese name is reported (`EVIDENCE-SCREEN-NO-VI`).
- Frames speak the reader's language (E2E-004): every step image gets an area caption saying what the step checks (highlight.js draws an area `label` as an unnumbered caption on the frame's top-left corner); captions and value tags are written in the prompt's language with the on-screen term in brackets (`Tổng tiền (合計) = 3,300円`). `e2eHighlight` results now include the kind and the text drawn.
- New `ds.py evidence frame --image <given screenshot> --output <case>/stepNN_<what>.png --targets targets.json`: frames a screenshot a developer took (rectangles in image pixels, drawn with highlight.js in Chromium via Playwright for Python), moves the original to `<case>/raw/`, names the framed image by step; warns without an area caption (`EVIDENCE-FRAME-NO-CAPTION`), blocks on a rectangle it cannot place or without Playwright. A tester's screenshots are their evidence: never moved, renamed or framed; summaries map them to steps by file name.
- Report screenshots are embedded (E2E-014): `report.html` is one file with no image links; with Pillow, screenshots wider than `--image-max-width` (default 1280) are scaled and re-encoded as WebP (JPEG without WebP support), otherwise embedded unchanged with a note. Each image is embedded once, filled in when its case is shown, and opens full size in a lightbox.
- `plan.html` filters (SPEC-010): dropdowns for section, item tag, confirm-question status, owner and sub task status, with search and counts; tag/status/owner filters narrow the items inside a section (matching items keep their parents and details), and the menu hides sections without matches.
- `plan.html` no longer lists all sections in one horizontal row above the content (the left menu lists them); a page switcher above and below the section names it: `‹ 02 Flow hiện tại · 2 / 12 ›`.
- Document pages: full width (no 1240/1120 px cap), menu groups fold (checklist and report by page, plan by block with its sub items), the filter block folds. Markdown in summaries renders `>` callouts and `- [x]` / `- [ ]` check items.
- Paragraphs are checked everywhere: a text over 100 characters or with two sentences/clauses (`.` + capital, `;`, `。`) is a paragraph; checklist `summary`, `rules`, `notes` and the plan `summary` may be lists and render as bullets; `EVIDENCE-TEXT-LONG` now covers the checklist summary, `SPEC-PROSE` (warn) covers plan bodies and the plan summary, `EVIDENCE-SUMMARY-PROSE` flags any paragraph in a case summary. The example checklist and plan are rewritten as lists.
- Writing rules (E2E-013, SPEC-009/010, agent rules): lists and check items, one fact per line, highlighted values and callouts; `evidence report` flags long prose lines in summaries (`EVIDENCE-SUMMARY-PROSE`). Tools before tokens (E2E-015): rendering, image resizing and embedding, counting and progress run in `ds.py`, not in the model.

- Evals: scenarios EV57-EV59 had been appended to `hard_fail` instead of `scenarios` (EV57 since 1.0.11); moved, and `tools/validate-evals.py` now rejects anything but a text in `hard_fail`.

## 1.0.11 (2026-11-30)

- e2e-evidence: progress is reported while a run goes (rule E2E-011). The runner appends each judged step, case result and stop to `<task>/progress.md` as it happens; the user gets a line after each case and at once on NG or a stop. New `ds.py evidence progress --task <task> [--wait SECONDS]` prints cases done per result, the case running with its steps that have screenshots and the last log lines (`--wait`, at most 600 s, first blocks until the run changes a file); its gate is `not_applicable` — progress is never a verdict. A background run gets a tracker beside the runner: latest Sonnet, effort low, read-only, re-running `progress --wait 90` and sending each change to the main conversation (brief in `references/run-and-capture.md` section 6).
- delegate-subagent: DLG-002 names Sonnet at effort low for tracking a background run, never the main model; the background-run brief template points E2E runs at the progress log and tracker.

## 1.0.10 (2026-11-30)

- Native Windows support (PowerShell/cmd, Python ≥ 3.11), tested in CI on Windows, macOS and Linux (`.github/workflows/tests.yml`, Python 3.11 and 3.13, without UTF-8 mode, plus an install/hook smoke test). INSTALL.md has a Windows section.
- Installer and hooks: on Windows the installed skills, agent rules and hook commands use `py -3` (or the installing `python.exe`) with double quotes instead of `python3 '<path>'`; settings/CLAUDE.md with a UTF-8 BOM are read; a file's CRLF line endings are kept; `--link` without symlink privilege explains Developer Mode; locked folders are retried; read-only files are removed. The `ds.py` shim waits for a relaunched interpreter on Windows (execv lost the exit code) and finds `py -3.x`.
- Skill gate: reads UTF-8 hook input and writes ASCII JSON on any console code page, matches Windows paths against skipped folders (incl. `%TEMP%`), gates the PowerShell tool and its write cmdlets, and recognizes skills read through Windows paths.
- Guard (security): no longer fails open on non-UTF-8 consoles; new rules for Windows destructive commands (`Format-Volume`, `Clear-Disk`, `format X:` and drive-root wipes deny; `Remove-Item -Recurse`, `rd /s`, `del /s`, registry deletes ask; build/temp folders stay exempt); Windows paths no longer hide later commands; `/bin/rm -rf ~/x` and failing exemption checks now ask instead of passing.
- Runner and native checks: Windows children run in a Job Object (kill-on-close, leftover count), Ctrl+C stops the process tree on every OS, `.cmd/.bat/.exe` siblings of extensionless shims are used, cmd.exe metacharacters in `.cmd` arguments are refused, child Pythons write UTF-8, Windows env essentials are kept, `tz_enforced` is recorded honestly, the Microsoft Store python stub is skipped, and check ids that are Windows device names (`con`, `nul`…) are rejected on every OS.
- Knowledge, preflight, secrets, simulator, screenshot: hashes ignore CRLF (a `core.autocrlf` checkout stays CURRENT; existing indexes report STALE once after updating), text is written with LF, glob matching is case-sensitive everywhere, unwritable long paths are listed instead of crashing; `.env` files with a BOM or in UTF-16 (PowerShell 5.1) are read by preflight and the secret scan; atomic writes retry while Windows holds the target; the simulator stops on SIGBREAK and does not share its port; screenshot names are sanitized.
- CLI output is UTF-8 on every console. Skill text gives PowerShell equivalents for port-owner and mount checks, reading line ranges and time-zone testing. `.gitattributes` keeps LF.

## 1.0.9 (2026-11-30)

- Token cost: the most-loaded skills keep their rules in SKILL.md and move explanations and examples to `references/` linked next to each rule — `dev-orchestrate` 19.3 → 11.1 KB (new `references/commit-identity.md`, `references/maintenance-and-bugs.md`), `change-database` 12.4 → 8.6 KB (new `references/non-local-db-approval.md`), `write-maintainable-code` 10.5 → 6.5 KB (new `references/code-rules.md`; DOC-003/DOC-005 labels now match the plan), `test-safely` 10.1 → 6.4 KB (new `references/safe-runner.md`, `references/ui-e2e-layout.md`). Safety rules (OPS-011..014, IDX-009) stay in SKILL.md. The always-loaded `tools/agent-rules.md` shrinks from 4.5 to 2.4 KB and points document lookups at `--search`.
- Knowledge index: `python3 .knowledge/build.py --search "<terms>" [--top 5]` (and `ds.py knowledge search`) prints the best-matching sections with source, heading, mirror line range and a short snippet, from a SQLite FTS5 cache in `.knowledge/.cache/` (git-ignored, one file per manifest version, built atomically, diacritic-insensitive) with a plain-scan fallback when FTS5 is missing or finds nothing (e.g. Japanese). INDEX.md lists each document once with a one-line summary (frontmatter `description`, else heading + first sentence) instead of two links per row. A generated `.knowledge/.ignore` keeps Markdown mirrors that duplicate their originals out of repository-wide ripgrep searches; converted Office/PDF/HTML copies stay searchable.
- Skill gate: harness `<task-notification>` and `<system-reminder>` blocks are no longer read as the user's request, so background results no longer replace the current requirement or inject routing text. The full rule is sent on the first prompt of a session and later prompts only add what changed. "nội dung" no longer routes to implement-frontend, and LLM-token phrases ("tiết kiệm token", "prompt tokens", "token usage") no longer route to review-security. The delegation hint is also sent once per session, and both are sent again after context compaction.
- AGENT-003 and OPS-014 no longer conflict: target classification may read only the connection-target keys (host, port, database name) of the env file a command loads, never printing or storing secret values. Scenario EV08 now follows the FK policy (DB-009) instead of assuming FKs are forbidden.

## 1.0.8 (2026-11-20)

- New `delegate-subagent` skill (21st): keeps the main context small. A request with two or more independent reading, search or run tasks gets one subagent per task, launched in one message whatever their size. A single new document or source tree beyond a small lookup goes to a sonnet subagent that returns a short sourced result, mechanical search over many files to haiku (effort high), and independent long runs (build, test suite, E2E) to a background subagent. Material already read, hard judgment, approvals (OPS-011..013) and code edits stay in the main thread; many similar items are split into 3–4 batches, never one subagent per item. Briefs state goal, inputs, scope, safety and a return contract; results are verified at their cited source before use (rules DLG-001..005, scenario EV56). `references/brief-templates.md` holds templates for reading, tracing, searching and background runs.
- Skill gate: a request that reads new material in bulk, summarizes, searches everything, or runs work in parallel or in the background requires `delegate-subagent` right after `dev-orchestrate` and adds a one-line delegation hint; read-only subagents are no longer told to load skills. dev-orchestrate and the always-loaded agent rules route the same work to the skill.

## 1.0.7 (2026-11-20)

- e2e-evidence: every step screenshot marks what it proves with red frames before capture — a dashed frame for the area, a frame for the title (label) and a thick filled frame with a numbered tag (`1  合計 = 31,460円`) for each value the expected result names. New `assets/highlight.js` (`e2eHighlight` / `e2eClearHighlight`) finds targets by CSS selector, visible text or a pixel rectangle, frames a single line of a memo/textarea (scrolling the field so the lines are in view), places tags where they cover no frame or text, and reports targets it could not place. Screenshots given by the user are framed by rectangle with the original kept in `<case>/raw/`. Verification retakes a screenshot whose frame is missing, misplaced or hides the value; summaries list values in frame order; checklists name the title and value of each expected result.

## 1.0.6 (2026-11-20)

- New `code-documentation` skill (20th): what to document per kind of code — class/interface, method/function, complex logic, constants/config, database/model, API endpoint, background job/event, security/performance decision — with examples in `references/categories.md` (rules DOC-007..012, scenario EV55). Comments state only behavior verified in the implementation (status codes, retries, schedules and constraints from the code and its configuration), follow user instructions → repository convention → language standard → skill (`Target:` blocks only where they fit), use the language's native doc syntax, are added automatically to new code only (existing code a change updates gets no new or rewritten docs, except a comment the change made false; more only when the user asks) and are checked against a quality checklist before handover.
- The workflow routes new code and explicit requests to add comments or docstrings to `code-documentation`. Claude's hook gives the same guidance without making the skill a condition of editing. `write-maintainable-code` covers existing comments during routine maintenance.

## 1.0.5 (2026-11-19)

- New `task-spec` skill (19th): one folder per task under the specs root turns a verbatim `require.md` into `plan.html` (overview with requirement mapping, current and target flow with diagrams, changes, impact, sub tasks, verify, tests, risks, questions to confirm, estimate, deploy — one block per page, small nested collapsible items, stat cards, step bar, light/dark), small `sub_tasks/taskNN_<slug>.md` files (overview, implementation, unit test, E2E test, verify) and a vi/en/ja `checklist.html` in the e2e-evidence schema (rules SPEC-001..009, scenario EV54). The folder keeps no JSON: pages embed their data.
- `ds.py spec init|build|source`: creates the task folder with a short `require.md`, validates the plan (flow diagrams required, readability limits on lines, cells and items), the sub task files and the checklist, sums total and remaining estimate, renders `plan.html` (inline SVG flow diagrams, offline) and `checklist.html`, and prints the embedded JSON back for the next edit. `.devskills.toml [spec] root` names the specs root.
- dev-orchestrate, design-change, e2e-evidence and the skill gate route plan/spec work to `task-spec`; e2e-evidence takes a spec's cases with `spec source --part checklist`.
- e2e-evidence: `checklist.html` uses the plan look (hero with live stats for ticked steps, OK, NG and untested; one card per case with preconditions and test data side by side; pill OK/NG toggles) and embeds its full data; summaries and plans render nested lists.
- e2e-evidence: `report.html` uses the same plan look — hero with the verdict and six stat cards, an overview card grouping every case NG → BLOCKED → PARTIAL → NOT RUN → OK (stacked rows on phones), one card per case with reason, conclusion, preconditions and test data, and one card per step with its result, expected and observed values and its own screenshot grid.

## 1.0.4 (2026-11-19)

- New `e2e-evidence` skill (18th): E2E and manual test runs by checklist leave the same evidence — a vi/en/ja `checklist.html` (left menu, collapsible cases with checkboxes, pages with totals) generated from the branch/prompt when missing, one folder per case with a screenshot per step, `summary_<case-id>.md` with an OK/NG/PARTIAL/BLOCKED/NOT_RUN result, one `report.html` per task — every case OK/NG with its reason and links first, then each case's checklist steps with the recorded result, observation and screenshots — under a gitignored evidence root (rules E2E-001..010, scenario EV53). Learned from a real manual run's evidence folder.
- `ds.py evidence init|checklist|report`: creates the task folder and the `.gitignore` entry, validates `checklist.json` and renders the checklist with its case folders, and builds the report from case summaries and screenshots (NG fails, missing evidence blocks; folders outside the checklist are listed, not counted). `.devskills.toml [evidence] root` names the evidence root.
- dev-orchestrate, test-safely and the skill gate route checklist/E2E evidence work to `e2e-evidence`.

## 1.0.3 (2026-11-19)

- Include responsive layout inspection in every UI E2E run.
- Reuse established UI patterns for development and maintenance. Consult the UI/UX skill for design gaps and during rendered review.

## 1.0.2 (2026-11-19)

- Route new UI design and rendered UI review to the available UI/UX skill, with responsive checks around affected breakpoints.
- Remove the GitHub Actions regression workflow.

## 1.0.1 (2026-11-17)

- Select skills by actual scope; add workflow modes and move Strict instructions to a reference.
- Make the UI reference install opt-in; add project gate support and require an explicit UI CLI release.
- Follow project FK/comment conventions with explicit overrides.
- Fail closed for risky test profiles without OS network isolation.
- Fix duplicate evaluation IDs; add definition validation, release-source packaging and CI matrix.
- Skill gate routes only the user's own words; pasted checklists, logs and documents no longer require every skill they mention.
- Comment templates no longer mandate block comments over the repository's style.
- Release ZIP excludes `*.egg-info/`; INSTALL documents building it with `tools/package-release.py`.
- New `code-style` skill (17th): explicit-over-short rules STYLE-001..007, per-language references (Python, TS/JS, Java, Kotlin, C#, PHP, Go, Swift, Dart, SQL) and per-framework references (Django, FastAPI, React/Next, Vue, Angular, NestJS, Spring, Android/Compose, ASP.NET Core, Laravel, SwiftUI, Flutter) with cited official sources; patterns applied by signal. Linked both ways with write-maintainable-code, routed by dev-orchestrate, review-code and the skill gate (scenario EV52).
- Automatic style routing: `ds.py style` (and a section in `inspect`) detects languages, frameworks and style tools per project root of a monorepo from manifests and file extensions (adds Flutter, Android/Compose, SwiftUI and the ASP.NET Core web SDK); the skill gate adds the matching code-style references as context, without blocking, on the first edit of each language in each root.
- OPS-014: classify command targets as proven local, non-local or unknown; tunnels, network mounts and indirect commands are not proof of local, and a timeout never approves a non-local target (scenarios EV50, EV51).
- The skill gate is installed by default by `install` and `update` (`--without-skill-gate` opts out; `--with-skill-gate` is kept and does nothing extra).
- Codex: `install --target codex` adds a non-blocking `apply_patch` hook to `~/.codex/hooks.json` that supplies the code-style references (`skill-gate.py codex-style`); it merges with existing hooks and needs one trust step in Codex `/hooks`.

See `docs/checklist-audit.md` for verification limits and proposed work not delivered.
