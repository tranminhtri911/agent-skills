---
name: e2e-evidence
description: "Use when executing or reporting checklist-based E2E or manual tests with per-step evidence and OK/NG results. Triggers (vi): chạy E2E, tạo checklist test, test theo checklist, chụp từng bước, báo cáo OK/NG."
metadata:
  version: "1.0.37"
  suite: devskills
---

# E2E Evidence

Every E2E or manual test run of a task leaves the same evidence: a checklist with concrete steps, data and expected results; one folder per case with a screenshot per step; a summary per case that says OK or NG from what the screenshots actually show; and a report over everything. Nothing is OK until a screenshot proves it.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs — load these too when the condition holds

Load each with the Skill tool before working on that part; dev-orchestrate routes the whole task in the main thread.

- Test environment, test data, profiles and anything with money, email, calendars or external providers → **REQUIRED:** test-safely.
- Any run that exercises rendered UI → verify-ui for layout and UX checks at the supported widths (FE-010, FE-014).
- Cases that read or write a database, or a target that may be a shared server → change-database and dev-orchestrate's authorization rules (OPS-011..014).

## Folder layout (E2E-001)

```
<evidence root>/                 gitignored; `deploy/evidence`, `evidence`, ... or .devskills.toml [evidence].root
  <task>/                        one folder per ticket or task, e.g. no63_5
    checklist.json               the cases (source of truth; stays with its run when the folder is moved)
    checklist.html               rendered checklist for manual ticking (DS evidence checklist)
    output.log                   every action of the run, one block per case (E2E-017)
    <case-id>_<slug>/            one folder per case, e.g. no63_5-TC01_main-case-allday-qty5
      step01_<what-is-shown>.png framed, 2x: shown in the report
      step02a_<...>.png  step02b_<...>.png
      raw/step01_<...>.webp      unframed original, same name, lossless: never drawn on, kept for reuse
      ai/step01_<...>.png        resized copy, the whole framed screen at 1280 px (DS evidence prepare): the only image the model opens (E2E-018)
      summary_<case-id>.md       result: OK | NG | PARTIAL | BLOCKED | NOT_RUN + step table
    report.html                  the one report (DS evidence report): every case OK/NG with reason and links,
                                 then each case's steps with result, observation and screenshots
```

## Procedure

1. **Task and root.** Task id from the prompt, else the branch (`fix/no63_5` → `no63_5`). `DS evidence init --task <task>` creates `<root>/<task>/` and adds the evidence root to `.gitignore` (screenshots can show personal data; evidence is never committed).
2. **Checklist (E2E-002).** If `<task>/checklist.json` exists, use it; if the task has a spec (`specs/<task>/checklist.html`, task-spec), take its cases: `DS spec source --task <task> --part checklist --out <root>/<task>/checklist.json`. Otherwise build every case for the task — from the prompt, the branch diff against its base, the ticket/spec documents, existing tests and any older checklist of the task (convert it; keep the original). Each case: id with the task prefix (`<task>-TC01`), title, purpose, preconditions, concrete test data, numbered steps with action, data and exact expected results (screen text, amounts computed by hand), all in Vietnamese, English and Japanese, and its labels: `screens` (with `screen` on each step), `kind` and `tags` (E2E-012). Coverage, schema and how to derive cases: [checklist-format.md](references/checklist-format.md). Then `DS evidence checklist --task <task>`: it validates, writes `checklist.html` (left menu, language switch, filters, collapsible cases with checkboxes, pages with totals) and creates the case folders. Fix its `EVIDENCE-CASE-NO-SCREEN` and `EVIDENCE-TEXT-LONG` findings. When the user only asked for the checklist, stop here and show it.
3. **Environment (E2E-003).** Classify the target before the first click (OPS-014). Prefer a local, disposable environment with synthetic data. Staging, production-like, shared servers and any app whose database or calendar/email/payment integrations are real need the user's explicit approval for the exact cases, data they create or change and cleanup (OPS-013 dialog); production never. A container on this machine can still be the shared server: check what its database and domain serve. Logins come from the user or test fixtures, never from reading `.env` or credential files. [run-and-capture.md](references/run-and-capture.md).
4. **Run and capture (E2E-004, E2E-017).** Run the suite or drive the steps manually. Log every action in the case's block of `output.log` as it happens. Preserve raw images and frame each expected result with [the highlight asset](assets/highlight.js). [Capture and frame](references/step-evidence.md#capture).
5. **Verify each screenshot (E2E-005, E2E-018, E2E-019).** Open only the resized copy in `<case>/ai/`; when it is missing, run `DS evidence prepare` first. Open every `ai/` image of a case in one message, then compare each with every expected value. [Verify step evidence](references/step-evidence.md#verify).
6. **Write the case summary (E2E-006).** Record each step and its evidence in `summary_<case-id>.md`. [Summary fields and table](references/step-evidence.md#summarize).
7. **Build the report (E2E-007).** Run `DS evidence report --task <task>`. [Report contents and gate](references/step-evidence.md#report).
8. **Tell the user** the verdict per case (OK/NG/PARTIAL/BLOCKED) with the reason, the NG details (expected vs observed, screenshot), what was not run and why, data created or changed on any shared environment, and the report path.

## Progress while the run goes (E2E-011)

- Append each case, judged step and stop to `progress.md` as it happens.
- Send case results, NG and stops directly when possible. Use the [progress format and relay fallback](references/run-progress.md).

## Batches of cases in separate sessions (E2E-016)

Every judged screenshot stays in the runner's context (about 1,370 tokens each), so a long run is split before it starts:

| Checklist size | Runs in |
| --- | --- |
| more than 8 cases or more than 40 step screenshots, and the host has subagents | batches of 5–8 cases (at most about 40 screenshots), one fresh runner subagent per batch |
| smaller, or no subagent tool | one runner as above |

- **Group** a batch by `screens` or by sub task `tags` (`ST02`), so one runner logs in and navigates once.
- **Batches run one after another**: they share the app, its database, the logins and the test records. Two batches run at the same time only when each has its own stack, database and login and no record is shared.
- **Runner agent**: launch each batch with `subagent_type: e2e-runner` when that agent is installed (the installer puts it in `~/.claude/agents/`).
  - It carries the runner's rules, so its brief says `Skills: none` and gives only the task, evidence root, checklist path, case ids, target with its classification or quoted approval, login and progress mode.
  - It has no MCP tools and no copy of this skill, so each call re-sends less context.
  - Without it, a general-purpose runner loads e2e-evidence and follows the same procedure.
- **Each runner** writes only its own case folders and appends to the shared `progress.md` (E2E-011) and its own case blocks to `output.log` (E2E-017); it does not run the report.
- **One tracker for the whole run** if the fallback in E2E-011 is needed. Start it with the first batch. Start the next batch when the previous one returns.
- **Model**, never above the session's own model: Sonnet for a checklist that judges screenshots. Use the main model (no `model` override) for money, permissions or approved shared data. Use a background command for an automated suite that only reports pass/fail with counts.
- **Announce each batch** in the chat before launching it, one line: `▶ Session E2E <task> batch 2/3 · TC06–TC10 · model sonnet · effort default`. A line `✔ Session E2E <task> batch 2/3 · model sonnet · effort default · OK n · NG n` follows when it returns; the tracker is announced the same way.
- **After the last batch** the main thread opens the `ai/` image of every NG and PARTIAL step itself (DLG-005), then runs `DS evidence report` once over all case folders (E2E-007) and lists each session with its model in the message to the user.

## Action log per case (E2E-017)

Every action of the run goes into `<task>/output.log`, so anyone can replay or audit a case without the chat.

- **One block per case run**, opened before the case's first action and closed after its summary:

```
=== no63_5-TC01 · run 1 · start 2026-12-04 10:15:02 · target http://127.0.0.1:8000 · runner sonnet ===
10:15:03 | step01 | goto   | http://127.0.0.1:8000/login
10:15:05 | step01 | fill   | #email = tester@example.test
10:15:05 | step01 | fill   | #password = ***
10:15:06 | step01 | click  | button[type=submit] "ログイン"
10:15:08 | step01 | wait   | url /bookings
10:15:09 | step01 | shot   | step01_booking-list.png
10:15:20 | step01 | judge  | PASS | 合計 = 3,300円
10:16:00 | step02 | cmd    | php artisan db:seed --class=BookingSeeder → exit 0
=== no63_5-TC01 · end 10:18:40 · result OK ===
```

- **Every action is a line**, appended at once, never rebuilt from memory afterwards:
  - browser: `goto`, `click`, `fill`, `select`, `check`, `upload`, `key`, `scroll`, `wait`, `dialog`;
  - evidence: `shot`, `frame`, `prepare`, `judge` (PASS / NG with expected / screen);
  - other effects: `cmd` (with exit code), `api` (method, URL, status), `db` (local query), `data` (record created or changed, e.g. booking UK1004);
  - run events: `deviation`, `error`, `retry`, `stop`.
- **Step column**: the checklist step the action belongs to; `pre` for preconditions, `-` for setup outside a step.
- **Secrets never appear**: passwords, tokens, keys and cookies are written as `***`.
- **Blocks never interleave**: one case at a time; a batch runner writes only its own cases' blocks (E2E-016).
- **A rerun appends a new block** (`run 2`); an old block is never edited or deleted.
- **A stop closes the block**: `=== <case-id> · stopped HH:MM · <what is needed> ===`.
- **A script logs for itself**: an automated or Playwright run writes these lines from the code (a `log()` helper), not from the model (E2E-015).
- `progress.md` stays the short status for the user (E2E-011); `output.log` is the full record, and an NG reproduction (E2E-008) cites its lines.

## Resized images for the model (E2E-018)

The model judges a resized copy that looks like the original, never the full-size image.

- **Three copies per step**, each with one job:
  - `raw/`: the unframed original, lossless, never sent to the model;
  - the step image in the case folder: framed at 2x, shown in the report;
  - `ai/`: the resized copy, the whole screen at **1280 px**, text still readable, about **1,370 tokens**.
- **Tokens follow the pixels, not the file size**: a 2880 px image costs more and gets scaled by the model in a way nobody controls.
- **Before opening any evidence image**, look for its `ai/` copy:
  - present → open it;
  - missing or older than the image → `DS evidence prepare --case <case folder>` first (or `--image <file>` for one), then open it.
- **A tester's screenshots** get an `ai/` copy too; prepare only resizes them (no frames, no raw check).
- **Never open** the step image or `raw/` to judge; JPEG and WebP copies are saved at quality 95, so nothing is lost for judging.
- **Hook**: with the skill gate, the first Read of an evidence image outside `ai/` is denied with the `ai/` path or the prepare command; a second Read of the same file passes only for a host without Pillow (prepare BLOCKED).

## Labels, writing and pages (E2E-012…E2E-015)

**Labels (E2E-012).** Every case carries:
- `screens`: the screens it passes through, named as on screen (`案件登録`, `案件詳細`, `見積書PDF`).
- `screen` on each step: one of the case's screens.
- `kind`: `main`, `branch`, `switch`, `create_edit`, `unaffected`, `existing`, `output` or `error` (the coverage table).
- `tags` when they help find cases: the sub task (`ST02`), a feature, a priority.
- `system_language` at the top: the language of the product's screens (`ja` for a Japanese system). Frame captions and tags use it.
- `screen_names` at the top: the Vietnamese name of each screen. Only the Vietnamese page shows it beside the original, `案件詳細 (Chi tiết đặt phòng)`; the English and Japanese pages show the original alone; the filter's search box finds both.

Checklist and report filter by every label, by result and, on the checklist, by tick progress. Schema: [checklist-format.md](references/checklist-format.md).

**Writing (E2E-013).** Applies to every text you write: checklist fields, summaries, notes, the message to the user.
- [ ] One fact per line, as a list or check items (`- [x] memo checked`), never a paragraph or a long one-line sentence.
- [ ] Child items for detail instead of `;` chains.
- [ ] The product's terms (screens, fields, buttons, messages, business concepts) stay in the system's language in every translation, so the reader can match them to the screen: vi adds the Vietnamese in brackets at the first use in each text (`終日料金 (giá cả ngày)`), en and ja keep the term alone.
- [ ] Highlight what the reader must not miss: **bold** for the verdict and the values compared, a `> ` callout for an NG (expected / screen).
- [ ] `summary`, `rules`, `notes` are lists too, not a paragraph under the title.
- [ ] A paragraph is allowed only for one short fact: at most 100 characters and one sentence.
- [ ] `DS` flags anything longer or with two sentences/clauses (`.` or `;` then more text): `EVIDENCE-TEXT-LONG` in checklist.json, `EVIDENCE-SUMMARY-PROSE` in a summary. Fix them.

**Pages (E2E-014).** `checklist.html` and `report.html` come from `DS` and already follow this layout. Any other HTML page or document you produce follows it too:
- Full width: no fixed maximum width for the layout.
- Desktop only: documents are read on a laptop or desktop; no mobile layout and no phone-width checks for them.
- A left menu; groups with sub items fold and unfold.
- Every block folds; expand-all and collapse-all buttons.
- A filter for everything that can be filtered: one dropdown per filter, with a box to type in and several choices; dropdowns in a grid that wraps, never all on one line.
- Pages with totals for long lists.
- The report embeds its screenshots: no link to an image file outside the page.

**Tools before tokens (E2E-015).** Mechanical work runs in the bundled `DS` commands, never in the model:
- render the checklist and the report
- frame screenshots a developer took (`DS evidence frame`), keep the originals, name the framed images by step
- make the image the model judges (`DS evidence prepare`: the whole screen at 1280 px in `<case>/ai/`) and store `raw/` as lossless WebP
- capture with `page.screenshot({ path })` in code, so no image is sent to the model until it opens one in `ai/`
- resize, encode and embed screenshots
- count results and track progress

Do not open images to re-encode them, do not hand-write HTML, and do not read a report back to count it. The model spends tokens only on judging screenshots and writing the summaries.

## Judge a case in one pass (E2E-019)

Every call re-sends the runner's whole context, so the number of calls drives the cost more than the images themselves (measured: about 3 images per call, about 45k tokens re-sent per call).

- **Capture every step of a case in one script run**, then `DS evidence prepare --case <case folder>`.
- **Open every `ai/` image of the case in one message** with parallel Read calls; more than 8 images → groups of up to 8.
- **Judge each image as E2E-005 says**: the same images, the same 1280 px, every value compared; nothing is skipped to save tokens.
- **Retake only what fails the frame check**, then open only that step's new `ai/` copy.
- **Record the case in one go**: judge lines, progress lines, summary and the block's end line.

## Rules (E2E-001…E2E-019)

- E2E-001 one folder per task under one gitignored evidence root; one folder per case named `<case-id>_<slug>`; nothing from it is committed or uploaded.
- E2E-002 a checklist exists before the run; cases carry the task prefix, concrete data and exact expected results in vi/en/ja; it is generated from evidence (diff, specs, tests), and assumptions are marked.
- E2E-003 no clicks on a non-local or unknown target without approval for those cases and their data effects; never production; no real payments, real recipients or real calendars without explicit approval.
- E2E-004 a screenshot per step with an expected result, named by step after it was checked, with its unframed original in `<case>/raw/` under the same name; the area, title and value it proves are marked with red frames so a reader of the image sees what is checked; the area carries a caption and the tags name the values, both in the system's language, with the Vietnamese in brackets only on a developer's screenshots; a developer's screenshots are framed with `DS evidence frame`; a tester's screenshots are never moved, renamed or redrawn.
- E2E-005 judge from the screenshot, not from the action having succeeded; recompute numbers yourself; open the `DS evidence prepare` images in `<case>/ai/`, never the full step image or `raw/`.
- E2E-006 results are OK, NG, PARTIAL, BLOCKED or NOT_RUN — no other word, no OK with a missing screenshot.
- E2E-007 the report is generated by `DS evidence report`, never written by hand, and reruns after every change of a case folder.
- E2E-008 a failed case gets a reproduction (steps, data, expected vs observed) before any fix. In a test-only run the fix is a separate task with its own checklist run. When the run belongs to the task that implements the change, fix a confirmed in-scope regression as verify-ui FE-010 says, then rerun the case as a new run and keep the NG observation in its summary's Notes.
- E2E-009 deviations from the checklist (another record used, a step skipped, different data) are written in the summary and lower the result to PARTIAL unless the purpose is still fully proven.
- E2E-010 do not change application code, tests or the checklist's expected results to make a case pass.
- E2E-011: Append each step, case result and stop to `progress.md` as it happens.
  - Give the user a line after each case and at once on NG or a stop.
  - Use the runner or host to deliver updates directly when supported. The fallback Haiku tracker only relays `DS evidence progress`.
  - Use `DS evidence report` for the final verdict.
- E2E-012 every case has `screens` (and `screen` per step), `kind`, and `tags` where they help, and every screen a Vietnamese name in `screen_names`; checklist and report filter by them and by result.
- E2E-013 written text is lists, one fact per line, with the important values highlighted; no one-line walls of text.
- E2E-014 pages are full width, desktop only (no mobile support or checks), with a folding left menu, folding blocks, dropdown filters with search, and pages; the report embeds its resized screenshots.
- E2E-015 rendering, image resizing and embedding, counting and progress run in `DS`, not in the model.
- E2E-016 a run of more than 8 cases or 40 step screenshots goes in batches of 5–8 cases, one fresh runner per batch, one after another unless each batch has an isolated environment; each session is announced in the chat with its model, never above the session's own model; the main thread reviews NG/PARTIAL steps and runs the report once.
- E2E-017 every action of the run (browser, screenshot, judgement, command, API, DB, data, deviation, stop) is appended at once to `<task>/output.log`, one block per case run with a start and an end line; secrets are masked; blocks never interleave; a rerun appends a new block.
- E2E-018 the model opens only the resized copy in `<case>/ai/` (whole screen at 1280 px), never the step image or `raw/`; a missing or outdated copy is made with `DS evidence prepare` (`--case` for a folder, a tester's screenshots included) before the image is opened.
- E2E-019 a case is captured in one script run and judged in one pass: every `ai/` image of the case opened in one message (groups of up to 8), each judged as E2E-005 says, then its judge lines, progress lines and summary written together; a batch runs in the `e2e-runner` agent when it is installed.

Learned from a real run (folder names, screenshot names, summary wording): [worked-example.md](references/worked-example.md).

See [common mistakes](references/common-mistakes.md) when diagnosing evidence or report findings.
