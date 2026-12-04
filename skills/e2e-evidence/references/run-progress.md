## Progress while the run goes (E2E-011)

The user sees how far the run has got while it runs, not only at the end.

- **The runner logs each event at once** in `<task>/progress.md`, one appended line per event, never held back to the end of the run: a case starts, a step is judged (after its screenshot was checked, E2E-005; a case judged in one pass appends its step lines together, E2E-019), a case summary is written, the run stops (login missing, app down, waiting for approval). Lines: `- HH:MM | <case-id> | step NN/MM | PASS|NG|NO_EVIDENCE | <screen values; NG: expected X / screen Y>`, `- HH:MM | <case-id> | result OK|NG|PARTIAL|BLOCKED | <reason>`, `- HH:MM | <case-id> | stopped | <what is needed>`.
- **`DS evidence progress --task <task> [--wait 90]`** prints the snapshot from the folder: cases done per result, the case running with how many steps have screenshots, the last progress.md lines. `--wait` first blocks until the run adds or changes a file (at most the given seconds). It is not a verdict; `DS evidence report` is.
- **Who tells the user:**
  - The main thread runs the cases → after each case, and at once on NG or a stop, it prints one progress line.
  - The background runner or host can deliver intermediate progress → have the runner or host send each case result, NG and stop directly.
  - A background runner cannot relay progress, but another background agent can send updates → launch one read-only **Haiku tracker** at effort `low` with the [relay brief](run-and-capture.md#6-track-progress-with-a-small-model).
  - The host cannot send messages from a background subagent → the main thread runs `DS evidence progress --task <task>` at each notification and whenever the user asks.
- **A progress line** is `E2E <task> · <done>/<total> done · OK n · NG n · now <case-id> step NN/MM`; an NG adds `NG <case-id> step NN: expected <value> / screen <value>`; a stop adds what is needed from the user.
