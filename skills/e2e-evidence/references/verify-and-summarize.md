# Verify screenshots and write the case summary (E2E-005, E2E-006)

## Verify

For every step of the case, in order:

0. `DS evidence prepare --case <case folder>` (or `--image <case>/output/stepNN_….png`), then open what it prints:
   - `output/stepNN_….png`: the whole framed screen at its captured size, never cropped or resized (about 1,530 tokens);
   - never `raw/`: it has no frames and is only the base for framing again;
   - it flags a step image without frames (`EVIDENCE-PREPARE-NO-FRAMES`) and stores `raw/` as lossless WebP;
   - without Pillow it reports BLOCKED: the frames are not checked, open `output/` as it is.
1. Read what the image shows: URL, screen title, the fields and values under test, messages.
   - Each value the step names has a red frame with a numbered tag; missing, misplaced or covering → retake, not pass.
   - The frame shows where to look: read the value itself, never the tag.
2. Compare with the expected result word for word, number for number. Recompute every amount from the inputs (tax, rounding, tiers); trust neither the screen nor the checklist.
3. The same value must agree everywhere it appears: form/memo, detail screen, PDF, calendar, CSV.
4. Decide the step: `PASS` (shown, matches), `NG` (shown, differs: write expected vs observed), `NO EVIDENCE` (no screenshot shows it), `NOT RUN`.
5. An image that belongs to another step than its name says: rename it now and update references.

- Never infer a value outside the frame.
- "The toast said saved" proves the save, not the saved values.

## Case result

| Result | When |
| --- | --- |
| `OK` | Every step with an expected result is PASS with a screenshot, and the purpose is proven as written |
| `NG` | At least one step differs from the expected result (a product defect, or a wrong expectation to raise) |
| `PARTIAL` | No NG, but a step lacks evidence, or the run deviated (other record, other data, merged step) so the purpose is only partly proven |
| `BLOCKED` | Could not run: environment down, no login, missing master data, approval refused |
| `NOT_RUN` | Not attempted in this run |

## `summary_<case-id>.md` template

```markdown
---
case: no63_5-TC01
title: Main case — tiered equipment + all-day price, quantity 5 (create)
result: OK
reason:
steps_passed: 10
steps_total: 10
environment: local http://127.0.0.1:8000 (test DB)
tested_at: 2026-11-19
tester: AI (Claude) / <name>
---
# no63_5-TC01: Main case — tiered equipment + all-day price, quantity 5

- Data created: booking UK1004 (`/bookings/1286`), 2026/11/18 08:00 - 20:00

## Steps

| Step | Checklist action | Image | What the image shows | Result |
|---|---|---|---|---|
| 1 | Open 案件登録, choose KBF | `step01_create-form-kbf.png` | Form 案件登録, 施設 = KBF, memo template with ◆備品 | PASS |
| 6 | Memo ◆備品 lines | `step06_memo-equipment-lines.png` | `(1,100円)×1` / `(550円)×1` / `(770円)×3` | PASS |

## Cross-check

- [x] Memo (incl. tax): 1,100 + 550 + 770 × 3 = **3,960** = 3,600 × 1.10
- [x] Detail (excl. tax): 1,000 + 500 + 700 × 3 = **3,600**
- [x] PDF: **3,960**, same as the memo

## Notes

- Deviations from the checklist: none
- Data created: booking UK1004

## Conclusion

- **Result: OK**
- 10 / 10 steps PASS with screenshots
- Memo, detail and PDF agree
```

An NG case puts the difference in a callout, so it stands out in the report:

```markdown
> **NG** step 04 PDF: expected **3,960円** / screen **3,600円**
```

## What the report reads

`DS evidence report` parses this layout; anything else shows as "not recorded".

- `## Steps` keeps exactly `Step | Checklist action | Image | What the image shows | Result`.
  - One row per checklist step; the first cell is the step number (`2`, or `2-3` for one row covering two steps).
  - Several rows for one step are merged; the worst result wins.
- `Result` is `PASS`, `NG`, `NO EVIDENCE` or `NOT RUN`; explanations go in the observation, not this cell.
- `What the image shows`: the exact screen values in frame-number order, joined by ` / `, each prefixed with `<frame number>: ` (`1: 備品 (1,100円)×1 / 2: 合計 31,460円`).
  - The report turns them into the case's "Values to check" table, one row per item, the frame number as a red tag.
  - ` / ` is only for table cells, where a list cannot go; no paragraphs in a cell.
- Every other section is a list, one fact per item (`- ...`, `- [x] ...`), with **bold** or a `> ` callout for highlights.
  - A section line over 160 characters outside lists and tables is flagged `EVIDENCE-SUMMARY-PROSE` (E2E-013).
- `reason:` is empty for OK; otherwise one line on why (`Step 02 NG: memo rewritten when 編集 opens`). The overview shows it; without it the first failing step is used.
- `## Cross-check`, `## Notes`, `## NG — reproduction` and a precondition deviation each become a block in the report; `## Conclusion` is shown at the top of the case.
- Write the summary in the user's working language (the checklist has all three).
- Mention every screenshot of the folder in the step table or the notes; the report flags unmentioned images and names that do not exist.

## After all cases

Run `DS evidence report --task <task>`, then tell the user:
- the verdict and per-case results;
- NG details with screenshot paths;
- not-run and blocked cases, and why;
- data created or changed on shared environments;
- the path of `<root>/<task>/report.html`.
