# Code rules: explanations, edge cases and the full common-mistakes table

Moved out of SKILL.md. The rule statements live there; this file explains them.

## Reuse the project's base (CTX-009)

Before writing a class, helper, hook, component or error type, look for the one the project already has. The "Project conventions" section of `DS inspect` lists project-owned bases (`BaseModel`, `BaseRepository`, `BaseError`), shared modules, custom hooks, house decorators and a reference module of the same kind.

- Extend the existing base or helper; if it lacks something, add it there (one place) instead of writing a parallel version.
- Copy the reference module's layout, naming, error handling, logging and test style; consistency with the repo beats a "better" pattern from elsewhere.
- Names follow the project's existing vocabulary (`*Repository` vs `*Repo`, `get_` vs `fetch_`, `*Request` vs `*Dto`), even where a general naming table would choose differently.
- A new base, library or pattern needs a reason in the design (nothing existing fits), never "I prefer it".

## No hard-coding (CODE-011)

Examples: `OrderStatus.PAID` not `"paid"`, `BookingStatus::CONFIRMED` not `'confirmed'`, `settings.PAYMENT_TIMEOUT_SECONDS` not `30`, the i18n key not the sentence.

- Look first: `inspect` lists the project's enums/choices/constant groups under "Project conventions"; also search the value and config/i18n/route/permission files.
- Missing and used twice, stored or sent over the API: add it where the project keeps such values, in its style, and use it throughout the change.
- Literals stay only in tests' expected payloads, migrations/seeds/fixtures, the definition itself and third-party protocol values.

## Patterns and architecture (DES-007, DES-008, ARC-003, ARC-007, CODE-012)

- Learn first: `inspect` lists the **patterns in use** (Repository, Service, Action, FormRequest, `selectors.py`... with where they live) and the **pattern libraries/tools** the project has; read one request end to end in the reference module and the real import directions. The source's architecture is the spec.
- Each job uses the project's existing pattern (queries, rules, validation, side effects, wiring). A new pattern, layer or library is justified only by a named problem in this change that the source has no answer for; never Clean Architecture, Repository, Builder or a DI container "because it is best practice". When a pattern's signal is present (repeated data access, interchangeable providers, many optional constructor parts...), apply it as code-style's `references/patterns.md` describes.
- Keep the boundaries the source keeps: no imports against its layer direction, features talk through public modules, no cycles.

## Changing existing code (CHG-001..006)

On a complex or long-lived system, judge each edit by risk: a small fix in well-tested code is made in place; complex calculation (price, fee, billing, schedule), many callers, weak tests or long-stable code means a separate new unit (sprout, wrap, new handler, versioned calculator chosen by effective date/flag) connected at one point, with characterization tests on the old path. Plan the files you will touch, keep contracts compatible, never edit a migration that may have run, and leave protected paths alone without the user's approval. Existing code is the baseline for unchanged behavior; specs support the comparison but do not silently override it.

## Structure (CODE-001..010)

- Length is a review signal (~60 lines), not a hard limit; guard clauses instead of deep nesting.
- Errors: catch at the boundary that can handle them, keep the cause, map to domain/system errors; never swallow, never "fix" by removing validation or returning success.
- Refactor procedure (characterization tests, call sites, small steps, scope control): [refactoring-workflow.md](refactoring-workflow.md).

## Comments and docs (DOC-001..006)

- Explain **why**, invariants, non-obvious decisions and the contract: inputs/constraints, output, errors, side effects. Never narrate what the line obviously does.
- DOC-001 covers additions inside existing files too. Documenting existing code happens only on the user's explicit request, within the requested scope, via code-documentation if available.
- DOC-005: use block or line comments as the repository does; Python uses `#` or docstrings, Go generally uses `//`. Only enforce a style when the project requests it through `[code].multiline_comment_style`. Templates are examples: [comment-templates.md](comment-templates.md).

## Check it

`DS check-code` reports naming, comment style, docstring, exception, resource and security signals, and literals that repeat an existing enum/constant (`GEN-HARDCODED-DOMAIN-VALUE`). Treat findings as review signals. Project tuning lives in `.devskills.toml`: `[code] multiline_comment_style = "block" | "line" | "off"`, `max_function_lines`, `fail_on`.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| New `ApiClient`/`AppError` next to the project's own | Use and extend the existing one (CTX-009) |
| `if order.status == "pending"` while `OrderStatus` exists | `OrderStatus.PENDING`; new values go into the enum (CODE-011) |
| Same status list re-typed in backend and frontend | One source: API schema `enum` + generated types, or one constants module |
| `BaseRepository<T>` / interface / factory added for one use | Use the project's existing pattern; inline layers that only forward (DES-007) |
| Second HTTP client, date or state library | Use the one in the manifest; new dependency only with DES-008 checklist |
| New pricing rule written into the 1,400-line calculator | Separate `PricingV2` + one selector by effective date; old path frozen with golden-master tests (CHG-002) |
| `/* ... */` block in a Python file | `#` lines, or a docstring at the top of the function |
| Comment repeats the code | Explain the business reason or constraint instead |
| `except Exception: pass` | Handle, log with context, or re-raise |
| `float` for money | Decimal or integer minor units + currency |
| One 300-line handler | Validate, authorize, use case, persist, map response, as separate functions |
