---
name: task-spec
description: "Use when producing a written ticket spec or task plan with plan.html, subtasks and a test checklist. Triggers (vi): viết spec, lên plan cho ticket, chia task, estimate task, require.md, plan.html."
metadata:
  version: "1.0.23"
  suite: devskills
---

# Task Spec

One folder per task turns a raw requirement into a plan people can review and work from: the plan explains what changes and why, with flow diagrams; the sub tasks are small enough to do and test one by one; the checklist says how to prove the result. Every statement comes from the requirement or from code you read; guesses are labelled.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs — load these too when the condition holds

Load each with the Skill tool before writing that part; dev-orchestrate routes the whole task.

- Reading the code the task touches (current flow, callers, data) → **REQUIRED:** discover-codebase.
- Options, tradeoffs, risks and rollout → **REQUIRED:** design-change; and the domain skill of every area the plan changes (change-database, design-api, implement-backend, implement-frontend, design-reliability, review-security, review-performance).
- Test plan and checklist cases → **REQUIRED:** test-safely. Use the checklist produced by `DS spec build`; apply e2e-evidence when executing or reporting the cases.

## Folder layout (SPEC-001)

```
specs/                           project's specs root: specs/, docs/specs/ or .devskills.toml [spec].root
  <task>/                        one folder per ticket or task, e.g. no63_5
    require.md                   the requirement, verbatim, plus one "Nguồn:" line — nothing else
    plan.html                    the plan (DS spec build): one block per page, small collapsible items, diagrams
    sub_tasks/
      task01_<slug>.md           one small task: overview, implementation, unit test, E2E test, verify
    checklist.html               test cases (DS spec build), the page e2e-evidence uses
```

No JSON file stays in the folder. Write the plan and checklist JSON in a scratch file outside it; each page embeds its data, and `DS spec source --task <task> --part plan|checklist --out <file>` gives it back for the next edit.

## Procedure

1. **Folder and requirement.** Task id from the prompt, else the branch (`fix/no63_5` → `no63_5`). `DS spec init --task <task>` creates the folder, `sub_tasks/` and a short `require.md` (never overwrites). Paste the requirement into `require.md` exactly as given — no translation, summary or analysis — and fill `Nguồn:` (who, when, ticket). No requirement → ask for it.
2. **Read before planning (SPEC-002).** Read `require.md`, the project's instructions and documents, and the code along the flow the requirement touches (discover-codebase): entry points, callers, data, jobs, outputs (PDF, CSV, mail, calendar). If the branch already has an implementation, read its diff against the base: the current flow is the base, the target flow is the branch.
3. **Write the plan (SPEC-003)** in vi/en/ja like the checklist: every title, body, summary item, sub task title and diagram label is `{vi, en, ja}`; code, paths, numbers and on-screen terms stay plain strings; inside every translation the product's terms stay in the system's language, vi adding the Vietnamese in brackets at the first use (`終日料金 (giá cả ngày)`). `DS spec build` reports Vietnamese-only texts (`SPEC-LANG`): the English and Japanese pages would show Vietnamese. The translation is part of the plan and runs on the session's own model like the rest (SPEC-012). All standard blocks: overview, current_flow, target_flow, changes, impact, verify, test, risks, confirm, estimate, deploy (`not_applicable` with the reason when one does not apply). Format, block contents and diagram schema: [plan-format.md](references/plan-format.md).
4. **Diagrams (SPEC-008).** current_flow and target_flow each carry a diagram `{nodes, edges}`: every step, decision, data store and external system on the path, in order; the target diagram marks nodes `new`, `changed` or `removed`. Add diagrams wherever a branch or a sequence is easier to see than to read.
5. **Small, explicit items (SPEC-009).** One item per point; one fact per line; lists and tables instead of paragraphs; child items (`items`) for detail. `DS spec build` fails on a line over 200 characters or a table cell over 140, and warns on an item over 18 lines and on any paragraph (`SPEC-PROSE`: over 100 characters or two sentences; the summary included).
6. **Sub tasks (SPEC-004).** One behaviour that can be done, reviewed and tested alone, across the layers it needs (about 2–6 h; split only above 8 h or when risk differs), ordered by `depends_on`, `status: done` for work already on the branch. Each `sub_tasks/taskNN_<slug>.md` has `## Overview`, `## Implementation`, `## Unit test`, `## E2E test`, `## Verify` (and Files, Done criteria), written as short lists. Template: [subtasks.md](references/subtasks.md).
7. **Checklist (SPEC-005).** Every case the change needs (main path, each rule branch, switching back and forth, create and edit, untouched data, every output, errors), concrete data and exact expected results in vi/en/ja: the e2e-evidence checklist schema, ids `<task>-TC01`. Reuse an existing checklist of the task as it is when one exists.
8. **Build (SPEC-006).** `DS spec build --task <task> --plan <scratch>/plan.json --checklist <scratch>/checklist.json` validates everything and writes `plan.html` and `checklist.html`. Fix every finding and build again until the gate passes. Later edits: `DS spec source … --out <scratch>/plan.json`, edit, build again.
9. **Report to the user:** the plan path, open questions (they block the decisions they name), total and remaining estimate, assumptions to confirm, and what you could not verify in the code. Do not implement unless the user asks; when asked, implement as SPEC-011 says.

## Plans run on the session's model (SPEC-012)

Writing a plan or spec is design work. Every step of it runs on the session's own model, the one the user selected:

- Reading `require.md`, the project documents and the code along the flow (SPEC-002).
- overview, current_flow, target_flow, changes, impact, risks, confirm, estimate, deploy.
- The sub task list (titles, `depends_on`, estimates, risk) and every sub task file.
- The checklist cases with their expected values.
- The vi/en/ja translation of all of it.

**Where it runs.** The main thread by default. When a request covers several specs or the context runs short, group related specs (same module or milestone) into at most 3 subagents; each writes its group one spec after another:

- It is launched without a `model` override, so it inherits the session's own model; never haiku or sonnet for any planning step.
- The main thread keeps the decisions: scope, sub task list, shared names, what is out of scope; the brief carries them.
- Announce it like any session: `▶ Session spec <task> · model main · effort default`.
- The main thread runs `DS spec build` on its output and reads it before reporting.

DLG-002's smaller models apply again once the plan is done: implementing sub tasks follows SPEC-011.

## Implement from the plan (SPEC-011)

Count the open sub tasks (status not `done`) and add up their estimates, then pick where they run:

| Open work | Runs in |
| --- | --- |
| 4 or more open sub tasks, or more than 8 h in total, and the host has subagents | one fresh subagent per session group (below, delegate-subagent) |
| Fewer, or no subagent tool | the main thread, one sub task after another, as usual |

**Session groups.** A session start-up (skills, task files, code) costs about the same for a 0.5 h sub task as for a 4 h one, so small sub tasks share a session:

- Group sub tasks that follow each other in `depends_on` order and sit in the same layer or share Files, about 4–8 h per group.
- A sub task of R2/R3 or of 4 h or more runs in its own session.
- Name the session by its range: `task03-05_<slug>`.

**Order.** Follow `depends_on`. Groups run one after another; up to 3 at the same time only when none depends on another and their Files lists share no file (one writer per file, DLG-004).

**Model per session**, from the highest risk of its sub tasks (dev-orchestrate R0–R3), never above the session's own model:

- R0, mechanical (constants, renames, boilerplate the task file spells out) → haiku, effort high.
- R1, local logic with its unit tests → sonnet.
- R2/R3 (DB, API contract, auth, money, batch, external calls) → the main model (a subagent with no `model` override), or the main thread itself.
- An incomplete result is escalated once (DLG-002): haiku → sonnet → finished in the main thread. Only the unfinished sub tasks of the group go up; finished ones keep their result after review.

**Announce each session** in the chat before launching it, one line: `▶ Session task03-05_<slug> · model sonnet · effort default · R1 local logic · 3 sub tasks 6 h`. A line `✔ Session task03-05_<slug> · model sonnet · effort default · <result>` follows when it returns, and the final report lists every session with its model and effort.

**Brief** (DLG-003): the paths of its `sub_tasks/taskNN_<slug>.md` files in order, the plan blocks it needs (Changes, Impact), the skills to load for its area, and **Decisions so far**: the decisions and deviations of earlier sessions, one per line. Inside the session each sub task passes its `## Verify` and unit tests before the next one starts. Return per sub task: changed files, tests run with command and result, deviations from the task file, open questions.

**Between sessions**, review depth follows the session's risk so the main context stays small:

- R0/R1: `git diff --stat`, the returned results, and the sub tasks' `## Verify` and unit tests run again by the main thread; open the full diff only when something does not match.
- R2/R3: the full diff, then `## Verify` and the unit tests.
- Then add new decisions to the list for the next briefs, set `status: done` in the plan source and rebuild (`DS spec build`). A failure is fixed before the next session starts.

## Rules (SPEC-001…SPEC-012)

- SPEC-001 one folder per task; `require.md` holds only the verbatim requirement and its source; no JSON next to the pages.
- SPEC-002 the plan cites what it is based on: requirement lines, file paths and functions read; current flow from the code, never from memory.
- SPEC-003 all standard blocks are present; "not applicable" carries its reason; requirement, assumption and proposal are labelled (DES-001).
- SPEC-004 sub tasks are small, ordered, estimated in hours, marked done when already implemented, and each says how it is implemented, unit-tested, E2E-tested and verified.
- SPEC-005 the checklist covers every behaviour the plan changes or must keep, with exact expected values, in vi/en/ja.
- SPEC-006 `plan.html` and `checklist.html` come from `DS spec build`, never by hand; rebuild after every change.
- SPEC-007 unclear money, permission, deletion or data semantics become `confirm` items with an owner; the plan continues with the parts not blocked (DES-003).
- SPEC-008 both flows have a diagram; the target diagram marks what is new, changed or removed.
- SPEC-009 one fact per line, small items, child items for detail, check items (`- [ ]`) for things to do or verify; highlight what matters (**bold** values and decisions, a `> ` callout for a risk or open question); no long paragraphs or one-line walls of text.
- SPEC-010 `plan.html` and `checklist.html` follow the document page layout: full width, desktop only (no mobile support or phone-width checks), a left menu whose groups fold, folding blocks, dropdown filters with a search box wherever items can be filtered, pages for long lists. The plan filters by section, item `tag`, question `status`, `owner` and sub task `status`: set them (plan-format.md). `DS spec build` produces it; never write or post-process these pages by hand (tools before tokens).
- SPEC-011 implementing 4 or more open sub tasks (or more than 8 h) uses one fresh subagent per session group in `depends_on` order: adjacent sub tasks of about 4–8 h together, R2/R3 or 4 h+ alone; each runs on the model of its highest risk, never above the session's own model, announced in the chat before launch; the main thread reviews by risk (diff stat or full diff) and runs Verify before the next one.
- SPEC-012 every step of writing a plan or spec (reading, flows, sub tasks, checklist, translation) runs on the session's own model: in the main thread, or in a subagent launched without a `model` override; never haiku or sonnet.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| Analysis or a translation added to require.md | require.md = the requirement as received + `Nguồn:`; the rest goes in the plan |
| "Current flow" as a paragraph | Diagram from the code + a short list of the functions on the path |
| One item with ten sentences | Split into child items, one point each |
| plan.json / checklist.json left in the folder | Keep JSON in a scratch file; `spec source` restores it |
| One sub task "implement feature" of 3 days | Split by behaviour until each fits about 2–6 h with its own test |
| A 1 h sub task per constant, per file or per layer | Merge into one behaviour of about 2–6 h; smaller sub tasks only cost reviews and session start-ups (SPEC-004) |
| Questions hidden in the text | One `confirm` item each, with status and owner |
| plan.html edited by hand | Edit the JSON, run `DS spec build` |
| 9 sub tasks implemented in one session until the context is full | Session groups of about 4–8 h, main thread reviews between them (SPEC-011) |
| Many sub tasks under 2 h, one subagent each | Merge them when writing the plan (SPEC-004); group adjacent ones, only R2/R3 or 4 h+ run alone (SPEC-011) |
| Main thread reads the full diff of every R0/R1 session | `git diff --stat` + Verify and tests; full diff for R2/R3 or a mismatch (SPEC-011) |
| 2 small sub tasks each sent to a subagent | Under the SPEC-011 threshold: do them in the main thread |
| The user cannot tell which model or effort wrote a sub task | `▶ Session … · model … · effort …` before each launch (SPEC-011) |
| Plan, sub task files or translation sent to a sonnet subagent "to save tokens" | Same model as the session: main thread, or a subagent without a `model` override (SPEC-012) |
