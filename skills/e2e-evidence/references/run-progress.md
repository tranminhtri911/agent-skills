## Progress while the run goes (E2E-011)

The user sees how far the run has got while it runs, not only at the end.

### What the runner writes

Append one line to `<task>/progress.md` per event, at once, never held back to the end:

- a case starts;
- a step is judged, after its screenshot was checked (E2E-005); a case judged in one pass appends its step lines together (E2E-019);
- a case summary is written;
- the run stops: login missing, app down, waiting for approval.

Line shapes:

```
- HH:MM | <case-id> | step NN/MM | PASS|NG|NO_EVIDENCE | <screen values; NG: expected X / screen Y>
- HH:MM | <case-id> | result OK|NG|PARTIAL|BLOCKED | <reason>
- HH:MM | <case-id> | stopped | <what is needed>
```

### Snapshot command

- `DS evidence progress --task <task> [--wait 90]` prints the state from the folder: cases done per result, the running case and how many of its steps have screenshots, the last `progress.md` lines.
- `--wait` blocks until the run adds or changes a file, at most the given seconds.
- It is not a verdict; `DS evidence report` is.

### Who tells the user

- **Main thread runs the cases** → one progress line after each case, and at once on NG or a stop.
- **Cases run in the background** (a script with `run_in_background`, or runner subagents) → progress at no token cost:
  - at launch print `▶ E2E <task> · background · progress.md`;
  - tell the user once: open `<task>/progress.md` in the editor (VS Code reloads it) or run `tail -f <task>/progress.md`;
  - in Claude Code arm **Monitor** with the run, only for what needs action:
    - command `tail -n 0 -F <task>/progress.md | grep --line-buffered -E '\| NG \||\| result (NG|PARTIAL|BLOCKED)|\| stopped |Error|FAILED'`;
    - `description` `E2E <task> NG/stop`, `timeout_ms` 1800000, re-armed until the run ends;
  - every Monitor event wakes the main thread and re-sends its context, so OK cases and passed steps never become events;
  - when the run's notification arrives, print `✔` with the counts from `DS evidence progress --task <task>`;
  - a Haiku tracker is no cheaper in Claude Code: its calls come on top, and each message it sends wakes the main thread too.
- **Runner or host can deliver messages mid-run** → the runner sends each case result, NG and stop directly.
- **Runner cannot relay, another background agent can** → one read-only **Haiku tracker** at effort `low`, with the [relay brief](run-and-capture.md#6-progress-lines-and-the-fallback-tracker).
- **Host cannot send messages from a background subagent** → the main thread runs `DS evidence progress --task <task>` at each notification and when the user asks.

### Progress line for the chat

- `E2E <task> · <done>/<total> done · OK n · NG n · now <case-id> step NN/MM`
- An NG adds `NG <case-id> step NN: expected <value> / screen <value>`.
- A stop adds what is needed from the user.
