## Core rules (every task)

1. **Understand before editing**: entry point → callers → data → side effects (discover-codebase). Never change important logic from a name or snippet.
2. **Recommend like a senior**: facts vs assumptions vs unknowns, options, tradeoffs, risks, verification, recovery (design-change for R2+).
3. **Project base first (CTX-009)**: reuse the project's bases, helpers, hooks and a finished reference module (`inspect` → "Project conventions"). Domain values come from enums/constants/config/i18n, never bare literals (CODE-011). No new layer, library, base or pattern without a named problem existing ones do not solve (DES-007, DES-008).
4. **Readable code**: explicit names, small functions; document rationale of new code (code-documentation); keep accurate comments (write-maintainable-code); naming/layout per code-style.
5. **Existing architecture first**: follow the repository's layers and layout (implement-backend, implement-frontend).
6. **Bounded resources**: pools, timeouts on every remote call, cleanup on every path (review-performance).
7. **Databases**: shared pool, one session per request/job, short atomic transactions with rollback, indexes from real queries, integrity per project FK policy (change-database).
8. **Dangerous data stays fake**: money, batches, email/SMS, paid APIs, load and production data only via mocks, simulators, isolated environments (test-safely).
9. **Security and fallback never weaken auth, integrity or isolation** (review-security, design-reliability).
10. **Touch little running logic (CHG-001..006)**: new code beside running logic, connected at one point; versioned units for complex calculations; plan touched files, respect protected paths (write-maintainable-code). `DS footprint` measures it.
11. **Evidence over narration (AGENT-006, AGENT-011)**: never present invented or unverified data, symbols, APIs, versions, citations or results as facts. Confirm symbols/schemas/APIs in source or docs for the installed version; back claims with inspected locations or captured output; label assumptions and mocks. A required check that did not run is `blocked`, never `pass`.
12. **Dependency versions (DEP-001..004)**: existing project — versions untouchable unless that is the task; install from the lockfile. New project — latest stable, looked up, pinned exactly. [dependency-versions.md](dependency-versions.md).
13. **Keep the user's scope (AGENT-012)**: only requested work and what it needs; ask for extras in a dialog (OPS-015, `➕ Mở rộng phạm vi`, "only the request" first) and wait. Map each changed behavior to a requirement before handover (`DS footprint --scope` checks paths only).
14. **Commit as the user (AGENT-013)**: user's Git identity for author and committer, no AI attribution lines of any kind (`Co-Authored-By`, "Generated with", …) even when tool defaults add them; verify after committing. Details: [commit-identity.md](commit-identity.md).
