# Safe runner, preservation baselines and common mistakes

## What `DS run-tests` does

- Passes only allowlisted environment variables; secrets are stripped, and one is added with `--env NAME`.
- Forces `TZ=UTC` (POSIX; Windows ignores `TZ`, so the run records the time zone as not enforced — make time-zone-sensitive tests inject their zone).
- Uses macOS OS network isolation when available, plus a partial Python socket guard.
- Integration, performance and provider profiles fail closed without an applicable OS wrapper. `unit_offline` alone may use the partial guard for trusted pure tests.
- It is not a filesystem/credential sandbox, and native tools can bypass the Python guard.
- Kills the whole process tree on `--timeout`, caps and redacts logs, rejects stale reports.
- Maps results honestly:
  - no tests collected → `blocked`
  - any unparseable or non-JUnit report → `blocked`
  - exit 0 without a report → `warn`
  - pass only after a retry → `flaky` (blocked)
- Parsed evidence records each testcase's file, class, exact name and outcome. Skipped or unrecorded tests cannot be verified by linking them to a passing check.

## Native tools (`DS native-checks`)

Shows the project's typecheck/lint/build/framework commands (from package.json scripts, pyproject, manage.py, composer, go.mod, Cargo, csproj, Makefile). `--execute --run <id>` runs them through the same safe runner. They never download tools, refuse scripts with deploy/publish/network side effects, and report missing dependencies as blocked.

## Preservation / baseline evidence (unchanged legacy behavior)

- Run the same assertions on an identified old snapshot and on the new code, in separate runs.
- Tag criteria `preservation` or `refactor`. Link `preservation.baseline_run`, `baseline_check` and `baseline_state` (copy `details.source_state` from the baseline check).
- `run-tests` records `source_state` plus test-source hashes before/after report-producing commands. These detect altered test sources, not changed external fixtures/configuration or semantic coverage: review those explicitly.
- Missing before/after evidence stays unverified.
- Keep bugfix `regression` criteria separate: they may intentionally fail on old code.
- When write-maintainable-code is available, the detailed workflow is its `references/refactoring-workflow.md`, section 5.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| `.env` points at staging and the framework loads it in tests | Use `.env.testing`/test settings; preflight blocks it |
| Mocking the DB to test a race condition | Two concurrent sessions against a real disposable DB |
| `sleep(2)` to wait for async work | Poll a condition with a deadline |
| Asserting the email "was sent" via mock count | Assert the outbox content in the simulator |
| Skipping/xfailing a failing test to get green | Fix it, or quarantine with owner and expiry; report it |
| Counting an exit code of 0 as a pass | Require a parsed JUnit report with the expected testcases |
| Trusting the Python socket guard as a sandbox | Use an integration profile with an OS wrapper; review native tools |
| Leaving containers/data from the run behind or cleaning with wildcards | Remove only resources the run created |
