---
name: test-safely
description: "Use when planning, writing or running tests, fixtures, reproductions and safe verification that may touch real data, payments or external services. Triggers (vi): viết test, chạy test, unit test, E2E, mock, seed, tái hiện lỗi."
metadata:
  version: "1.0.33"
  suite: devskills
---

# Test Safely

Tests prove behavior with evidence and never charge money, message real people, create cloud resources, load shared servers or touch production data. The runner enforces safety.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs — load these too when the condition holds

Load each with the Skill tool before working on that part.

- Transactions, locks, deletes or migrations (real isolated engine, never a mocked DB) → **REQUIRED:** change-database.
- Payment, email or external-provider failure paths → **REQUIRED:** design-reliability.
- Any UI E2E run, screenshots or visual baselines → **REQUIRED:** `verify-ui` (routes to the available `ui-ux-pro-max`).
- Checklist E2E/manual cases with per-step screenshots and OK/NG evidence → **REQUIRED:** `e2e-evidence`.

## Profiles

**Cloud (OPS-011):** warn and get explicit approval before any test, script or tool uses a cloud profile, key, token, service account, SSO session or ambient credentials, including read-only and identity/connection checks. `provider_sandbox`, `--allow-host` and a general request to test are not approval. Prefer credential-free local mocks. Approval never waives test isolation.

**Non-local DB (OPS-012):** any non-local database connection or operation (incl. SELECT, schema/plan inspection, health checks, backups; via apps/scripts/tests, existing sessions or localhost tunnels) needs the same warning and approval. A general request to test is not approval; never connect to validate an unknown target. Use disposable confirmed local databases. Approval never waives the ban on shared/staging/production data.

| Profile | Allowed | Not allowed |
| --- | --- | --- |
| `unit_offline` (default) | pure unit tests, fakes, fake clock, local fixtures | network beyond loopback, credentials, side effects |
| `integration_isolated` | local disposable DB/cache/queue containers, synthetic data | shared/staging/production data, outbound Internet |
| `provider_sandbox` | a provider sandbox the user explicitly approved (`--allow-host`) | live mode, real people, cost beyond budget |
| `performance_isolated` | bounded load on local test resources | load on production or guessed targets |

## What to use for dangerous things

| Thing | Use | Never |
| --- | --- | --- |
| Payments, refunds, payouts | `DS simulate payment` or provider test mode | live keys, real cards |
| Email/SMS/push | simulator outbox (`/v1/messages`) or local catcher (Mailpit) | real recipients |
| Paid/third-party APIs | fakes, recorded fixtures, simulators | real calls in CI |
| DB behavior (transactions, locks, migrations, indexes) | same-version real engine, disposable container | SQLite/mocks as proof of PostgreSQL/MySQL behavior |
| Batch jobs | small synthetic data, fault injection at item N, resume tests | production data, full runs on shared DBs |
| Load/performance | `performance_isolated` on localhost | production, shared staging, paid APIs |

## Procedure

1. **Preflight**: `DS preflight [--run <id>]` blocks live keys, production markers and non-local DB/queue/SMTP hosts in env files.
2. **Run via the safe runner**: `DS run-tests --profile unit_offline --check-id tests.unit --junit reports/junit.xml [--run <id>] -- python -m pytest -q --junitxml=reports/junit.xml` (no tests/unparseable report → blocked, retry-pass → flaky). Details: [safe-runner.md](references/safe-runner.md).
3. **Integration**: start disposable services yourself (e.g. `docker compose -f docker-compose.test.yml up -d`), then `DS run-tests --profile integration_isolated --check-id tests.integration …`; never use a database you did not create for the run.
4. **Native tools**: `DS native-checks` lists typecheck/lint/build commands; `--execute --run <id>` runs them safely ([safe-runner.md](references/safe-runner.md#native-tools-ds-native-checks)).
5. **Record** results with `--run <id>` so `DS report` can aggregate them.

Test selection, required cases, examples, what each test double proves, CodeGraph affected-tests: [test-matrix.md](references/test-matrix.md).

**UI E2E (FE-010, FE-014):** every run includes rendered layout checks at target widths via `verify-ui` + `ui-ux-pro-max`; report behavior and layout evidence separately; report UX conflicting with product context even when tests pass. [ui-e2e-layout.md](references/ui-e2e-layout.md)

## Rules (TEST-001…TEST-013, SAFE-001…SAFE-013)

- Map each important acceptance criterion to a test or review evidence; bugfixes get a regression test when safely reproducible.
- Assert behavior and invariants, not mock call counts.
- Money/auth/concurrency/transactions need negative and failure-path tests.
- **TEST-013:** for business behavior, apply the [scenario review](references/test-matrix.md#derive-scenarios-from-the-real-flow) during analysis and before handover (source, assumptions, outcomes, gaps recorded) with isolated production-shaped synthetic fixtures.
- Control seed, clock, IDs, locale and time zone.
- Never delete, skip or xfail tests to get green; quarantine needs owner and expiry; a retry that passes is still flaky.
- A required test that did not run is `blocked`/`not_run`; collection errors are not passes.
- Record failures that existed before the change separately from new regressions.
- Unchanged legacy behavior: same assertions on an old snapshot and new code in separate runs (`preservation`/`refactor`); missing evidence stays unverified: [safe-runner.md](references/safe-runner.md#preservation--baseline-evidence-unchanged-legacy-behavior).
- Cleanup removes only resources created by the run; never wildcard deletes on shared servers.

## Common mistakes (more in [safe-runner.md](references/safe-runner.md#common-mistakes))

| Mistake | Fix |
| --- | --- |
| `.env` points at staging and the framework loads it in tests | Use `.env.testing`/test settings; preflight blocks it |
| Mocking the DB to test a race condition | Two concurrent sessions against a real disposable DB |
| `sleep(2)` to wait for async work | Poll a condition with a deadline |
