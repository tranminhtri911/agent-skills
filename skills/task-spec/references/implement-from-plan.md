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

**Preview.** `DS spec groups --task <task> [--decisions <file>] [--main-only]` prints the proposed waves and short briefs.
Use the brief paths to read the exact subtask and plan sections needed. Review groups with missing risk or file metadata in the main thread.
- Fix blocking spec findings before preparing groups.
- The preview checks file aliases. Review shared ports, environments and test data before running groups in parallel.

**Order.** Follow `depends_on`. Groups run one after another; up to 3 at the same time only when none depends on another and their Files lists share no file (one writer per file, DLG-004).

**Model per session**, from the highest risk of its sub tasks (dev-orchestrate R0–R3), never above the session's own model:

- R0, mechanical (constants, renames, boilerplate the task file spells out) → haiku, effort high.
- R1, local logic with its unit tests → sonnet.
- R2/R3 (DB, API contract, auth, money, batch, external calls) → the main model (a subagent with no `model` override), or the main thread itself.
- An incomplete result is escalated once (DLG-002): haiku → sonnet → finished in the main thread. Only the unfinished sub tasks of the group go up; finished ones keep their result after review.

**Announce each session** in the chat before launching it, one line: `▶ Session task03-05_<slug> · model sonnet · effort default · R1 local logic · 3 sub tasks 6 h`. A line `✔ Session task03-05_<slug> · model sonnet · effort default · <result>` follows when it returns, and the final report lists every session with its model and effort.

**Brief** (DLG-003): the paths of its `sub_tasks/taskNN_<slug>.md` files in order, the plan blocks it needs (Changes, Impact), the skills to load for its area, and **Decisions so far**: the decisions and deviations of earlier sessions, one per line. Inside the session each sub task passes its `## Verify` and unit tests before the next one starts. Each new unit test runs once before its code is written, and the session keeps the failing test name and line (the red step). A test that passes at once does not prove the change. Return per sub task: changed files, the red step (or `no red step` and why), tests run with command and result, deviations from the task file, open questions.

**Between sessions**, review depth follows the session's risk so the main context stays small:

- R0/R1: `git diff --stat`, the returned results, and the sub tasks' `## Verify` and unit tests run again by the main thread; open the full diff only when something does not match.
- R2/R3: the full diff, then `## Verify` and the unit tests.
- Then add new decisions to the list for the next briefs, set `status: done` in the plan source and rebuild (`DS spec build`). A failure is fixed before the next session starts.

**Common mistakes**

| Mistake | Fix |
| --- | --- |
| Main thread reads the full diff of every R0/R1 session | `git diff --stat` + Verify and tests; full diff for R2/R3 or a mismatch (above) |
| 2 small sub tasks each sent to a subagent | Under the SPEC-011 threshold: do them in the main thread |
