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
| 40-minute background run, the user hears nothing until it ends | Runner appends to `progress.md` and sends updates directly when supported (E2E-011) |
| Runner cannot deliver updates directly | Use one Haiku tracker at low effort to relay `DS evidence progress` only when background messages are supported |
| 25 cases in one runner until its context is full of screenshots | Batches of 5–8 cases, one runner each, one after another (E2E-016) |
| Runner opens 3 screenshots per call, 12 calls for 34 images, re-sending its whole context each time | Capture the case in one script run, open all its `ai/` images in one message (E2E-019) |
| Runner is a general-purpose agent carrying every MCP tool and the whole skill | `subagent_type: e2e-runner` when installed (E2E-016) |
| Two batches at once against the same app and database | One after another; parallel only with an isolated stack per batch (E2E-016) |
| The user cannot tell which model or effort judged a batch | `▶ Session E2E … · model … · effort …` before each launch (E2E-016) |
