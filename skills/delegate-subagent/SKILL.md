---
name: delegate-subagent
description: "Use when a task needs to read a new document, source tree or reference beyond what this session already holds, or has independent long-running work (build, test suite, E2E run, log analysis) that can run beside the main thread. Keeps the main context small by delegating to subagents with their own context. Triggers (vi): subagent, tách agent, chạy song song, chạy nền, đọc tài liệu khác, tóm tắt tài liệu, tiết kiệm context, tràn context."
metadata:
  version: "1.0.50"
  suite: devskills
---

# Delegate Subagent

The main context is the scarce resource of a session: every file, log and page read into it stays there until compaction, and a full context degrades every later step. A subagent has its own context. It reads, analyses or runs, and returns only the conclusion. Delegate so that the main thread keeps the user's requirement, the decisions and the edits; keep in the main thread whatever needs its judgment or the user's approval.

## Where each piece of work runs (DLG-001)

- **First, count the independent tasks in the request.** Small lookups with a known target (one file or section under about 300 lines, one grep) stay in the main thread.
- **Run deterministic work with a tool or script.** Filter its output before it reaches the model. Use the host's background command and completion notification for a long command that only needs to return status, counts or error lines.
- **Group the remaining independent work by source or module** into at most 3 subagents. Launch independent groups together and use one subagent per group.

| Work | Runs in | Model (DLG-002) |
| --- | --- | --- |
| Material already read into this session (files, documents or output the main thread has opened) | main: reuse what you have; never re-read it through a subagent. A file the request only names, not yet opened, is new material | — |
| The request's only task is a small lookup with a known target: one file or section under about 300 lines, one grep | main: delegating costs more than reading | — |
| A new document, source tree or reference not read yet and larger than that: spec PDF/Excel/Word, another module, a library's docs, several files, a log over about 500 lines | subagent: analyse or summarize, return the conclusion with sources | sonnet |
| Mechanical search or extraction over many files: find references, list files, pull fields from a known format | `rg`, a parser or a script first. Use a subagent if it needs to follow references or reconcile results | haiku, effort high if an agent is needed |
| Independent long run that shares no files, ports or data with the main thread's next step | Background command for build, lint or test pass/fail. Background subagent for a run that needs interpretation or visual judgment | sonnet for diagnosing test failures or judging E2E evidence |
| Hard judgment: root cause, design choice, money/security/permission review, conflicting evidence, the final verification of a claim | main decides; gathering new evidence for it (reading code or documents not yet read) may go to a subagent first | main model |
| Anything that needs the user's approval: cloud, non-local database, staging data, push, posting, sending | main asks first (OPS-011..013) and runs short approved actions itself (a few commands, about a minute); only a longer approved run (an E2E checklist on staging) goes to a subagent, with the approval quoted in its brief | — |
| Code edits | main by default; a subagent edits only files nobody else touches during its run: one writer per file, also for edits made one after another. Exception: a long spec implementation runs one subagent per group of sub tasks (task-spec SPEC-011); they may change the same file only one after another, each after the main thread reviewed the previous diff | by risk: R0 haiku, R1 sonnet with a complete brief, R2/R3 and unclear work the session's own model (a subagent launched without a `model` override); plan sub tasks follow SPEC-011 |

Thresholds are guides for a single-task request, not limits: a 200-line file read once is cheap; a 2,000-line log is not, however it arrives. When the host has no subagent tool, say so in one line and keep the main context lean instead: read in sections, keep short notes, never re-read what you already summarized.

## Choose the smallest model that does the job (DLG-002)

- **haiku** (effort high where the host offers it) for bounded searches that need light interpretation, such as tracing aliases across files. Use a command for literal matches and pass/fail reporting.
- **sonnet**: reading and summarizing documents, tracing a module's flow, comparing versions, running an E2E checklist and judging screenshots.
- **haiku, effort low** for a progress relay only when the host or runner cannot deliver the required intermediate updates directly (E2E-011). A command that needs only its final status uses the host's completion notification.
- **main model**: ambiguity, design, money/security/permissions, and anything a sonnet result left uncertain on a point that matters. A subagent on the main model is launched without a `model` override so it inherits the session's model, never a model name (`opus` on a Sonnet session would exceed the user's choice). Every step of writing a plan or spec, its reading and translation included, runs on the session's own model: a subagent for it gets no `model` override (task-spec SPEC-012).
- **Code edits** pick the model by risk, never above the session's model: R0 mechanical → haiku, effort high; R1 local logic → sonnet, only with a complete brief (files, the exact change, the Verify command); R2/R3 (DB, API, auth, money, batch, external calls) and unclear work → the session's own model without a `model` override, or the main thread. The main thread reviews the diff on the session's model (`SUBAGENT DIFF`); plan sub tasks follow task-spec SPEC-011. Measured: subagents on the session's model averaged about 15M input tokens each.
- Escalate once, do not loop: an incomplete haiku result gets that part rerun with sonnet; an incomplete sonnet result is finished in the main thread.
- A subagent's model is never above the session's own model: on a Sonnet session the choice is haiku or sonnet, on a Haiku session haiku. Where a row above names a larger model, use the session's model, or keep the work in the main thread.
- **Announce every launch** in the chat before the Agent call, one line per subagent: `▶ Session <what it does> · model <haiku|sonnet|main> · effort <low|medium|high|default>`.
  - When it returns: `✔ Session <what it does> · model <m> · effort <e> · <one-line result>`.
  - `default` means the launch passed no `effort`, so the agent runs at its usual level.
  - The host shows a subagent's task and model but not its effort; these lines are where the user sees it.
  - The final report lists each session with its model and effort.

## Write a brief the subagent can act on alone (DLG-003)

A fresh subagent starts with the brief you give it. Every brief states:

1. **Goal**: one sentence, and what the answer is for (the decision or edit it feeds).
2. **Inputs**: exact paths, URLs, pages, sheets, commands; what is already known or ruled out, so it is not repeated.
3. **Scope**: read-only, or exactly what it may create or change; nothing outside.
4. **Safety**: no `.env`, keys or credential files; no cloud, non-local database, push or external sends unless the brief quotes the user's approval for that exact action. List the skills needed for the delegated work in a `Skills:` line; the subagent loads exactly those, all in one message. Fresh subagents start without the parent's loaded skill content. Read-only analysis alone needs no skill gate loading: `Skills: none`. Work that edits, tests or touches data names only the domain skills of what it touches; the gate also blocks a subagent's code edits until the main request's safety skills (change-database, review-security, design-api, implement-backend, design-reliability) are loaded, so name them. dev-orchestrate and the process skills (brainstorming, writing-plans, delegate-subagent) stay in the main thread, which already routed and planned. Each skill costs about 2k tokens in every subagent that loads it. Table: [brief-templates.md](references/brief-templates.md) "Skills by kind of work".
5. **Return contract**: format and length limit (e.g. at most 15 bullets or 300 words), each fact with its source (`path:line`, page, `Sheet!A1`), exact quotes for wording that matters (requirements, amounts, messages), `unknown` instead of a guess, no file dumps.

Ask a question; do not hand over your hypothesis to be confirmed, or it comes back confirmed. Templates per kind of work: [brief-templates.md](references/brief-templates.md).

## Run it (DLG-004)

- Run in the foreground when the next step depends on the result. Use background execution for independent work and rely on its completion notification.
- **Fresh** for new, self-contained material. Give the agent exact paths, the question and a short return contract.
- **Resume** the same agent for follow-up on the same source or run when the host supports it. This reuses its reads and results.
- **Fork** only when the work needs most of the current conversation. In Claude Code, a fork can reuse the parent's prompt cache and it still carries the full conversation and uses the parent model.
- Launch independent subagents in one message so they run in parallel.
- While they run, continue only work that does not touch their files, ports or data.
- Never do the delegated work yourself as well, and never state a result that has not arrived; if the user asks, say it is still running.
- Many similar items (spec files, screens or endpoints): list them with a glob or search, group related items into at most 3 concurrent batches, and give each batch the same return format. Merge the results in the main thread.
- Parallel writers work on separate files. An isolated worktree each keeps their checkouts apart; it does not make two edits of the same file safe to merge.

## Take the result back (DLG-005)

- A subagent's mistakes arrive in the same confident tone as its facts. Before editing code or telling the user, open the cited source for the one or two facts the next step depends on.
- A subagent that changed files is reviewed by its diff only, with review-code: the `SUBAGENT DIFF:` line the skill gate adds when it finishes names the files and the `git diff` to run. Do not re-read its whole report or the files it did not change.
- Keep only the conclusion and its sources in the main thread. The user does not see the subagent's report: relay what matters in your own words.
- Contradictions, `unknown` on a point that matters, or a missing source: check it in the main thread or send one narrower question.
- In the final report, name what was delegated and which of its facts you verified.

## Ask before more than one subagent (DLG-006)

The user picks the plan before a request runs more than one subagent: batches, groups or parallel readers.

- **When**: before the first launch of a plan with two or more subagents, or a brief marked `batch N/M`.
- **Not asked**:
  - one subagent;
  - the user's prompt already chose (`chạy song song`, `3 agents`, `1 agent thôi`);
  - inside a subagent.
- **One dialog** with the question tool, title `🤖 Subagent · <what>`, one option per plan:
  - the split you planned (agents, model, grouping);
  - one agent, or the main thread when the work is small;
  - last, `Không làm gì nữa`: launch nothing and end the turn (OPS-016).
- **Every option shows the comparison**, estimated from the material:
  - agents × model;
  - estimated input tokens;
  - peak context per agent;
  - the main risk (quality drop over ~150k context, compaction, a shared app between parallel runs).
- **The cheaper plan first**, labelled `(Recommended)`, with one line why.
- **How to estimate**:
  - fixed context ~33k per model call of each agent;
  - plus what the agent reads (images ~1.4k each, text ~4 characters per token);
  - re-sent in every later call;
  - E2E measured 2026-12-04: 3 judge agents, 91 images, 38 calls, **2.95M** input; one agent estimated **3.5–4M** with a ~250k peak.

```
🤖 Subagent · E2E no75 (91 ảnh)
- 3 batch · sonnet · ~3.0M token · ctx ≤140k/agent · ổn định (Recommended)
- 1 agent · sonnet · ~3.8M token · ctx ~250k · dễ chấm sai, có thể bị compact
```

- **Hook**: with the skill gate, a second subagent launch (or a `batch N/M` brief) is denied until the request has a question-tool call; a `<task-notification>` does not reset it, so later batches pass.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| Reading a 40-page spec into the main thread to answer one question | Sonnet subagent with the question and a return limit (DLG-001) |
| "1. read the price master 2. read the evidence folder" done one after another in main | The one small file in main while a subagent reads the evidence folder, launched together (DLG-001) |
| Six independent questions → six subagents | Small lookups in main; the rest grouped by material into at most 3 subagents (DLG-001) |
| A subagent to re-read the file the task started from | Reuse what the main thread already has |
| Launching an agent for "find every literal reference to X" | Run `rg` and limit the output (DLG-002) |
| "Look at the billing code" | Goal, paths, scope, return contract (DLG-003) |
| "Confirm the bug is in `calc_fee`" | "Which function produces the wrong fee for input …? Cite lines." |
| Launching a model to wait on a build | Background command with filtered output and completion notification (DLG-004) |
| Missing intermediate updates during a long background E2E run | Runner reports updates directly when supported. Otherwise one Haiku tracker relays progress (DLG-002, E2E-011) |
| 26 spec files → 26 subagents | Group into at most 3 concurrent batches with one agent per batch (DLG-004) |
| Two subagents editing `routes.py` | One writer per file; a worktree each does not make it safe (DLG-004) |
| Pasting the subagent's whole report to the user | Relay the conclusion; verify the facts it rests on (DLG-005) |
| A subagent told "test on staging" without the approval text | Ask the user first; quote the approved cases and data in the brief |
