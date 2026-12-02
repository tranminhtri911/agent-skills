"""Code lookups start from the code graph when one exists, in the main thread and in subagents (CTX-005)."""

import re
import unittest

from tests._support import REPO_ROOT


def read(relative_path):
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def template_body(number):
    templates = read("skills/delegate-subagent/references/brief-templates.md")
    return templates.split(f"\n## {number}. ", 1)[1].split("\n## ", 1)[0]


class CodeGraphGuidanceTest(unittest.TestCase):
    def test_always_loaded_rules_send_the_main_thread_to_the_code_graph_first(self):
        # The always-loaded rule reaches the main thread without discover-codebase being loaded.
        rules = read("tools/agent-rules.md")
        self.assertIn("CTX-005", rules)
        self.assertIn("codegraph_explore", rules)
        self.assertIn("`.codegraph/`", rules)
        self.assertIn("never run `codegraph init`", rules)

    def test_router_states_the_lookup_order(self):
        router = read("skills/dev-orchestrate/SKILL.md")
        self.assertIn("CTX-005", router)
        self.assertIn("codegraph_explore", router)

    def test_discover_codebase_prefers_the_mcp_tools_and_numbers_its_steps_in_order(self):
        skill = read("skills/discover-codebase/SKILL.md")
        self.assertIn("codegraph_explore", skill)
        self.assertIn("CTX-005", skill)
        procedure = skill.split("## Procedure", 1)[1].split("\n## ", 1)[0]
        numbers = [int(number) for number in re.findall(r"^(\d+)\. ", procedure, flags=re.MULTILINE)]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_subagent_hook_points_to_the_code_graph(self):
        source = read("tools/skill-gate/skill-gate.py")
        hook = source.split("def cmd_subagent", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("codegraph_explore", hook)

    def test_code_reading_templates_look_up_with_the_code_graph(self):
        for number in (2, 3):
            with self.subTest(template=number):
                self.assertIn("codegraph", template_body(number))


if __name__ == "__main__":
    unittest.main()
