---
name: write-maintainable-code
description: "Use when editing or refactoring source while preserving existing behavior, structure, comments and error handling. Triggers (vi): sửa code, refactor, gộp code trùng, dễ bảo trì, cập nhật comment cũ."
metadata:
  version: "1.0.18"
  suite: devskills
---

# Write Maintainable Code

Code is read far more than it is written: explicit names, small single-purpose functions, comments that explain why and state contracts, errors handled at the right boundary, always in the idiom of the repository's language and framework.

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Hand-offs

This skill covers how code reads, not what it must do. Load the domain skill before editing that area: queries, transactions, deletes → change-database; endpoints → design-api; services, jobs → implement-backend; screens → implement-frontend; external calls → design-reliability; auth, input → review-security; concurrency, loops → review-performance; tests → test-safely; diff/PR review → review-code.

Naming, layout and per-language/framework patterns → **REQUIRED:** code-style, loaded with this skill for every code change. New code needing docs or explicit comment requests → code-documentation (load if available).

## Rules

**Reuse and patterns** ([code-rules.md](references/code-rules.md): base reuse, patterns)
- CTX-009: before writing a class, helper, hook, component or error type, find and extend the project's own base (`DS inspect` "Project conventions"); copy a reference module's layout and error handling; use the project's vocabulary.
- CODE-011: domain values (status, type, role, limit, URL, timeout, user text) come from the project's enum/constant/config/i18n, never bare literals; add a missing one where the project keeps them. Per-stack table, allowed literals: [no-hardcoding.md](references/no-hardcoding.md).
- DES-007, DES-008: learn the source's patterns first; add a pattern, layer or library only for a named problem the source cannot solve.
- ARC-003, ARC-007: keep the source's layer direction and public module boundaries; no cycles.
- CODE-012: search before writing a helper; two copies are a note, three go into the owning module.
- Pattern table, red flags, dependency checklist: [patterns-and-architecture.md](references/patterns-and-architecture.md).

**Changing existing code** (CHG-001..006)
- CHG-001: list the files/symbols to touch before editing; `DS footprint` measures it.
- CHG-002: add via existing extension points or one seam; on risky code (complex calculation, many callers, weak tests) add a separate unit connected at one point.
- CHG-003: leave protected paths alone without the user's approval.
- CHG-004: keep contracts compatible; preserve every behavior outside the requested change, with old code as the baseline.
- CHG-005: pin the old commit plus working-tree snapshot, trace the old flow, list keep vs requested differences, show before/after evidence, not just green new tests.
- CHG-006: never edit a migration that may have run.
- Comparison contract, decision table, seams: [changing-existing-code.md](references/changing-existing-code.md); refactor steps, paired `trace`: [refactoring-workflow.md](references/refactoring-workflow.md).

**Code** ([code-rules.md](references/code-rules.md) "Structure": length, error handling)
- CODE-001: name with the project's domain vocabulary and language conventions (code-style STYLE-001/002); include entity and scope (`tenant_id`).
- CODE-002: explicit types at public boundaries; no `any` or unchecked casts without validation.
- CODE-003: one responsibility per function; length (~60 lines) is a review signal, not a limit.
- CODE-004: side effects explicit at statements/boundaries, never hidden in conditions, comprehensions or render functions.
- CODE-005: guard clauses and named values instead of deep nesting and magic literals.
- CODE-006: no mutable default arguments, no hidden global state.
- CODE-007: catch at the boundary that can handle the error, keep the cause, map to domain/system errors; never swallow.
- CODE-008: never "fix" a failure by removing validation, blanket casts/ignores or returning success.
- CODE-009: separate refactors from features; keep diffs reviewable.
- CODE-010: never hand-edit generated files; edit the source and regenerate.

**Comments and docs** (templates: [comment-templates.md](references/comment-templates.md); edge cases: [code-rules.md](references/code-rules.md) "Comments and docs")
- DOC-001: briefly document new public functions, business rules, transaction/lock/retry code and non-obvious algorithms, including additions inside existing files; on an explicit request for comments or docstrings, load code-documentation if available and stay within the requested scope.
- DOC-002: explain why, invariants and the contract (inputs/constraints, output, errors, side effects); never narrate the obvious.
- DOC-003: in maintenance keep existing comments. When your change makes an existing comment inaccurate, correct or remove only that comment, even when it sits outside the changed lines; add or rewrite other documentation for existing code only when the user requests it.
- DOC-004: TODO needs an owner or issue: `TODO(tri): ...` or `TODO(#123): ...`.
- DOC-005: follow the repository's comment conventions and language idioms; enforce block/line style only via `[code].multiline_comment_style` (`off` by default).
- DOC-006: comment language follows the repository; identifiers in English.

## Check it

`DS check-code` (changed files; `--paths src/feature` to scope) reports naming, comment, exception, resource, security and hard-coded-value signals. Fix real problems; for a deliberate exception add `devskills:ignore RULE-ID reason` on that line. Tuning: [code-rules.md](references/code-rules.md) "Check it".

## Common mistakes

Full table (incl. money, comments, handler size): [code-rules.md](references/code-rules.md) "Common mistakes".

| Mistake | Fix |
| --- | --- |
| New `ApiClient`/`AppError` next to the project's own | Use and extend the existing one (CTX-009) |
| `if order.status == "pending"` while `OrderStatus` exists | `OrderStatus.PENDING` (CODE-011) |
| `BaseRepository<T>`/interface/factory added for one use | Use the project's pattern; inline layers that only forward (DES-007) |
| New pricing rule written into the big calculator | Separate `PricingV2` + one selector; old path frozen by golden-master tests (CHG-002) |
