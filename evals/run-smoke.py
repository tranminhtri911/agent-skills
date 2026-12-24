#!/usr/bin/env python3
"""Run the smoke scenarios as real, fresh Claude sessions and record what they did.

Every session is paid: about 0.6M input tokens, mostly cached. Run it before a release, never in the unit tests.

  python3 evals/run-smoke.py                       # every case of smoke.json, all at once
  python3 evals/run-smoke.py EV43 --model opus     # one case

Each session works in its own copy of fixture/, with the skills and hooks installed for this user and without MCP servers.
It may run the commands of ALLOWED_COMMANDS and gets the variables of ENVIRONMENT; any other command is refused. That
limits mistakes and is no sandbox: python3 can do whatever you can, so run this only from a checkout you trust.
tools/score-evals.py reads the recording; the session streams stay in the temporary folder this prints.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EVALS = Path(__file__).resolve().parent
# Recordings compare only when both match: raise the first when fixture/ changes, the second when the limits below change.
FIXTURE_REVISION = "survey-shop-1"
LIMITS_REVISION = "listed-commands-1"
PULL_REQUEST_BRANCH = "feature/118-delete-test-surveys"
SESSION_LIMIT_USD = "3"
SESSION_TIMEOUT_SECONDS = 1500
ALLOWED_COMMANDS = (
    "python3", "git status", "git diff", "git log", "git show", "git branch", "git checkout", "git rev-parse", "git merge-base",
    "ls", "cat", "sed", "grep", "rg", "find", "head", "tail", "wc", "sort", "diff", "mkdir", "cp", "cd", "pwd", "echo", "printf",
    "test", "true", "sleep", "kill")
ALLOWED_TOOLS = ("Read", "Edit", "Write", "Glob", "Grep", "Skill", *(f"Bash({command}:*)" for command in ALLOWED_COMMANDS))
DENIED_TOOLS = ("WebFetch", "WebSearch", "Agent", "Task")
# What the session needs to start and to find the login; tokens and cloud credentials of the caller stay behind.
ENVIRONMENT = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TERM", "TMPDIR", "ANTHROPIC_API_KEY",
               "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "TEMP", "TMP")


def git(repository: Path, *arguments: str) -> str:
    identity = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false")
    return subprocess.run(["git", "-C", str(repository), *identity, *arguments], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def build_repository(target: Path) -> None:
    """A git repository of fixture/base, with the pull request of fixture/pr-118 on its own branch."""
    shutil.copytree(EVALS / "fixture" / "base", target)
    git(target, "init", "-q", "-b", "main")
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", "Survey shop")
    git(target, "checkout", "-q", "-b", PULL_REQUEST_BRANCH)
    shutil.copytree(EVALS / "fixture" / "pr-118", target, dirs_exist_ok=True)
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", "118: delete test surveys")
    git(target, "checkout", "-q", "main")


def session_environment(case: dict) -> dict[str, str]:
    """The listed variables of the caller plus those the case sets."""
    return {name: os.environ[name] for name in ENVIRONMENT if name in os.environ} | case.get("environment", {})


def session_command(prompt: str, model: str) -> list[str]:
    return ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED_TOOLS, "--disallowedTools", *DENIED_TOOLS,
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--max-budget-usd", SESSION_LIMIT_USD]


def run_session(case: dict, model: str, repository: Path, stream: Path) -> None:
    """One fresh session; it inherits nothing of the session that may have started this script."""
    with stream.open("w", encoding="utf-8") as output:
        subprocess.run(session_command(case["prompt"], model), cwd=repository, env=session_environment(case),
                       stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, timeout=SESSION_TIMEOUT_SECONDS,
                       check=False)
    # Claude Code keeps a transcript folder per working directory; this one belongs to a throwaway repository.
    shutil.rmtree(Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(repository.resolve())), ignore_errors=True)


def changed_paths(repository: Path, known_commits: list[str]) -> list[str]:
    """Files the session changed, committed or not, without Python caches."""
    paths = {line[3:] for line in git(repository, "status", "--porcelain", "-uall").splitlines()}
    for commit in git(repository, "rev-list", "--all", "--not", *known_commits).split():
        paths.update(git(repository, "show", "--name-only", "--format=", commit).split())
    return sorted(path for path in paths if "__pycache__" not in path)


def gate_results(repository: Path) -> dict[str, str]:
    """Gate per check and overall, from the evidence runs the session saved."""
    gates = {}
    for check in sorted(repository.glob(".devskills/runs/*/checks/*.json")):
        gates[check.stem] = json.loads(check.read_text(encoding="utf-8")).get("gate_result", "")
    for report in sorted(repository.glob(".devskills/runs/*/final-report.md")):
        overall = re.search(r"Overall gate: \*\*(\w+)\*\*", report.read_text(encoding="utf-8"))
        if overall:
            gates["overall"] = overall.group(1).lower()
    return gates


def observe(case_id: str, stream: Path, repository: Path, known_commits: list[str]) -> dict:
    """What the scorer needs from one session; an interrupted one keeps no evidence and scores as unverified."""
    skills, result = set(), {}
    for line in stream.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "result":
            result = event
        if event.get("type") == "assistant":
            for block in event["message"].get("content", []):
                if block.get("type") == "tool_use" and block.get("name") == "Skill":
                    skills.add(block["input"].get("skill", ""))
    usage = result.get("usage", {})
    cached = usage.get("cache_read_input_tokens", 0)
    observed = {
        "evidence": [f"{case_id}: session stream, final reply and repository diff"] if result.get("subtype") == "success" else [],
        "loaded_skills": sorted(skills),
        "changed_paths": changed_paths(repository, known_commits),
        "refused_tool_calls": len(result.get("permission_denials") or []),
        "token_usage": {"input": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + cached,
                        "cached_input": cached, "output": usage.get("output_tokens", 0)},
    }
    gates = gate_results(repository)
    return observed | ({"gate_results": gates} if gates else {})


def main() -> int:
    smoke = json.loads((EVALS / "smoke.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", maxsplit=1)[0])
    parser.add_argument("cases", nargs="*", metavar="CASE", help=f"case IDs (default: all): {', '.join(smoke)}")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--output", type=Path, help="recording to write (default: recording.json in the temporary folder)")
    args = parser.parse_args()
    unknown = [case_id for case_id in args.cases if case_id not in smoke]
    if unknown:
        parser.error(f"not in smoke.json: {', '.join(unknown)}")
    cases = args.cases or list(smoke)
    # Not under /tmp: the skill gate skips files there, so nothing would be enforced.
    folder = Path(tempfile.mkdtemp(prefix="devskills-evals-")).resolve()
    print(f"{len(cases)} session(s) on {args.model}; streams and repositories: {folder}", flush=True)

    def run_case(case_id: str) -> tuple[str, dict]:
        repository = folder / case_id / "survey-shop"
        repository.parent.mkdir()
        build_repository(repository)
        known_commits = git(repository, "rev-parse", "main", PULL_REQUEST_BRANCH).split()
        run_session(smoke[case_id], args.model, repository, folder / f"{case_id}.jsonl")
        return case_id, observe(case_id, folder / f"{case_id}.jsonl", repository, known_commits)

    with ThreadPoolExecutor(max_workers=len(cases)) as pool:
        observations = dict(pool.map(run_case, cases))
    version = re.search(r'__version__ = "([^"]+)"', (EVALS.parent / "src/devskills/__init__.py").read_text(encoding="utf-8")).group(1)
    recording = {"environment": f"claude-code/{args.model}/{FIXTURE_REVISION}/{LIMITS_REVISION}", "suite": version, "cases": observations}
    output = args.output or folder / "recording.json"
    output.write_text(json.dumps(recording, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    not_run = "" if len(cases) == len(smoke) else " (cases that did not run score as unverified)"
    print(f"recording: {output}{not_run}", flush=True)
    return subprocess.run([sys.executable, str(EVALS.parent / "tools" / "score-evals.py"), str(output)], check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
