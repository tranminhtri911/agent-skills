# Brief templates (DLG-003)

Fill the angle brackets; delete lines that do not apply. Keep the brief short: the inputs and the return contract matter more than background.

## Skills by kind of work

The main thread already routed and planned, so a subagent loads only the skills of what it touches (DLG-003). It loads exactly the skills of its `Skills:` line, all in one message; each costs about 2k tokens in its context.

| Subagent work | `Skills:` line in the brief |
| --- | --- |
| Read, search, trace or summarize; no edits, tests, DB or commits | none |
| Run tests or a build and interpret failures | test-safely |
| UI E2E or checklist run with evidence | test-safely, e2e-evidence, verify-ui (+ ui-ux-pro-max) |
| Fix or change code in named files | write-maintainable-code, code-style + the domain owner of those files when it has rules for the change (change-database, design-api, implement-backend, implement-frontend …) |
| Implement a plan's sub tasks | write-maintainable-code, code-style + the domain owners of its files; test-safely when it runs the tests |

- Never in a subagent: dev-orchestrate, brainstorming, writing-plans, delegate-subagent, task-spec planning. They belong to the main thread, which already routed and planned; safety rules reach the subagent through the agent rules it reads at start.
- The skill gate asks a subagent only for the skills of its own action (edits: write-maintainable-code and code-style; tests: test-safely; database: change-database), never for the main request's areas.
- Code lookup when the project has `codegraph_*` MCP tools or a `.codegraph/` index (CTX-005): put the `Look up code with` line of template 2 in every brief that reads code.

## 1. Read and summarize a document (sonnet)

```
Goal: <question the summary must answer>, used to <decision or edit it feeds>.
Read: <path or URL>, <pages / sheets / sections>. Skip <parts already known>.
Already known: <facts from this session; do not repeat them>.
Skills: none (read-only).
Scope: read-only. Do not open .env, keys or credential files.
Return (max 15 bullets):
- the answer to the goal first;
- each fact with its source (page, section, Sheet!A1);
- exact quotes for requirements, amounts, dates and messages;
- contradictions or gaps in the document;
- "unknown" for what the document does not say. No full-text copies.
```

## 2. Trace a part of the source code (sonnet)

```
Goal: how <behavior> works today in <module>, to decide <change>.
Start at: <entry point: route, screen, command, function>.
Already known: <files read in the main thread, ruled-out paths>.
Look up code with: one codegraph_explore "<behavior or symbol names>" (MCP; CLI `codegraph explore`), then codegraph_callers / codegraph_impact; grep/Read only to confirm a line. <Drop this line when the project has no code graph.>
Skills: none (read-only).
Scope: read-only; no edits, no test runs, no database connections.
Return (max 300 words):
- call chain entry → service → data, one line per hop with path:line;
- tables/files/external calls written, with path:line;
- every other caller or writer of the same data;
- open questions. No pasted functions longer than 10 lines.
```

## 3. Mechanical search or extraction (haiku, effort high when interpretation is needed)

Use `rg` or a script for literal matches and extraction from known formats. Use this brief when the search also needs to follow references or reconcile results.

```
Goal: list every <definition / use / file / endpoint / value> of <X> in <folders>.
Search with: <names, patterns>; ignore <vendor, build, generated folders>.
Symbols and callers: codegraph_search / codegraph_callers when the project has a code graph; `rg` for literal text.
Skills: none (read-only).
Scope: read-only.
Return: a table <path:line | match | one-line context>, then the total count.
If there are more than 50 matches, return the first 50 and the count.
```

## 4. Independent run in the background (sonnet for interpretation)

When the result is an exit status, counts and error lines, run a background command with filtered output and use the host's completion notification.

```
Goal: run <build / test suite / lint / E2E checklist for task X> and report the outcome.
Command or procedure: <exact command, working directory> (or: e2e-evidence for <task>).
Target: <local URL / disposable stack>. Approved by the user: "<quoted approval, if any>".
Skills: <test-safely, e2e-evidence, verify-ui … per "Skills by kind of work">; load them first.
Scope: may write only <report folder / evidence folder>; no source edits, no push.
Return (max 20 lines):
- verdict: pass / fail / blocked, with counts;
- each failure: test or case id, expected vs actual, the 5-10 log lines that show it, file path;
- what did not run and why;
- paths of reports and screenshots. No full logs.
```

An E2E runner appends each judged step, case result and stop to `<task>/progress.md`. Follow E2E-011 for live progress. The fallback relay brief is in e2e-evidence `references/run-and-capture.md` section 6.

## How to start a subagent

**Claude Code** — the Agent tool:

| Field | Value |
| --- | --- |
| `subagent_type` | `Explore` for read-only search. Use `general-purpose` for work that needs commands or follow-up |
| `model` | `haiku` or `sonnet` (DLG-002); omit to use the session's model |
| `effort` | `high` with Haiku for searches that need interpretation. Use `low` for a Haiku progress relay |
| `run_in_background` | for independent work while the main thread can continue (DLG-004) |
| `isolation` | `worktree` when parallel subagents edit files |
| `description` | 3-5 words: what it does |
| `prompt` | the brief |

- Put independent Agent calls in one message.
- Resume a follow-up with `SendMessage` to the existing agent ID when available.
- Choose `fork` only when the task needs most of the parent's history and its model.

**Codex and other hosts** — use the host's subagent or task tool when it has one, with the same brief and return contract. Without one, do the work inline and keep the main context lean: read in sections, write short notes, never re-read what you summarized.
