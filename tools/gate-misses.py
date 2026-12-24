#!/usr/bin/env python3
"""Find where the skill gate misroutes the user's own requests, from Claude Code transcripts.

Every prompt the user typed is routed again with the current gate (tools/skill-gate/skill-gate.py) and compared with
what happened in that turn:
  - skipped   the gate still requires a skill that Claude reported as `Skipped skill: <skill>[, <skill>] — <reason>`;
  - blocks    Stop blocks the transcript recorded, and how many the current gate would still raise.
Prompts whose required skills keep being skipped are candidates for a keyword exclusion and a routing test case.
Every skill load and every Stop block costs tokens, so fewer misroutes means a smaller token quota.

Reads transcripts only and writes nothing; prompt excerpts are printed to this terminal.

  python3 tools/gate-misses.py [--since 2026-11-01] [--project case-ms] [--top 15] [--json]
"""
import argparse
import collections
import glob
import importlib.util
import json
import os
import re
import sys
import time

GATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill-gate", "skill-gate.py")
EXCERPT_CHARS = 90
EXAMPLES_PER_SKILL = 3
SKILL_FILE_RE = re.compile(r"/skills/([a-z][a-z-]*)/SKILL\.md$")


def load_gate():
    spec = importlib.util.spec_from_file_location("skill_gate", GATE_PATH)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def record_text(record):
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    return "\n".join(item.get("text", "") for item in content or [] if isinstance(item, dict) and item.get("type") == "text")


class Turn:
    """One user prompt and what Claude did until the next one."""

    def __init__(self, prompt, required, loaded):
        self.prompt, self.required = prompt, required
        self.skipped, self.loaded = set(), loaded  # loaded skills stay valid for the whole session, as in the gate
        self.changed, self.stop_blocks = False, 0


def turns_of(path, gate):
    """The turns of one transcript, routed with the current gate (a follow-up keeps the previous request)."""
    turns, last_required, loaded = [], [], set()
    with_superpowers = gate.superpowers_enabled()
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            try:
                record = json.loads(raw)
            except ValueError:
                continue
            if record.get("isSidechain"):
                continue
            if gate.is_turn_start(record):
                prompt = gate.own_words(record_text(record)).strip()
                if not prompt or prompt.startswith("<"):
                    continue  # slash commands and harness notes are not requests
                route = gate.route_prompt(prompt)
                required = gate.skills_for_request(route, with_superpowers)
                if route["work"] and route["follow_up"]:
                    required = last_required
                elif route["work"] and route["clarification"]:
                    required = gate.dedupe(last_required + required)
                if route["work"]:
                    last_required = required
                turns.append(Turn(prompt, required if route["work"] else [], loaded))
                continue
            if not turns:
                continue
            turn = turns[-1]
            if record.get("type") == "user" and record.get("isMeta"):
                text = record_text(record)
                if "Stop hook feedback" in text and "SKILL GATE" in text:
                    turn.stop_blocks += 1
            if record.get("type") != "assistant":
                continue
            for item in (record.get("message") or {}).get("content") or []:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "text":
                    turn.skipped |= gate.skipped_skills(item.get("text", ""))
                elif item.get("type") == "tool_use":
                    tool_input = item.get("input") or {}
                    skill_file = SKILL_FILE_RE.search(tool_input.get("file_path") or "")
                    if item.get("name") == "Skill":
                        turn.loaded.add(gate.norm(tool_input.get("skill")))
                    elif item.get("name") == "Read" and skill_file:
                        turn.loaded.add(skill_file.group(1))  # the gate also counts a read SKILL.md as loaded
                    elif gate.tool_use_changes_code(item.get("name"), tool_input):
                        turn.changed = True
    return turns


def would_block(turn, gate, code_change_check=True):
    """Skills the current gate would ask for at the end of this turn; without the code-change check as before 1.0.31."""
    valid_skips = turn.skipped - gate.STOP_REQUIRED  # as in the gate, a skip line never excuses a safety skill
    missing = [s for s in turn.required if gate.norm(s) not in turn.loaded and gate.norm(s) not in valid_skips]
    if code_change_check and not turn.changed:
        missing = [s for s in missing if s not in gate.CHANGE_ONLY]
    return missing


def analyse(projects_dir, since, project, gate):
    since_epoch = time.mktime(time.strptime(since, "%Y-%m-%d"))
    skipped, blocking, examples = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    totals = collections.Counter()
    for path in sorted(glob.glob(os.path.join(projects_dir, "*", "*.jsonl"))):
        if os.path.getmtime(path) < since_epoch or (project and project not in os.path.basename(os.path.dirname(path))):
            continue
        totals["transcripts"] += 1
        for turn in turns_of(path, gate):
            totals["prompts"] += 1
            totals["recorded_stop_blocks"] += turn.stop_blocks
            still_blocking = would_block(turn, gate)
            totals["stop_blocks_now"] += bool(still_blocking)
            totals["stop_blocks_without_code_check"] += bool(would_block(turn, gate, code_change_check=False))
            if turn.stop_blocks:
                totals["blocked_turns"] += 1
                totals["blocked_turns_still_blocked"] += bool(still_blocking)
            blocking.update(still_blocking)
            for skill in [s for s in turn.required if gate.norm(s) in turn.skipped]:
                skipped[skill] += 1
                excerpt = " ".join(turn.prompt.split())[:EXCERPT_CHARS]
                if len(examples[skill]) < EXAMPLES_PER_SKILL and excerpt not in examples[skill]:
                    examples[skill].append(excerpt)
    return {"totals": dict(totals), "skipped": dict(skipped), "blocking": dict(blocking), "examples": dict(examples)}


def print_report(result, top):
    totals = collections.Counter(result["totals"])
    print(f"transcripts {totals['transcripts']}, prompts {totals['prompts']}")
    print(f"Stop blocks recorded in the transcripts: {totals['recorded_stop_blocks']} "
          "(sessions without the gate record none)")
    print(f"Turns that were blocked: {totals['blocked_turns']}; "
          f"the current gate would still block {totals['blocked_turns_still_blocked']} of them")
    print(f"Turns the current routing would block: {totals['stop_blocks_now']} with the code-change check, "
          f"{totals['stop_blocks_without_code_check']} without it")
    print("\nRequired by the current gate but skipped by Claude (keyword or route candidates):")
    for skill, count in collections.Counter(result["skipped"]).most_common(top):
        print(f"  {count:4d}  {skill}")
        for excerpt in result["examples"].get(skill, []):
            print(f"          - {excerpt}")
    print("\nSkills the current gate would still block on:")
    for skill, count in collections.Counter(result["blocking"]).most_common(top):
        print(f"  {count:4d}  {skill}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--since", default=time.strftime("%Y-%m-%d", time.localtime(time.time() - 30 * 86400)),
                        help="first day to read, YYYY-MM-DD (default: 30 days ago)")
    parser.add_argument("--project", help="only transcript folders whose name contains this text")
    parser.add_argument("--projects-dir", default=os.path.join(os.path.expanduser("~"), ".claude", "projects"))
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)
    result = analyse(args.projects_dir, args.since, args.project, load_gate())
    if args.json:
        json.dump(result, sys.stdout, ensure_ascii=False, indent=1)
        print()
    else:
        print_report(result, args.top)
    return 0


if __name__ == "__main__":
    sys.exit(main())
