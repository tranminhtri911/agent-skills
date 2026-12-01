---
name: dev-orchestrate
description: "Use when a repository task needs routing, from a question about its code to a ticket, fix, test, review or commit. Start here, then apply the skills for the requested work. Triggers (vi): làm task, sửa lỗi, tính năng, test, review, commit. General programming questions can be answered directly."
metadata:
  version: "1.0.22"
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

1. **Understand before editing**: entry point → callers → data → side effects (discover-codebase). Never change important logic from a name or snippet.
2. **Recommend like a senior**: facts vs assumptions vs unknowns, options, tradeoffs, risks, verification, recovery (design-change for R2+).
3. **Project base first (CTX-009)**: reuse the project's bases, helpers, hooks and a finished reference module (`inspect` → "Project conventions"). Domain values come from enums/constants/config/i18n, never bare literals (CODE-011). No new layer, library, base or pattern without a named problem existing ones do not solve (DES-007, DES-008).
4. **Readable code**: explicit names, small functions; document rationale of new code (code-documentation); keep accurate comments (write-maintainable-code); naming/layout per code-style.
5. **Existing architecture first**: follow the repository's layers and layout (implement-backend, implement-frontend).
6. **Bounded resources**: pools, timeouts on every remote call, cleanup on every path (review-performance).
7. **Databases**: shared pool, one session per request/job, short atomic transactions with rollback, indexes from real queries, integrity per project FK policy (change-database).
8. **Dangerous data stays fake**: money, batches, email/SMS, paid APIs, load and production data only via mocks, simulators, isolated environments (test-safely).
9. **Security and fallback never weaken auth, integrity or isolation** (review-security, design-reliability).
10. **Touch little running logic (CHG-001..006)**: new code beside running logic, connected at one point; versioned units for complex calculations; plan touched files, respect protected paths (write-maintainable-code). `DS footprint` measures it.
11. **Evidence over narration (AGENT-006, AGENT-011)**: never present invented or unverified data, symbols, APIs, versions, citations or results as facts. Confirm symbols/schemas/APIs in source or docs for the installed version; back claims with inspected locations or captured output; label assumptions and mocks. A required check that did not run is `blocked`, never `pass`.
12. **Dependency versions (DEP-001..004)**: existing project — versions untouchable unless that is the task; install from the lockfile. New project — latest stable, looked up, pinned exactly. [dependency-versions.md](references/dependency-versions.md).
13. **Keep the user's scope (AGENT-012)**: only requested work and what it needs; propose extras and wait. Map each changed behavior to a requirement before handover (`DS footprint --scope` checks paths only).
14. **Commit as the user (AGENT-013)**: user's Git identity for author and committer, no AI attribution lines of any kind (`Co-Authored-By`, "Generated with", …) even when tool defaults add them; verify after committing. Details: [commit-identity.md](references/commit-identity.md).

## Authorization (OPS-011..014)

Local work needed for the task proceeds without per-command confirmation: read, transform, export, edit, build, test, clean task artifacts, and in-scope local development DB work. SQL keywords, bulk changes or recursive deletes alone are no reason to interrupt.

- **Cloud (OPS-011)**: no cloud connection or use of any profile, key, token, service account, SSO session or ambient credential — read-only list/get/describe, identity checks, login, connection tests and remote plans included — until you have warned (exact actions, account/profile, environment, target, risks/costs) and the user explicitly approved those actions. Do not connect to discover the account first.
- **Non-local databases (OPS-012)**: no connection or operation on any database outside this machine — SELECT, schema/plan inspection, health checks, backups, writes, migrations; via CLI, ORM, apps, tests, MCP, SSH, tunnels or remote contexts — without the same warning (exact queries, server, database, purpose, risks) and explicit approval. Existing sessions, credentials or a localhost tunnel are not permission.
- **Approval dialog (OPS-013)**: supported interactive confirmation tool, short icon/action/environment title (`🗄️ Đọc DB · STG`), refusal first, scoped approval second; silence, defaults and timeouts are not consent. No suitable tool → say so and wait in chat. [approval-dialog.md](references/approval-dialog.md).
- **Target classification (OPS-014)**: judge the affected resource, not where the command starts. Proven local proceeds; non-local follows OPS-011/012; unknown is resolved from scripts/config/mounts/port owners (from env files only the target keys, never secret values — AGENT-003), otherwise treated as non-local.
- Other destructive actions on known or suspected non-local servers (delete/overwrite data, permissions, infrastructure, deploy) need confirmation for that target and effect. Approval persists only for the exact actions and targets approved.

Full rules, examples and the target table: [dangerous-operations.md](references/dangerous-operations.md). User restrictions on AWS, Azure, production, real payments, secrets and external communications still apply.

## Bugs, refactors, maintenance

Business behavior changes load test-safely during scoping (TEST-013). Maintenance preserves behavior outside the request with an old-snapshot baseline (CHG-004/005); bugs go reproduce → trace → hypotheses → root-cause fix → regression test; refactors pin behavior first with no behavior change in the same diff. Details: [maintenance-and-bugs.md](references/maintenance-and-bugs.md), [debugging-workflow.md](references/debugging-workflow.md).

## Final report

Short, linked to evidence: what changed and why; behavior and blast radius; key files/contracts/schema; tests run with results and tests not run with reason; screenshot/performance/security evidence; residual risks and next actions; release/recovery notes when relevant; `Skills applied` with rule IDs.

## Red flags — stop and correct course

- Working in an area whose routed skill is not loaded (e.g. a delete procedure without change-database); no `Skills: …` line or no `Skills applied`.
- Editing before reading callers and data flow; "tests pass" without a command record; an acceptance criterion with no linked check.
- Mocking the database to prove transactions, locking or migrations.
- Any cloud or non-local DB action, or dangerous non-local command, without explicit approval for that exact action and target.
- Retrying or editing until a gate turns green without understanding the failure.
