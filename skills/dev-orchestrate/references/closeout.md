# Closeout: free disk after finished tasks (CLOSE-001)

## When

Offer closeout, in this order of priority:
1. After a **long or large task**: R2/R3, several runs, a spec implemented in groups, many screenshots.
2. After an **E2E run** (e2e-evidence): screenshots and raw images are the largest artifacts.
3. When the session-start note says `CLOSEOUT:`. It needs **either** condition, not both:
   - task artifacts passed **500 MB** (`DEVSKILLS_CLOSEOUT_AT_MB`, `0` = off);
   - a run, check log or E2E task folder has not changed for **7 days** (`DEVSKILLS_CLOSEOUT_AFTER_DAYS`, `0` = off).
   - Ask first in a dialog (OPS-015, "not now" first); only then run the steps below.
4. After any other task that created artifacts: runs, logs, exports, generated plans, caches.

- Artifacts unchanged for **7 days** or more are offered too (`--older-than-days`, `0` = off; `5` for a tighter project).
- A task that only edited code, with no note, skips closeout.

## Steps

1. List the candidates; nothing is deleted:
   `DS closeout [--path <scratch folder>] [--older-than-days 7] --json`.
   - The E2E evidence root (`evidence/`, `deploy/evidence/`, `.devskills.toml [evidence].root`) is scanned automatically.
   - Add `--path` for other folders the task wrote, for example the session scratchpad.
2. `candidates` empty → say "nothing to clean" in one line and stop.
3. Show the **checklist** in the reply first: the JSON `checklist` lines, grouped by category, largest first.
   - Each line: `- [ ] <size> · <path> (newer kept: … / unchanged N days)`.
   - Under each category heading: what it cleans and why (`categories`), and its total size (`totals`).
   - The first line states the total that can be freed.
4. Show the **dialog** with the interactive question tool (OPS-013), built from the JSON `dialog`:
   - title `🧹 Dọn dẹp · local`, multi-select;
   - "Keep everything" first, then one option per category with its size, its paths and why;
   - the smallest categories merged into one "Other" option when there are more than three;
   - the question stays one line (it renders as one line); option descriptions one short line;
   - the JSON `summary` list (total, size per category) goes into the reply right before the dialog, since multi-select dialogs have no preview;
   - labels and descriptions translated into the user's language; paths and sizes unchanged.
5. Delete only the picked options' ids: `DS closeout [--path ...] --delete <id> ...`.
   - "Keep everything", silence, a dismissed dialog or a timeout deletes nothing.
6. Report in one line what was deleted and how many MB were freed (`removed`, `failed`).

## What each category cleans and why

| Category | Cleans | Why it is safe to delete |
| --- | --- | --- |
| `old_runs` | `.devskills/runs/<id>/` of earlier tasks | Each run is a full copy of one task's evidence; long tasks make many. The newest describes the finished work. |
| `old_logs` | `.devskills/logs/<check>-<stamp>/` | Only the latest log of each check explains the current result. |
| `old_versions` | `name-<YYYYmmdd-HHMMSS>.ext`, `name_v2.ext`, the plain `name.ext` when a newer version exists | Two or more versions of one thing: the newest is the one in use or under review. |
| `stale` | Runs, check logs, E2E task folders unchanged for N days | Finished work nobody opened since; its result is in the report, the commit or the PR. |
| `cache` | `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache` | The tools rebuild them on the next run. |

- Versions are grouped by kind (run id, date stamp, `_vN`), base name and extension.
- Newest = the latest date or highest number in the name (`_v10` after `_v9`); the plain `name.ext` counts as the oldest.
- Modification time only breaks ties, so touching an old file never makes it the kept one.
- The newest `--keep` (default **1**) of each group stay in `old_*`; they can still appear under `stale` when old.
- Run folders with a hand-picked id, for example a baseline, are never proposed by version or age.

## Never deleted

- **Git-tracked files**, symlinks, and paths outside the repository, the evidence root and `--path`.
- Shared caches: `node_modules`, `.venv`, the package manager and browser caches.
- Database rows, containers and remote resources. Remove those in the test run itself, and only the ones that run created (test-safely, e2e-evidence).
- An artifact the user still needs as evidence. When unsure, leave it out of the picked ids.
