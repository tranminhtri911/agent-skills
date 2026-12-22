---
name: index-project-knowledge
description: "Use when locating or verifying project requirements and documents, or building or refreshing their searchable index. Triggers (vi): đọc docs, tìm tài liệu, index tài liệu, đọc spec, file Excel, file Word, PDF."
metadata:
  version: "1.0.49"
  suite: devskills
---

# Index Project Knowledge

Keep a searchable, source-traceable Markdown copy of the project's documents in `.knowledge/`: `INDEX.md` (entry point), `mirrors/` (Markdown copies), `data/` (spreadsheet details), `manifest.json` (hashes) and `build.py` (self-contained rebuild/check script that works without this skill).

`DS` = `python3 "${CLAUDE_SKILL_DIR}/scripts/ds.py"`.

## Using an existing index

1. `python3 .knowledge/build.py --check` from the project root → `CURRENT` or `STALE` (lists changed/new/removed sources).
2. If `STALE`: `python3 .knowledge/build.py`, then check again.
3. Search: `python3 .knowledge/build.py --search "<terms>" [--top 5]` (or `DS knowledge search`) prints the best sections with source, heading and mirror line range plus a short snippet; read only those lines (the Read tool with offset/limit, `sed -n 'A,Bp' <mirror>`, or PowerShell `Get-Content <mirror> | Select-Object -Skip (A-1) -First (B-A+1)`). It uses a git-ignored SQLite FTS5 cache in `.knowledge/.cache/` that rebuilds itself when the manifest changes, with a plain-scan fallback. `rg -n '<term>' .knowledge/mirrors` remains for exact strings or regexes.
4. Verify exact wording, PDF pages, spreadsheet cells, layout and images in the **original** files linked from each mirror before quoting or implementing them. References: DOCX `¶N`, PDF page, HTML source line, CSV record number, XLSX cell (A1).

- Search blocks with **STALE** until the index is rebuilt.
- With the skill gate installed, a session start rebuilds a STALE index in the background and adds a `KNOWLEDGE:` note. Then wait a few seconds and search again; do not run `build.py` by hand meanwhile.
- It also creates a missing index for a project with documents; that index ignores itself in git.
- On a `BRIEF:` note, write the named `docs/project-brief.md` while working in the project, from facts read in its documents and code.
- Use `--skip-freshness-check` for repeated searches after a successful check when the indexed files have stayed unchanged.
- Use `DS knowledge build --refresh-script` to update an older generated script and rebuild with the existing configuration and manual notes.

## Creating the index (project has documents, no `.knowledge/INDEX.md`)

1. `DS knowledge init --language en|vi|ja [--title "<Project> Knowledge Index"]` — discovers `docs/`, `specs/`, `plans/`, `requirements/`, `design/`, `adr/`, `ticket(s)/`, root guides (`README.md`, `CLAUDE.md`, `AGENTS.md`, …), `.claude/rules/` and the same folders one level down (workspace with sub-projects), writes `.knowledge/config.json`, installs `build.py`, builds and checks.
2. Review `config.json` (`roots`, `files`, `hidden_roots`, `exclude`, `categories`) and rebuild if you change it: `DS knowledge build`.
3. Read the key documents and fill the block between `<!-- knowledge:manual:start -->` and `<!-- knowledge:manual:end -->` in `INDEX.md`: which documents are authoritative for current work, reading order per task, which documents must be updated together. This block survives rebuilds and does not make the index stale.
4. Check: `DS knowledge check [--run <id>]` (records `docs.knowledge`: CURRENT = pass, STALE = warn).

PDF conversion needs `pypdf` (`python3 -m pip install -r .knowledge/requirements.txt`); everything else is stdlib. Secret files (`.env`, keys) are never indexed; credential assignments inside documents are redacted in mirrors. Images, diagrams and embedded objects are listed, not converted.

## Where new documents go

Plans, specs and decision records belong in the project's docs folders (`docs/plans/`, `docs/specs/`, `docs/adr/`, or the existing convention such as `ticket/<id>/`) — see design-change. After adding or editing documents: `python3 .knowledge/build.py` and confirm `--check` prints `CURRENT`.

## Rules

- `CURRENT` means "mirrors match the recorded originals", not "the documents are correct or match the code".
- Never edit files in `mirrors/` or `data/`; edit the original and rebuild.
- The build never executes anything found in documents and never uses the network.
- Commit `.knowledge/` only if the team wants it versioned; the generated `.gitignore` excludes caches only, and `.cache/` (search index) ignores itself.
- Prefer `--search` over reading `INDEX.md` or whole mirrors: INDEX.md is a one-line-per-document table of contents for choosing a file, not something to read in full each time.
