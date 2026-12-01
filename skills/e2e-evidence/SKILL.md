---
name: e2e-evidence
description: "Use when executing or reporting checklist-based E2E or manual tests with per-step evidence and OK/NG results. Triggers (vi): chạy E2E, tạo checklist test, test theo checklist, chụp từng bước, báo cáo OK/NG."
metadata:
  version: "1.0.20"
  suite: devskills
---

# E2E Evidence

Every E2E or manual test run of a task leaves the same evidence: a checklist with concrete steps, data and expected results; one folder per case with a screenshot per step; a summary per case that says OK or NG from what the screenshots actually show; and a report over everything. Nothing is OK until a screenshot proves it.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs — load these too when the condition holds

Load each with the Skill tool before working on that part; dev-orchestrate routes the whole task.

- Test environment, test data, profiles and anything with money, email, calendars or external providers → **REQUIRED:** test-safely.
- Any run that exercises rendered UI → verify-ui for layout and UX checks at the supported widths (FE-010, FE-014).
- Cases that read or write a database, or a target that may be a shared server → change-database and dev-orchestrate's authorization rules (OPS-011..014).

## Folder layout (E2E-001)

```
<evidence root>/                 gitignored; `deploy/evidence`, `evidence`, ... or .devskills.toml [evidence].root
  <task>/                        one folder per ticket or task, e.g. no63_5
    checklist.json               the cases (source of truth; stays with its run when the folder is moved)
    checklist.html               rendered checklist for manual ticking (DS evidence checklist)
    <case-id>_<slug>/            one folder per case, e.g. no63_5-TC01_main-case-allday-qty5
      step01_<what-is-shown>.png framed, 2x: shown in the report
      step02a_<...>.png  step02b_<...>.png
      raw/step01_<...>.webp      unframed original, same name, lossless: never drawn on, kept for reuse
      ai/step01_<...>.png        the whole framed screen at 1280 px (DS evidence prepare): the only image the model opens
      summary_<case-id>.md       result: OK | NG | PARTIAL | BLOCKED | NOT_RUN + step table
    report.html                  the one report (DS evidence report): every case OK/NG with reason and links,
                                 then each case's steps with result, observation and screenshots
```

## Procedure

1. **Task and root.** Task id from the prompt, else the branch (`fix/no63_5` → `no63_5`). `DS evidence init --task <task>` creates `<root>/<task>/` and adds the evidence root to `.gitignore` (screenshots can show personal data; evidence is never committed).
2. **Checklist (E2E-002).** If `<task>/checklist.json` exists, use it; if the task has a spec (`specs/<task>/checklist.html`, task-spec), take its cases: `DS spec source --task <task> --part checklist --out <root>/<task>/checklist.json`. Otherwise build every case for the task — from the prompt, the branch diff against its base, the ticket/spec documents, existing tests and any older checklist of the task (convert it; keep the original). Each case: id with the task prefix (`<task>-TC01`), title, purpose, preconditions, concrete test data, numbered steps with action, data and exact expected results (screen text, amounts computed by hand), all in Vietnamese, English and Japanese, and its labels: `screens` (with `screen` on each step), `kind` and `tags` (E2E-012). Coverage, schema and how to derive cases: [checklist-format.md](references/checklist-format.md). Then `DS evidence checklist --task <task>`: it validates, writes `checklist.html` (left menu, language switch, filters, collapsible cases with checkboxes, pages with totals) and creates the case folders. Fix its `EVIDENCE-CASE-NO-SCREEN` and `EVIDENCE-TEXT-LONG` findings. When the user only asked for the checklist, stop here and show it.
3. **Environment (E2E-003).** Classify the target before the first click (OPS-014). Prefer a local, disposable environment with synthetic data. Staging, production-like, shared servers and any app whose database or calendar/email/payment integrations are real need the user's explicit approval for the exact cases, data they create or change and cleanup (OPS-013 dialog); production never. A container on this machine can still be the shared server: check what its database and domain serve. Logins come from the user or test fixtures, never from reading `.env` or credential files. [run-and-capture.md](references/run-and-capture.md).
4. **Run and capture (E2E-004).** Run the project's E2E suite when it exists (through test-safely), otherwise drive the browser step by step, or take the user's screenshots for a manual run. Save at least one screenshot per step that has an expected result, straight into the case folder, named `stepNN[a-z]_<what-is-shown>.png`; preconditions are `step00[a-z]_...`, extra proof is `extra_...`, one screenshot proving two steps is `step02-03_...`. Keep the value being checked inside the frame. Capture at device scale 2 (`deviceScaleFactor: 2`, a 1440×900 viewport gives 2880 px), or the text is blurred on a Retina screen. Capture the screen first without frames into `<case>/raw/<the step image's name>`: the raw original is never drawn on. Then mark the value with red frames and capture the step image: [assets/highlight.js](assets/highlight.js) draws a dashed frame around the area, a frame around the title (label) and a filled frame with a numbered tag (`1  合計 = 3,300円`) around each value the expected result names, then clears them. Every image also gets an area caption saying what the step checks. Captions and tags are written in the system's language (`system_language`: a Japanese product → Japanese, an English one → English); on a developer's screenshots the Vietnamese follows in brackets (`合計 = 3,300円 (Tổng tiền)`), on the screenshots of an automated run it does not. A screenshot a developer took is framed with `DS evidence frame`, which moves the original to `<case>/raw/<step name>` and saves the framed image under its step name. A tester's screenshots are their evidence: never moved, renamed or drawn on — the summary maps them to steps by file name. [run-and-capture.md](references/run-and-capture.md#4-frame-what-the-step-checks). While the cases run, report progress as below (E2E-011).
5. **Verify each screenshot (E2E-005).** Run `DS evidence prepare --image <step image>` and open only the image it writes to `<case>/ai/`: the whole framed screen, never cut, at 1280 px (readable text at about 1,370 tokens; never open the full step image or `raw/`). Check that its frames sit on the values the step names (retake if a frame is missing, misplaced or hides the value), and compare what it shows with the expected result of its step: exact text, every amount (recompute independently), state and URL. Rename images that do not match their step yet. Record a step as passed only from a screenshot you looked at; no screenshot means no evidence, never a pass. A screen that differs from the expected result is NG even when the app did not error.
6. **Summary per case (E2E-006).** Write `summary_<case-id>.md`: front matter (`case`, `result`, `reason` for anything not OK, `steps_passed`, `steps_total`, `environment`, `tested_at`, `tester`), a `## Steps` table with exactly the columns `Step | Checklist action | Image | What the image shows | Result` (one row per step, the step number in the first column — the report reads it), then `## Cross-check`, `## Notes` and `## Conclusion`, each written as a list, one fact per item (E2E-013). In the step table, separate the screen values of one cell with ` / `. Template and result rules: [verify-and-summarize.md](references/verify-and-summarize.md).
7. **Report (E2E-007).** `DS evidence report --task <task>` writes the task's only report, `<task>/report.html`, as one self-contained file: the screenshots are embedded in it, resized by the command (E2E-014). Its content: verdict and counts, a table of every case grouped NG → BLOCKED → PARTIAL → NOT RUN → OK with its reason and links to its block, folder and summary, then per case its checklist steps, each with the ticked/unticked result, expected and observed values and its own screenshots. Folders that are not cases of the checklist are listed separately and not counted. Gate: any NG fails; NOT_RUN/BLOCKED or a missing summary blocks; PARTIAL warns; all OK passes. Fix naming and missing-image findings before handing over. Keep `checklist.json` inside the task folder, also when copying or moving a run.
8. **Tell the user** the verdict per case (OK/NG/PARTIAL/BLOCKED) with the reason, the NG details (expected vs observed, screenshot), what was not run and why, data created or changed on any shared environment, and the report path.

## Progress while the run goes (E2E-011)

The user sees how far the run has got while it runs, not only at the end.

- **The runner logs each event at once** in `<task>/progress.md`, one appended line per event, never batched: a case starts, a step is judged (after its screenshot was checked, E2E-005), a case summary is written, the run stops (login missing, app down, waiting for approval). Lines: `- HH:MM | <case-id> | step NN/MM | PASS|NG|NO_EVIDENCE | <screen values; NG: expected X / screen Y>`, `- HH:MM | <case-id> | result OK|NG|PARTIAL|BLOCKED | <reason>`, `- HH:MM | <case-id> | stopped | <what is needed>`.
- **`DS evidence progress --task <task> [--wait 90]`** prints the snapshot from the folder: cases done per result, the case running with how many steps have screenshots, the last progress.md lines. `--wait` first blocks until the run adds or changes a file (at most the given seconds). It is not a verdict; `DS evidence report` is.
- **Who tells the user:**
  - The main thread runs the cases → after each case, and at once on NG or a stop, it prints one progress line.
  - The run went to a background subagent (DLG-001) → in the same message launch a **tracker**: a background subagent on the latest Sonnet (Claude Code: `model: "sonnet"`; `model: "haiku"` when the session itself runs on Sonnet or Haiku) with effort `low`, read-only, with the brief in [run-and-capture.md](references/run-and-capture.md#6-track-progress-with-a-small-model). It loops `progress --wait 90` and sends each line to the main conversation (Claude Code: `SendMessage` to `main`; the user already sees it, so the main thread does not repeat it).
  - The host cannot send messages from a background subagent → the main thread runs `DS evidence progress --task <task>` at each notification and whenever the user asks.
- **A progress line** is `E2E <task> · <done>/<total> done · OK n · NG n · now <case-id> step NN/MM`; an NG adds `NG <case-id> step NN: expected <value> / screen <value>`; a stop adds what is needed from the user.

## Batches of cases in separate sessions (E2E-016)

Every judged screenshot stays in the runner's context (about 1,370 tokens each), so a long run is split before it starts:

| Checklist size | Runs in |
| --- | --- |
| more than 8 cases or more than 40 step screenshots, and the host has subagents | batches of 5–8 cases (at most about 40 screenshots), one fresh runner subagent per batch |
| smaller, or no subagent tool | one runner as above |

- **Group** a batch by `screens` or by sub task `tags` (`ST02`), so one runner logs in and navigates once.
- **Batches run one after another**: they share the app, its database, the logins and the test records. Two batches run at the same time only when each has its own stack, database and login and no record is shared.
- **Each runner** writes only its own case folders and appends to the shared `progress.md` (E2E-011); it does not run the report.
- **One tracker for the whole run**, launched with the first batch; the next batch starts as soon as the previous one returns.
- **Model**, never above the session's own model: sonnet for a checklist run that judges screenshots; haiku for an automated suite that only reports pass/fail with counts; the main model (no `model` override) for cases on money, permissions or approved shared data.
- **Announce each batch** in the chat before launching it, one line: `▶ Session E2E <task> batch 2/3 · TC06–TC10 · model sonnet · effort default`. A line `✔ Session E2E <task> batch 2/3 · sonnet · OK n · NG n` follows when it returns; the tracker is announced the same way.
- **After the last batch** the main thread opens the `ai/` image of every NG and PARTIAL step itself (DLG-005), then runs `DS evidence report` once over all case folders (E2E-007) and lists each session with its model in the message to the user.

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

## Rules (E2E-001…E2E-016)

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
- E2E-011 progress is reported during the run: the runner appends each step, case result and stop to `progress.md` as it happens; the user gets a line after each case and at once on NG or a stop; tracking a background run uses the latest Sonnet at effort low, which only relays what `DS evidence progress` shows — it does not open screenshots, judge, edit, or announce the final verdict (that comes from `DS evidence report`).
- E2E-012 every case has `screens` (and `screen` per step), `kind`, and `tags` where they help, and every screen a Vietnamese name in `screen_names`; checklist and report filter by them and by result.
- E2E-013 written text is lists, one fact per line, with the important values highlighted; no one-line walls of text.
- E2E-014 pages are full width, desktop only (no mobile support or checks), with a folding left menu, folding blocks, dropdown filters with search, and pages; the report embeds its resized screenshots.
- E2E-015 rendering, image resizing and embedding, counting and progress run in `DS`, not in the model.
- E2E-016 a run of more than 8 cases or 40 step screenshots goes in batches of 5–8 cases, one fresh runner per batch, one after another unless each batch has an isolated environment; each session is announced in the chat with its model, never above the session's own model; the main thread reviews NG/PARTIAL steps and runs the report once.

Learned from a real run (folder names, screenshot names, summary wording): [worked-example.md](references/worked-example.md).

## Common mistakes

| Mistake | Fix |
| --- | --- |
| "PASS" because the save button worked | Open the saved record and compare the values with the expected result |
| Screenshot cuts off the line being checked | Scroll or capture the element; take `step02b` |
| Frames drawn on the page and only the framed image saved: the original screen is lost | Capture `raw/stepNN_….png` first, then frame and capture `stepNN_….png` (E2E-004) |
| A full screen with nothing marked: the reader has to hunt for the value | Red frames on the area, title and value before capturing (E2E-004) |
| `Screenshot 2026-11-18 at 16.37.12.png` in the folder | Rename to `stepNN_<what-is-shown>.png` after checking which step it proves |
| Testing on staging without asking because it is "only a test" | Approval for the cases and the data they change (E2E-003) |
| Checklist in one language only | vi / en / ja for every title, step and expected result |
| Report hand-written in HTML | `DS evidence report` |
| Cases without screens: the report cannot be filtered by screen | `screens` per case, `screen` per step (E2E-012) |
| `Notes: memo ok, detail ok, PDF shows 2,200 instead of 3,300 so NG; rerun later` | `- [x] memo` / `- [x] detail` / `> **NG** PDF: expected 3,300円 / screen 2,200円` (E2E-013) |
| Report linking `step03.png`: broken when the folder is sent | `DS evidence report` embeds every screenshot (E2E-014) |
| Opening screenshots to shrink or base64 them with the model | `DS evidence report` does it (lossless, wider than 2880 px scaled down) (E2E-015) |
| Frames written in Vietnamese on a Japanese system (`Tổng tiền = 3,300円`) | The system's language: `合計 = 3,300円`; a developer's screenshot adds `(Tổng tiền)`. Call `e2eHighlight(targets, { language })` and redraw on any `languageWarning` (E2E-004) |
| vi/en texts that translate the product's terms (`giá cả ngày`, `all-day price`) | Keep the original term: vi `終日料金 (giá cả ngày)` at its first use, en `終日料金` (E2E-013) |
| A Playwright script written to frame each developer screenshot | `DS evidence frame --image … --output stepNN_….png --targets targets.json` (E2E-015) |
| A tester's `Screenshot ….png` renamed or framed by the agent | Leave the tester's files as they are; the summary's `Image` column names them (E2E-004) |
| 40-minute background run, the user hears nothing until it ends | Runner appends to `progress.md`; a Sonnet low-effort tracker relays each case (E2E-011) |
| Tracking with the main model, or the tracker re-judging screenshots | Tracker on the latest Sonnet, effort low, relays `DS evidence progress` only |
| 25 cases in one runner until its context is full of screenshots | Batches of 5–8 cases, one runner each, one after another (E2E-016) |
| Two batches at once against the same app and database | One after another; parallel only with an isolated stack per batch (E2E-016) |
| The user cannot tell which model judged a batch | `▶ Session E2E … · model …` before each launch (E2E-016) |
