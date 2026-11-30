---
name: e2e-evidence
description: "Use when executing or reporting checklist-based E2E or manual tests with per-step evidence and OK/NG results. Triggers (vi): chạy E2E, tạo checklist test, test theo checklist, chụp từng bước, báo cáo OK/NG."
metadata:
  version: "1.0.11"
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
      step01_<what-is-shown>.png
      step02a_<...>.png  step02b_<...>.png
      summary_<case-id>.md       result: OK | NG | PARTIAL | BLOCKED | NOT_RUN + step table
    report.html                  the one report (DS evidence report): every case OK/NG with reason and links,
                                 then each case's steps with result, observation and screenshots
```

## Procedure

1. **Task and root.** Task id from the prompt, else the branch (`fix/no63_5` → `no63_5`). `DS evidence init --task <task>` creates `<root>/<task>/` and adds the evidence root to `.gitignore` (screenshots can show personal data; evidence is never committed).
2. **Checklist (E2E-002).** If `<task>/checklist.json` exists, use it; if the task has a spec (`specs/<task>/checklist.html`, task-spec), take its cases: `DS spec source --task <task> --part checklist --out <root>/<task>/checklist.json`. Otherwise build every case for the task — from the prompt, the branch diff against its base, the ticket/spec documents, existing tests and any older checklist of the task (convert it; keep the original). Each case: id with the task prefix (`<task>-TC01`), title, purpose, preconditions, concrete test data, numbered steps with action, data and exact expected results (screen text, amounts computed by hand), all in Vietnamese, English and Japanese. Coverage, schema and how to derive cases: [checklist-format.md](references/checklist-format.md). Then `DS evidence checklist --task <task>`: it validates, writes `checklist.html` (left menu, language switch, collapsible cases with checkboxes, pages with totals) and creates the case folders. When the user only asked for the checklist, stop here and show it.
3. **Environment (E2E-003).** Classify the target before the first click (OPS-014). Prefer a local, disposable environment with synthetic data. Staging, production-like, shared servers and any app whose database or calendar/email/payment integrations are real need the user's explicit approval for the exact cases, data they create or change and cleanup (OPS-013 dialog); production never. A container on this machine can still be the shared server: check what its database and domain serve. Logins come from the user or test fixtures, never from reading `.env` or credential files. [run-and-capture.md](references/run-and-capture.md).
4. **Run and capture (E2E-004).** Run the project's E2E suite when it exists (through test-safely), otherwise drive the browser step by step, or take the user's screenshots for a manual run. Save at least one screenshot per step that has an expected result, straight into the case folder, named `stepNN[a-z]_<what-is-shown>.png`; preconditions are `step00[a-z]_...`, extra proof is `extra_...`, one screenshot proving two steps is `step02-03_...`. Keep the value being checked inside the frame, and right before each capture mark it with red frames: [assets/highlight.js](assets/highlight.js) draws a dashed frame around the area, a frame around the title (label) and a filled frame with a numbered tag (`1  合計 = 3,300円`) around each value the expected result names, then clears them. A screenshot you were given is framed the same way and its original kept in `<case>/raw/`. [run-and-capture.md](references/run-and-capture.md#4-frame-what-the-step-checks). While the cases run, report progress as below (E2E-011).
5. **Verify each screenshot (E2E-005).** Open every image, check that its frames sit on the values the step names (retake if a frame is missing, misplaced or hides the value), and compare what it shows with the expected result of its step: exact text, every amount (recompute independently), state and URL. Rename images that do not match their step yet. Record a step as passed only from a screenshot you looked at; no screenshot means no evidence, never a pass. A screen that differs from the expected result is NG even when the app did not error.
6. **Summary per case (E2E-006).** Write `summary_<case-id>.md`: front matter (`case`, `result`, `reason` for anything not OK, `steps_passed`, `steps_total`, `environment`, `tested_at`, `tester`), a `## Steps` table with exactly the columns `Step | Checklist action | Image | What the image shows | Result` (one row per step, the step number in the first column — the report reads it), then `## Cross-check`, `## Notes` and `## Conclusion`. Write each observation as the exact screen values, one fact per line or separated by ` / `. Template and result rules: [verify-and-summarize.md](references/verify-and-summarize.md).
7. **Report (E2E-007).** `DS evidence report --task <task>` writes the task's only report, `<task>/report.html`: verdict and counts, a table of every case grouped NG → BLOCKED → PARTIAL → NOT RUN → OK with its reason and links to its block, folder and summary, then per case its checklist steps, each with the ticked/unticked result, expected and observed values and its own screenshots. Folders that are not cases of the checklist are listed separately and not counted. Gate: any NG fails; NOT_RUN/BLOCKED or a missing summary blocks; PARTIAL warns; all OK passes. Fix naming and missing-image findings before handing over. Keep `checklist.json` inside the task folder, also when copying or moving a run.
8. **Tell the user** the verdict per case (OK/NG/PARTIAL/BLOCKED) with the reason, the NG details (expected vs observed, screenshot), what was not run and why, data created or changed on any shared environment, and the report path.

## Progress while the run goes (E2E-011)

The user sees how far the run has got while it runs, not only at the end.

- **The runner logs each event at once** in `<task>/progress.md`, one appended line per event, never batched: a case starts, a step is judged (after its screenshot was checked, E2E-005), a case summary is written, the run stops (login missing, app down, waiting for approval). Lines: `- HH:MM | <case-id> | step NN/MM | PASS|NG|NO_EVIDENCE | <screen values; NG: expected X / screen Y>`, `- HH:MM | <case-id> | result OK|NG|PARTIAL|BLOCKED | <reason>`, `- HH:MM | <case-id> | stopped | <what is needed>`.
- **`DS evidence progress --task <task> [--wait 90]`** prints the snapshot from the folder: cases done per result, the case running with how many steps have screenshots, the last progress.md lines. `--wait` first blocks until the run adds or changes a file (at most the given seconds). It is not a verdict; `DS evidence report` is.
- **Who tells the user:**
  - The main thread runs the cases → after each case, and at once on NG or a stop, it prints one progress line.
  - The run went to a background subagent (DLG-001) → in the same message launch a **tracker**: a background subagent on the latest Sonnet (Claude Code: `model: "sonnet"`) with effort `low`, read-only, with the brief in [run-and-capture.md](references/run-and-capture.md#6-track-progress-with-a-small-model). It loops `progress --wait 90` and sends each line to the main conversation (Claude Code: `SendMessage` to `main`; the user already sees it, so the main thread does not repeat it).
  - The host cannot send messages from a background subagent → the main thread runs `DS evidence progress --task <task>` at each notification and whenever the user asks.
- **A progress line** is `E2E <task> · <done>/<total> done · OK n · NG n · now <case-id> step NN/MM`; an NG adds `NG <case-id> step NN: expected <value> / screen <value>`; a stop adds what is needed from the user.

## Rules (E2E-001…E2E-011)

- E2E-001 one folder per task under one gitignored evidence root; one folder per case named `<case-id>_<slug>`; nothing from it is committed or uploaded.
- E2E-002 a checklist exists before the run; cases carry the task prefix, concrete data and exact expected results in vi/en/ja; it is generated from evidence (diff, specs, tests), and assumptions are marked.
- E2E-003 no clicks on a non-local or unknown target without approval for those cases and their data effects; never production; no real payments, real recipients or real calendars without explicit approval.
- E2E-004 a screenshot per step with an expected result, named by step after it was checked; the area, title and value it proves are marked with red frames so a reader of the image sees what is checked.
- E2E-005 judge from the screenshot, not from the action having succeeded; recompute numbers yourself.
- E2E-006 results are OK, NG, PARTIAL, BLOCKED or NOT_RUN — no other word, no OK with a missing screenshot.
- E2E-007 the report is generated by `DS evidence report`, never written by hand, and reruns after every change of a case folder.
- E2E-008 a failed case gets a reproduction (steps, data, expected vs observed) before any fix. In a test-only run the fix is a separate task with its own checklist run. When the run belongs to the task that implements the change, fix a confirmed in-scope regression as verify-ui FE-010 says, then rerun the case as a new run and keep the NG observation in its summary's Notes.
- E2E-009 deviations from the checklist (another record used, a step skipped, different data) are written in the summary and lower the result to PARTIAL unless the purpose is still fully proven.
- E2E-010 do not change application code, tests or the checklist's expected results to make a case pass.
- E2E-011 progress is reported during the run: the runner appends each step, case result and stop to `progress.md` as it happens; the user gets a line after each case and at once on NG or a stop; tracking a background run uses the latest Sonnet at effort low, which only relays what `DS evidence progress` shows — it does not open screenshots, judge, edit, or announce the final verdict (that comes from `DS evidence report`).

Learned from a real run (folder names, screenshot names, summary wording): [worked-example.md](references/worked-example.md).

## Common mistakes

| Mistake | Fix |
| --- | --- |
| "PASS" because the save button worked | Open the saved record and compare the values with the expected result |
| Screenshot cuts off the line being checked | Scroll or capture the element; take `step02b` |
| A full screen with nothing marked: the reader has to hunt for the value | Red frames on the area, title and value before capturing (E2E-004) |
| `Screenshot 2026-11-18 at 16.37.12.png` in the folder | Rename to `stepNN_<what-is-shown>.png` after checking which step it proves |
| Testing on staging without asking because it is "only a test" | Approval for the cases and the data they change (E2E-003) |
| Checklist in one language only | vi / en / ja for every title, step and expected result |
| Report hand-written in HTML | `DS evidence report` |
| 40-minute background run, the user hears nothing until it ends | Runner appends to `progress.md`; a Sonnet low-effort tracker relays each case (E2E-011) |
| Tracking with the main model, or the tracker re-judging screenshots | Tracker on the latest Sonnet, effort low, relays `DS evidence progress` only |
