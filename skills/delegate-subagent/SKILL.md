---
name: delegate-subagent
description: "Use when a task needs a new document, source tree or reference beyond what this session already holds, or has independent long-running work (build, test suite, E2E run, log analysis) that can run beside the main thread. Triggers (vi): subagent, tách agent, chạy song song, chạy nền, đọc tài liệu khác, tóm tắt tài liệu, tiết kiệm context, tràn context."
metadata:
  version: "1.0.53"
  suite: devskills
---

# Delegate Subagent

The main context is the scarce resource of a session: whatever is read into it stays until compaction, and a full context degrades every later step. A subagent reads, analyses or runs in its own context and returns only the conclusion. The main thread keeps the user's requirement, the decisions, the approvals and the edits.

## Where each piece of work runs (DLG-001)

- **First, count the independent tasks in the request.** Small lookups with a known target (one file or section under about 300 lines, one grep) stay in the main thread.
- **Deterministic work runs as a tool or script**, its output filtered before it reaches the model. A long command that only returns status, counts or error lines runs in the background, with the host's completion notification.
- **Group the remaining independent work by source or module** into at most 3 subagents, launched together, one per group.

| Work | Runs in | Model (DLG-002) |
| --- | --- | --- |
| Material already read into this session | main: reuse it, never re-read it through a subagent. A file the request only names, not yet opened, is new material | — |
| A small lookup with a known target as the request's only task | main: delegating costs more than reading | — |
| A new document, source tree or reference larger than that: spec PDF/Excel/Word, another module, a library's docs, several files, a log over about 500 lines | subagent: analyse or summarize, return the conclusion with sources | sonnet |
| Mechanical search or extraction over many files | `rg`, a parser or a script first; a subagent only to follow references or reconcile results | haiku, effort high if an agent is needed |
| Independent long run that shares no files, ports or data with the main thread's next step | Background command for build, lint or test pass/fail. Background subagent for a run that needs interpretation or visual judgment | sonnet |
| Hard judgment: root cause, design choice, money/security/permission review, conflicting evidence, the final verification of a claim | main decides; a subagent may gather new evidence for it first | main model |
| Anything that needs the user's approval: cloud, non-local database, staging data, push, posting, sending | main asks first (OPS-011..013) and runs short approved actions itself; only a longer approved run (an E2E checklist on staging) goes to a subagent, with the approval quoted in its brief | — |
| Code edits | main by default; one writer per file, also for edits made one after another. Exception: a long spec implementation runs one subagent per group of sub tasks (task-spec SPEC-011), each after the main thread reviewed the previous diff | by risk: R0 haiku, R1 sonnet with a complete brief, R2/R3 and unclear work the session's own model (launched without a `model` override) |

Thresholds are guides: a 200-line file read once is cheap, a 2,000-line log is not. When the host has no subagent tool, say so in one line and keep the main context lean: read in sections, keep short notes, never re-read what you already summarized.

## Choose the smallest model that does the job (DLG-002)

- **haiku** (effort high where the host offers it): bounded searches that need light interpretation, such as tracing aliases across files. Effort low: a progress relay, only when the host or runner cannot deliver the intermediate updates directly (E2E-011).
- **sonnet**: reading and summarizing documents, tracing a module's flow, comparing versions, running an E2E checklist and judging screenshots.
- **main model**: ambiguity, design, money/security/permissions, and anything a sonnet result left uncertain on a point that matters. Launch without a `model` override so the agent inherits the session's model, never a model name (`opus` on a Sonnet session would exceed the user's choice). Every step of writing a plan or spec runs on it (task-spec SPEC-012).
- **Code edits** pick the model by risk, never above the session's model: R0 mechanical → haiku, effort high; R1 local logic → sonnet, only with a complete brief (files, the exact change, the Verify command); R2/R3 (DB, API, auth, money, batch, external calls) and unclear work → the session's own model, or the main thread. The main thread reviews the diff on the session's model (`SUBAGENT DIFF`); plan sub tasks follow task-spec SPEC-011.
- A subagent is never above the session's own model: on a Sonnet session the choice is haiku or sonnet, on a Haiku session haiku.
- Escalate once, do not loop: an incomplete haiku result gets that part rerun with sonnet; an incomplete sonnet result is finished in the main thread.
- **Announce every launch** in the chat before the Agent call, one line per subagent: `▶ Session <what it does> · model <haiku|sonnet|main> · effort <low|medium|high|default>`.
  - When it returns: `✔ Session <what it does> · model <m> · effort <e> · <one-line result>`.
  - `default` means the launch passed no `effort`. The host does not show the effort, so these lines do.
  - The final report lists each session with its model and effort.

## Write a brief the subagent can act on alone (DLG-003)

A fresh subagent starts with the brief you give it. Every brief states:

1. **Goal**: one sentence, and the decision or edit the answer feeds.
2. **Inputs**: exact paths, URLs, pages, sheets, commands; what is already known or ruled out, so it is not repeated.
3. **Scope**: read-only, or exactly what it may create or change; nothing outside.
4. **Safety**: no `.env`, keys or credential files; no cloud, non-local database, push or external sends unless the brief quotes the user's approval for that exact action.
5. **Skills**: one `Skills:` line; the subagent loads exactly those, all in one message. Fresh subagents start without the parent's loaded skill content, and each skill costs about 2k tokens.
   - Read-only analysis: `Skills: none`.
   - Edits, tests or data: the domain skills of what it touches, and the main request's safety skills (change-database, review-security, design-api, implement-backend, design-reliability), because the gate blocks its code edits without them.
   - dev-orchestrate and the process skills (brainstorming, writing-plans, delegate-subagent) stay in the main thread.
   - Table: [brief-templates.md](references/brief-templates.md) "Skills by kind of work".
6. **Return contract**: format and length limit (e.g. at most 15 bullets or 300 words), each fact with its source (`path:line`, page, `Sheet!A1`), exact quotes for wording that matters (requirements, amounts, messages), `unknown` instead of a guess, no file dumps.

Ask a question; do not hand over your hypothesis to be confirmed, or it comes back confirmed. Templates per kind of work: [brief-templates.md](references/brief-templates.md).

## Run it (DLG-004)

- Foreground when the next step depends on the result; background for independent work, with its completion notification.
- **Fresh** for new, self-contained material. **Resume** the same agent for follow-up on the same source or run when the host supports it. **Fork** only when the work needs most of the current conversation: it carries all of it and uses the parent model.
- Launch independent subagents in one message. While they run, continue only work that does not touch their files, ports or data.
- Never do the delegated work yourself as well, and never state a result that has not arrived; if the user asks, say it is still running.
- Many similar items (spec files, screens or endpoints): list them with a glob or search, group related items into at most 3 concurrent batches with the same return format, and merge the results in the main thread.
- Parallel writers work on separate files. A worktree each does not make two edits of the same file safe to merge.

## Take the result back (DLG-005)

- A subagent's mistakes arrive in the same confident tone as its facts. Before editing code or telling the user, open the cited source for the one or two facts the next step depends on.
- A subagent that changed files is reviewed by its diff only, with review-code: the `SUBAGENT DIFF:` line the skill gate adds when it finishes names the files and the `git diff` to run. Do not re-read its whole report or the files it did not change.
- Keep only the conclusion and its sources in the main thread. The user does not see the subagent's report: relay what matters in your own words.
- Contradictions, `unknown` on a point that matters, or a missing source: check it in the main thread or send one narrower question.
- In the final report, name what was delegated and which of its facts you verified.

## Ask before more than one subagent (DLG-006)

The user picks the plan before a request runs more than one subagent: batches, groups or parallel readers.

- **When**: before the first launch of a plan with two or more subagents, or a brief marked `batch N/M`. Not for one subagent, not inside a subagent, and not when the user's prompt already chose (`chạy song song`, `3 agents`, `1 agent thôi`).
- **One dialog** with the question tool, title `🤖 Subagent · <what>`, one option per plan, the cheaper plan first and labelled `(Recommended)` with one line why:
  - the split you planned (agents, model, grouping);
  - one agent, or the main thread when the work is small;
  - last, `Không làm gì nữa`: launch nothing and end the turn (OPS-016).
- **Every option shows** agents × model, estimated input tokens, peak context per agent and the main risk (quality drop over ~150k context, compaction, a shared app between parallel runs).
- **How to estimate**: about 33k fixed context per model call of each agent, plus what it reads (images ~1.4k each, text ~4 characters per token), re-sent in every later call. E2E measured 2026-12-04: 3 judge agents, 91 images, 38 calls, **2.95M** input; one agent estimated **3.5–4M** with a ~250k peak.

```
🤖 Subagent · E2E no75 (91 ảnh)
- 3 batch · sonnet · ~3.0M token · ctx ≤140k/agent · ổn định (Recommended)
- 1 agent · sonnet · ~3.8M token · ctx ~250k · dễ chấm sai, có thể bị compact
```

- **Hook**: with the skill gate, a second subagent launch (or a `batch N/M` brief) is denied until the request has a question-tool call; a `<task-notification>` does not reset it, so later batches pass.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| Six independent questions → six subagents | Small lookups in main; the rest grouped by material into at most 3 subagents (DLG-001) |
| Launching an agent for "find every literal reference to X" | Run `rg` and limit the output (DLG-002) |
| "Look at the billing code" | Goal, paths, scope, return contract (DLG-003) |
| "Confirm the bug is in `calc_fee`" | "Which function produces the wrong fee for input …? Cite lines." |
| Launching a model to wait on a build | Background command with filtered output and completion notification (DLG-004) |
| Pasting the subagent's whole report to the user | Relay the conclusion; verify the facts it rests on (DLG-005) |
