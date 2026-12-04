# Run the cases and capture screenshots (E2E-003, E2E-004)

## 1. Decide the target before the first click

Classify the URL and what stands behind it (dev-orchestrate OPS-014):

| Target | Action |
| --- | --- |
| Local app with a database created for the run (docker compose test stack, `php artisan serve` on a test DB, seeded synthetic data) | Proceed |
| Local container or port that serves a shared environment: its domain is the staging/production domain, its database holds shared data, its calendar/email/payment integrations are live | Treat as non-local |
| Staging / dev server / shared test server | Ask first (below) |
| Production | Never run test cases; read-only viewing only on the user's explicit request |
| Unknown | Read the compose file, nginx/server config and the `.env` *names* the app loads (not values) to resolve it; still unknown → non-local |

Before proposing `docker compose up`, `migrate`, `seed` or any reset as "the local environment", prove it is not the shared one (local reads, no approval needed):

1. Container names in the compose file you would use (`container_name:`) versus the running containers (`docker ps`) and the other compose files (`docker-compose.prod.yml`, `docker-compose.stg.yml`).
2. Which containers the web server routes the real domains to (`nginx/*.conf` `upstream` / `fastcgi_pass` / `proxy_pass`, `server_name`).
3. If the dev compose file reuses a container name that a production or staging compose file or a public domain uses, `up`, `down`, `migrate` or `seed` would replace or write the live system: never run them; ask for a separate, isolated test stack (other project name, container names, ports and a fresh database) instead.

Asking for a non-local run (OPS-013 dialog, e.g. `🧪 Chạy E2E · STG`): list the cases, the records each creates, edits or deletes, external effects (Google Calendar events, emails, PDFs sent, payments), the account used and the cleanup. Approval covers exactly that list; extra cases or data need a new approval. While waiting, finish the checklist and everything offline.

Logins: use the test account the user names or the project's seeded test user. Never read `.env`, credential files or browser profiles to find a password; ask. Never type real customer data.

## 2. Choose how to drive the browser

1. **The project's E2E suite** (Playwright Test, Cypress, Dusk, Selenium) — run it through test-safely `DS run-tests --profile integration_isolated ...`; configure its screenshot output into the case folders, or copy the produced screenshots there and rename them by step.
2. **An agent-driven browser** — a browser tool of the host (Playwright MCP, built-in browser, Chrome extension), or a short Playwright script kept outside the repository (scratch directory), using an already installed Playwright and browser. Do not add a dependency to the project for this.
3. **Manual run** — someone else does the steps and takes the screenshots. Who took them decides what you may do:
   - **a developer** (or the user working as one): frame, rename and report them as below;
   - **a tester**: the screenshots are the tester's evidence. Never move, rename or draw on them; map each one to its step in the summary's step table (`Image` column, exact file name) and run `DS evidence report`. Unclear who took them → ask before touching a file.

Do not install packages or browsers without the user's approval.

## 3. Capture rules

- At least one screenshot per step that has an expected result; take the screenshot after the screen settled (spinner gone, estimate recalculated, toast shown).
- The value under test is inside the frame and marked with red frames (section 4). Long forms: scroll to the section, or capture the element, and add `step02b_...` for the next part.
- Names: `stepNN[a-z]_<what-is-shown>.png`, lowercase, words joined by `-`: `step03b_booking-detail-amounts-qty3.png`. Preconditions `step00a_...`; extra proof `extra_...`; one image for two steps `step02-03_...`.
- Viewport: desktop 1440×900 unless the case is about another device; use the same viewport for the whole task.
- Device scale 2 (Playwright `deviceScaleFactor: 2`): the image is 2880×1800 and stays sharp on a Retina screen.
  - At scale 1 the report has to enlarge the image about 1.4× on Retina: small text blurs.
  - The report keeps captures up to 2880 px as they are, lossless.
- Record the record ids/numbers the run creates (e.g. booking UK1004) — the summary lists them and the cleanup uses them.
- Do not capture secrets (tokens, passwords, API keys); mask or retake if one appears.

## 4. Frame what the step checks

Before every step screenshot, draw red frames so the image says what it proves; clear them before the next action.

- [ ] **Raw original first.** Capture the screen without frames into `<case>/raw/<the step image's name>` (`raw/step02_memo-lines.png`), then draw the frames and capture the step image itself.
  - The raw copy is the screen as the app showed it: proof that a frame hides nothing, and a base to frame again.
  - Retake a step → retake both images.
  - `DS evidence report` reports a step image without its raw copy (`EVIDENCE-RAW-MISSING`).

| Kind | Drawn as | Put it on |
| --- | --- | --- |
| `area` | dashed frame | the section or card the step is about (memo block, amounts table) |
| `title` | frame | the label or heading of the value (`カレンダーメモ`, `合計(税込)`) |
| `value` (default) | thick frame, light fill, numbered tag | each value the expected result names: one line of a memo, an amount, a status |

- Take the targets from the step's expected result: every value it names gets a `value` frame, with its title. The tag `label` is the title and the expected value, short enough to read.
- Every step image has one `area` frame **with a caption** (`label`) saying what the step checks. The caption has no number; the value tags are numbered.
- Captions and tags are written in the system's language (checklist `system_language`: the language of the product's screens), so they read like the screen they mark:
  - screenshots of an automated run: the system's language only — area `手順3 · 見積書PDFの合計`, value `合計 = 3,300円`;
  - a developer's screenshots (`DS evidence frame`): the Vietnamese follows in brackets — `手順3 · 見積書PDFの合計 (Bước 3 · Tổng tiền trên PDF)`, `合計 = 3,300円 (Tổng tiền)`;
  - an English system: the same with English in place of Japanese.
- A memo or other multi-line field: `line:` frames just the line of its value that contains the text, not the whole field.
- `e2eHighlight` returns `found: false` with a reason for a target it could not place. Fix the selector or text and draw again; never capture with a missing frame.
- Call it with the checklist's language: `e2eHighlight(targets, { language: 'ja' })`.
  - A label not in that language comes back with `languageWarning`: Vietnamese on a `ja`/`en` system, or no kana/kanji on a `ja` system.
  - Rewrite the label as on the screen and draw again; never capture with a warning.
  - `DS evidence frame` checks a developer's labels the same way (`EVIDENCE-FRAME-WRONG-LANGUAGE`).
- Frames sit outside the element with a light fill; if one still hides a value, use `kind: 'title'` for that target or take a `stepNNb` without it.
- The project's own E2E suite (Playwright Test, Cypress): inject the same file before its screenshot call (`page.addScriptTag`, `cy.window().then(...)`) when the suite allows a helper; otherwise frame the screenshots it produced as below.

Load it from this skill's folder (`<skill dir>/assets/highlight.js`); a browser tool that only evaluates JavaScript can paste the file's content.

**Screenshots a developer took** (or the project suite's output): never write a script or re-encode images yourself. A tester's screenshots stay as they are (section 2). For each developer image:

- [ ] Open it once and decide which step it proves and where the values are, in image pixels.
- [ ] Write the targets in a scratch file:

```json
[
  {"kind": "area", "rect": [24, 80, 600, 130], "label": {"ja": "手順3 · 見積書PDFの合計", "vi": "Bước 3 · Tổng tiền trên PDF"}},
  {"kind": "value", "rect": [1124, 222, 130, 30], "label": {"ja": "合計 = 31,460円", "vi": "Tổng tiền"}}
]
```

- [ ] Run `DS evidence frame --image "<case>/Screenshot … .png" --output <case>/step03_pdf-total.png --targets <scratch>/targets.json`:
  - the original moves to `<case>/raw/` under the step name (`raw/step03_pdf-total.png`; the report ignores sub folders); a retake replaces it;
  - the framed image gets the step name: no separate rename;
  - each label is drawn as `<system language> (<Vietnamese>)`; the system's language comes from `system_language` in the task's checklist.json (or `--system-language`);
  - `EVIDENCE-FRAME-NO-VI` means a label has no Vietnamese;
  - `EVIDENCE-FRAME-NO-CAPTION` means the area caption is missing; `EVIDENCE-FRAME-NOT-PLACED` means a rectangle is off the image.
- [ ] Open the framed image and check the frames sit on the values (E2E-005), then write the summary and run `DS evidence report`.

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
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, locale: 'ja-JP', timezoneId: 'Asia/Tokyo' });
  const highlightJs = '/abs/path/.claude/skills/e2e-evidence/assets/highlight.js';
  page.on('response', (response) => { // every HTTP call of the app, under the step that made it
    const request = response.request();
    if (['document', 'xhr', 'fetch'].includes(request.resourceType())) {
      const body = (request.postData() || '').replace(/("password"\s*:\s*")[^"]*/g, '$1***').slice(0, 300);
      log(request.method(), `${new URL(request.url()).pathname} → ${response.status()} ${body}`);
    }
  });
  const shot = async (name) => {
    await page.screenshot({ path: `${caseDir}/${name}.png`, fullPage: false });
    log('SHOT', `${name}.png`);
  };
  // ... log in with the test account the user gave (the response listener masks the password as ***)
  stepStart('01', '案件登録を開く', '入力フォームが表示される');
  await page.goto('http://127.0.0.1:8000/bookings/create');
  await shot('step01_create-form');
  stepEnd('01');
  stepStart('02', '数量 3 を入力', 'カレンダーメモ = (1,100円)×3');
  await page.fill('#quantity', '3');
  log('FILL', '#quantity = 3');
  await page.waitForTimeout(1000); // the estimate recalculates after input
  await page.addScriptTag({ path: highlightJs }); // again after every navigation: a new page drops it
  const frames = await page.evaluate((targets) => window.e2eHighlight(targets), [
    { kind: 'area', selector: '#calendar-memo-section' },
    { kind: 'title', text: 'カレンダーメモ' },
    { kind: 'value', selector: '#calendar-memo', line: '(1,100円)×3', label: '備品 = (1,100円)×3' },
  ]);
  if (frames.some((frame) => !frame.found)) {
    log('ERROR', `frame target not found ${JSON.stringify(frames)}`);
    write(`[${caseId}] stopped ${new Date().toISOString()} · ${seconds(caseStarted)} · frame target not found`);
    throw new Error(JSON.stringify(frames)); // fix the target instead of capturing without its frame
  }
  await shot('step02_memo-equipment-lines');
  stepEnd('02');
  await page.evaluate(() => window.e2eClearHighlight());
  await browser.close();
  // the runner appends the Judge part and the `[<case-id>] end <RESULT> <time> · <duration>` line after judging (E2E-019)
})();
```

Selectors and URLs come from the real screens; read the page before writing the script. After the run, open every screenshot (step 5 of the skill) — a script that finished is not a passed case.

## 6. Track progress with a small model

The runner (main thread or a background subagent) appends to `<task>/progress.md` as each event happens (SKILL.md, E2E-011). A runner subagent gets these lines in its brief:

- "After each judged step, each case summary and any stop, append one line to `<task>/progress.md` in the E2E-011 shape before doing anything else."
- "Write the whole run into `<task>/output.log` in the E2E-017 shape, the only log: start and end lines with time and duration for each run, case and step; every operation under its step as it happens; the Judge part after judging; mask secrets as `***`; never edit another case's block."

- Ask the background runner to send each case result, NG and stop to the main conversation when the host can deliver those messages while the run is active.
- If the runner cannot relay updates and a separate background agent can, start one read-only tracker with the first runner. In Claude Code use `subagent_type: "general-purpose"`, `model: "haiku"`, `effort: "low"` and the brief below.
- Announce the fallback as `▶ Session E2E <task> tracker · model haiku · effort low`. One tracker covers the entire run, including batches (E2E-016).

```
Goal: tell the user how far the E2E run of task <task> has got, while it runs.
Command: python3 "<e2e-evidence skill dir>/scripts/ds.py" evidence progress --task <task> --wait 90
  (working directory: <repository root>). Run it again each time it returns.
Send to the main conversation (SendMessage to "main"), one line each, only when something moved:
- a case got its result:   E2E <task> · <done>/<total> done · OK n · NG n · now <case-id> step NN/MM
- a log line with NG:      NG <case-id> step NN: expected <value> / screen <value>   (copy the values from the log line)
- a log line with stopped: STOP <case-id>: <what is needed>
Stop when the output says `complete`, or after 15 minutes without `changed: yes`
(then send: E2E <task> stalled at <case-id> step NN/MM, last log: <line>).
Read-only: run only that command; do not open screenshots or summaries, judge results, edit files or load skills.
Return (max 3 lines): the last progress line you sent and why you stopped.
```

The tracker relays; it never decides. The final verdict per case comes from `DS evidence report` after the runner returns (procedure steps 7-8). Hosts without background messages: run `DS evidence progress --task <task>` in the main thread at each notification and when the user asks.
