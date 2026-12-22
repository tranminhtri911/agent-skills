"""OPS-015, CLOSE-001, CTX-010: decisions that change what gets done are asked in a dialog, not in prose."""

import unittest

from tests._support import REPO_ROOT


def read(relative):
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


class DialogRulesTest(unittest.TestCase):
    def test_the_decision_table_lists_every_dialog_with_no_first(self):
        dialog = read("skills/dev-orchestrate/references/approval-dialog.md")
        table = dialog.split("## Other decisions asked in a dialog (OPS-015)", 1)[1].split("\n## ", 1)[0]
        for title, first_option in (("➕ Mở rộng phạm vi", "`Chỉ làm đúng yêu cầu`"),
                                    ("🛠️ Sửa dữ liệu · local", "`Chỉ chạy dry-run`"),
                                    ("🧹 Dọn dẹp · local", "`Keep everything`"),
                                    ("🧠 Context", "continue")):
            row = next(line for line in table.splitlines() if title in line)
            options = row.split("|")[3]
            self.assertTrue(options.strip().startswith(first_option), row)

    def test_scope_expansion_and_data_repair_point_at_the_dialog(self):
        for relative in ("skills/dev-orchestrate/references/core-rules.md",
                         "skills/discover-codebase/SKILL.md",
                         "skills/write-maintainable-code/references/refactoring-workflow.md",
                         "skills/write-maintainable-code/references/changing-existing-code.md",
                         "skills/dev-orchestrate/references/debugging-workflow.md"):
            self.assertIn("OPS-015", read(relative), relative)
        for relative in ("skills/dev-orchestrate/SKILL.md", "tools/agent-rules.md"):
            text = read(relative)
            self.assertIn("OPS-015", text, relative)
            self.assertIn("CLOSE-001", text, relative)

    def test_choice_questions_go_in_the_dialog_with_a_recommendation_only_for_how_to(self):
        dialog = read("skills/dev-orchestrate/references/approval-dialog.md")
        section = dialog.split("## Choice questions asked in a dialog (OPS-016)", 1)[1].split("\n## ", 1)[0]
        approval_row = next(line for line in section.splitlines() if line.startswith("| Approval or risk"))
        how_to_row = next(line for line in section.splitlines() if line.startswith("| How to do it"))
        self.assertIn('"no" first', approval_row)
        self.assertIn("**never**", approval_row)
        self.assertIn("(Recommended)", how_to_row)
        for relative in ("skills/dev-orchestrate/SKILL.md", "tools/agent-rules.md"):
            text = read(relative)
            self.assertIn("OPS-016", text, relative)
            handoff = next(line for line in text.splitlines() if "HANDOFF-001" in line)
            self.assertIn("question tool", handoff, "open-question bullets must not replace the dialog")

    def test_choice_dialogs_offer_to_do_nothing_more(self):
        for relative in ("skills/dev-orchestrate/references/approval-dialog.md", "skills/dev-orchestrate/SKILL.md",
                         "tools/agent-rules.md"):
            self.assertIn("`Không làm gì nữa`", read(relative), relative)

    def test_closeout_is_offered_only_above_the_size_limit(self):
        for relative in ("skills/dev-orchestrate/references/closeout.md", "skills/dev-orchestrate/SKILL.md",
                         "skills/dev-orchestrate/references/execution-workflow.md", "tools/agent-rules.md"):
            closeout_text = " ".join(line for line in read(relative).splitlines() if "500 MB" in line)
            self.assertIn("only", closeout_text, relative)
        self.assertNotIn("any task that created artifacts", read("tools/agent-rules.md"))

    def test_closeout_checklist_comes_before_the_dialog(self):
        closeout = read("skills/dev-orchestrate/references/closeout.md")
        self.assertLess(closeout.index("**checklist**"), closeout.index("**dialog**"))
        self.assertIn("deletes nothing", closeout)


if __name__ == "__main__":
    unittest.main()
