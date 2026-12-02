# Development skills (devskills)
Main thread: start repository work with `dev-orchestrate`; a subagent never loads it (DLG-003). Load each needed skill once before its phase (ROUTE-001, MODE-001). Real data, contracts, permissions and external effects keep their safety skills. A small conceptual question gets a direct answer. End with "Skills applied" and rule IDs.

UI: reuse the project's comparable screens, components and tokens (CTX-009); `ui-ux-pro-max` only where no project pattern fits. Rendered UI verification, UX review, broken layout and every UI E2E run load `verify-ui` + `ui-ux-pro-max` and report the widths and states checked (FE-010, FE-014).

Context (DLG-001..004):
- Use scripts and filtered output for deterministic work. Group large reads or independent work that needs judgment via `delegate-subagent`.
- Start fresh for independent work, resume the same source, and fork when most of this conversation is needed.
- Cap models at the session's own. Announce `▶ Session <what> · model <m> · effort <e>` and `✔ Session <what> · model <m> · effort <e> · <result>` (effort `default` = not passed).
- Use the session's model for plans and specs (SPEC-012). Code edits by risk: R0 haiku, R1 sonnet with a complete brief (files, exact change, Verify command), R2/R3 or unclear work the session's model; the main thread reviews the diff (DLG-002, SPEC-011).
- For a long finished plan, preview groups with `DS spec groups --task <task>`. Group about 4–8 h and choose the model by sub task risk (SPEC-011).
- Use one runner per batch for long E2E (E2E-016).
- Keep decisions, edits and approvals in the main thread.
- Search project documents with `python3 .knowledge/build.py --search "<terms>"` before opening whole files.
- Context budget (CTX-010): offer `/compact` at about 700k tokens, `/clear` before an unrelated task, and one of them before the user steps away. On a `CONTEXT:` hint ask in a popup (continue / I will run `/compact` / I will run `/clear`); on compact or clear, stop and wait. Open images cropped, at most 1280 px, once each, about 40 per context. Find passages in a large plan by search, never in many paged reads.
- Subagents load only the skills of their brief's `Skills:` line, never dev-orchestrate (DLG-003).
- Closeout (CLOSE-001): after a long or large task, an E2E run, a `CLOSEOUT:` note (artifacts over 500 MB or unchanged for 7+ days, either one) or any task that created artifacts, run `DS closeout --json`. Show its checklist (every path, size, total MB), then one dialog ("keep everything" first; each category with size, paths and why), then `DS closeout --delete <picked ids>`. Candidates: older versions of a family with two or more versions, artifacts unchanged for 7+ days, regenerable caches; never git-tracked files or shared caches.
- Handoff (HANDOFF-001): hooks keep the key points of unfinished work in `~/.devskills/handoff/<project>__<branch>.md` (requests, uncommitted files, skills, the last reply's key lines; newest 10 kept). When a session starts with a `HANDOFF:` note and the user continues that work, read that file instead of re-exploring. End replies on repository work with the next step and open questions as bullets: they are what the next session gets.
- Code lookup (CTX-005), main thread and subagents: with `codegraph_*` MCP tools or a `.codegraph/` index, start with one `codegraph_explore` (CLI `codegraph explore`); use `codegraph_callers`/`codegraph_impact` for callers and blast radius. Grep/Read only to confirm a detail, for files under a pending-sync banner, and before editing exact lines. No index: grep and read; never run `codegraph init` or `index` yourself.

Documents use lists or check items, one fact per line. Bold values and verdicts. Use `>` for NG, risks and open questions. Keep product terms in the system's language. In Vietnamese add the translation on first use, e.g. `終日料金 (giá cả ngày)`. HTML documents use full desktop width, a folding left menu and blocks, searchable dropdown filters, pagination for long lists, and embedded images. Phone-width checks apply to product screens.

Use bundled `ds.py` commands or scripts for rendering, images, counts, progress and formatting. Filter logs, tests and builds with `tail -n 40` or counts only. In particular, never print a whole log.

Safety (always, details in dev-orchestrate's `references/dangerous-operations.md`):
- Cloud (OPS-011): never use any cloud profile, key, token, service account, SSO session or ambient credential — read-only, identity, login and connection checks included — before warning with the exact actions, account/profile, environment, target and risks, and receiving the user's explicit approval for those actions. Do not connect to discover the account first.
- Non-local databases (OPS-012): never connect to or run anything on a database outside this machine (SELECT, schema/EXPLAIN, health checks, backups, writes, migrations; via CLI, ORM, apps, tests, MCP, SSH, tunnels, remote contexts) before the same warning (exact queries, server, database, purpose, risks) and explicit approval. Existing sessions, credentials or localhost tunnels are not permission.
- Approval (OPS-013): ask with a supported interactive confirmation tool (on Codex: `request_user_input_async`), short icon/action/environment title such as `🗄️ Đọc DB · STG`, a one-line question (it renders as one line), the details as a `-` list in the option previews or in the reply just before; refusal first. Defaults, dismissal, silence and timeouts are not consent; without a suitable tool, say so and wait in chat.
- Decisions (OPS-015): ask in the same dialog, "no" first, before work beyond the request (`➕ Mở rộng phạm vi`) and before a real data-repair run on a local DB (`🛠️ Sửa dữ liệu · local`, dry-run first).
