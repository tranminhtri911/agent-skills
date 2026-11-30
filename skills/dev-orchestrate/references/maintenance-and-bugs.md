# Bugs, refactors and maintenance of existing behavior


- For analysis, features, fixes and refactors that affect business behavior, load test-safely during scoping. Apply TEST-013 before proposing or editing the behavior and recheck the scenarios before closing. Analysis-only work may leave scenarios unexecuted. Label source inferences and runtime results separately, and run focused safe probes when needed to support material claims.

- Maintenance/update of existing logic: preserve behavior outside the requested change. Pin the old commit plus working-tree snapshot, trace actual old code/callers, and list preserved cases versus authorized differences (CHG-004/005, write-maintainable-code `references/changing-existing-code.md`). Specs are supporting evidence; discrepancies with old code must be reported, not silently corrected. Add `preservation` acceptance criteria with a separate baseline run; `trace` cannot verify them from current-only passes.
- Bug: reproduce → trace the flow → test hypotheses → fix the root cause → regression test: [debugging-workflow.md](debugging-workflow.md).
- Refactor: pin behaviour first, map every call site, small steps, no behaviour change in the same diff; use `refactor` criteria with paired baseline/current tests: REQUIRED: write-maintainable-code (its `references/refactoring-workflow.md`). A bugfix regression may fail before the fix; keep it separate from passing preservation cases.

