"""tools/gate-misses.py: the user's own prompts, routed again by the current gate, show where it misroutes."""

import contextlib
import importlib.util
import io
import json
import unittest

from tests._support import REPO_ROOT, make_temp_dir, write

spec = importlib.util.spec_from_file_location("gate_misses", REPO_ROOT / "tools" / "gate-misses.py")
gate_misses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate_misses)


def prompt(text):
    return {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}


def assistant(*content):
    return {"type": "assistant", "message": {"content": list(content)}}


def skill(name):
    return {"type": "tool_use", "name": "Skill", "input": {"skill": name}}


def text(value):
    return {"type": "text", "text": value}


STOP_FEEDBACK = {"type": "user", "isMeta": True,
                 "message": {"role": "user", "content": "Stop hook feedback:\nSKILL GATE: this request touches skills"}}


class GateMissesTest(unittest.TestCase):
    def run_tool(self, records, *extra):
        projects = make_temp_dir(self)
        write(projects, "-Volumes-Working-Projects-demo/s1.jsonl", "\n".join(json.dumps(r) for r in records) + "\n")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            gate_misses.main(["--projects-dir", str(projects), "--since", "2000-01-01", "--json", *extra])
        return json.loads(output.getvalue())

    def test_a_skip_counts_only_while_the_current_gate_still_requires_the_skill(self):
        result = self.run_tool([
            prompt("thêm API đăng nhập bằng token"),
            assistant(skill("dev-orchestrate"), text("Skipped skill: review-security — No auth in this change.")),
            prompt("tối ưu token/context agent trong project này"),
            assistant(text("Skipped skill: review-security — LLM tokens, not login tokens.")),
        ])
        self.assertEqual(result["skipped"], {"review-security": 1})
        self.assertEqual(result["examples"]["review-security"], ["thêm API đăng nhập bằng token"])
        self.assertEqual(result["totals"]["prompts"], 2)

    def test_blocked_turns_without_a_code_change_are_no_longer_blocked_for_code_change_skills(self):
        loaded = [skill(name) for name in ("dev-orchestrate", "discover-codebase", "change-database",
                                           "superpowers:systematic-debugging", "superpowers:brainstorming")]
        result = self.run_tool([
            prompt("Xóa các khảo sát test khỏi danh sách kết quả"),
            assistant(*loaded, text("Bạn muốn xóa cả dữ liệu cũ không?")),
            STOP_FEEDBACK,
        ])
        totals = result["totals"]
        self.assertEqual(totals["recorded_stop_blocks"], 1)
        self.assertEqual(totals["blocked_turns"], 1)
        self.assertEqual(totals["blocked_turns_still_blocked"], 0)
        self.assertEqual(totals["stop_blocks_without_code_check"], 1)

    def test_a_read_skill_file_counts_as_loaded_and_a_project_filter_applies(self):
        result = self.run_tool([
            prompt("Xóa các khảo sát test khỏi danh sách kết quả"),
            assistant({"type": "tool_use", "name": "Read",
                       "input": {"file_path": "/Users/u/.claude/skills/change-database/SKILL.md"}}),
        ], "--project", "other")
        self.assertEqual(result["totals"], {})
