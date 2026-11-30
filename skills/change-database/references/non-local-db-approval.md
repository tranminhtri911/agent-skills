# Non-local database approval (OPS-012, OPS-011)

Process in-scope, confirmed local and development databases directly, including necessary resets, bulk changes and migration rollbacks; do not ask merely because SQL changes data. Check the actual database target and preserve unrelated data.

Every non-local database connection or operation requires a warning and explicit user approval (dev-orchestrate OPS-012), whether cloud or non-cloud, dev/STG/production or another remote/shared environment.

- Before each action or explicitly listed batch, show: exact commands/queries, server/environment, database, purpose and risks. Wait for approval covering those actions and targets.
- Covered actions: SELECT, schema/metadata inspection, estimated/actual EXPLAIN, health/connection checks, exports/backups, writes, migrations, restores and maintenance.
- Covered paths: CLI, ORM/SDK, apps/scripts/tests, MCP, SSH/tunnels, remote Docker/Kubernetes contexts.
- Not approval: existing credentials, open sessions, read-only intent, general inspect/debug/test requests.
- Do not connect to identify or validate an unknown target before approval; a localhost tunnel can still target a non-local DB.
- Cloud DB access also follows OPS-011.
- Offline review may proceed; tests use a disposable local database created for the run.
