# Checklist: format and how to derive the cases (E2E-002)

`<root>/<task>/checklist.json` is the source of truth; `DS evidence checklist --task <task>` validates it and renders `checklist.html`. Never hand-edit the HTML: edit the JSON and render again. A complete example: [checklist.example.json](../assets/checklist.example.json).

## Where the cases come from

Collect before writing a single case, and note in `source` what you used:

1. The prompt: the ticket text, the customer request, screens and values it names.
2. The branch: `git log <base>..HEAD`, `git diff <base>...HEAD --stat`, then the diff of each changed file. Every changed rule, branch, screen, query, PDF/CSV/calendar/email output is a candidate case. Base = the branch the task merges into (usually `main`).
3. Ticket and spec documents: the task folder in `docs/`, `specs/`, `deploy/fix/`, `ticket/`, `.knowledge/` mirrors, an existing checklist of the task (convert its cases; keep the original file untouched).
4. Existing automated tests of the task: their fixtures and assertions give concrete data and expected values.
5. The running screens (read-only browsing of a local environment) for labels and navigation, only when the target is local or approved.

If the branch and the prompt disagree, or a rule is ambiguous (money, permissions, deletion), ask one narrow question and mark the case's expected result as an assumption in `notes` until answered.

## Coverage — one case per behavior, not per screen

| Kind | Cases |
| --- | --- |
| Main path | The customer's request end to end, with the exact values they gave |
| Each rule branch | Every condition in the diff: on/off flags, thresholds, tiers, each side of a boundary |
| Switching | The same input changed back and forth (time, quantity, option) and the output follows |
| Create and edit | New record and edit of a saved record go through the same rule |
| Unaffected | Records/items the rule must not touch stay as before |
| Existing data | Records saved before the change are not rewritten until edited |
| Outputs | Every place the value appears: detail screen, PDF, CSV, email, calendar, API |
| Errors | Validation and permission failures the change can trigger |

Each expected result names the screen title and the value to check (`カレンダーメモ: ◆備品 line …`, `合計(税込) = 31,460円`): they become the red frames of the screenshot. Numbers are written out: inputs, the hand calculation and the expected screen text (`1,000 + 500 × 2 = 2,000`, `・DEMO Projector(1,100円)×1`).

## Schema `devskills.e2e-checklist/1`

A *text* is a string shown in every language, or `{"vi": "...", "en": "...", "ja": "..."}` with all three filled. `TODO` anywhere fails validation.

| Field | Required | Content |
| --- | --- | --- |
| `schema` | yes | `"devskills.e2e-checklist/1"` |
| `task` | yes | Task id = folder name, e.g. `no63_5` |
| `title` | yes | text |
| `summary` | | list of texts (or one short text): the request and what the run proves, one fact per item |
| `source` | | `{branch, base, ticket, docs: [...]}` |
| `environment` | | text: where the cases run (local URL, or the approved shared environment) |
| `system_language` | | `ja`, `en` or `vi`: the language of the product's screens; frame captions and tags are written in it |
| `screen_names` | | `{"案件詳細": {"vi": "Chi tiết đặt phòng"}}`: the Vietnamese name shown beside a screen name on the Vietnamese page only (the English and Japanese pages show the name alone); every non-Latin screen name needs `vi` (`EVIDENCE-SCREEN-NO-VI`) |
| `page_size` | | cases per page in the HTML (default 10); every page shows its totals |
| `preparation` | | list of texts: master data, accounts, dates to prepare |
| `rules` | | text or list of texts: the rule under test, one fact per item |
| `cases[]` | yes | see below |

Case fields:

| Field | Required | Content |
| --- | --- | --- |
| `id` | yes | `<task>-TC01`, `<task>-TC02`, … — the task prefix is enforced; folder = `<id>_<slug>` |
| `slug` | yes | lowercase words of the case, e.g. `edit-change-quantity` |
| `title`, `purpose` | yes | text |
| `kind` | | coverage kind: `main`, `branch`, `switch`, `create_edit`, `unaffected`, `existing`, `output`, `error` |
| `screens` | | list of the screens the case passes through, named as on screen (`案件登録`, `案件詳細`, `見積書PDF`); `evidence checklist` warns when a case has none |
| `tags` | | list of short labels to filter by: sub task (`ST02`), feature, priority |
| `preconditions` | | list of texts |
| `data` | | list of `{label: text, value: text}` with concrete values |
| `steps[]` | yes | `{screen?, action, data?, expected?, expected_block?}`; `screen` is one of the case's `screens`; `expected_block` is exact screen text shown as a code block |
| `notes` | | text or list of texts: assumptions, totals, what to skip when — one fact per item |

At least one step of every case has an expected result. A paragraph (a single text over 100 characters, or with two sentences or clauses) and a list item over 160 characters are reported (`EVIDENCE-TEXT-LONG`): split them into list items (E2E-013).

Labels make the pages filterable (E2E-012): `checklist.html` and `report.html` have one dropdown each for result, screen, kind and tag (the checklist also for tick progress), each with a box to type in. Write the three languages yourself. The product's terms (screens, fields, buttons, messages, business concepts such as 終日料金, 備品, 案件詳細) stay in the system's language in every translation, so a reader can match them to the screen: the vi text adds the Vietnamese in brackets at the term's first use (`終日料金 (giá cả ngày)`), the en and ja texts keep the term alone.
