"""Closeout (CLOSE-001): list what finished tasks left behind and delete only what the user picks.

Candidates, all untracked by git and all rebuildable, superseded or old:
- older versions of any family with two or more versions (evidence runs, check logs,
  `name-<stamp>.ext`, `name_v2.ext`); the newest `--keep` stay;
- task artifacts not modified for `--older-than-days` days (runs, logs, E2E task folders);
- regenerable caches (`__pycache__`, `.pytest_cache`, ...).

Without `--delete` nothing is removed. The JSON output carries a ready dialog and a checklist of
every path with its size, grouped by category, largest first. Git-tracked files, symlinks and
anything outside the repository or the explicit `--path` roots are never candidates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from devskills.evidence import evidence_root
from devskills.fsutil import is_within, resolve_repo_root, run_git
from devskills.models import UsageError

STATE_DIR_NAME = ".devskills"
DELETE_ALL = "all"
SECONDS_PER_DAY = 86400
DIALOG_TITLE = "🧹 Dọn dẹp · local"
KEEP_ALL_LABEL = "Keep everything"
# AskUserQuestion shows at most 4 options: "keep everything" plus 3 categories; smaller ones are merged.
DIALOG_CATEGORY_OPTIONS = 3
DIALOG_PATHS_PER_OPTION = 5

# What each heading cleans and why; shown in the checklist and in the approval dialog (OPS-013).
CATEGORIES: dict[str, dict[str, str]] = {
    "old_runs": {
        "title": "Old evidence runs",
        "what": "`.devskills/runs/<id>/` folders of earlier tasks (run.json, checks, screenshots, reports).",
        "why": "Each run is a full copy of one task's evidence; long and large tasks make many. "
               "Only the newest describes the work just finished.",
    },
    "old_logs": {
        "title": "Old check logs",
        "what": "`.devskills/logs/<check>-<stamp>/` folders written by run-tests without a run.",
        "why": "Build and test output is large and only the latest log of each check explains the current result.",
    },
    "old_versions": {
        "title": "Older versions of the same file",
        "what": "Untracked files or folders such as `shot-20260101-120000.png` or `plan_v2.html` "
                "when a newer version of the same name exists.",
        "why": "Two or more versions of one thing: the newest is the one in use or under review, "
               "the older copies only take disk.",
    },
    "stale": {
        "title": "Task artifacts not touched for days",
        "what": "Evidence runs, check logs and E2E task folders with no change for the configured number of days.",
        "why": "Finished work that nobody opened since; its result is already in the report, the commit or the PR.",
    },
    "cache": {
        "title": "Regenerable caches",
        "what": "`__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache` folders that are not tracked by git.",
        "why": "The tools rebuild them on the next run, so deleting them costs only a slower first run. "
               "Shared caches such as `node_modules` or the package manager cache are never touched.",
    },
}

_CACHE_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
_SKIPPED_DIR_NAMES = frozenset({".git", "node_modules", ".venv", "venv"})
_STATE_UNIT_DIR_NAMES = ("runs", "logs")
# Run ids from `run start`, then `name-<YYYYmmdd-HHMMSS>.ext`, then `name_v<N>.ext`.
_RUN_ID = re.compile(r"(?P<base>)(?P<stamp>\d{8}-\d{6}-[0-9a-f]{4})(?P<ext>)")
_STAMPED = re.compile(r"(?P<base>.+?)[-_.](?P<stamp>\d{8}[-_]?\d{6})(?P<ext>(\.[A-Za-z0-9]+)*)")
_NUMBERED = re.compile(r"(?P<base>.+?)[-_.]v(?P<stamp>\d+)(?P<ext>(\.[A-Za-z0-9]+)*)")
_VERSION_PATTERNS = (_RUN_ID, _STAMPED, _NUMBERED)
_BYTES_PER_UNIT = 1024


@dataclass
class Candidate:
    """One path closeout proposes to delete."""

    id: str
    category: str
    path: str
    size_bytes: int
    kept: str | None = None
    idle_days: int | None = None


def format_size(size_bytes: int) -> str:
    size = float(size_bytes)
    for unit in ("B", "KB", "MB"):
        if size < _BYTES_PER_UNIT:
            return f"{size:.0f} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= _BYTES_PER_UNIT
    return f"{size:.1f} GB"


def size_and_last_change(path: Path) -> tuple[int, float]:
    """Total bytes and newest modification time of a file or folder; links are never followed."""
    try:
        own = path.lstat()
    except OSError:
        return 0, 0.0
    if path.is_symlink() or not path.is_dir():
        return own.st_size, own.st_mtime
    total, newest = 0, own.st_mtime
    for current, _, files in os.walk(path):
        for name in files:
            try:
                info = (Path(current) / name).lstat()
            except OSError:
                continue
            total += info.st_size
            newest = max(newest, info.st_mtime)
    return total, newest


def tracked_with_parents(root: Path) -> set[str]:
    """Every git-tracked file plus all its parent folders, as repo-relative posix paths."""
    listing = run_git(root, ["ls-files"])
    tracked: set[str] = set()
    for line in (listing or "").splitlines():
        parts = line.split("/")
        for depth in range(1, len(parts) + 1):
            tracked.add("/".join(parts[:depth]))
    return tracked


def is_tracked(path: Path, root: Path, tracked: set[str]) -> bool:
    try:
        return path.relative_to(root).as_posix() in tracked
    except ValueError:
        return False  # Outside the repository: git knows nothing about it.


def _split_version(name: str) -> tuple[re.Pattern[str], str, str, str] | None:
    """`(pattern, family base, extension, version text)` for a versioned name, else None."""
    for pattern in _VERSION_PATTERNS:
        match = pattern.fullmatch(name)
        if match is not None:
            return pattern, match.group("base"), match.group("ext"), match.group("stamp")
    return None


def _version_value(pattern: re.Pattern[str], version_text: str | None) -> tuple[int, str]:
    """Sortable value of the date or number in a name; the plain name (no version) sorts first.

    Dates compare as digits (`20260101-120000` and `20260101_120000` are equal); `_v10` sorts after `_v9`.
    """
    if version_text is None:
        return -1, ""
    if pattern is _NUMBERED:
        return int(version_text), ""
    return 0, re.sub(r"[-_]", "", version_text)


def _modified_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def older_versions(directory: Path, names: list[str], keep: int) -> list[tuple[Path, Path]]:
    """`(older entry, newest kept entry)` pairs for each family in `directory` with more than `keep` versions.

    A family is every name of one kind (run id, date stamp, `_vN`) with the same base and extension,
    plus the plain `base.ext` when it exists. Newest = the latest date or highest number in the name;
    the plain name counts as the oldest; modification time only breaks ties.
    """
    families: dict[tuple[re.Pattern[str], str, str], list[tuple[str | None, Path]]] = {}
    for name in names:
        split = _split_version(name)
        if split is None or (directory / name).is_symlink():
            continue
        pattern, base, extension, version_text = split
        families.setdefault((pattern, base, extension), []).append((version_text, directory / name))
    pairs: list[tuple[Path, Path]] = []
    for (pattern, base, extension), members in families.items():
        unversioned = directory / f"{base}{extension}"
        if base and unversioned.exists() and not unversioned.is_symlink():
            members.append((None, unversioned))
        if len(members) <= keep:
            continue
        members.sort(key=lambda member: (_version_value(pattern, member[0]), _modified_ns(member[1]), member[1].name))
        newest = members[-1][1]
        pairs.extend((older, newest) for _, older in members[:-keep])
    return pairs


def _is_state_unit_dir(directory: Path) -> bool:
    """`.devskills/runs` and `.devskills/logs` hold folders judged as one unit each; closeout never looks inside."""
    return directory.parent.name == STATE_DIR_NAME and directory.name in _STATE_UNIT_DIR_NAMES


def _version_category(directory: Path) -> str:
    if _is_state_unit_dir(directory):
        return f"old_{directory.name}"
    return "old_versions"


def version_candidates(scan_root: Path, keep: int) -> list[tuple[str, Path, Path | None]]:
    found: list[tuple[str, Path, Path | None]] = []
    for current, dirnames, filenames in os.walk(scan_root):
        directory = Path(current)
        dirnames[:] = [name for name in dirnames if name not in _SKIPPED_DIR_NAMES]
        pairs = older_versions(directory, [*dirnames, *filenames], keep)
        found.extend((_version_category(directory), older, newest) for older, newest in pairs)
        if _is_state_unit_dir(directory):
            dirnames[:] = []
            continue
        proposed = {older.name for older, _ in pairs}
        dirnames[:] = [name for name in dirnames if name not in proposed]
    return found


def stale_units(root: Path, artifact_roots: list[Path]) -> list[Path]:
    """Whole units judged by age: generated runs, check logs, and each child of an evidence or `--path` root.

    Hand-named runs (a kept baseline) never match the run-id pattern, so age alone never proposes them.
    """
    state_dir = root / STATE_DIR_NAME
    units: list[Path] = []
    for unit_dir_name in _STATE_UNIT_DIR_NAMES:
        unit_dir = state_dir / unit_dir_name
        if unit_dir.is_dir():
            units.extend(entry for entry in unit_dir.iterdir() if _split_version(entry.name) is not None)
    for artifact_root in artifact_roots:
        if artifact_root.is_dir():
            units.extend(artifact_root.iterdir())
    return [unit for unit in units if not unit.is_symlink()]


def cache_candidates(root: Path) -> list[Path]:
    found: list[Path] = []
    for current, dirnames, _ in os.walk(root):
        caches = [name for name in dirnames if name in _CACHE_DIR_NAMES]
        found.extend(Path(current) / name for name in caches)
        dirnames[:] = [name for name in dirnames if name not in _SKIPPED_DIR_NAMES and name not in caches]
    return found


def _candidate_id(path: Path) -> str:
    """Short id stable across runs for the same path, so a dialog choice maps back to one path."""
    return hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:6]


def artifact_roots_for(root: Path, extra_paths: list[Path]) -> list[Path]:
    """The project's E2E evidence root when it exists, then the explicit `--path` folders."""
    roots = [*extra_paths]
    evidence = evidence_root(root, None)
    if evidence.is_dir() and evidence not in roots:
        roots.insert(0, evidence)
    return roots


def collect_candidates(root: Path, extra_paths: list[Path], keep: int, older_than_days: int,
                       now: float | None = None) -> list[Candidate]:
    """Everything closeout would propose, largest category first; git-tracked paths are dropped.

    A path found by several rules is listed once, under the first: versions, then age, then cache.
    """
    current_time = now if now is not None else time.time()
    cutoff = current_time - older_than_days * SECONDS_PER_DAY
    tracked = tracked_with_parents(root)
    artifact_roots = artifact_roots_for(root, extra_paths)
    raw: list[tuple[str, Path, Path | None]] = []
    for scan_root in [root / STATE_DIR_NAME, *artifact_roots]:
        if scan_root.is_dir():
            raw.extend(version_candidates(scan_root, keep))
    if older_than_days > 0:
        raw.extend(("stale", unit, None) for unit in stale_units(root, artifact_roots))
    raw.extend(("cache", cache, None) for cache in cache_candidates(root))
    seen: set[Path] = set()
    candidates: list[Candidate] = []
    for category, path, newest in raw:
        if path in seen or is_tracked(path, root, tracked):
            continue
        size_bytes, last_change = size_and_last_change(path)
        if category == "stale" and last_change > cutoff:
            continue
        seen.add(path)
        shown = path.relative_to(root).as_posix() if is_within(path, root) else str(path)
        candidates.append(Candidate(id=_candidate_id(path), category=category, path=shown, size_bytes=size_bytes,
                                    kept=newest.name if newest else None,
                                    idle_days=int((current_time - last_change) // SECONDS_PER_DAY)))
    totals = category_totals(candidates)
    candidates.sort(key=lambda candidate: (-totals[candidate.category], candidate.category,
                                           -candidate.size_bytes, candidate.path))
    return candidates


def category_totals(candidates: list[Candidate]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for candidate in candidates:
        totals[candidate.category] = totals.get(candidate.category, 0) + candidate.size_bytes
    return totals


def checklist_line(candidate: Candidate) -> str:
    """`- [ ] 12.0 MB · path (why this one)`: one line per path the user is asked to delete."""
    notes = []
    if candidate.kept:
        notes.append(f"newer kept: {candidate.kept}")
    if candidate.category == "stale" and candidate.idle_days is not None:
        notes.append(f"unchanged {candidate.idle_days} days")
    suffix = f" ({'; '.join(notes)})" if notes else ""
    return f"- [ ] {format_size(candidate.size_bytes)} · {candidate.path}{suffix}"


def _dialog_groups(ordered_categories: list[str]) -> list[list[str]]:
    """One option per category, the smallest merged into the last option so every candidate stays pickable."""
    if len(ordered_categories) <= DIALOG_CATEGORY_OPTIONS:
        return [[category] for category in ordered_categories]
    head = [[category] for category in ordered_categories[:DIALOG_CATEGORY_OPTIONS - 1]]
    return [*head, ordered_categories[DIALOG_CATEGORY_OPTIONS - 1:]]


def build_dialog(candidates: list[Candidate]) -> dict | None:
    """Question for the approval dialog: keep-everything first, then the largest categories with paths and sizes."""
    if not candidates:
        return None
    totals = category_totals(candidates)
    ordered = sorted(totals, key=lambda category: -totals[category])
    options = [{"label": KEEP_ALL_LABEL, "description": "Delete nothing.", "ids": []}]
    for group in _dialog_groups(ordered):
        members = [candidate for candidate in candidates if candidate.category in group]
        size = sum(member.size_bytes for member in members)
        titles = [CATEGORIES[category]["title"] for category in group]
        title = titles[0] if len(titles) == 1 else "Other: " + ", ".join(titles)
        largest = members[0]
        options.append({"label": f"{title} · {format_size(size)}",
                        "description": f"{len(members)} item(s), largest {largest.path} ({format_size(largest.size_bytes)})",
                        "ids": [member.id for member in members]})
    total = format_size(sum(totals.values()))
    # The question field of a dialog renders as one line, and multi-select dialogs have no preview pane:
    # the question stays short and the list goes into the reply right before the dialog (`summary`).
    summary = [f"- Can be freed: **{total}**",
               *(f"- {CATEGORIES[category]['title']}: {format_size(totals[category])}" for category in ordered),
               "- Every path and size: the checklist",
               "- Nothing is deleted without a pick"]
    return {"title": DIALOG_TITLE, "multiSelect": True, "options": options, "summary": summary,
            "question": f"{DIALOG_TITLE}: delete which groups (up to {total})?"}


def delete_candidates(root: Path, artifact_roots: list[Path],
                      selected: list[Candidate]) -> tuple[list[Candidate], list[str]]:
    """Delete the selected candidates; a path that cannot be removed is reported and left for the next closeout."""
    removed: list[Candidate] = []
    failed: list[str] = []
    allowed_roots = [root, *artifact_roots]
    for candidate in selected:
        path = Path(candidate.path)
        if not path.is_absolute():
            path = root / path
        if path.is_symlink() or not any(is_within(path, allowed) for allowed in allowed_roots):
            failed.append(candidate.path)
            continue
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError:
            failed.append(candidate.path)
            continue
        removed.append(candidate)
    return removed, failed


def select_by_id(candidates: list[Candidate], requested: list[str]) -> list[Candidate]:
    if requested == [DELETE_ALL]:
        return candidates
    by_id = {candidate.id: candidate for candidate in candidates}
    unknown = [item for item in requested if item not in by_id]
    if unknown:
        raise UsageError(f"unknown candidate id(s): {', '.join(unknown)}; run closeout without --delete to list them")
    return [by_id[item] for item in requested]


def render_checklist(candidates: list[Candidate], keep: int, older_than_days: int) -> list[str]:
    """Checklist shown before the dialog: every path and size, grouped by category, largest first."""
    totals = category_totals(candidates)
    age_rule = f"unchanged for {older_than_days}+ days" if older_than_days > 0 else "age rule off"
    lines = [(f"closeout: {len(candidates)} item(s), {format_size(sum(totals.values()))} can be freed "
              f"(newest {keep} of each version family stays; stale = {age_rule})")]
    for category in sorted(totals, key=lambda name: -totals[name]):
        text = CATEGORIES[category]
        members = [candidate for candidate in candidates if candidate.category == category]
        lines.append(f"[{category}] {text['title']} — {len(members)} item(s), {format_size(totals[category])}")
        lines.append(f"  cleans: {text['what']}")
        lines.append(f"  why: {text['why']}")
        lines.extend(f"  {checklist_line(member)}  id={member.id}" for member in members)
    if not candidates:
        lines.append("nothing to clean")
    return lines


def run(args: argparse.Namespace) -> int:
    """CLI handler for `closeout`: checklist and dialog by default, delete only the ids given to `--delete`."""
    root = resolve_repo_root(args.repo)
    extra_paths = [Path(item).expanduser().resolve() for item in args.path or []]
    if args.keep < 1:
        raise UsageError("--keep must be at least 1")
    if args.older_than_days < 0:
        raise UsageError("--older-than-days must be 0 (off) or more")
    candidates = collect_candidates(root, extra_paths, args.keep, args.older_than_days)
    removed: list[Candidate] = []
    failed: list[str] = []
    if args.delete:
        selected = select_by_id(candidates, args.delete)
        removed, failed = delete_candidates(root, artifact_roots_for(root, extra_paths), selected)
    if args.json:
        payload = {"categories": CATEGORIES, "totals": category_totals(candidates),
                   "total_bytes": sum(item.size_bytes for item in candidates),
                   "candidates": [asdict(item) for item in candidates],
                   "checklist": [checklist_line(item) for item in candidates],
                   "dialog": None if args.delete else build_dialog(candidates),
                   "removed": [asdict(item) for item in removed], "failed": failed}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    lines = render_checklist(candidates, args.keep, args.older_than_days)
    if args.delete:
        lines.append(f"deleted {len(removed)} path(s), freed {format_size(sum(item.size_bytes for item in removed))}")
        lines.extend(f"could not delete: {path}" for path in failed)
    print("\n".join(lines))
    return 0
