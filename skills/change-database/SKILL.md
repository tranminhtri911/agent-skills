---
name: change-database
description: "Use when inspecting or changing database queries, schema, ORM, migrations, records, indexes, transactions or locks, including data-backed lists and deletes. Triggers (vi): DB, SQL, truy vấn, migration, thêm cột, xóa dữ liệu, khóa bản ghi, sao lưu DB."
metadata:
  version: "1.0.16"
  suite: devskills
---

# Change Database

Correct data first, then contention and speed: atomic units of work with automatic rollback, short transactions, indexes justified by real queries, schemas that evolve safely, explicit referential integrity per project convention.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

**Project base (CTX-009).** Follow the repo's base model, naming and migration style; read two recent migrations first. Status/type columns use the project's enum class; queries filter by it, not a literal (CODE-011). Status changes use the one transition function with a lock or conditional update (BE-011). No repository layer over the ORM (DES-007). [Examples, literal exceptions](references/table-design.md#project-base-ctx-009).

## Hand-offs — load these too when the condition holds

Load each with the Skill tool before working on that part.

- Schema change, data deletion or more than one reasonable approach → **REQUIRED:** design-change.
- A unit of work also calls a payment, email, queue, file store or external API, or a job must not run twice or die halfway → **REQUIRED:** design-reliability.
- Bulk deletes/updates, batches over many rows, N+1 or pool exhaustion → **REQUIRED:** review-performance.
- Tenant filters, who may delete or read which rows, dynamic SQL → **REQUIRED:** review-security.
- A test, seed or SQL script that writes data → **REQUIRED:** test-safely.

## Local data and authorization (OPS-011, OPS-012)

Confirmed local/dev databases: act directly after checking the target; preserve unrelated data. **Any non-local database connection or operation (cloud or not; dev/STG/production/remote/shared) needs a warning and explicit user approval first (dev-orchestrate OPS-012) — including SELECT, metadata inspection, estimated or actual EXPLAIN, health checks, backups, writes, migrations, restores.** The warning lists exact commands/queries, server/environment, database, purpose, risks; approval covers only those. Credentials, sessions, read-only intent or a general inspect/test request are not approval; never connect to identify an unknown target (a localhost tunnel may be non-local). Cloud DBs also follow OPS-011. Tests use a disposable local DB. [Access paths covered](references/non-local-db-approval.md).

## Table design (DB-001…DB-008)

- Each table: PK strategy, owner module, lifecycle, documented columns; snake_case, `<entity>_id` references, `is_/has_` booleans, units in names. [Naming, DDL template, checklist](references/table-design.md).
- Types, nullability, defaults, CHECK/UNIQUE follow the domain; no string/JSON for queried or validated data.
- Money: `NUMERIC(p,s)` or `BIGINT` minor units + `currency`; never FLOAT/DOUBLE (MONEY-002).
- Timestamps with time zone when audit/sync needs them; `version` column for optimistic locking; soft delete needs uniqueness, filtering, restore and retention rules.

## Foreign keys: project policy (DB-009)

Follow existing migrations and `.devskills.toml` `[database].foreign_key_policy` (`allowed` default, `discouraged`, `forbidden`); never remove constraints to match a preference. New projects prefer DB-enforced integrity within one database. FK-free projects document integrity owner, parent/delete races, reference index, deletion policy, orphan reconciliation; money/ledger/permissions need an explicit tradeoff. [FK-free details](references/fk-free-integrity.md), only for that policy.

## Indexes and query plans (IDX-001…IDX-009)

Each new index names its query, selectivity, column order (equality → range → sort) and write/storage cost; check duplicates; validate with `EXPLAIN` on synthetic volume in an isolated DB. Never drop a uniqueness-enforcing index for low usage.

**IDX-008.** A new or changed query that can touch a large or growing table (100k+ rows, unknown or unbounded: lists, reports, bulk UPDATE/DELETE, batches) gets its plan read before handover; record engine/version, row counts, access path, estimated vs actual rows, duration. [Plan evidence record, red flags, per-engine commands](references/query-and-orm.md#query-plans-safely-per-engine-idx-008-idx-009).

**IDX-009.** Estimated plans (`EXPLAIN`, `SHOWPLAN_XML`, Oracle `EXPLAIN PLAN`) do not execute but on a non-local DB still need OPS-012 approval. Actual plans (`EXPLAIN ANALYZE`, `STATISTICS XML ON`) **run the whole statement** (load, locks, real DML changes): only on an isolated or local DB with synthetic volume. On dev/STG/production use approved estimated plans; an actual plan there needs explicit approval and is never run for DML.

## Transactions and concurrency (TX-001…TX-011)

- The use case owns the unit of work; atomic writes share one transaction; any exception rolls back. [Atomic example](references/transactions-and-migrations.md).
- Keep transactions short: no user waits, remote calls, sleeps or heavy CPU inside (`check-code`: `*-SLOW-CALL-IN-TRANSACTION`); lock hot rows last.
- TX-011: a long transaction times out the system through waiters holding pooled connections. Ladder: `lock_timeout` < `statement_timeout` ≤ pool acquire < request < proxy timeout; idle-in-transaction limit; small separate pool and chunked commits for batch/report work; busy response (not 500) on lock timeout. [Settings, detection, runbook](references/long-transactions.md).
- Prevent lost updates/oversell with conditional updates (check affected rows), version checks or row locks in consistent order. [Concurrency table](references/transactions-and-migrations.md#choosing-a-concurrency-control).
- Retry deadlocks/serialization failures only for whole, safe units, bounded; never when the commit outcome is unknown — look it up by operation id.
- DB + payment/email: transaction + outbox + idempotent consumer + compensation (design-reliability). [Outbox flow](references/transactions-and-migrations.md#multi-system-flow-db--provider--notification).

## Keys next to large transactions (TX-010, MIG-009)

For PK, unique key, reference column or FK (or FK-free parent/child locking) on tables that long transactions (batches, imports, reports) touch: list those transactions first (schedule, duration, lock order); run key DDL online with `lock_timeout` (MySQL `lock_wait_timeout`) and bounded retry, never `ALTER COLUMN id TYPE` on a large table; new locking follows the existing lock order, uses the weakest sufficient lock, never updates keys; the large transaction commits per chunk; verify on an isolated engine (DDL fails fast under a long transaction, no deadlock, p95 before/after). [Online forms per engine, tests](references/keys-under-load.md).

## Migrations (MIG-001…MIG-009)

Expand → backfill in checkpointed chunks → switch → contract after the compatibility window. State lock impact, duration, stop condition and recovery per migration; test on the same engine/version with synthetic data. PostgreSQL large-table indexes: `CREATE INDEX CONCURRENTLY` outside a transaction. Write "rollback" only if you know what happens to new data; else roll forward. [Phases](references/transactions-and-migrations.md#migration-phases-expandcontract).

## Connection pools (POOL-001…POOL-006)

One engine/pool per process, one session per request/job/task, explicit size/overflow/acquire timeout, cleanup on success, error and cancellation, no live connections across fork. Budget at deployment **peak** with `DS pool-budget`. [Per-stack settings, budget command](references/connection-pools.md). DB provisioning: design-infrastructure.

## Find every writer first (CTX-003)

Before renaming/retyping a column, changing a model or adding a constraint, list every code path that reads or writes it (jobs, admin tools, imports). [CodeGraph commands](references/transactions-and-migrations.md#find-every-writer-first-ctx-003).

## Verify

Run `DS native-checks --execute --run <id>` and `DS check-sql` on changed SQL/ORM files, then integration tests on an isolated real engine via test-safely (rollback at each step, concurrent buyers for the last item, duplicate key). SQLite does not prove PostgreSQL/MySQL locking or migration behaviour. [check-sql flags, fixtures, resume tests](references/verification-db.md); [N+1, lost updates, transaction scope](references/query-and-orm.md).
