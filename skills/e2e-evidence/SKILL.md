---
name: e2e-evidence
description: "Use when executing or reporting checklist-based E2E or manual tests with per-step evidence and OK/NG results. Triggers (vi): chạy E2E, tạo checklist test, test theo checklist, chụp từng bước, báo cáo OK/NG."
metadata:
  version: "1.0.44"
  suite: devskills
---

# E2E Evidence

Every E2E or manual run of a task leaves the same evidence: a checklist, one folder per case with a screenshot per step, a summary per case and one report. A step is OK only when a screenshot shows it.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs

Load each with the Skill tool before that part; dev-orchestrate routes the task.

- Test environment, test data, money, email, calendars, external providers → **REQUIRED:** test-safely.
- Rendered UI → verify-ui, layout and UX at the supported widths (FE-010, FE-014).
- Database reads or writes, or a target that may be a shared server → change-database and OPS-011..014.

## Folder layout (E2E-001)

```
<evidence root>/                 gitignored: deploy/evidence, evidence, or .devskills.toml [evidence].root
  <task>/                        one per ticket or task, e.g. no63_5
    checklist.json               the cases; source of truth, moves with the run
    checklist.html               for manual ticking (DS evidence checklist)
    output.log                   the whole run, one block per case (E2E-017)
    progress.md                  live status for the user (E2E-011)
    <case-id>_<slug>/            e.g. no63_5-TC01_main-case-allday-qty5
      output/step01_<...>.png    framed, whole screen as captured (2x); the report and the model use it (E2E-018)
      raw/step01_<...>.webp      unframed original, lossless, never drawn on
      summary_<case-id>.md       OK | NG | PARTIAL | BLOCKED | NOT_RUN + step table
    report.html                  the one report (DS evidence report)
```

## Procedure

1. **Task and root.** Task id from the prompt, else the branch (`fix/no63_5` → `no63_5`).
   - `DS evidence init --task <task>` creates the folder and gitignores the root.
   - Screenshots may show personal data: evidence is never committed.
2. **Checklist (E2E-002).** Use `<task>/checklist.json` when it exists.
   - From a task-spec spec: `DS spec source --task <task> --part checklist --out <root>/<task>/checklist.json`.
   - Otherwise derive the cases from the prompt, the branch diff, ticket/spec documents, existing tests and any older checklist (convert it, keep the original).
   - Each case: id `<task>-TC01`, title, purpose, preconditions, concrete data, steps with action, data and exact expected results, in vi/en/ja, plus its labels (E2E-012). Details: [checklist-format.md](references/checklist-format.md).
   - `DS evidence checklist --task <task>` validates, renders `checklist.html` and creates the case folders. Fix its `EVIDENCE-CASE-NO-SCREEN` and `EVIDENCE-TEXT-LONG` findings.
   - Only the checklist was asked for → stop here and show it.
3. **Environment (E2E-003).** Classify the target before the first click (OPS-014); prefer a local, disposable stack with synthetic data.
   - Staging, shared or production-like targets, or real calendar/email/payment integrations → approval for the exact cases, data effects and cleanup (OPS-013). Never production.
   - A local container can still be the shared server: check what its database and domain serve.
   - Logins come from the user or test fixtures, never from `.env` or credential files. [run-and-capture.md](references/run-and-capture.md).
4. **Run and capture (E2E-004, E2E-017).** Run the suite or drive the steps; log every action in `output.log` as it happens; keep the raw image and frame each expected value with [the highlight asset](assets/highlight.js). [Capture](references/step-evidence.md#capture).
5. **Verify (E2E-005, E2E-018, E2E-019).** `DS evidence prepare --case <case folder>`, then open the `output/` images whole, all of a case in one message, and compare each with every expected value. [Verify](references/step-evidence.md#verify).
6. **Summary (E2E-006).** Write `summary_<case-id>.md`. [Fields and table](references/step-evidence.md#summarize).
7. **Report (E2E-007).** `DS evidence report --task <task>`. [Contents and gate](references/step-evidence.md#report).
8. **Tell the user**:
   - the verdict per case with its reason;
   - NG details: expected vs observed, screenshot;
   - what did not run and why;
   - data created or changed on a shared environment;
   - the report path.

## Progress while the run goes (E2E-011)

- Append each case, judged step and stop to `progress.md` as it happens.
- **Progress at no token cost**: at launch print `▶ E2E <task> · background · progress.md` and tell the user once where to watch:
  - open `<task>/progress.md` in the editor (VS Code reloads it);
  - or `tail -f <task>/progress.md`.
- **The chat gets only what needs action**: NG, stop, crash.
  - Claude Code: a Monitor on `progress.md`, filtered to those lines, armed with the run.
  - Every event re-sends the main context, so OK steps never become events.
- When the run's notification arrives, print `✔` with the counts.
- Format, Monitor filter and fallbacks: [run-progress.md](references/run-progress.md).

## Batches of cases in separate sessions (E2E-016)

Each judged screenshot stays in the runner's context (about 1,530 tokens), so split a long run before it starts:

| Checklist | Runs in |
| --- | --- |
| more than 8 cases or more than 40 step screenshots, and the host has subagents | batches of 5–8 cases (about 40 screenshots at most), one fresh runner each |
| smaller, or no subagents | one runner |

- **Group** a batch by `screens` or sub task `tags` (`ST02`), so a runner logs in and navigates once.
- **Batches run one after another**: they share the app, database, logins and test records. Parallel only when each has its own stack, database and login and no record is shared.
- **Runner agent**: `subagent_type: e2e-runner` when installed (in `~/.claude/agents/`).
  - It carries the runner's rules, so the brief says `Skills: none`.
  - The brief gives: task, evidence root, checklist path, case ids, target with its classification or quoted approval, login, progress mode.
  - No MCP tools and no skill copy, so each call re-sends less.
  - Not installed → a general-purpose runner loads e2e-evidence and follows the same procedure.
- **Each runner** writes only its own case folders, appends to the shared `progress.md` (E2E-011) and its own case blocks to `output.log` (E2E-017); it does not run the report.
- **One tracker for the whole run**, only if the E2E-011 fallback is needed: start it with batch 1. Start each batch when the previous one returns.
- **Model**, never above the session's own model: Sonnet for judging screenshots; the main model (no `model` override) for money, permissions or approved shared data; a background command for an automated suite that only reports counts.
- **Ask first (DLG-006)**: before batch 1, one dialog compares the batches with one runner (agents, model, estimated tokens, peak context, risk).
- **Announce each batch**: `▶ Session E2E <task> batch 2/3 · TC06–TC10 · model sonnet · effort default` before, the same line with `✔` and `OK n · NG n` after; the tracker the same way.
- **After the last batch** the main thread:
  - opens the `output/` image of every NG and PARTIAL step itself (DLG-005);
  - runs `DS evidence report` once over all case folders;
  - lists each session with its model for the user.

## Action log per case (E2E-017)

`<task>/output.log` is the whole run: the steps (action, expected, observed, evidence) and every operation under them. No second log (`stg_teste2e.log`, a step log): a case can be replayed or audited from this file alone.

```
# E2E log · no75_1_stg · target https://stg.example.test · account tester01 · branch fix/no75_1 · times UTC
# cases 26 · steps 98

==== setup start 2026-12-04T01:22:26Z
01:22:33.000Z POST  /login → 302 {"login_id":"tester01","password":"***"}
01:31:49.000Z POST  /master/venues → 302 · CREATED venue 22 No75大ホール
==== setup end 2026-12-04T01:33:00Z · 10m34s

==== run 4 start 2026-12-04T01:45:58Z · full run TC01–TC26 · runner sonnet
====================================================================================================
[no75_1_stg-TC01] start 2026-12-04T01:45:59.381Z · run 4 · output
  お客様の表示例：SBF 9:00〜23:00
  Mẫu hiển thị của khách: SBF 9:00〜23:00
  Screens  : 案件登録, 見積書PDF
  Folder   : no75_1_stg-TC01_display-sample-0900-2300
  Step 01 start 01:46:00.237Z
    Action   : 案件登録を開き、ＳＢＦ、2028-02-28 09:00–23:00 を選ぶ。
    Expected : 会場料金 = 241,280円、合計（税込） = 265,408円
    01:46:00.237Z POST  /login → 302 {"login_id":"tester01","password":"***"}
    01:46:02.035Z POST  /bookings/calculate → 200 {"venue_id":1,"use_date":"2028-02-28"}
    01:46:03.050Z SHOT  step01_form-estimate.png
  Step 01 end 01:46:03.120Z · 2.9s
  Judge 01:46:20.410Z
    Step 01 [OK]
      Observed : 会場料金 241,280円
      Observed : 合計（税込） 265,408円
      Evidence : step01_form-estimate.png
[no75_1_stg-TC01] end OK 2026-12-04T01:46:21.002Z · 21.6s
====================================================================================================
==== run 4 end 2026-12-04T02:34:11Z · 48m13s · OK 26 · NG 0 · PARTIAL 0 · BLOCKED 0 · NOT_RUN 0
```

- **Every block has a start line and an end line** with time and duration:
  - `==== setup` (before the cases), `==== run N` (end line with counts);
  - `[<case-id>]` (end line with the result), `Step NN`.
- **Operations** under their step, as they happen:
  - `GOTO` `CLICK` `FILL` `SELECT` `UPLOAD` `WAIT`; `GET`/`POST` with status and payload;
  - `SHOT` `FRAME` `PREPARE`; `CMD` with exit code; `DB` (local);
  - `CREATED` `UPDATED` `DELETED` with the id; `DEVIATION` `ERROR` `RETRY`.
- **Judge**, right after judging (E2E-019): per step `[OK|NG]`, one `Observed` per value, `Evidence`; an NG adds `Expected X / screen Y`.
- **Appended as it happens**, never rebuilt from memory; a script writes its own lines (a `log()` helper). Secrets are written as `***`.
- **Blocks never interleave**: one case at a time; a batch runner writes only its own cases.
- **A rerun appends a new case block** (`run N+1`); old blocks are never edited.
- **A stop closes the open blocks**: `[<case-id>] stopped 2026-12-04T01:50:02Z · 3m10s · <what is needed>`.
- An NG reproduction (E2E-008) cites the log's lines.

## One framed image per step (E2E-018)

The framed image is the evidence: the report shows it and the model judges it, so it stays whole.

- **Two copies per step**:
  - `output/`: framed, the whole screen at its captured size (2x, 2880 px), never cropped or resized; the report and the model use it (about **1,530 tokens**);
  - `raw/`: unframed original, lossless, never drawn on, never sent to the model.
- **After capturing a case** → `DS evidence prepare --case <case folder>` (or `--image <output image>`):
  - checks each `output/` image has frames and matches its `raw/` size; stores `raw/` as lossless WebP;
  - moves an older run's step images from the case folder into `output/` and removes its `ai/` copies.
- **A tester's screenshots** stay where they were given and are judged as they are; no copy.
- **Hook**: with the skill gate, the first Read of a `raw/` original, an older step image or an `ai/` copy is denied with the `output/` path or the prepare command; a second Read passes.

## Labels, writing and pages (E2E-012…E2E-015)

**Labels (E2E-012).** Schema: [checklist-format.md](references/checklist-format.md).
- Per case: `screens` named as on screen (`案件登録`), `screen` on each step, `kind`, `tags` where they help (`ST02`).
- At the top: `system_language` (the product's screen language; frames use it) and `screen_names` (the Vietnamese name of each screen, shown only on the Vietnamese page; the search box finds both).
- Checklist and report filter by every label and by result.

**Writing (E2E-013).** Every text: checklist fields, summaries, notes, the message to the user.
- [ ] Lists or check items, one fact per line; child items instead of `;` chains.
- [ ] Product terms (screens, fields, buttons, messages, business concepts) stay in the system's language in every translation:
  - vi adds its translation in brackets at first use: `終日料金 (giá cả ngày)`;
  - en and ja keep the term alone.
- [ ] **Bold** the verdict and the compared values; a `> ` callout for an NG (expected / screen).
- [ ] `summary`, `rules` and `notes` are lists too.
- [ ] A paragraph only for one short fact: one sentence, at most 100 characters.
- [ ] Fix what `DS` flags: `EVIDENCE-TEXT-LONG` in checklist.json, `EVIDENCE-SUMMARY-PROSE` in a summary.

**Pages (E2E-014).** The `DS` pages follow this; any other HTML you produce does too:
- full width, desktop only (no phone checks);
- folding left menu; folding blocks with expand/collapse-all;
- one searchable, multi-choice dropdown per filter, in a wrapping grid;
- pages with totals; screenshots embedded.

**Tools before tokens (E2E-015).** `DS` does the mechanical work:
- render the checklist and report; frame a developer's screenshots (`evidence frame`);
- check frames and compact `raw/` (`evidence prepare`); embed images; count and track progress.
- Capture with `page.screenshot({ path })`.
- Never open images to re-encode them, hand-write HTML or read a report back to count it: tokens go only to judging and summaries.

## Judge a case in one pass (E2E-019)

Each call re-sends the runner's whole context, so the number of calls drives the cost more than the images (measured: about 3 images and 45k re-sent tokens per call).

- **Capture every step of a case in one script run**, then `DS evidence prepare --case <case folder>`.
- **Open every `output/` image of the case in one message**, whole, with parallel Read calls; more than 8 → groups of up to 8.
- **Judge each image as E2E-005 says**: the whole framed screen, every value compared; nothing is cropped or skipped to save tokens.
- **Retake only what fails the frame check**, then open only that step's new `output/` image.
- **Record the case in one go**: judge lines, progress lines, summary and the block's end line.

## Rules (E2E-001…E2E-019)

- E2E-001 one gitignored evidence root, one folder per task, one `<case-id>_<slug>` folder per case; nothing from it is committed or uploaded.
- E2E-002 the checklist exists before the run: task-prefixed ids, concrete data, exact expected results in vi/en/ja, derived from evidence (diff, specs, tests), assumptions marked.
- E2E-003 no clicks on a non-local or unknown target without approval for those cases and their data effects; never production; no real payments, recipients or calendars without explicit approval.
- E2E-004 a screenshot per step with an expected result, named by step, framed in `<case>/output/`, its unframed original in `<case>/raw/`; red frames and a caption in the system's language mark what it proves (Vietnamese in brackets only on a developer's screenshots, framed with `DS evidence frame`); a tester's screenshots are never moved, renamed or drawn on.
- E2E-005 judge from the screenshot, not from the action succeeding; recompute numbers yourself; open the `output/` images whole, never `raw/`.
- E2E-006 results are OK, NG, PARTIAL, BLOCKED or NOT_RUN only; never OK with a missing screenshot.
- E2E-007 the report comes from `DS evidence report`, never by hand, and reruns after any case folder changes.
- E2E-008 a failed case gets a reproduction (steps, data, expected vs observed) before any fix. In a test-only run the fix is a separate task with its own checklist run. In the task that implements the change, fix a confirmed in-scope regression as verify-ui FE-010 says, rerun the case as a new run and keep the NG observation in its summary's Notes.
- E2E-009 deviations (another record, a skipped step, other data) go in the summary and lower the result to PARTIAL unless the purpose is still fully proven.
- E2E-010 never change application code, tests or the checklist's expected results to make a case pass.
- E2E-011 live progress goes to `progress.md` as it happens; a foreground run prints a line per case, a background run sends the chat only NG, stop and crash; the final verdict comes from `DS evidence report`.
- E2E-012 every case has `screens` (`screen` per step), `kind` and useful `tags`, and every screen a Vietnamese name in `screen_names`; checklist and report filter by them and by result.
- E2E-013 text is lists, one fact per line, key values highlighted; no walls of text.
- E2E-014 pages are full width, desktop only, with a folding menu and blocks, searchable dropdown filters and pagination; the report embeds its screenshots.
- E2E-015 rendering, image resizing and embedding, counting and progress run in `DS`, not in the model.
- E2E-016 more than 8 cases or 40 step screenshots → batches of 5–8 cases, one fresh runner each, one after another unless isolated; each launch is announced with its model, never above the session's own model; the main thread reviews NG/PARTIAL steps and runs the report once.
- E2E-017 one `<task>/output.log` is the run's only log: one block per case run with its steps, every operation and the judge part; every block has timed start and end lines; secrets are masked; blocks never interleave; a rerun appends a new block.
- E2E-018 one framed image per step in `<case>/output/`, the whole screen at its captured size, never cropped or resized: the report embeds it and the model opens it, never `raw/`; `DS evidence prepare` checks it after each case.
- E2E-019 a case is captured in one script run and judged in one pass: all its `output/` images in one message (groups of up to 8), each judged as E2E-005 says, then its log, progress and summary written together; batches use the `e2e-runner` agent when installed.

The real run this skill was learned from: [worked-example.md](references/worked-example.md). Diagnosing findings: [common-mistakes.md](references/common-mistakes.md).
