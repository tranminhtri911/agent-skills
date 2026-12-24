# Run the cases and capture screenshots (E2E-003, E2E-004)

## 1. Decide the target before the first click

Classify the URL and what stands behind it (dev-orchestrate OPS-014):

| Target | Action |
| --- | --- |
| Local app with a database made for the run (docker compose test stack, `php artisan serve` on a test DB, seeded synthetic data) | Proceed |
| Local container or port serving a shared environment: staging/production domain, shared data, live calendar/email/payment integrations | Treat as non-local |
| Staging, dev server, shared test server | Ask first (below) |
| Production | Never run cases; read-only viewing only on the user's explicit request |
| Unknown | Read the compose file, nginx/server config and the `.env` *names* the app loads (not values); still unknown → non-local |

Before calling `docker compose up`, `migrate`, `seed` or a reset "the local environment", prove it is not the shared one (local reads, no approval needed):

1. Compare `container_name:` in the compose file you would use with `docker ps` and the other compose files (`docker-compose.prod.yml`, `docker-compose.stg.yml`).
2. Check which containers the web server routes the real domains to (`nginx/*.conf`: `upstream`, `fastcgi_pass`, `proxy_pass`, `server_name`).
3. The dev compose file reuses a container name of a production/staging compose file or a public domain → `up`, `down`, `migrate` or `seed` would replace or write the live system.
   - Never run them.
   - Ask for an isolated test stack: other project name, container names, ports, a fresh database.

**Asking for a non-local run** (OPS-013 dialog, e.g. `🧪 Chạy E2E · STG`):
- list the cases, the records each creates, edits or deletes, external effects (calendar events, emails, PDFs sent, payments), the account and the cleanup;
- approval covers exactly that list; extra cases or data need a new approval;
- while waiting, finish the checklist and all offline work.

**Logins**: the test account the user names or the project's seeded test user.
- Never read `.env`, credential files or browser profiles for a password; ask.
- Never type real customer data.

## 2. Choose how to drive the browser

1. **The project's E2E suite** (Playwright Test, Cypress, Dusk, Selenium) through test-safely `DS run-tests --profile integration_isolated ...`. Point its screenshots into the case folders, or copy them there and rename them by step.
2. **An agent-driven browser**: a host browser tool (Playwright MCP, built-in browser, Chrome extension), or a short Playwright script in a scratch directory outside the repository, with an installed Playwright and browser. Add no dependency to the project.
3. **Manual run**: someone else does the steps and screenshots. Who took them decides what you may do:
   - **a developer** (or the user working as one): frame, rename and report them as below;
   - **a tester**: the screenshots are the tester's evidence. Never move, rename or draw on them; map each to its step in the summary's `Image` column (exact file name) and run `DS evidence report`;
   - unclear who → ask before touching a file.

Do not install packages or browsers without the user's approval.

## 3. Capture rules

- At least one screenshot per step with an expected result, taken after the screen settled (spinner gone, estimate recalculated, toast shown).
- The value under test is inside the image and framed (section 4). Long forms: scroll to the section and capture the whole screen again, never one element; the next part is `step02b_...`.
- Names `stepNN[a-z]_<what-is-shown>.png`, lowercase, words joined by `-`: `step03b_booking-detail-amounts-qty3.png`.
  - Preconditions `step00a_...`; extra proof `extra_...`; one image for two steps `step02-03_...`.
- Viewport 1440×900 for the whole task, unless the case is about another device.
- Device scale 2 (`deviceScaleFactor: 2`): 2880×1800, sharp on Retina.
  - At scale 1 the report enlarges the image about 1.4× on Retina and small text blurs.
  - The report keeps captures up to 2880 px as they are, lossless.
- Record the ids of records the run creates (e.g. booking UK1004): the summary lists them, the cleanup uses them.
- Never capture secrets (tokens, passwords, API keys); mask or retake.

## 4. Frame what the step checks

Before every step screenshot draw red frames so the image says what it proves; clear them before the next action.

- [ ] **Raw original first**: capture the unframed screen into `<case>/raw/<the step image's name>` (`raw/step02_memo-lines.png`), then frame and capture the step image into `<case>/output/` (`output/step02_memo-lines.png`), the whole screen, never cropped.
  - Both show the same part of the page: `e2eHighlight` scrolls to its first target, so scroll first (section 5).
  - The raw copy proves a frame hides nothing and is the base for framing again.
  - Retake a step → retake both.
  - `DS evidence report` flags a step image without its raw copy (`EVIDENCE-RAW-MISSING`).

| Kind | Drawn as | Put it on |
| --- | --- | --- |
| `area` | dashed frame | the section or card the step is about (memo block, amounts table) |
| `title` | frame | the label or heading of the value (`カレンダーメモ`, `合計(税込)`) |
| `value` (default) | thick frame, light fill, numbered tag | each value the expected result names: a memo line, an amount, a status |

- Targets come from the step's expected result: each value it names gets a `value` frame and its title. The tag `label` is the title and the expected value, short.
- One `area` frame per image **with a caption** (`label`) saying what the step checks; the caption has no number, value tags do.
- Captions and tags use the system's language (checklist `system_language`), so they read like the screen:
  - automated run: system language only, area `手順3 · 見積書PDFの合計`, value `合計 = 3,300円`;
  - a developer's screenshots (`DS evidence frame`): Vietnamese in brackets, `手順3 · 見積書PDFの合計 (Bước 3 · Tổng tiền trên PDF)`, `合計 = 3,300円 (Tổng tiền)`;
  - an English system: English in place of Japanese.
- A multi-line field (memo): `line:` frames only the line holding the value.
- `e2eHighlight` returns `found: false` with a reason for a target it could not place: fix the selector or text and draw again; never capture with a missing frame.
- Call it with the checklist's language: `e2eHighlight(targets, { language: 'ja' })`.
  - A label in another language comes back with `languageWarning`: Vietnamese on a `ja`/`en` system, or no kana/kanji on a `ja` system.
  - Rewrite the label as on screen and draw again; never capture with a warning.
  - `DS evidence frame` checks a developer's labels the same way (`EVIDENCE-FRAME-WRONG-LANGUAGE`).
- Frames sit outside the element with a light fill; one still hides a value → `kind: 'title'` for that target, or a `stepNNb` without it.
- The project's own suite (Playwright Test, Cypress): inject the same file before its screenshot call (`page.addScriptTag`, `cy.window().then(...)`) when it allows a helper; otherwise frame its screenshots as below.

Load it from `<skill dir>/assets/highlight.js`; a browser tool that only evaluates JavaScript can paste the file's content.

**Screenshots a developer took** (or the project suite's output): never write a script or re-encode images yourself. A tester's screenshots stay as they are (section 2). Per developer image:

- [ ] Open it once: which step it proves, where the values are, in image pixels.
- [ ] Write the targets to a scratch file:

```json
[
  {"kind": "area", "rect": [24, 80, 600, 130], "label": {"ja": "手順3 · 見積書PDFの合計", "vi": "Bước 3 · Tổng tiền trên PDF"}},
  {"kind": "value", "rect": [1124, 222, 130, 30], "label": {"ja": "合計 = 31,460円", "vi": "Tổng tiền"}}
]
```

- [ ] Run `DS evidence frame --image "<case>/Screenshot … .png" --output <case>/output/step03_pdf-total.png --targets <scratch>/targets.json`:
  - the original moves to `<case>/raw/` under the step name (the report ignores sub folders); a retake replaces it;
  - the framed image gets the step name, no separate rename;
  - labels are drawn as `<system language> (<Vietnamese>)`; the system language comes from the checklist's `system_language` (or `--system-language`);
  - findings: `EVIDENCE-FRAME-NO-VI` (no Vietnamese), `EVIDENCE-FRAME-NO-CAPTION` (no area caption), `EVIDENCE-FRAME-NOT-PLACED` (rectangle off the image).
- [ ] Open the framed image, check the frames sit on the values (E2E-005), then write the summary and run `DS evidence report`.

The command shows the image 1:1 in Chromium (Playwright for Python) and draws with the same highlight.js; without Playwright it reports BLOCKED and makes no image.

## 5. Minimal Playwright (Node) step capture, outside the repository

```js
// capture.cjs — run from a scratch directory: node capture.cjs
const fs = require('fs');
const { chromium } = require('playwright'); // an installed copy; do not add it to the project
(async () => {
  const caseId = '<case-id>';
  const caseDir = `/abs/path/<root>/<task>/${caseId}_<slug>`;
  const outputLog = '/abs/path/<root>/<task>/output.log'; // E2E-017: the whole run, one block per case
  const highlightJs = '/abs/path/.claude/skills/e2e-evidence/assets/highlight.js';
  const systemLanguage = 'ja'; // the checklist's system_language: every label is checked against it
  const write = (line) => fs.appendFileSync(outputLog, `${line}\n`);
  const clock = () => new Date().toISOString().slice(11); // HH:MM:SS.mmmZ
  const seconds = (since) => `${((Date.now() - since) / 1000).toFixed(1)}s`;
  const log = (kind, detail) => write(`    ${clock()} ${kind.padEnd(5)} ${detail}`);
  let stepStarted = 0;
  const stepStart = (step, action, expected) => {
    stepStarted = Date.now();
    write(`  Step ${step} start ${clock()}`);
    write(`    Action   : ${action}`);
    write(`    Expected : ${expected}`);
  };
  const stepEnd = (step) => write(`  Step ${step} end ${clock()} · ${seconds(stepStarted)}`);
  const caseStarted = Date.now();
  write(`[${caseId}] start ${new Date().toISOString()} · run 1 · main`);
  write(`  Folder   : ${caseId}_<slug>`);
  const browser = await chromium.launch();
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, locale: 'ja-JP', timezoneId: 'Asia/Tokyo',
  });
  page.on('response', (response) => { // every HTTP call of the app, under the step that made it
    const request = response.request();
    if (['document', 'xhr', 'fetch'].includes(request.resourceType())) {
      const body = (request.postData() || '').replace(/("password"\s*:\s*")[^"]*/g, '$1***').slice(0, 300);
      log(request.method(), `${new URL(request.url()).pathname} → ${response.status()} ${body}`);
    }
  });
  const draw = (targets, options) => page.evaluate(
    ([list, settings]) => window.e2eHighlight(list, settings), [targets, { language: systemLanguage, ...options }]);
  const clearFrames = () => page.evaluate(() => window.e2eClearHighlight());
  // One step: the unframed original in raw/ and the framed image in output/, the same whole view (E2E-004, E2E-018).
  const shot = async (name, targets) => {
    await page.addScriptTag({ path: highlightJs }); // again for every shot: a navigation drops it
    const frames = await draw(targets); // scrolls to the first target and looks for all of them
    const problem = frames.find((frame) => !frame.found || frame.languageWarning);
    if (problem) {
      log('ERROR', `frame target ${JSON.stringify(problem)}`);
      write(`[${caseId}] stopped ${new Date().toISOString()} · ${seconds(caseStarted)} · fix the frame target of ${name}`);
      throw new Error(JSON.stringify(problem)); // fix the target instead of capturing without its frame
    }
    await clearFrames();
    await page.screenshot({ path: `${caseDir}/raw/${name}.png` });
    await draw(targets, { scroll: false });
    await page.screenshot({ path: `${caseDir}/output/${name}.png` }); // whole viewport, never clipped
    await clearFrames();
    log('SHOT', `${name}.png`);
  };
  // ... log in with the test account the user gave (the response listener masks the password as ***)
  stepStart('01', '案件登録を開く', '入力フォームが表示される');
  await page.goto('http://127.0.0.1:8000/bookings/create');
  await shot('step01_create-form', [
    { kind: 'area', selector: '#booking-form', label: '手順1 · 案件登録の入力フォーム' },
    { kind: 'title', text: '案件登録' },
  ]);
  stepEnd('01');
  stepStart('02', '数量 3 を入力', 'カレンダーメモ = (1,100円)×3');
  await page.fill('#quantity', '3');
  log('FILL', '#quantity = 3');
  await page.waitForTimeout(1000); // the estimate recalculates after input
  await shot('step02_memo-equipment-lines', [
    { kind: 'area', selector: '#calendar-memo-section', label: '手順2 · カレンダーメモの備品' },
    { kind: 'title', text: 'カレンダーメモ' },
    { kind: 'value', selector: '#calendar-memo', line: '(1,100円)×3', label: '備品 = (1,100円)×3' },
  ]);
  stepEnd('02');
  await browser.close();
  // the runner appends the Judge part and the `[<case-id>] end <RESULT> <time> · <duration>` line after judging (E2E-019)
})();
```

- Selectors and URLs come from the real screens: read the page before writing the script.
- A finished script is not a passed case: open every screenshot afterwards (procedure step 5).

## 6. Progress lines and the fallback tracker

The runner (main thread or a background subagent) appends to `<task>/progress.md` as each event happens (E2E-011). A runner subagent's brief carries these lines:

- "After each judged step, each case summary and any stop, append one line to `<task>/progress.md` in the E2E-011 shape before doing anything else."
- "Write the whole run into `<task>/output.log` in the E2E-017 shape, the only log: start and end lines with time and duration for each run, case and step; every operation under its step as it happens; the Judge part after judging; mask secrets as `***`; never edit another case's block."

Relay:

- **Claude Code: no tracker.** A Monitor on `progress.md` reports NG and stops at no model cost ([run-progress.md](run-progress.md#who-tells-the-user)).
- Another host: ask the background runner to send each case result, NG and stop to the main conversation when the host can deliver them mid-run.
- If the runner cannot relay updates and a separate background agent can, start one read-only tracker with the first runner (`model: "haiku"` or the host's smallest model, low effort) and the brief below.
- Announce it as `▶ Session E2E <task> tracker · model haiku · effort low`. One tracker covers the whole run, batches included (E2E-016).

```
Goal: tell the user how far the E2E run of task <task> has got, while it runs.
Command: python3 "<e2e-evidence skill dir>/scripts/ds.py" evidence progress --task <task> --wait 90
  (working directory: <repository root>). Run it again each time it returns.
Send to the main conversation, one line each, only when something moved:
- a case got its result:   E2E <task> · <done>/<total> done · OK n · NG n · now <case-id> step NN/MM
- a log line with NG:      NG <case-id> step NN: expected <value> / screen <value>   (copy the values from the log line)
- a log line with stopped: STOP <case-id>: <what is needed>
Stop when the output says `complete`, or after 15 minutes without `changed: yes`
(then send: E2E <task> stalled at <case-id> step NN/MM, last log: <line>).
Read-only: run only that command; do not open screenshots or summaries, judge results, edit files or load skills.
Return (max 3 lines): the last progress line you sent and why you stopped.
```

- The tracker relays; it never decides. The final verdict per case comes from `DS evidence report` after the runner returns (procedure steps 7–8).
- Hosts without background messages: the main thread runs `DS evidence progress --task <task>` at each notification and when the user asks.
