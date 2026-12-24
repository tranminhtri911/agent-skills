---
name: task-spec
description: "Use when producing a written ticket spec or task plan with plan.html, subtasks and a test checklist. Triggers (vi): viết spec, lên plan cho ticket, chia task, estimate task, require.md, plan.html."
metadata:
  version: "1.0.53"
  suite: devskills
---

# Task Spec

One folder per task turns a raw requirement into a plan people can review and work from: the plan explains what changes and why, with flow diagrams; the sub tasks are small enough to do and test one by one; the checklist says how to prove the result. Every statement comes from the requirement or from code you read; guesses are labelled.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs — load these too when the condition holds

Load each with the Skill tool before writing that part; dev-orchestrate routes the whole task in the main thread.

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
2. **Read before planning (SPEC-002).** Read `require.md`, the project's instructions and documents, and the code along the flow the requirement touches (discover-codebase): entry points, callers, data, jobs, outputs (PDF, CSV, mail, calendar). If the branch already has an implementation, read its diff against the base: the current flow is the base, the target flow is the branch. The plan cites the requirement lines, file paths and functions it rests on.
3. **Write the plan (SPEC-003)** in vi/en/ja like the checklist: every title, body, summary item, sub task title and diagram label is `{vi, en, ja}`; code, paths, numbers and on-screen terms stay plain strings; inside every translation the product's terms stay in the system's language, vi adding the Vietnamese in brackets at the first use (`終日料金 (giá cả ngày)`). `DS spec build` reports Vietnamese-only texts (`SPEC-LANG`): the English and Japanese pages would show Vietnamese. The translation is part of the plan and runs on the session's own model like the rest (SPEC-012). All standard blocks: overview, current_flow, target_flow, changes, impact, verify, test, risks, confirm, estimate, deploy (`not_applicable` with the reason when one does not apply). Label requirement, assumption and proposal (DES-001). Format, block contents and diagram schema: [plan-format.md](references/plan-format.md).
4. **Diagrams (SPEC-008).** current_flow and target_flow each carry a diagram `{nodes, edges}`: every step, decision, data store and external system on the path, in order; the target diagram marks nodes `new`, `changed` or `removed`. Add diagrams wherever a branch or a sequence is easier to see than to read.
5. **Small, explicit items (SPEC-009).** One item per point; one fact per line; lists and tables instead of paragraphs; child items (`items`) for detail; check items (`- [ ]`) for things to do or verify; **bold** for values and decisions, a `> ` callout for a risk or open question. `DS spec build` fails on a line over 200 characters or a table cell over 140, and warns on an item over 18 lines and on any paragraph (`SPEC-PROSE`: over 100 characters or two sentences; the summary included).
6. **Sub tasks (SPEC-004).** One verifiable behaviour across the layers it needs, about 2–6 h. Record `depends_on`, `risk` and concrete write targets in `files`. Mark work already on the branch `done`. Use [the subtask template](references/subtasks.md) for implementation, tests and verification.
7. **Checklist (SPEC-005).** Every case the change needs (main path, each rule branch, switching back and forth, create and edit, untouched data, every output, errors), concrete data and exact expected results in vi/en/ja: the e2e-evidence checklist schema, ids `<task>-TC01`. Reuse an existing checklist of the task as it is when one exists.
8. **Build (SPEC-006).** `DS spec build --task <task> --plan <scratch>/plan.json --checklist <scratch>/checklist.json` validates everything and writes `plan.html` and `checklist.html`. Fix every finding and build again until the gate passes. Later edits: `DS spec source … --out <scratch>/plan.json`, edit, build again.
9. **Report to the user:** the plan path, open questions (they block the decisions they name), total and remaining estimate, assumptions to confirm, and what you could not verify in the code. Do not implement unless the user asks; when asked, implement as SPEC-011 says.

## Plans run on the session's model (SPEC-012)

Writing a plan or spec is design work. Every step runs on the session's own model, the one the user selected, never haiku or sonnet: reading `require.md`, the documents and the code; overview, current_flow, target_flow and the other blocks; the sub task list and files; the checklist cases with their expected values; the vi/en/ja translation of all of it.

- **Where**: the main thread by default. When a request covers several specs or the context runs short, group related specs (same module or milestone) into at most 3 subagents, each launched without a `model` override and writing its group one spec after another.
- **The main thread keeps the decisions**: scope, sub task list, shared names, what is out of scope; the brief carries them. It runs `DS spec build` on the output and reads it before reporting.
- Announce it like any session: `▶ Session spec <task> · model main · effort default`.

DLG-002's smaller models apply again once the plan is done: implementing sub tasks follows SPEC-011.

## Implement from the plan (SPEC-011)

- 4 or more open sub tasks, or more than 8 h: one fresh subagent per session group in `depends_on` order, each reviewed before the next one starts. Fewer: the main thread.
- Preview open work and runner briefs with `DS spec groups --task <task>`.
- Each runner reads its sub task files and the plan sections its brief names. Find anything else in `plan.html` or `plan.md` with `python3 .knowledge/build.py --search "<terms>"`; never page through the whole plan (CTX-010).
- Read [implement-from-plan.md](references/implement-from-plan.md) for grouping, model selection and handoffs before starting implementation.
- Use `--main-only` when the host has no subagent tool.

## Rules (SPEC-001…SPEC-012)

- SPEC-001 to SPEC-006, SPEC-008, SPEC-009 and SPEC-011: the layout, the procedure steps and the sections above that carry these IDs.
- SPEC-007 unclear money, permission, deletion or data semantics become `confirm` items with an owner; the plan continues with the parts not blocked (DES-003).
- SPEC-010 `plan.html` and `checklist.html` come only from `DS spec build`, which gives them the document layout (full width, desktop only, folding menu and blocks, dropdown filters with a search box, pages for long lists); never write or post-process them by hand. The plan filters by section, item `tag`, question `status`, `owner` and sub task `status`: set them (plan-format.md).
- SPEC-012 every planning step runs on the session's own model: in the main thread, or in a subagent launched without a `model` override.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| Analysis or a translation added to require.md | require.md = the requirement as received + `Nguồn:`; the rest goes in the plan |
| "Current flow" as a paragraph | Diagram from the code + a short list of the functions on the path |
| A 1 h sub task per constant, per file or per layer | Merge into one behaviour of about 2–6 h; smaller sub tasks only cost reviews and session start-ups (SPEC-004) |
| Questions hidden in the text | One `confirm` item each, with status and owner |
| Plan, sub task files or translation sent to a sonnet subagent "to save tokens" | Same model as the session: main thread, or a subagent without a `model` override (SPEC-012) |
