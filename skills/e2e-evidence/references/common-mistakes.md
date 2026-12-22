## Common mistakes

| Mistake | Fix |
| --- | --- |
| "PASS" because the save button worked | Open the saved record and compare its values with the expected result |
| The screenshot cuts off the line being checked | Scroll to it and capture the whole screen again as `step02b` |
| Only the framed image saved: the original screen is lost | Capture `raw/stepNN_….png` first, then frame and capture `stepNN_….png` (E2E-004) |
| A full screen with nothing marked: the reader hunts for the value | Red frames on the area, title and values before capturing (E2E-004) |
| `Screenshot 2026-11-18 at 16.37.12.png` in the folder | Rename to `stepNN_<what-is-shown>.png` after checking which step it proves |
| Testing on staging without asking, "only a test" | Approval for the cases and the data they change (E2E-003) |
| Checklist in one language only | vi / en / ja for every title, step and expected result |
| Report hand-written in HTML | `DS evidence report` |
| Cases without screens: the report cannot filter by screen | `screens` per case, `screen` per step (E2E-012) |
| `Notes: memo ok, detail ok, PDF shows 2,200 instead of 3,300 so NG; rerun later` | `- [x] memo` / `- [x] detail` / `> **NG** PDF: expected 3,300円 / screen 2,200円` (E2E-013) |
| Report links `step03.png`: broken once the folder is sent | `DS evidence report` embeds every screenshot (E2E-014) |
| The model opens screenshots to shrink or base64 them | `DS evidence report` does it, lossless, scaling down only above 2880 px (E2E-015) |
| Vietnamese frames on a Japanese system (`Tổng tiền = 3,300円`) | System language: `合計 = 3,300円`; a developer's screenshot adds `(Tổng tiền)`. Pass `{ language }` to `e2eHighlight`, redraw on `languageWarning` (E2E-004) |
| vi/en texts translate product terms (`giá cả ngày`, `all-day price`) | Keep the term: vi `終日料金 (giá cả ngày)` at first use, en `終日料金` (E2E-013) |
| A Playwright script written to frame a developer's screenshots | `DS evidence frame --image … --output stepNN_….png --targets targets.json` (E2E-015) |
| The agent renames or frames a tester's `Screenshot ….png` | Leave the tester's files as they are; the summary's `Image` column names them (E2E-004) |
| A 40-minute background run; the user hears nothing until it ends | Runner appends to `progress.md`; the user watches it, the chat gets NG and stops (E2E-011) |
| The runner cannot deliver updates directly | One Haiku tracker at low effort relays `DS evidence progress`, only where background messages work |
| 25 cases in one runner until its context is full of screenshots | Batches of 5–8 cases, one runner each, one after another (E2E-016) |
| 3 screenshots per call, 12 calls for 34 images, the whole context re-sent each time | Capture a case in one script run, open all its `output/` images in one message (E2E-019) |
| A general-purpose runner carrying every MCP tool and the whole skill | `subagent_type: e2e-runner` when installed (E2E-016) |
| Two batches at once against the same app and database | One after another; parallel only with an isolated stack per batch (E2E-016) |
| Nobody can tell which model or effort judged a batch | `▶ Session E2E … · model … · effort …` before each launch (E2E-016) |
