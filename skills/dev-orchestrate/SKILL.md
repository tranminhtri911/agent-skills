---
name: dev-orchestrate
description: "Use when a repository task needs routing, from a question about its code to a ticket, fix, test, review or commit. Start here, then apply the skills for the requested work. Triggers (vi): làm task, sửa lỗi, tính năng, test, review, commit. General programming questions can be answered directly."
metadata:
  version: "1.0.30"
  suite: devskills
---

# Dev Orchestrate

Every code change goes through scope → context → design → implement → verify → report, scaled by risk. A result that was not verified is reported as not verified, never as passed.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"` (bundled runtime, Python ≥ 3.11, no dependencies).

## Skill routing — scoped loading (ROUTE-001)

Identify the requested action (inspect, plan, change, test, review), the affected behavior, commands and risk. Load each owner once per session, before its phase; open its references only when needed. Queries, locks, migrations, payments, permissions and external effects always get their safety skills, whatever the diff size.

- Read/trace code → discover-codebase. Compare approaches, impact, plan → design-change.
- SQL/ORM/data integrity → change-database; endpoint contracts → design-api; server logic → implement-backend.
- UI build/maintenance → `implement-frontend`, starting from the project's comparable screens (CTX-009); `ui-ux-pro-max` only where no project pattern fits (FE-014).
- Rendered UI verification, UX review, responsive defects, every UI E2E run → `verify-ui` + `ui-ux-pro-max`, review-only requests included (FE-010, FE-014). If `ui-ux-pro-max` is missing, say so and use the local visual checklist.
- Remote calls/retries/jobs → design-reliability; concurrency/resources → review-performance; trust boundaries, secrets, permissions → review-security.
- Ticket plan/spec from `specs/<task>/require.md` → task-spec (with design-change), written on the session's own model (SPEC-012); implementing its sub tasks → task-spec SPEC-011 (one session per group of sub tasks when the spec is long) plus the domain owners of each sub task.
- Automated tests → test-safely; E2E/manual cases with per-step evidence → e2e-evidence too.
- Infrastructure → design-infrastructure; source edits → write-maintainable-code and code-style; load code-documentation for new code that needs documentation and for explicit comment/docstring requests.
- Project documents → index-project-knowledge; diff review → review-code.
- New large document/source tree or independent work that needs judgment → delegate-subagent when the host has subagents (DLG-001). Use a background command for deterministic runs that only need a short result. Decisions, edits and approvals stay in the main thread.

**Order with superpowers, one plan per task (ROUTE-002).** This router first, then the superpowers process skill (debugging, brainstorming or planning), then the domain owners of the phase; test-driven-development while implementing; verification-before-completion and review-code before handover. For a ticket spec, task-spec owns `specs/<task>/plan.html` and replaces brainstorming and writing-plans; other written plans go where design-change says. Design and plan live in that one document even when superpowers suggests `docs/superpowers/`.

A rename confined to a local variable uses the lightweight edit workflow and a focused diff review. Load the Superpowers test-driven-development and verification skills if the task also changes behavior.

Small conceptual questions without repository work get a direct answer. State selected skills briefly; end repository work with `Skills applied` and rule IDs. A project may narrow routing for unrelated areas, never waive safety for real cloud, remote DB, money or permission operations.

## Execution modes (MODE-001) and risk

| Mode | Selection | Required work |
| --- | --- | --- |
| Lightweight | R0 or bounded R1, no trust/data/contract effects | read affected context, focused check, review diff, concise result |
| Standard | R1 across modules or needing reproducible evidence | context map, focused tests and stack checks, concise evidence |
| Strict | R2/R3, API/data/auth/payment/concurrency/providers | full workflow in [execution-workflow.md](references/execution-workflow.md), safety checks, failure paths, recovery |

| Risk | Typical change | Minimum evidence |
| --- | --- | --- |
| R0 | text, comment, small layout | diff review + focused check |
| R1 | local logic, no contract/data change | + context map, focused unit tests |
| R2 | API, DB, auth, cache, queue, concurrency, external calls | + preflight, integration tests on isolated engines, decision memo recommended |
| R3 | money, batch, data deletion, permissions, production impact | + decision memo, failure-path and simulator tests, recovery plan |

Risk comes from side effects, not diff size. `DS risk` suggests; you may raise it, lowering needs a written reason. No mode bypasses OPS-011..014, truthful evidence or scope protection.

## Core rules (every task)

- Trace entry points, callers, data and side effects before editing. Reuse project conventions and keep the diff in scope (CTX-009, CHG-001..006, AGENT-012).
- CTX-005: when `codegraph_*` MCP tools or a `.codegraph/` index exist, look code up with `codegraph_explore` first (callers/impact for blast radius), in the main thread and in subagent briefs; grep/Read confirm details and the exact lines before an edit.
- Verify claims against inspected source or captured output. Mark assumptions, mocks and verification that could not run (AGENT-006, AGENT-011).
- Read [core rules](references/core-rules.md) for architecture, resources and dependencies when those areas apply.
- Before committing, verify the user's author and committer identity and exclude AI attribution (AGENT-013). [Commit identity](references/commit-identity.md).

## Context budget (CTX-010)

Every model call re-sends the whole context. Retained thinking, images and long outputs grow it each turn.

- **Compact early.** Offer `/compact` at about 700k tokens to keep working (the hook asks at each 700k step), `/clear` before an unrelated task. Offer one of them before the user steps away, because an idle cache expiry writes the whole context again (400–900k tokens measured).
- **Ask in a popup.** When the `CONTEXT:` hint arrives, ask with the interactive question tool (`🧠 Context · <N>k tokens`): continue / "I will run `/compact`" / "I will run `/clear`". Claude cannot run either command: on compact or clear, stop and wait. No such tool: one line at the start of the reply.
- **Long chains run in fresh contexts.** Split E2E runs with many screenshots and long plans into subagent batches (E2E-016, SPEC-011), each with its own context.
- **Images cost about 1.4–1.8k tokens each.** Open only the image that proves a step, cropped to the element or region, at most 1280 px wide. Check text and structure from the DOM or accessibility snapshot instead. Never re-open an image you already judged. After about 40 images in one context, continue in a fresh runner.
- **Large documents by search.** Find passages in a long plan, spec or `plan.md` with `python3 .knowledge/build.py --search "<terms>"` or open the sub task file. Read only the listed lines; never page through a large file in many reads.

## Authorization (OPS-011..014)

Local work needed for the task proceeds without per-command confirmation: read, transform, export, edit, build, test, clean task artifacts, and in-scope local development DB work. SQL keywords, bulk changes or recursive deletes alone are no reason to interrupt.

- **Cloud (OPS-011)**: no cloud connection or use of any profile, key, token, service account, SSO session or ambient credential — read-only list/get/describe, identity checks, login, connection tests and remote plans included — until you have warned (exact actions, account/profile, environment, target, risks/costs) and the user explicitly approved those actions. Do not connect to discover the account first.
- **Non-local databases (OPS-012)**: no connection or operation on any database outside this machine — SELECT, schema/plan inspection, health checks, backups, writes, migrations; via CLI, ORM, apps, tests, MCP, SSH, tunnels or remote contexts — without the same warning (exact queries, server, database, purpose, risks) and explicit approval. Existing sessions, credentials or a localhost tunnel are not permission.
- **Approval dialog (OPS-013)**: supported interactive confirmation tool, short icon/action/environment title (`🗄️ Đọc DB · STG`), refusal first, scoped approval second; silence, defaults and timeouts are not consent. No suitable tool → say so and wait in chat. [approval-dialog.md](references/approval-dialog.md).
- **Decisions in a dialog (OPS-015)**: work beyond the request, a real data-repair run on a local DB, closeout (CLOSE-001) and the context hint (CTX-010) are asked with the same dialog, "no" first. Suggestions that change nothing now stay in the report.
- **Target classification (OPS-014)**: judge the affected resource, not where the command starts. Proven local proceeds; non-local follows OPS-011/012; unknown is resolved from scripts/config/mounts/port owners (from env files only the target keys, never secret values — AGENT-003), otherwise treated as non-local.
- Other destructive actions on known or suspected non-local servers (delete/overwrite data, permissions, infrastructure, deploy) need confirmation for that target and effect. Approval persists only for the exact actions and targets approved.

Full rules, examples and the target table: [dangerous-operations.md](references/dangerous-operations.md). User restrictions on AWS, Azure, production, real payments, secrets and external communications still apply.

## Bugs, refactors, maintenance

Business behavior changes load test-safely during scoping (TEST-013). Maintenance preserves behavior outside the request with an old-snapshot baseline (CHG-004/005); bugs go reproduce → trace → hypotheses → root-cause fix → regression test; refactors pin behavior first with no behavior change in the same diff. Details: [maintenance-and-bugs.md](references/maintenance-and-bugs.md), [debugging-workflow.md](references/debugging-workflow.md).

## Final report

Short, linked to evidence: what changed and why; behavior and blast radius; key files/contracts/schema; tests run with results and tests not run with reason; screenshot/performance/security evidence; residual risks and next actions; release/recovery notes when relevant; `Skills applied` with rule IDs.

**CLOSE-001 Closeout.** Free disk after the report. Priority:
- after a long or large task (R2/R3, several runs, spec groups);
- after an E2E run;
- when a `CLOSEOUT:` session note says artifacts passed 500 MB **or** some are unchanged for 7+ days (either is enough);
- after any other task that created artifacts.

Procedure:
- `DS closeout [--path <scratch folder>] --json` lists and deletes nothing.
- Candidates: older versions of any family with two or more versions (newest kept), artifacts unchanged for 7+ days, regenerable caches.
- Before deleting, show the checklist: every path with its size, and the total MB per category and overall.
- Then one OPS-013 dialog (`🧹 Dọn dẹp · local`) from the JSON `dialog`: "keep everything" first; each category with size, paths and why.
- `DS closeout --delete <picked ids>`, then report the MB freed.
- Git-tracked files and shared caches are never candidates. A code-only task with no note skips this. [closeout.md](references/closeout.md).

**HANDOFF-001.** Hooks copy the last reply's key lines, the requests, uncommitted files and loaded skills into `~/.devskills/handoff/<project>__<branch>.md` at every stop, compaction and session end. Keep the next step and open questions as bullets in the report so an abrupt stop loses nothing. A new session that starts with a `HANDOFF:` note reads that file, not the whole history, when the user continues the work.

## Red flags — stop and correct course

- Working in an area whose routed skill is not loaded (e.g. a delete procedure without change-database); no `Skills: …` line or no `Skills applied`.
- Editing before reading callers and data flow; "tests pass" without a command record; an acceptance criterion with no linked check.
- Mocking the database to prove transactions, locking or migrations.
- Any cloud or non-local DB action, or dangerous non-local command, without explicit approval for that exact action and target.
- Retrying or editing until a gate turns green without understanding the failure.
