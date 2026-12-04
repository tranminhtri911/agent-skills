# Checklist: format and how to derive the cases (E2E-002)

- `<root>/<task>/checklist.json` is the source of truth.
- `DS evidence checklist --task <task>` validates it and renders `checklist.html`.
- Never hand-edit the HTML: edit the JSON and render again.
- Full example: [checklist.example.json](../assets/checklist.example.json).

## Where the cases come from

Collect before writing a case, and note in `source` what you used:

1. The prompt: ticket text, customer request, the screens and values it names.
2. The branch: `git log <base>..HEAD`, `git diff <base>...HEAD --stat`, then each changed file's diff.
   - Every changed rule, branch, screen, query and PDF/CSV/calendar/email output is a candidate case.
   - Base = the branch the task merges into (usually `main`).
3. Ticket and spec documents: the task folder in `docs/`, `specs/`, `deploy/fix/`, `ticket/`, `.knowledge/` mirrors, an existing checklist of the task (convert its cases, keep the original file).
4. The task's automated tests: their fixtures and assertions give concrete data and expected values.
5. The running screens (read-only browsing) for labels and navigation, only on a local or approved target.

Branch and prompt disagree, or a rule is ambiguous (money, permissions, deletion) → ask one narrow question and mark the expected result as an assumption in `notes` until answered.

## Coverage: one case per behavior, not per screen

| Kind | Cases |
| --- | --- |
| Main path | The customer's request end to end, with the exact values they gave |
| Each rule branch | Every condition in the diff: flags, thresholds, tiers, both sides of a boundary |
| Switching | The same input changed back and forth (time, quantity, option); the output follows |
| Create and edit | A new record and an edited saved record go through the same rule |
| Unaffected | Records or items the rule must not touch stay as before |
| Existing data | Records saved before the change are not rewritten until edited |
| Outputs | Every place the value appears: detail screen, PDF, CSV, email, calendar, API |
| Errors | Validation and permission failures the change can trigger |

- Each expected result names the screen title and the value (`カレンダーメモ: ◆備品 line …`, `合計(税込) = 31,460円`); they become the screenshot's red frames.
- Numbers are written out: inputs, the hand calculation, the expected screen text (`1,000 + 500 × 2 = 2,000`, `・DEMO Projector(1,100円)×1`).

## Schema `devskills.e2e-checklist/1`

A *text* is a string shown in every language, or `{"vi": "...", "en": "...", "ja": "..."}` with all three filled. `TODO` anywhere fails validation.

| Field | Required | Content |
| --- | --- | --- |
| `schema` | yes | `"devskills.e2e-checklist/1"` |
| `task` | yes | Task id = folder name, e.g. `no63_5` |
| `title` | yes | text |
| `summary` | | list of texts (or one short text): the request and what the run proves |
| `source` | | `{branch, base, ticket, docs: [...]}` |
| `environment` | | text: where the cases run (local URL or the approved shared environment) |
| `system_language` | | `ja`, `en` or `vi`: the language of the product's screens; frame captions and tags use it |
| `screen_names` | | `{"案件詳細": {"vi": "Chi tiết đặt phòng"}}`: shown beside the screen name on the Vietnamese page only; every non-Latin screen name needs `vi` (`EVIDENCE-SCREEN-NO-VI`) |
| `page_size` | | cases per HTML page (default 10); each page shows its totals |
| `preparation` | | list of texts: master data, accounts, dates to prepare |
| `rules` | | text or list of texts: the rule under test |
| `cases[]` | yes | see below |

Case fields:

| Field | Required | Content |
| --- | --- | --- |
| `id` | yes | `<task>-TC01`, `<task>-TC02`, …; the task prefix is enforced; folder = `<id>_<slug>` |
| `slug` | yes | lowercase words, e.g. `edit-change-quantity` |
| `title`, `purpose` | yes | text |
| `kind` | | `main`, `branch`, `switch`, `create_edit`, `unaffected`, `existing`, `output`, `error` |
| `screens` | | screens the case passes through, named as on screen (`案件登録`, `案件詳細`, `見積書PDF`); a case without one is warned |
| `tags` | | short filter labels: sub task (`ST02`), feature, priority |
| `preconditions` | | list of texts |
| `data` | | list of `{label: text, value: text}` with concrete values |
| `steps[]` | yes | `{screen?, action, data?, expected?, expected_block?}`; `screen` is one of the case's `screens`; `expected_block` is exact screen text, shown as a code block |
| `notes` | | text or list of texts: assumptions, totals, what to skip when |

- Every case has at least one step with an expected result.
- Flagged as `EVIDENCE-TEXT-LONG`: a single text over 100 characters or with two sentences/clauses, and a list item over 160 characters. Split them into list items (E2E-013).

## Labels and languages

- Labels make the pages filterable (E2E-012): one dropdown each for result, screen, kind and tag (the checklist also for tick progress), each with a search box.
- Write all three languages yourself.
- Product terms (screens, fields, buttons, messages, business concepts such as 終日料金, 備品, 案件詳細) stay in the system's language in every translation, so the reader can match them to the screen:
  - vi adds the Vietnamese in brackets at first use: `終日料金 (giá cả ngày)`;
  - en and ja keep the term alone.
