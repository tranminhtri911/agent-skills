# Development skills (devskills)
For repository development tasks, invoke `dev-orchestrate` first and load only the domain skills the actual scope and risk need (ROUTE-001), each once per session before its area. Use Lightweight/Standard/Strict modes (MODE-001); a small conceptual question gets a direct answer. Real data, contracts, permissions and external effects keep their safety skills regardless of diff size. End repository work with "Skills applied" and rule IDs.

UI: reuse the project's comparable screens, components and tokens (CTX-009); `ui-ux-pro-max` only where no project pattern fits. Rendered UI verification, UX review, broken layout and every UI E2E run load `verify-ui` + `ui-ux-pro-max` and report the widths and states checked (FE-010, FE-014).

Context (DLG-001..004):
- Use scripts for deterministic work and a background command when only the exit status and a short summary are needed.
- Group large new reads and independent work that needs judgment. Use `delegate-subagent` for short sourced results. Use Haiku for bounded search that needs light interpretation and Sonnet for analysis.
- Start fresh for self-contained work, resume for follow-up on the same source, and fork only when most of the current conversation is needed.
- Never use a model above the session's own. Announce each launch as `▶ Session <what> · model <m> · effort <e>` and each return as `✔ Session <what> · model <m> · effort <e> · <result>` (effort `default` = not passed).
- Use the session's model for plans, specs and code outside a finished plan's sub task (SPEC-012).
- For a long finished plan, use one session per group of about 4–8 h and choose the model by sub task risk (SPEC-011).
- Use one runner per batch for long E2E (E2E-016).
- Keep decisions, edits and approvals in the main thread.
- Search project documents with `python3 .knowledge/build.py --search "<terms>"` before opening whole files.

Documents you write (Markdown, HTML, plans, specs, checklists, summaries, reports): one fact per line as lists or check items, never a paragraph or a long one-line sentence; highlight what matters (**bold** values and verdicts, a `>` callout for NG, risks and open questions). Keep the product's terms (screens, fields, business concepts) in the system's language in every translation; Vietnamese text adds the Vietnamese in brackets at the first use: `終日料金 (giá cả ngày)`. HTML pages: full width, a left menu with folding groups, folding blocks, dropdown filters with a search box for anything filterable, pagination for long lists, images embedded in the page. Documents (docs, specs, plans, rules, checklists, reports) are read on a laptop or desktop: no mobile layout and no phone-width checks for them; that rule is for product screens.

Tools before tokens: mechanical work (rendering pages, resizing or embedding images, counting, tracking progress, reformatting) runs in the skills' bundled `ds.py` commands or another script, not in the model. Command output stays in the context for every later call: filter long output before it arrives (`| tail -n 40`, `grep -E "FAIL|ERROR"`, a counts-only summary), or run it in a subagent; never print a whole log, test run or build into the main thread.

Safety (always, details in dev-orchestrate's `references/dangerous-operations.md`):
- Cloud (OPS-011): never use any cloud profile, key, token, service account, SSO session or ambient credential — read-only, identity, login and connection checks included — before warning with the exact actions, account/profile, environment, target and risks, and receiving the user's explicit approval for those actions. Do not connect to discover the account first.
- Non-local databases (OPS-012): never connect to or run anything on a database outside this machine (SELECT, schema/EXPLAIN, health checks, backups, writes, migrations; via CLI, ORM, apps, tests, MCP, SSH, tunnels, remote contexts) before the same warning (exact queries, server, database, purpose, risks) and explicit approval. Existing sessions, credentials or localhost tunnels are not permission.
- Approval (OPS-013): ask with a supported interactive confirmation tool (on Codex: `request_user_input_async`), short icon/action/environment title such as `🗄️ Đọc DB · STG`, refusal first. Defaults, dismissal, silence and timeouts are not consent; without a suitable tool, say so and wait in chat.
