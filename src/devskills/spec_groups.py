"""Prepare dependency-ordered session groups and short briefs from a built task plan."""

from __future__ import annotations

import argparse
import json
import stat
from pathlib import Path, PurePosixPath
from typing import Any

from devskills.evidence import split_sections, task_dir_for
from devskills.models import UsageError, severity_rank
from devskills.spec import (
    PLAN_HTML,
    SPEC_GATE_SEVERITY,
    SUB_TASKS_DIR,
    SUBTASK_RISKS,
    SUBTASK_SECTIONS,
    _load_sources,
    _repo_and_root,
    _subtask_order,
    collect_findings,
    subtask_file_name,
)

VERIFY_PREVIEW_CHARS = 800


def _related(left: set[str], right: set[str]) -> bool:
    if left & right:
        return True
    left_dirs = {PurePosixPath(file).parent for file in left if "/" in file}
    right_dirs = {PurePosixPath(file).parent for file in right if "/" in file}
    return bool(left_dirs & right_dirs)


def _ready_metadata(task: dict[str, Any]) -> bool:
    return "risk" in task and bool(task.get("files"))


def _runs_alone(task: dict[str, Any]) -> bool:
    return not _ready_metadata(task) or task["risk"] in ("R2", "R3") or task["estimate_hours"] >= 4


def _combinable(group: list[dict[str, Any]], task: dict[str, Any]) -> bool:
    if _runs_alone(task) or _runs_alone(group[0]):
        return False
    if sum(member["estimate_hours"] for member in group) + task["estimate_hours"] > 8:
        return False
    return _related({path.casefold() for member in group for path in member["files"]},
                    {path.casefold() for path in task["files"]})


def _verify_preview(task_file: Path) -> dict[str, str]:
    if not task_file.is_file():
        raise UsageError(f"{task_file} is missing. Build a complete plan before preparing groups.")
    for heading, body in split_sections(task_file.read_text(encoding="utf-8")):
        if heading.lower().startswith(SUBTASK_SECTIONS["verify"]):
            if len(body) <= VERIFY_PREVIEW_CHARS:
                return {"section": heading, "text": body}
            return {"section": heading, "note": "Open this section in the task file for all steps."}
    raise UsageError(f"{task_file} has no Verify section. Build a complete plan before preparing groups.")


def _brief(task_dir: Path, tasks: list[dict[str, Any]], use_agents: bool, decisions: str | None) -> dict[str, Any]:
    ready = all(_ready_metadata(task) for task in tasks)
    risk = max((task["risk"] for task in tasks), key=SUBTASK_RISKS.index) if ready else None
    model = {"R0": "haiku", "R1": "sonnet"}.get(risk, "main") if use_agents else "main"
    task_files = {task["id"]: task_dir / SUB_TASKS_DIR / subtask_file_name(task) for task in tasks}
    return {
        "tasks": [task["id"] for task in tasks],
        "hours": sum(task["estimate_hours"] for task in tasks),
        "risk": risk,
        "runner": "main" if not use_agents or not ready else "fresh",
        "model": model,
        "effort": "high" if model == "haiku" else "default",
        "needs_scope_review": not ready,
        "files": sorted({file for task in tasks for file in task.get("files", [])}),
        "task_files": [str(path) for path in task_files.values()],
        "verify_steps": {task: _verify_preview(path) for task, path in task_files.items()},
        "plan": str(task_dir / PLAN_HTML),
        "plan_sections": ["Changes", "Impact"],
        "decisions_file": decisions,
        "verify": (
            "Run each new unit test before writing the code and keep the failing test name and line (the red step); "
            "say `no red step` and why when a test passed at once. Then run Unit test and Verify in each task file. "
            "Return changed files, the red step, results, deviations and open questions."
        ),
    }


def _write_target_keys(repo_root: Path, file: str) -> set[str | tuple[int, int]]:
    """Identify aliases of existing files and paths for files that will be created later."""
    try:
        target = (repo_root / file).resolve()
        if not target.is_relative_to(repo_root):
            raise UsageError(f"write target resolves outside the repository: {file}")
        keys: set[str | tuple[int, int]] = {target.as_posix().casefold()}
        try:
            info = target.stat()
        except FileNotFoundError:
            return keys
        if not stat.S_ISREG(info.st_mode):
            raise UsageError(f"write target must be a file: {file}")
        if info.st_ino:
            keys.add((info.st_dev, info.st_ino))
        return keys
    except (OSError, RuntimeError) as error:
        raise UsageError(f"cannot resolve write target {file}: {error}") from error


def _waves(
    groups: list[dict[str, Any]], dependencies: dict[str, list[str]], repo_root: Path,
) -> list[list[dict[str, Any]]]:
    """Group only ready sessions with disjoint files, up to three per wave."""
    finished: set[str] = set()
    waves = []
    remaining = list(groups)
    declared_files = {file for group in groups for file in group["files"]}
    target_keys = {file: _write_target_keys(repo_root, file) for file in sorted(declared_files)}
    while remaining:
        wave = []
        files: set[str | tuple[int, int]] = set()
        for group in remaining:
            members = set(group["tasks"])
            external = {dependency for task in members for dependency in dependencies[task]} - members
            if not external <= finished:
                continue
            if group["needs_scope_review"]:
                if not wave:
                    wave.append(group)
                break
            current_files = set().union(*(target_keys[file] for file in group["files"]))
            if not files & current_files:
                wave.append(group)
                files.update(current_files)
            if len(wave) == 3:
                break
        if not wave:
            raise UsageError("session groups have unsatisfied dependencies")
        waves.append(wave)
        for group in wave:
            finished.update(group["tasks"])
            remaining.remove(group)
    return waves


def cmd_groups(args: argparse.Namespace) -> int:
    """Print a preview from the built plan. The main thread owns runner launches and verification."""
    repo_root, root = _repo_and_root(args)
    task_dir = task_dir_for(root, args.task)
    plan, checklist = _load_sources(task_dir)
    findings = collect_findings(task_dir, plan, checklist)
    threshold = severity_rank(SPEC_GATE_SEVERITY)
    blockers = [finding.message for finding in findings if severity_rank(finding.severity) >= threshold]
    if blockers:
        raise UsageError("fix spec build errors before preparing session groups:\n  " + "\n  ".join(blockers))
    tasks = {task["id"]: task for task in plan["subtasks"]}
    done = {key for key, task in tasks.items() if task.get("status") == "done"}
    open_tasks = [tasks[key] for key in _subtask_order(plan["subtasks"]) if key not in done]
    use_agents = not args.main_only and (
        len(open_tasks) >= 4 or sum(task["estimate_hours"] for task in open_tasks) > 8
    )
    groups: list[list[dict[str, Any]]] = []
    if open_tasks and not use_agents:
        groups.append(open_tasks)
    elif use_agents:
        for task in open_tasks:
            if groups and _combinable(groups[-1], task):
                groups[-1].append(task)
            else:
                groups.append([task])
    decisions = str(Path(args.decisions).resolve()) if args.decisions else None
    briefs = [_brief(task_dir, group, use_agents, decisions) for group in groups]
    dependencies = {task["id"]: [key for key in task.get("depends_on", []) if key not in done]
                    for task in open_tasks}
    waves = _waves(briefs, dependencies, repo_root.resolve())
    print(json.dumps({"task": args.task, "waves": waves}, ensure_ascii=False, indent=2))
    return 0
