# Step evidence

## Capture

**Run and capture (E2E-004).** Detail: [run-and-capture.md](run-and-capture.md#4-frame-what-the-step-checks).

- Drive the steps: the project's E2E suite through test-safely, else the browser step by step, else the user's screenshots of a manual run.
- At least one screenshot per step with an expected result, value under test inside the image: framed in `<case>/output/`, its unframed original in `<case>/raw/`.
- Names: `stepNN[a-z]_<what-is-shown>.png`; preconditions `step00[a-z]_…`; extra proof `extra_…`; one image for two steps `step02-03_…`.
- Device scale 2 (`deviceScaleFactor: 2`, 1440×900 → 2880 px), or text blurs on a Retina screen.
- Per step:
  - capture the unframed screen into `<case>/raw/<step image name>`; it is never drawn on;
  - draw red frames with [highlight.js](../assets/highlight.js): dashed around the area, a frame around the title, a filled, numbered frame around each value (`1  合計 = 3,300円`);
  - capture the framed step image into `<case>/output/<step image name>`, the whole screen, then clear the frames.
- Every image has an area caption saying what the step checks.
- Captions and tags use the system's language (`system_language`).
  - A developer's screenshots add the Vietnamese in brackets: `合計 = 3,300円 (Tổng tiền)`.
  - An automated run's screenshots do not.
- A developer's screenshot → `DS evidence frame`: moves the original to `<case>/raw/<step name>`, saves the framed image in `<case>/output/<step name>`.
- A tester's screenshots are their evidence: never moved, renamed or drawn on; the summary maps them to steps by file name.
- Report progress while the cases run (E2E-011).

## Verify

**Verify each screenshot (E2E-005, E2E-018).** Detail: [verify-and-summarize.md](verify-and-summarize.md).

- `DS evidence prepare --case <case folder>` (or `--image <output image>`) checks the frames against `raw/`; an older run's step images move into `output/`.
- Open `<case>/output/`: the whole framed screen at its captured size, never cropped or resized (about 1,530 tokens). Never `raw/`.
- A tester's screenshots: open them as given, where they are.
- Open every `output/` image of the case in one message, groups of up to 8 (E2E-019): each call re-sends the whole context, and one image per call costs more without judging better.
- Check the frames sit on the values the step names; missing, misplaced or hiding → retake.
- Compare with the step's expected result: exact text, every amount recomputed yourself, state and URL.
- Rename an image that does not match its step yet.
- A step passes only from a screenshot you looked at; no screenshot means no evidence, never a pass.
- A screen that differs from the expected result is NG, even when the app raised no error.

## Summarize

**Summary per case (E2E-006).** Template and result rules: [verify-and-summarize.md](verify-and-summarize.md).

- File `summary_<case-id>.md`.
- Front matter: `case`, `result`, `reason` (anything not OK), `steps_passed`, `steps_total`, `environment`, `tested_at`, `tester`.
- `## Steps` table with exactly `Step | Checklist action | Image | What the image shows | Result`, one row per step, step number first (the report reads it).
- Values of one cell joined by ` / `.
- Then `## Cross-check`, `## Notes`, `## Conclusion`, each a list, one fact per item (E2E-013).

## Report

**Report (E2E-007).** `DS evidence report --task <task>` writes the task's only report, `<task>/report.html`.

- One self-contained file: the command embeds the screenshots, lossless and at their captured size up to 2880 px (E2E-014).
- Content:
  - verdict and counts;
  - every case grouped NG → BLOCKED → PARTIAL → NOT RUN → OK, with its reason and links to its block, folder and summary;
  - per case its checklist steps: ticked result, expected and observed values, its own screenshots.
- Folders that are not cases of the checklist are listed apart and not counted.
- Gate: any NG fails; NOT_RUN, BLOCKED or a missing summary blocks; PARTIAL warns; all OK passes.
- Fix naming and missing-image findings before handing over.
- Keep `checklist.json` in the task folder, also when a run is copied or moved.
