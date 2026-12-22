---
name: dev-orchestrate
description: "Use when a repository task needs routing, from a question about its code to a ticket, fix, test, review or commit. Start here, then apply the skills for the requested work. Triggers (vi): làm task, sửa lỗi, tính năng, test, review, commit. General programming questions can be answered directly."
metadata:
  version: "1.0.49"
  suite: devskills
---

# Dev Orchestrate

Every code change goes scope → context → design → implement → verify → report, scaled by risk. Unverified results are reported as not verified, never as passed.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"` (bundled runtime, Python ≥ 3.11, no dependencies).

## Skill routing — scoped loading (ROUTE-001)

Identify the action (inspect, plan, change, test, review), affected behavior, commands and risk. Load each owner once per session, before its phase; open references only when needed. Queries, locks, migrations, payments, permissions and external effects always get their safety skills.

- Read/trace code → discover-codebase. Compare approaches, impact, plan → design-change.
- SQL/ORM/data integrity → change-database; endpoint contracts → design-api; server logic → implement-backend.
- UI build/maintenance → `implement-frontend`, starting from the project's comparable screens (CTX-009); `ui-ux-pro-max` only where no project pattern fits (FE-014).
- Rendered UI verification, UX review, responsive defects, every UI E2E run → `verify-ui` + `ui-ux-pro-max` (FE-010, FE-014); if it is missing, say so and use the local visual checklist.
- Remote calls/retries/jobs → design-reliability; concurrency/resources → review-performance; trust boundaries, secrets, permissions → review-security.
- Ticket plan/spec from `specs/<task>/require.md` → task-spec with design-change, on the session's own model (SPEC-012); its sub tasks → task-spec SPEC-011 (one session per group) plus their domain owners.
- Automated tests → test-safely; E2E/manual cases with per-step evidence → e2e-evidence too.
- Infrastructure → design-infrastructure; source edits → write-maintainable-code and code-style; load code-documentation for new code that needs documentation and for explicit comment/docstring requests.
- Project documents → index-project-knowledge; diff review → review-code.
- New large document/source tree or independent work that needs judgment → delegate-subagent (DLG-001); deterministic runs → a background command. Decisions, edits and approvals stay in the main thread.

**Order with superpowers, one plan per task (ROUTE-002).** This router, then the superpowers process skill (debugging, brainstorming or planning), then the phase's domain owners; test-driven-development while implementing; verification-before-completion and review-code before handover. For a ticket, task-spec's `specs/<task>/plan.html` replaces brainstorming and writing-plans; never a second plan under `docs/superpowers/`.

A local-variable rename uses the lightweight workflow and a focused diff review. Small conceptual questions get a direct answer. End repository work with `Skills applied` and rule IDs. A project may narrow routing, never waive safety for cloud, remote DB, money or permission operations.

## Execution modes (MODE-001) and risk

| Mode | Risk | Required work |
| --- | --- | --- |
| Lightweight | R0 text/comment/small layout, bounded R1 | read affected context, focused check, diff review |
| Standard | R1 local logic across modules | + context map, focused unit tests, stack checks |
| Strict | R2 API/DB/auth/concurrency/external calls; R3 money/batch/deletion/permissions | + preflight, isolated integration tests, decision memo, failure paths, recovery ([execution-workflow.md](references/execution-workflow.md)) |

Risk comes from side effects, not diff size (`DS risk` suggests; lowering needs a written reason). No mode bypasses OPS-011..014.

## Core rules (every task)

- Trace entry points, callers, data and side effects before editing; reuse project conventions; keep the diff in scope (CTX-009, CHG-001..006, AGENT-012). Architecture, resources, dependencies: [core rules](references/core-rules.md).
- CTX-005: with `codegraph_*` MCP tools or a `.codegraph/` index, look code up with `codegraph_explore` first (callers/impact for blast radius), in the main thread and in subagent briefs; grep/Read confirm details and the exact lines before an edit.
- Verify claims against source or captured output; mark assumptions and checks that could not run (AGENT-006, AGENT-011).
- Before committing, verify the user's author/committer identity and exclude AI attribution (AGENT-013, [commit-identity.md](references/commit-identity.md)).

## Context budget (CTX-010)

Every model call re-sends the whole context, so whatever is read stays in the cost of every later call.

- Offer `/compact` at about 700k tokens, `/clear` before an unrelated task, one of them before the user steps away (an idle cache expiry re-writes the context). On the `CONTEXT:` hint ask in a popup (`🧠 Context · <N>k tokens`): continue / "I will run `/compact`" / "I will run `/clear`"; then stop and wait.
- Read narrowly: one symbol or under 200 lines, `--stat` before a diff, `grep -n`/`tail` on saved outputs, `python3 .knowledge/build.py --search "<terms>"` for large plans and specs, never paging. Follow `READ HINT:` lines.
- Images cost about 1.5k tokens each: open only the one that proves a step; check text in the DOM. Every screenshot shows the whole screen and is kept and opened as captured, never cropped or resized (E2E evidence: the framed `output/` image, E2E-018). After about 40 images, continue in a fresh runner. Long E2E runs and long plans run in subagent batches (E2E-016, SPEC-011).

## Authorization (OPS-011..015)

Local task work (read, edit, build, test, clean artifacts, in-scope local DB) needs no per-command confirmation.

- **Cloud (OPS-011)** and **non-local databases (OPS-012)**: no connection or use of any profile, key, token, SSO session or ambient credential, and no query of any kind (SELECT, schema, health check, backup) on a database outside this machine, before a warning with the exact actions/queries, account, environment, target and risks, and the user's explicit approval. Never connect to discover the account first; existing sessions and localhost tunnels are not permission.
- **Dialog (OPS-013)**: question tool, short title (`🗄️ Đọc DB · STG`), refusal first; silence is not consent ([approval-dialog.md](references/approval-dialog.md)).
- **Target (OPS-014)**: judge the affected resource; unknown is treated as non-local.
- **Decisions (OPS-015)**: work beyond the request, a real data-repair run on a local DB, closeout and the context hint are asked in the same dialog, "no" first.
- **Choices (OPS-016)**: a question with 2–4 answers or a yes/no on an action (delete, overwrite, commit, push, run) goes in the question tool, never only in prose. Approvals: "no" first, no recommendation; how-to choices: the agent's pick first as `(Recommended)`. Last option: `Không làm gì nữa`; if picked, end the turn. Questions without options stay bullets.

Full rules and the target table: [dangerous-operations.md](references/dangerous-operations.md).

## Bugs, refactors, maintenance

Business behavior changes load test-safely (TEST-013). Maintenance keeps behavior outside the request against an old-snapshot baseline (CHG-004/005); bugs: reproduce → root cause → regression test ([maintenance-and-bugs.md](references/maintenance-and-bugs.md), [debugging-workflow.md](references/debugging-workflow.md)).

## Final report

Short, with evidence: what changed and why, blast radius, tests run and not run, risks, next actions, `Skills applied`.

- **CLOSE-001**: only when task artifacts pass 500 MB (a `CLOSEOUT:` note, or measured after a long task or E2E run) or the user asks, run `DS closeout --json` (deletes nothing), show its checklist, then one dialog (`🧹 Dọn dẹp · local`, "keep everything" first), then `DS closeout --delete <picked ids>` ([closeout.md](references/closeout.md)).
- **HANDOFF-001**: hooks keep unfinished work in the project's one `.devskills/handoff.md`; end with the next step and open questions as bullets; a question with options goes in the question tool instead (OPS-016). On a `HANDOFF:` note, read that file instead of re-exploring.

## Red flags — stop and correct course

- Working in an area whose skill is not loaded; no `Skills: …` or `Skills applied`.
- Editing before reading callers; "tests pass" without a command record; a mocked DB as proof of transactions.
- Any cloud or non-local DB action without explicit approval; retrying until a gate turns green.
