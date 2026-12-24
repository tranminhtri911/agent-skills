"""Skill gate (tools/skill-gate/skill-gate.py): skills are routed by what the work is, not by file names."""

import importlib.util
import json
import subprocess
import sys
import unittest

from tests._support import REPO_ROOT, home_env, make_temp_dir, write

GATE = REPO_ROOT / "tools" / "skill-gate" / "skill-gate.py"
spec = importlib.util.spec_from_file_location("skill_gate", GATE)
skill_gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skill_gate)

BASE = ["dev-orchestrate", "discover-codebase", "write-maintainable-code", "code-style"]
SP = "superpowers:"


def needs(prompt, superpowers=True):
    return skill_gate.skills_for_request(skill_gate.route_prompt(prompt), superpowers)


class PromptRoutingTest(unittest.TestCase):
    """Real requests (several from the lich_am sessions) and the skills their work touches."""

    CASES = [
        # (prompt, must include, must not include)
        ("có thể thêm chức năng backup lên google driver ko ?",
         ["change-database", "design-reliability", "design-change", SP + "brainstorming", SP + "test-driven-development",
          "write-maintainable-code", "test-safely", SP + "verification-before-completion"], [SP + "systematic-debugging"]),
        ("Xóa các khảo sát test khỏi danh sách kết quả", ["change-database", "dev-orchestrate"], []),
        ("vi sao cai app-realease-unsigned.apk ko đc?",
         ["implement-frontend", SP + "systematic-debugging"], [SP + "brainstorming"]),
        ("trong app android làm sao cho hiển thị ngày ở lockscreen?", ["implement-frontend", "verify-ui"], []),
        ("riêng phần setting thông báo nên có trên bản web, app", ["implement-frontend", "design-reliability"], []),
        ("thêm các điều khoản, chính sách bảo mật, giới thiệu nhiều vào", ["implement-frontend"], ["review-security"]),
        ("thêm API đăng nhập bằng token", ["design-api", "implement-backend", "review-security"], []),
        ("review PR #12 giúp tôi", ["review-code"], [SP + "test-driven-development", "write-maintainable-code"]),
        ("lên kế hoạch triển khai bản iOS", ["design-change", SP + "writing-plans", "implement-frontend"], []),
        ("sửa theo góp ý của codex review", [SP + "receiving-code-review"], []),
        ("trang danh sách tải chậm quá, tối ưu giúp", ["review-performance", "change-database", "implement-frontend"], []),
        ("viết test e2e cho màn hình lịch", ["test-safely"], ["implement-frontend", "verify-ui", "e2e-evidence"]),
        ("tạo VPC và RDS bằng terraform", ["design-infrastructure"], []),
        # LLM tokens and document content are not auth or UI work.
        ("OK làm theo như ý bạn, tôi muốn tiết kiệm token, có thể cache lại nội dung ,... nếu dùng được sqlite thì tốt, sửa đi",
         ["change-database"], ["implement-frontend", "verify-ui", "review-security"]),
        ("giảm số token của prompt và context window", [], ["review-security"]),
        # The user's own requests from the token-quota sessions (12/2026).
        ("tối ưu ở đây là về token/context agent ấy, check trong project này", [], ["review-security"]),
        ("tóm lại mục đích base trên hành vi của tôi mà tối ưu token quota", [], ["review-security"]),
        ("nghiên cứu các repo gần đây của tôi có thể tối ưu đuọc nữa ko", ["review-performance"],
         ["write-maintainable-code", "review-code", SP + "test-driven-development"]),
        ("nghiên cứu lỗi chậm rồi sửa luôn", ["review-performance", "write-maintainable-code", "review-code"], []),
        ("tối ưu bảo mật đăng nhập bằng token", ["review-security"], []),
        # "token" alone is the LLM's; next to an auth word it is security work.
        ("flow này Ok đảm bảo chất lượng nhung ôtis ưu token chư", [], ["review-security"]),
        ("refresh token hết hạn thì app bị logout, sửa đi", ["review-security"], []),
        ("token của API bị lộ trong log", ["review-security"], []),
        # "push" in the user's requests is git's; a push message names the notification or the web push.
        ("xong thì commit + push + install đi", ["review-code"], ["design-reliability"]),
        ("gửi push notification khi có lịch mới", ["design-reliability"], []),
        ("thêm web push cho app lịch", ["design-reliability"], []),
    ]

    def test_requests_route_to_the_skills_their_work_touches(self):
        for prompt, included, excluded in self.CASES:
            required = needs(prompt)
            for skill in included:
                self.assertIn(skill, required, f"{prompt!r} should need {skill}; got {required}")
            for skill in excluded:
                self.assertNotIn(skill, required, f"{prompt!r} should not need {skill}; got {required}")

    def test_questions_and_chat_require_nothing(self):
        for prompt in ("vì sao claude dùng ít skills vậy", "ok bỏ đi", "cùng 1 session thì ko cần đúng ko"):
            self.assertEqual(needs(prompt), [], prompt)

    # Measured on 2,285 of the user's prompts: 371 of 581 routed as code work changed no code, 108 of them questions.
    def test_a_question_about_work_does_not_order_a_code_change(self):
        for prompt in ("có nên thêm 1 skill nếu yêu cầu khác nhau ko?", "bản này có sửa icon logo app ko",
                       "nếu chỉ sửa mỗi màn hình này thì sao ?", "đã thêm API đăng nhập ở bản trước ?"):
            with self.subTest(prompt=prompt):
                self.assertFalse(skill_gate.route_prompt(prompt)["build"])
                self.assertNotIn("write-maintainable-code", needs(prompt))
        self.assertIn("design-api", needs("đã thêm API đăng nhập ở bản trước ?"), "the areas it names stay")

    def test_an_order_phrased_as_a_question_is_still_code_work(self):
        for prompt in ("có thể thêm nút xuất file ko?", "sửa nút lưu giúp tôi được ko?", "sửa màn hình đơn hàng đi, ok ko?",
                       "nút lưu bị ẩn, thêm lại chứ ?"):
            with self.subTest(prompt=prompt):
                self.assertTrue(skill_gate.route_prompt(prompt)["build"])

    def test_token_audit_has_no_build_or_auth_requirements(self):
        for prompt in (
            "check lai source xem có skills nào gây ngốn token ko? và xem có thể tối ưu lại đc nữa ko",
            "kiểm tra source xem có thể tối ưu token không",
        ):
            self.assertEqual(needs(prompt), [])
            self.assertFalse(skill_gate.route_prompt(prompt)["work"])
        self.assertIn("review-security", needs("kiểm tra giảm ngốn token, rồi thêm API đăng nhập bằng token"))

    def test_conditional_fix_after_an_audit_is_implementation_work(self):
        read_only = "Kiểm tra xem validate dependency có bị lọt không"
        self.assertFalse(skill_gate.route_prompt(read_only)["work"])
        for suffix in (", nếu có thì sửa luôn giúp tôi.", ", nếu phát hiện lỗi thì sửa.", ", viết test và sửa."):
            with self.subTest(suffix=suffix):
                prompt = read_only + suffix
                self.assertTrue(skill_gate.route_prompt(prompt)["build"])
                self.assertIn("write-maintainable-code", needs(prompt))

    def test_claude_log_audit_does_not_route_to_database_or_build(self):
        for prompt in (
            ("thôi bạn nên veriry lai toàn diện 1 lượt check xem có skills nào đang gây ngốn token ko? "
            "ngoài ra đọc data từ claude dể nhận biết"),
            "đọc log Claude để đếm token, không sửa code",
            "Read Claude Code logs and count prompt tokens. Do not change code.",
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(needs(prompt), [])
        prompt = "review thay đổi trên branch, chỉ đọc"
        self.assertEqual(needs(prompt), ["dev-orchestrate", "review-code"])

    def test_log_provenance_and_negation_do_not_hide_real_work(self):
        prompt = "đọc data từ Claude, không sửa code; sau đó thêm migration MySQL và sửa JWT auth token"
        route = skill_gate.route_prompt(prompt)
        self.assertTrue(route["build"])
        self.assertIn("change-database", needs(prompt))
        self.assertIn("review-security", needs(prompt))
        self.assertIn(SP + "test-driven-development", needs(prompt))

    def test_local_variable_rename_uses_the_lightweight_edit_route(self):
        for prompt in ("sửa typo trong tên biến", "rename a local variable in a Python function"):
            with self.subTest(prompt=prompt):
                self.assertEqual(needs(prompt), BASE + ["review-code"])
        self.assertIn(SP + "test-driven-development", needs("rename a local variable and add an auth endpoint"))
        self.assertIn(SP + "test-driven-development", needs("rename a column in a migration"))

    def test_markdown_typo_only_needs_the_router(self):
        self.assertEqual(needs("sửa typo trong README.md"), ["dev-orchestrate"])
        self.assertIn("write-maintainable-code", needs("sửa typo trong app.py"))
        self.assertIn("design-api", needs("sửa typo trong README.md rồi thêm API"))

    PASTED_CHECKLIST = (
        '<pasted_content id="b419">\nChecklist: sửa chính sách Foreign Key trong database, bổ sung sandbox '
        'bảo mật, viết test cho Terraform, React, thanh toán; hãy kiểm tra lỗi sai trước khi thay đổi.\n'
        '</pasted_content id="b419">'
    )

    def test_pasted_text_does_not_route_the_users_own_question(self):
        # A pasted checklist names many areas; the user only asked whether it was done.
        self.assertEqual(needs("\n\n" + self.PASTED_CHECKLIST + "\n\ncheck xem đã sửa chưa"), [])

    def test_pasted_text_is_routed_when_the_user_wrote_nothing_else(self):
        required = needs('<pasted_content id="x1">\nthêm API đăng nhập bằng token\n</pasted_content id="x1">')
        self.assertIn("design-api", required)
        self.assertIn("review-security", required)

    def test_accents_and_typing_without_accents_route_the_same(self):
        self.assertEqual(needs("xóa dữ liệu khách hàng"), needs("xoa du lieu khach hang"))

    def test_superpowers_are_required_only_when_the_plugin_is_enabled(self):
        self.assertFalse([s for s in needs("sửa lỗi crash khi lưu dữ liệu", superpowers=False) if s.startswith(SP)])
        self.assertIn(SP + "systematic-debugging", needs("sửa lỗi crash khi lưu dữ liệu", superpowers=True))

    def test_additional_domain_phrases_match_with_and_without_accents(self):
        cases = [
            ("sửa khóa bản ghi", "change-database"),
            ("sửa response body", "design-api"),
            ("sửa nghiệp vụ", "implement-backend"),
            ("sửa vỡ layout và xuống dòng", "implement-frontend"),
            ("sửa gửi trùng khi mất mạng", "design-reliability"),
            ("thêm xác thực", "review-security"),
            ("sửa rò rỉ bộ nhớ", "review-performance"),
            ("tái hiện lỗi", "test-safely"),
            ("đề xuất giải pháp", "design-change"),
            ("kiểm tra code trước khi bàn giao", "review-code"),
            ("cập nhật knowledge index", "index-project-knowledge"),
            ("sửa security group", "design-infrastructure"),
        ]
        for prompt, skill in cases:
            with self.subTest(prompt=prompt):
                route = skill_gate.route_prompt(prompt)
                self.assertIn(skill, route["areas"])
                self.assertTrue(route["work"])
                self.assertEqual(route, skill_gate.route_prompt(skill_gate.fold(prompt)))

    def test_new_phrases_keep_word_boundaries_and_question_handling(self):
        for prompt in ("sửa rebucketed", "sửa controllerish", "sửa reprojection"):
            with self.subTest(prompt=prompt):
                self.assertEqual(skill_gate.route_prompt(prompt)["areas"], [])
        for prompt in ("response body là gì?", "knowledge index để làm gì?", "xác thực là gì?"):
            with self.subTest(prompt=prompt):
                self.assertFalse(skill_gate.route_prompt(prompt)["work"])

    def test_a_question_mark_mid_prompt_keeps_it_a_question(self):
        # A word after the "?" (a topic tag such as "subagent") used to turn the question into work.
        question = "hiện tại khi viết specs có vẻ giao cho model sonet viết là sao nhỉ? subagent"
        self.assertFalse(skill_gate.route_prompt(question)["work"])
        self.assertTrue(skill_gate.route_prompt("lỗi đăng nhập là sao? sửa giúp")["work"], "an imperative stays work")


class EditAndCommandRoutingTest(unittest.TestCase):
    def test_a_code_edit_needs_the_base_skills_plus_what_the_request_touches(self):
        self.assertEqual(skill_gate.required_for("/p/src/pricing.py"), BASE)
        task = ["change-database", "verify-ui", SP + "verification-before-completion"]
        required = skill_gate.required_for("/p/src/pricing.py", task)
        self.assertIn("change-database", required)
        self.assertNotIn("verify-ui", required, "after-work skills are not needed before the first edit")

    def test_routing_never_depends_on_class_names_or_file_contents(self):
        # Same request, very different files: same requirement.
        task = ["implement-frontend"]
        self.assertEqual(skill_gate.required_for("/p/android/data/EventDao.kt", task),
                         skill_gate.required_for("/p/web/app/page.tsx", task))

    def test_commands_are_routed_by_what_they_do(self):
        route = skill_gate.required_for_command
        for command in ("npm run test", "python3 -m pytest -q", "./gradlew :app:testDebugUnitTest", "npx vitest run"):
            self.assertIn("test-safely", route(command), command)
        self.assertIn("change-database", route("psql -h localhost -c 'select 1'"))
        self.assertIn("change-database", route("python manage.py migrate"))
        self.assertIn("review-code", route("git commit -m 'feat: x'"))
        self.assertIn("write-maintainable-code", route("cat > /p/web/app/page.tsx <<'EOF'"))
        for harmless in ("ls -la", "git status", "rg foo", "cat README.md"):
            self.assertEqual(route(harmless), [], harmless)


class SkillDescriptionTest(unittest.TestCase):
    """Descriptions are what Claude matches a request against; Vietnamese prompts need Vietnamese triggers."""

    def test_every_skill_lists_vietnamese_triggers_within_the_listing_budget(self):
        import re
        trigger_lists = set()
        for path in sorted((REPO_ROOT / "skills").glob("*/SKILL.md")):
            description = re.search(r'^description: "(.*)"$', path.read_text(encoding="utf-8"), re.MULTILINE).group(1)
            description = description.replace('\\"', '"')
            self.assertIn("Triggers (vi):", description, path.parent.name)
            self.assertNotIn("Repo questions: làm sao sửa/kiểm tra?", description, path.parent.name)
            triggers = description.split("Triggers (vi):", 1)[1].strip()
            self.assertNotIn(triggers, trigger_lists, path.parent.name)
            trigger_lists.add(triggers)
            self.assertLessEqual(len(description), 600, f"{path.parent.name}: the tail (Vietnamese triggers) gets truncated")


class HookEndToEndTest(unittest.TestCase):
    """The installed command run as Claude Code runs it: JSON on stdin, decision on stdout."""

    def setUp(self):
        self.home = make_temp_dir(self)
        self.transcript = write(self.home, "session.jsonl", "")
        self.base = {"session_id": "s1", "transcript_path": str(self.transcript)}

    def enable_superpowers(self, enabled):
        write(self.home, ".claude/settings.json",
              json.dumps({"enabledPlugins": {"superpowers@claude-plugins-official": enabled}}))

    def hook(self, sub, **payload):
        # The hook runs from this repository, which has no project brief on purpose.
        env = home_env(self.home, DEVSKILLS_BRIEF_AUTO="off")
        env.pop("SKILL_GATE", None)
        completed = subprocess.run([sys.executable, str(GATE), sub], input=json.dumps(dict(self.base, **payload)),
                                   capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout) if completed.stdout.strip() else None

    def load(self, *skills):
        with self.transcript.open("a") as handle:
            for skill in skills:
                handle.write(json.dumps({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}}) + "\n")

    def say(self, text):
        with self.transcript.open("a") as handle:
            handle.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}) + "\n")

    def use_tool(self, name, **tool_input):
        with self.transcript.open("a") as handle:
            handle.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": name, "input": tool_input}]}}) + "\n")

    def user_prompt(self, text):
        """The record Claude Code writes for a typed prompt: where the current turn starts."""
        with self.transcript.open("a") as handle:
            handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": [
                {"type": "text", "text": text}]}}) + "\n")

    def load_in_subagent(self, agent_id, *skills):
        """Skill calls in a subagent's own transcript, where Claude Code keeps it next to the main one."""
        path = self.transcript.parent / "s1" / "subagents" / f"agent-{agent_id}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            for skill in skills:
                handle.write(json.dumps({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Skill", "input": {"skill": skill}}]}}) + "\n")

    def test_a_subagent_needs_the_skills_of_its_action_and_the_requests_safety_areas(self):
        # Measured: subagents loaded 4-18 skills (about 2k tokens each) because the gate asked them for the
        # main request's areas and dev-orchestrate, although the main thread had already routed the work.
        # Of the main request a subagent keeps only the safety areas (1.0.34): a brief that forgets
        # change-database still cannot edit a query without it.
        self.hook("prompt", prompt="Sửa lỗi truy vấn xóa dữ liệu và thêm màn hình xác nhận")
        started = self.hook("subagent", agent_id="a1")
        self.assertIn("This request touches change-database", started["hookSpecificOutput"]["additionalContext"])
        self.load_in_subagent("a1")
        edit = {"file_path": "app/service.py", "new_string": "return []"}
        denied = self.hook("gate", agent_id="a1", tool_name="Edit", tool_input=edit)
        reason = denied["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("change-database, write-maintainable-code, code-style", reason)
        for routed_by_main in ("dev-orchestrate", "discover-codebase", "implement-frontend", "verify-ui"):
            self.assertNotIn(routed_by_main, reason, "process and UI skills come from the brief")
        self.load_in_subagent("a1", "change-database", "write-maintainable-code", "code-style")
        self.assertIsNone(self.hook("gate", agent_id="a1", tool_name="Edit", tool_input=edit))
        tests = self.hook("gate", agent_id="a1", tool_name="Bash", tool_input={"command": "python -m pytest -q"})
        reason = tests["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("test-safely", reason)
        self.assertNotIn("dev-orchestrate", reason)

    def test_a_subagent_does_not_count_the_main_threads_skills(self):
        # A fresh subagent never holds the skill content the main thread loaded.
        self.hook("prompt", prompt="đổi tên một biến nội bộ")
        self.load("dev-orchestrate", "discover-codebase", "write-maintainable-code", "code-style")
        self.load_in_subagent("a2")
        edit = {"file_path": "app/service.py", "new_string": "return []"}
        self.assertIsNotNone(self.hook("gate", agent_id="a2", tool_name="Edit", tool_input=edit))
        # Without the subagent's transcript the gate cannot see its calls and falls back to the session's skills.
        self.assertIsNone(self.hook("gate", agent_id="unknown", tool_name="Edit", tool_input=edit))

    def test_request_is_routed_and_finishing_without_its_skills_is_blocked_once(self):
        self.enable_superpowers(True)
        context = self.hook("prompt", prompt="Xóa các khảo sát test khỏi danh sách kết quả")
        text = context["hookSpecificOutput"]["additionalContext"]
        self.assertIn("change-database", text)
        self.assertIn(SP + "test-driven-development", text)

        self.say("Done.")
        blocked = self.hook("stop")
        self.assertEqual(blocked["decision"], "block")
        self.assertIn("change-database", blocked["reason"])
        self.assertIsNone(self.hook("stop", stop_hook_active=True), "never blocks twice in a row")

        self.load("dev-orchestrate", "discover-codebase", "change-database", "test-safely", "write-maintainable-code",
                  "code-style", "review-code", SP + "test-driven-development", SP + "verification-before-completion")
        self.assertIsNone(self.hook("stop"), "allowed once the request's skills are loaded")

    def test_follow_up_without_an_area_keeps_the_previous_request(self):
        self.enable_superpowers(False)
        self.hook("prompt", prompt="thêm API xuất báo cáo doanh thu")
        self.hook("prompt", prompt="ok làm đi")
        self.say("Done.")
        blocked = self.hook("stop")
        self.assertIsNotNone(blocked)
        self.assertIn("design-api", blocked["reason"])
        self.assertNotIn(SP, blocked["reason"], "no superpowers requirement when the plugin is disabled")

    def test_independent_work_does_not_inherit_previous_domain_requirements(self):
        self.hook("prompt", prompt="Sửa API và migration DB")
        self.hook("prompt", prompt="Sửa lỗi")
        self.load(*BASE, "test-safely", "review-code")
        edit = {"file_path": "app/style.py", "new_string": "return False"}
        self.assertIsNone(self.hook("gate", tool_name="Edit", tool_input=edit))
        self.assertIsNone(self.hook("stop"))
        self.hook("prompt", prompt="Đọc docs")
        self.assertIn("index-project-knowledge", self.hook("stop")["reason"])

    NOTIFICATION = ("<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n"
                    "<summary>Background command \"python3 -m unittest\" completed (exit code 0)</summary>\n"
                    "<result>error in backend; layout fail on the UI screen; API and database tests</result>\n"
                    "</task-notification>")

    def test_system_notifications_neither_route_nor_replace_the_users_request(self):
        self.enable_superpowers(False)
        self.hook("prompt", prompt="Xóa các khảo sát test khỏi danh sách kết quả")
        self.assertIsNone(self.hook("prompt", prompt=self.NOTIFICATION), "nothing is injected for a notification")
        self.assertIsNone(self.hook("prompt", prompt="<system-reminder>\nbackend layout API\n</system-reminder>"))
        edit = {"file_path": "app/service.py", "new_string": "return []"}
        reason = self.hook("gate", tool_name="Edit", tool_input=edit)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("change-database", reason, "the user's request still applies")
        for skill in ("implement-frontend", "implement-backend", "design-api", "design-reliability"):
            self.assertNotIn(skill, reason, f"{skill} came only from the notification")

    def test_user_words_next_to_a_notification_are_still_routed(self):
        context = self.hook("prompt", prompt=self.NOTIFICATION + "\nthêm API xuất báo cáo doanh thu")
        text = context["hookSpecificOutput"]["additionalContext"]
        self.assertIn("design-api", text)
        self.assertNotIn("implement-frontend", text)

    def test_the_full_rule_is_sent_once_per_session(self):
        first = self.hook("prompt", prompt="thêm API xuất báo cáo doanh thu")["hookSpecificOutput"]["additionalContext"]
        self.assertIn(skill_gate.RULE, first)
        second = self.hook("prompt", prompt="Sửa API và migration DB")["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(skill_gate.RULE, second)
        self.assertIn("SKILL GATE", second, "a one-line reminder keeps the gate visible")
        self.assertIn("change-database", second)
        self.assertIsNone(self.hook("prompt", prompt="vì sao claude dùng ít skills vậy"), "chat after the rule adds nothing")

    def test_compaction_resends_the_full_rule_once(self):
        self.hook("prompt", prompt="thêm API xuất báo cáo doanh thu")
        self.hook("compact", source="compact")
        after = self.hook("prompt", prompt="Sửa API và migration DB")["hookSpecificOutput"]["additionalContext"]
        self.assertIn(skill_gate.RULE, after, "the rule lost in the summary comes back")
        again = self.hook("prompt", prompt="Sửa API và migration DB")["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(skill_gate.RULE, again)

    def test_the_delegation_hint_is_sent_once_per_session(self):
        first = self.hook("prompt", prompt="đọc toàn bộ tài liệu spec rồi tóm tắt")["hookSpecificOutput"]["additionalContext"]
        self.assertIn(skill_gate.DELEGATION_HINT.strip(), first)
        second = self.hook("prompt", prompt="đọc toàn bộ tài liệu spec rồi tóm tắt")
        second_text = second["hookSpecificOutput"]["additionalContext"] if second else ""
        self.assertNotIn(skill_gate.DELEGATION_HINT.strip(), second_text)

    def test_edit_denial_orders_router_process_and_domain(self):
        self.enable_superpowers(True)
        self.hook("prompt", prompt="Sửa lỗi truy vấn")
        edit = {"file_path": "app/service.py", "new_string": "return []"}
        reason = self.hook("gate", tool_name="Edit", tool_input=edit)["hookSpecificOutput"]["permissionDecisionReason"]
        order = reason.split("in this order: ", 1)[1]
        expected = ["dev-orchestrate", SP + "systematic-debugging", "discover-codebase", "change-database",
                    SP + "test-driven-development"]
        self.assertEqual([name for name in order.split(". Then", 1)[0].split(", ") if name in expected], expected)

    def test_missing_skills_are_loaded_in_one_message(self):
        # One Skill call per model turn re-sends the whole context for each skill.
        self.hook("prompt", prompt="Sửa lỗi truy vấn")
        edit = {"file_path": "app/service.py", "new_string": "return []"}
        reason = self.hook("gate", tool_name="Edit", tool_input=edit)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("all in one message", reason)
        context = self.hook("prompt", prompt="thêm API xuất báo cáo doanh thu")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("in one message", context)

    def call(self, context_tokens):
        with self.transcript.open("a") as handle:
            handle.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}],
                                     "usage": {"input_tokens": 10, "cache_creation_input_tokens": 1000,
                                               "cache_read_input_tokens": context_tokens - 1010}}}) + "\n")

    def context_of(self, prompt):
        output = self.hook("prompt", prompt=prompt)
        return output["hookSpecificOutput"]["additionalContext"] if output else ""

    def test_a_large_context_gets_one_compact_hint_per_step(self):
        # Measured: main sessions ran to 800-930k tokens, mostly retained thinking, and an idle cache expiry
        # re-wrote up to 892k tokens at once. The first hint comes at 700k (the user's choice).
        self.context_of("vì sao vậy")
        self.call(699_999)
        self.assertNotIn("/compact", self.context_of("còn gì nữa"))
        self.call(700_000)
        hint = self.context_of("còn gì nữa")
        self.assertIn("/compact", hint)
        self.assertIn("/clear", hint)
        self.assertIn("700k", hint)
        self.assertIn("stepping away", hint)
        self.assertIn("interactive question tool", hint, "the user picks in a popup, not a line that scrolls by")
        self.assertIn("stop and wait", hint, "Claude cannot run /compact or /clear itself")
        self.call(1_399_999)
        self.assertNotIn("/compact", self.context_of("tiếp"))
        self.call(1_400_000)
        self.assertIn("/compact", self.context_of("tiếp"))

    def test_compaction_resets_the_compact_hint(self):
        self.call(700_000)
        self.assertIn("/compact", self.context_of("tiếp"))
        self.hook("compact", source="compact")
        self.call(700_000)
        self.assertIn("/compact", self.context_of("tiếp"))

    def test_a_question_never_blocks(self):
        self.enable_superpowers(True)
        self.hook("prompt", prompt="vì sao claude dùng ít skills vậy")
        self.say("Because ...")
        self.assertIsNone(self.hook("stop"))

    def test_build_prompt_defers_test_and_review_to_their_phase(self):
        self.enable_superpowers(False)
        context = self.context_of("đổi tên một biến nội bộ")
        before, after = context.split("Load at test or verification time:")
        self.assertIn("code-style", before)
        self.assertNotIn("test-safely", before)
        self.assertIn("Load test-safely if you run tests", after)
        self.assertIn("review-code", after)
        business_context = self.context_of("thêm API đăng nhập bằng token")
        before_verification = business_context.split("Load at test or verification time:")[0]
        self.assertIn("review-security", before_verification)
        self.assertIn("test-safely", before_verification)

    def test_routine_edit_finishes_without_loading_optional_test_skill(self):
        self.enable_superpowers(False)
        self.hook("prompt", prompt="đổi tên một biến nội bộ")
        self.load(*BASE, "review-code")
        self.say("Đã đổi tên và kiểm tra diff.")
        self.assertIsNone(self.hook("stop"))
        command = {"tool_name": "Bash", "tool_input": {"command": "python3 -m unittest"}}
        reason = self.hook("gate", **command)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("test-safely", reason)
        self.hook("prompt", prompt="viết unit test cho hàm format ngày")
        self.use_tool("Write", file_path="tests/test_dates.py", content="import unittest\n")
        self.assertIn("test-safely", self.hook("stop")["reason"])

    def test_a_new_audit_clears_previous_unrelated_work_on_follow_up(self):
        for audit in ("kiểm tra source xem có thể tối ưu token không", "đọc log Claude, không sửa code"):
            with self.subTest(audit=audit):
                self.hook("prompt", prompt="thêm API đăng nhập bằng token")
                self.hook("prompt", prompt=audit)
                self.hook("prompt", prompt="ok làm đi")
                self.say("Done.")
                self.assertIsNone(self.hook("stop"))

    def test_maintenance_can_edit_and_finish_without_code_documentation(self):
        self.hook("prompt", prompt="Sửa docstring của hàm cũ theo giới hạn mới")
        self.load(*BASE, "test-safely", "review-code")
        edit = {"file_path": "app/rates.py", "old_string": "max_retries = 3", "new_string": "max_retries = 5"}
        self.assertIsNone(self.hook("gate", tool_name="Edit", tool_input=edit))
        self.assertIsNone(self.hook("stop"))

    def test_new_declarations_get_documentation_guidance(self):
        context = self.hook("prompt", prompt="Thêm hàm tính phí mới vào module hiện tại")
        self.assertIn("Load code-documentation for new code that needs documentation", context["hookSpecificOutput"]["additionalContext"])
        self.load(*BASE, "test-safely")
        edit = {"file_path": "app/rates.py", "old_string": "from decimal import Decimal\n",
                "new_string": "from decimal import Decimal\n\ndef calculate_fee(rate):\n    return rate * Decimal('0.1')\n"}
        self.assertIsNone(self.hook("gate", tool_name="Edit", tool_input=edit))

    def test_prompt_can_request_comments_on_existing_code(self):
        context = self.hook("prompt", prompt="Thêm comment giải thích cách làm tròn trong hàm tính phí hiện có")
        guidance = context["hookSpecificOutput"]["additionalContext"]
        self.assertIn("This request explicitly adds code comments or docstrings", guidance)
        self.load(*BASE, "test-safely", "review-code")
        self.assertIsNone(self.hook("stop"))

    def test_previous_documentation_requirement_does_not_block_after_update(self):
        required = ["code-documentation", "design-api"]
        write(self.home, ".claude/state/skill-gate/s1.json", json.dumps({
            "last_request": required, "request_required": required, "task_required": required,
        }))
        self.load(*BASE)
        edit = {"file_path": "app/rates.py", "old_string": "return 3", "new_string": "return 5"}
        reason = self.hook("gate", tool_name="Edit", tool_input=edit)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("design-api", reason)
        self.assertNotIn("code-documentation", reason)
        self.load("design-api")
        self.assertIsNone(self.hook("stop"))
        self.hook("prompt", prompt="ok làm đi")
        self.assertIsNone(self.hook("gate", tool_name="Edit", tool_input=edit))
        self.assertIsNone(self.hook("stop"))

    def test_code_edit_is_denied_until_the_requests_skills_are_loaded(self):
        root = make_temp_dir(self)
        if any(part in skill_gate.portable_path(str(root)) for part in skill_gate.SKIP_PARTS):
            self.skipTest("temp dir is on a path the gate skips by design (e.g. /tmp)")
        self.enable_superpowers(False)
        code = write(root, "app/survey_service.py", "def list_results():\n    return []\n")
        self.hook("prompt", prompt="Xóa các khảo sát test khỏi danh sách kết quả")
        self.load(*BASE)
        edit = {"tool_name": "Edit", "tool_input": {"file_path": str(code), "new_string": "x = 1"}}
        reason = self.hook("gate", **edit)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("change-database", reason, "the request, not the file, routes the database skill")
        self.assertNotIn("dev-orchestrate,", reason, "skills already loaded are not asked for again")
        self.load("change-database", "test-safely")
        self.assertIsNone(self.hook("gate", **edit))

    def test_running_tests_is_denied_until_test_safely_is_loaded(self):
        command = {"tool_name": "Bash", "tool_input": {"command": "python3 -m pytest -q"}}
        self.assertEqual(self.hook("gate", **command)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.load("dev-orchestrate", "test-safely")
        self.assertIsNone(self.hook("gate", **command))
        self.assertIsNone(self.hook("gate", tool_name="Bash", tool_input={"command": "git status"}))

    def test_ui_e2e_checks_are_loaded_before_the_run(self):
        self.hook("prompt", prompt="Chạy E2E UI")
        self.load("dev-orchestrate", "test-safely")
        command = {"tool_name": "Bash", "tool_input": {"command": "npm run e2e"}}
        reason = self.hook("gate", **command)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("verify-ui", reason)
        self.assertIn("e2e-evidence", reason)
        self.load("e2e-evidence", "verify-ui")
        self.assertIsNone(self.hook("gate", **command))

    def test_skills_applied_naming_an_unloaded_skill_is_blocked(self):
        self.load("dev-orchestrate")
        self.say("Done.\n\nSkills applied: dev-orchestrate AGENT-012, change-database TX-001, superpowers:brainstorming")
        reason = self.hook("stop")["reason"]
        self.assertIn("change-database", reason)
        self.assertIn(SP + "brainstorming", reason)

    def test_only_the_last_skills_applied_section_is_checked(self):
        # Mentioning "Skills applied" in the body used to turn every later example skill name into a claim.
        self.load("dev-orchestrate")
        self.say("Main ends with `Skills applied`; a subagent loads e.g. implement-backend or test-safely.\n\n"
                 "Skills applied\n- dev-orchestrate: ROUTE-001")
        self.assertIsNone(self.hook("stop"))

    def test_stop_accepts_an_explained_skip_for_an_inferred_non_safety_skill(self):
        self.hook("prompt", prompt="phân tích lỗi app bị treo")
        self.load("dev-orchestrate", "review-performance")
        self.say("Đã phân tích.\nSkills applied: dev-orchestrate, review-performance\n"
                 "Skipped skill: `implement-frontend` — The hang was in a background process.")
        self.assertIsNone(self.hook("stop"))

    def test_stop_rejects_an_empty_skip_and_keeps_tool_gate_requirements(self):
        self.hook("prompt", prompt="phân tích lỗi app bị treo")
        self.load("dev-orchestrate", "review-performance")
        self.say("Skipped skill: implement-frontend —   ")
        self.assertIn("implement-frontend", self.hook("stop")["reason"])
        self.say("Skipped skill: implement-frontend — The hang was in a background process.")
        edit = {"file_path": "app/service.py", "new_string": "return []"}
        reason = self.hook("gate", tool_name="Edit", tool_input=edit)["hookSpecificOutput"]
        self.assertIn("implement-frontend", reason["permissionDecisionReason"])

    def test_stop_keeps_safety_and_rejects_skills_claimed_and_skipped(self):
        self.hook("prompt", prompt="Xóa các khảo sát test khỏi danh sách kết quả")
        self.say("Skipped skill: change-database — No database work.")
        self.assertIn("change-database", self.hook("stop")["reason"])
        self.say("Skills applied: implement-frontend\nSkipped skill: implement-frontend — Not needed.")
        self.assertIn("'Skills applied' names skills never loaded", self.hook("stop")["reason"])

    # Measured on the user's sessions up to 2026-12-24: 88 of 91 blocks for "unloaded" claims hit a reply that explained
    # why a skill was not used; each block re-sent the whole context once more.
    def test_explaining_why_a_skill_was_not_used_is_not_a_claim(self):
        self.load("dev-orchestrate")
        for explanation in (
            "\nSkipped skill: code-style, verify-ui — chỉ đọc",
            "\n**Skipped skill:** code-style — chỉ đọc",
            "\n- Skipped skill: code-style / verify-ui: không có diff",
            "\nSkipped skill: change-database (TX-001) — không có migration",
            ". Skipped skill: review-security, vì chỉ đọc source.",
            ". Không nạp review-security, verify-ui vì chỉ sửa câu chữ.",
            ". `implement-backend` không áp dụng vì chỉ là câu hỏi.",
            ". I didn't load review-security because nothing touched secrets.",
            "; design-reliability không áp dụng, vì không có job.",
            "\n- implement-backend: không sửa code server",
        ):
            with self.subTest(explanation=explanation):
                self.say("Xong.\n\n**Skills applied:** dev-orchestrate (ROUTE-001: chỉ đọc)" + explanation)
                self.assertIsNone(self.hook("stop"))

    def test_an_unloaded_claim_is_still_caught_next_to_an_explanation(self):
        self.load("dev-orchestrate")
        for report in (
            "Skills applied: dev-orchestrate (ROUTE-001), design-reliability (dừng ngay, không gửi xuống máy)",
            "Skills applied: dev-orchestrate, design-reliability (REL-001), không nạp verify-ui vì không có UI",
            "Skills applied\n- dev-orchestrate: ROUTE-001\n- design-reliability: REL-001, không đổi job\n- verify-ui: không có UI",
        ):
            with self.subTest(report=report):
                self.say("Xong.\n\n" + report)
                reason = self.hook("stop")["reason"]
                self.assertIn("design-reliability", reason)
                self.assertNotIn("verify-ui", reason)

    def test_one_skip_line_may_name_several_skills(self):
        self.hook("prompt", prompt="phân tích lỗi app bị treo")
        self.load("dev-orchestrate")
        self.say("Đã phân tích.\nSkipped skill: `implement-frontend`, review-performance — lỗi nằm ở tiến trình nền.")
        self.assertIsNone(self.hook("stop"))
        self.say("Đã phân tích.\nSkipped skill: implement-frontend, review-performance")
        self.assertIn("implement-frontend", self.hook("stop")["reason"], "a skip needs its reason")

    def test_prompt_does_not_repeat_the_route_when_its_skills_are_already_loaded(self):
        prompt = "phân tích lỗi app bị treo"
        self.assertIn("implement-frontend", self.context_of(prompt))
        self.load("dev-orchestrate", "implement-frontend", "review-performance")
        self.assertEqual(self.context_of(prompt), "")

    # Measured over one month of the user's sessions: about 360 Stop blocks, most asking for code-change skills on
    # turns that only answered or reported; each re-sent the whole context once more.
    def test_stop_skips_code_change_skills_for_a_turn_that_changed_no_code(self):
        self.enable_superpowers(True)
        self.hook("prompt", prompt="Xóa các khảo sát test khỏi danh sách kết quả")
        self.user_prompt("Xóa các khảo sát test khỏi danh sách kết quả")
        self.load("dev-orchestrate", "discover-codebase")
        self.use_tool("Read", file_path="app/survey.py")
        self.use_tool("Edit", file_path="docs/notes.md", new_string="x")
        self.use_tool("AskUserQuestion", questions=[{"question": "🗑️ Xóa dữ liệu · local: xóa cả dữ liệu cũ?"}])
        self.say("Bạn muốn xóa cả dữ liệu cũ không?")
        reason = self.hook("stop")["reason"]
        self.assertIn("change-database", reason, "safety skills stay required")
        for change_only in ("write-maintainable-code", "code-style", "review-code", "test-safely",
                            SP + "test-driven-development", SP + "verification-before-completion"):
            self.assertNotIn(change_only, reason)
        self.load("change-database")
        self.assertIsNone(self.hook("stop"))

    # Measured 2026-11-02 to 2026-12-22: 442 Stop blocks, 52 led to a skill load.
    def test_stop_never_blocks_for_the_generic_process_skills_even_after_a_code_edit(self):
        self.enable_superpowers(True)
        prompt = "Xóa các khảo sát test khỏi danh sách kết quả"
        self.hook("prompt", prompt=prompt)
        self.user_prompt(prompt)
        self.load("dev-orchestrate", "discover-codebase", "change-database")
        self.use_tool("Edit", file_path="app/survey.py", new_string="x")
        self.say("Done.")
        reason = self.hook("stop")["reason"]
        self.assertIn("test-safely", reason, "devskills rules for changed code stay required")
        self.assertNotIn(SP + "test-driven-development", reason)
        self.assertNotIn(SP + "verification-before-completion", reason)
        self.load("test-safely", "write-maintainable-code", "code-style", "review-code")
        self.assertIsNone(self.hook("stop"))

    def test_every_dialog_the_gate_asks_for_offers_to_stop(self):
        self.user_prompt("file report đâu rồi?")
        self.load("dev-orchestrate")
        self.say("- Bạn có muốn xóa `_edited.xlsx` không?")
        self.assertIn(skill_gate.STOP_OPTION, self.hook("stop")["reason"])
        self.assertIn(skill_gate.STOP_OPTION, skill_gate.MULTI_AGENT_DENY)
        self.transcript.write_text(json.dumps({"type": "assistant", "message": {"usage": {
            "cache_read_input_tokens": skill_gate.COMPACT_HINT_STEP_TOKENS}}}) + "\n")
        self.assertIn(skill_gate.STOP_OPTION, skill_gate.compact_hint(str(self.transcript), {}))

    def test_stop_asks_for_code_change_skills_once_the_turn_edits_code_or_delegates(self):
        for tool, tool_input in (("Edit", {"file_path": "app/survey.py", "new_string": "x"}),
                                 ("Bash", {"command": "python3 -m unittest"}),
                                 ("Bash", {"command": "cat > app/survey.py <<'EOF'\nx\nEOF"}),
                                 ("Agent", {"prompt": "implement the delete"})):
            with self.subTest(tool=tool, tool_input=tool_input):
                self.transcript.write_text("")
                self.hook("prompt", prompt="Xóa các khảo sát test khỏi danh sách kết quả")
                self.user_prompt("Xóa các khảo sát test khỏi danh sách kết quả")
                self.load("dev-orchestrate", "discover-codebase", "change-database")
                self.use_tool(tool, **tool_input)
                self.say("Done.")
                self.assertIn("write-maintainable-code", self.hook("stop")["reason"])

    def test_code_edited_before_the_users_last_prompt_does_not_count_for_this_turn(self):
        self.hook("prompt", prompt="sửa lỗi hiển thị ngày")
        self.user_prompt("sửa lỗi hiển thị ngày")
        self.use_tool("Edit", file_path="app/dates.py", new_string="x")
        self.hook("prompt", prompt="sửa lỗi hiển thị ngày")
        self.user_prompt("sửa lỗi hiển thị ngày")
        self.load("dev-orchestrate", "discover-codebase", "implement-frontend", "verify-ui")
        self.say("Lỗi nằm ở múi giờ.")
        self.assertIsNone(self.hook("stop"))

    # The cookai session of 2026-12-03 asked every choice in prose and never opened a dialog.
    CHOICE_QUESTIONS = [
        "- Bạn có muốn xóa `_edited.xlsx` không?",
        "- Bạn muốn mình điền 2 ô trống bằng cách nào? Mình không gọi Azure.",
        "- Bạn có sửa tay sheet STG không? Nếu có thì mình chạy lại với `--out`.",
        "Lỗi nằm ở múi giờ; bạn muốn hiển thị theo giờ Nhật hay giờ máy?",
        "ban co muon xoa file cu ko?",
        "Should I push the branch now?",
        "Có commit bản 1.0.35 không?",
        "STG と DEV のどちらを先に更新しますか？",
    ]
    NOT_CHOICE_QUESTIONS = [
        "- Nếu vẫn không thấy, bạn gửi ảnh chụp chỗ đang xem để mình kiểm tra.",
        "- Giá trị Microsoft Entra 認証のみ trên Portal là gì?",
        "Câu \"Bạn có muốn xóa `_edited.xlsx` không?\" lẽ ra phải là popup.",
        "```\nread -p 'Overwrite? [y/n] or skip?' answer\n```",
        "Done. Skills applied: dev-orchestrate ROUTE-001",
    ]

    def test_prose_choice_questions_are_detected_and_other_questions_are_not(self):
        for text in self.CHOICE_QUESTIONS:
            with self.subTest(text=text):
                self.assertTrue(skill_gate.prose_choice_question("Kết quả.\n\n" + text))
        for text in self.NOT_CHOICE_QUESTIONS:
            with self.subTest(text=text):
                self.assertEqual(skill_gate.prose_choice_question(text), "")

    def test_a_choice_asked_in_prose_is_blocked_once_and_a_dialog_passes(self):
        self.hook("prompt", prompt="file report đâu rồi?")
        self.user_prompt("file report đâu rồi?")
        self.load("dev-orchestrate")
        self.say("File nằm trong `stg/`.\n\n**Câu hỏi mở**\n- Bạn có muốn xóa `_edited.xlsx` không?")
        reason = self.hook("stop")["reason"]
        self.assertIn("OPS-016", reason)
        self.assertIn("Bạn có muốn xóa", reason)
        self.assertIsNone(self.hook("stop", stop_hook_active=True), "blocked once, never in a loop")
        self.use_tool("AskUserQuestion", questions=[{"question": "🗑️ Dọn dẹp · local: xóa `_edited.xlsx`?"}])
        self.say("Bạn có muốn xóa `_edited.xlsx` không?")
        self.assertIsNone(self.hook("stop"))

    def test_a_dialog_from_an_earlier_turn_does_not_cover_a_new_prose_choice(self):
        self.user_prompt("dọn file thừa")
        self.use_tool("AskUserQuestion", questions=[{"question": "🧹 Dọn dẹp · local: dọn gì?"}])
        self.user_prompt("còn file nào nữa")
        self.load("dev-orchestrate")
        self.say("- Bạn muốn giữ bản STG hay bản DEV?")
        self.assertIn("OPS-016", self.hook("stop")["reason"])

    def test_a_clarification_keeps_the_running_request(self):
        self.hook("prompt", prompt="trang danh sách tải chậm quá, tối ưu giúp")
        self.hook("prompt", prompt="tóm lại mục đích là giảm thời gian tải trang")
        self.use_tool("Edit", file_path="app/list.py", new_string="x")
        reason = self.hook("stop")["reason"]
        self.assertIn("review-performance", reason)
        self.assertIn("write-maintainable-code", reason)

    def test_a_clarification_without_a_running_request_routes_its_own_words(self):
        self.hook("prompt", prompt="ở đây là lỗi truy vấn xóa dữ liệu, sửa đi")
        self.use_tool("Edit", file_path="app/survey.py", new_string="x")
        reason = self.hook("stop")["reason"]
        self.assertIn("change-database", reason)
        self.assertIn("write-maintainable-code", reason)

    def test_large_shell_reads_get_a_one_line_hint_and_are_never_blocked(self):
        project = make_temp_dir(self)
        write(project, "big.py", "x = 1\n" * 10000)
        write(project, ".codegraph/index.db", "")
        cases = (("grep -rn calculate src", "CodeGraph index"),
                 ("sed -n '1,400p' app.py", "prints about 400 lines"),
                 ("cat big.py", "big.py is 60k characters"),
                 ("git diff HEAD~1", "Run `--stat` first"))
        for command, expected in cases:
            with self.subTest(command=command):
                output = self.hook("gate", cwd=str(project), tool_name="Bash", tool_input={"command": command})
                self.assertNotIn("permissionDecision", output["hookSpecificOutput"])
                self.assertIn(expected, output["hookSpecificOutput"]["additionalContext"])
        for narrow in ("sed -n '1,120p' app.py", "cat big.py | head -50", "git diff --stat", "git diff -- app.py"):
            with self.subTest(narrow=narrow):
                self.assertIsNone(self.hook("gate", cwd=str(project), tool_name="Bash", tool_input={"command": narrow}))
        self.assertIsNone(self.hook("gate", cwd=str(project), tool_name="Bash",
                                    tool_input={"command": "grep -rn other src"}), "the CodeGraph hint comes once")

    def git_project(self):
        project = make_temp_dir(self)

        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=project,
                           check=True, capture_output=True, timeout=30)
        git("init", "-q")
        write(project, "app/fee.py", "FEE = 1\n")
        write(project, "app/other.py", "OTHER = 1\n")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        write(project, "app/other.py", "OTHER = 2\n")  # the main thread's own uncommitted change
        return project, git

    def test_a_foreground_subagent_is_reviewed_by_its_diff_only(self):
        project, _ = self.git_project()
        call = {"cwd": str(project), "tool_name": "Agent", "tool_use_id": "toolu_fg"}
        self.assertIsNone(self.hook("agent-start", tool_input={"prompt": "fix the fee"}, **call))
        write(project, "app/fee.py", "FEE = 2\n")
        write(project, "app/fee_test.py", "assert True\n")
        output = self.hook("agent-diff", tool_response={"content": [{"type": "text", "text": "done"}]}, **call)
        text = output["hookSpecificOutput"]["additionalContext"]
        self.assertIn("SUBAGENT DIFF", text)
        self.assertIn("R0/R1 `git diff --stat`", text)
        self.assertIn("R2/R3 the full `git diff -- app/fee.py`", text)
        self.assertIn("Read the new files: app/fee_test.py", text)
        self.assertNotIn("other.py", text, "the main thread's earlier change is not the subagent's")

    def test_a_background_subagent_is_reviewed_when_its_notification_arrives(self):
        project, git = self.git_project()
        call = {"cwd": str(project), "tool_name": "Agent", "tool_use_id": "toolu_bg"}
        self.hook("agent-start", tool_input={"prompt": "fix the fee"}, **call)
        launched = {"isAsync": True, "status": "async_launched", "agentId": "a1"}
        self.assertIsNone(self.hook("agent-diff", tool_response=launched, **call), "nothing is known at launch")
        write(project, "app/fee.py", "FEE = 3\n")
        git("commit", "-q", "-am", "subagent fix")
        notification = ("<task-notification><task-id>a1</task-id><tool-use-id>toolu_bg</tool-use-id>"
                        "<status>completed</status></task-notification>")
        text = self.context_of(notification)
        self.assertIn("It also committed: `git diff --stat ", text)
        self.assertEqual(self.context_of(notification), "", "a repeated notification without new changes adds nothing")

    def test_a_subagent_that_changed_nothing_or_ran_outside_a_repository_adds_nothing(self):
        project, _ = self.git_project()
        for cwd in (str(project), str(make_temp_dir(self))):
            with self.subTest(cwd=cwd):
                call = {"cwd": cwd, "tool_name": "Agent", "tool_use_id": "toolu_ro"}
                self.hook("agent-start", tool_input={"prompt": "read the spec"}, **call)
                self.assertIsNone(self.hook("agent-diff", tool_response={"content": []}, **call))

    def test_a_subagent_cannot_load_the_skills_that_route_plan_or_delegate(self):
        for skill in ("dev-orchestrate", "delegate-subagent", "superpowers:brainstorming", "writing-plans"):
            with self.subTest(skill=skill):
                denied = self.hook("skill", agent_id="a9", tool_name="Skill", tool_input={"skill": skill})
                reason = denied["hookSpecificOutput"]["permissionDecisionReason"]
                self.assertIn("never loads", reason)
                self.assertIn("DLG-003", reason)
        self.assertIsNone(self.hook("skill", agent_id="a9", tool_name="Skill", tool_input={"skill": "code-style"}))
        self.assertIsNone(self.hook("skill", tool_name="Skill", tool_input={"skill": "dev-orchestrate"}),
                          "the main thread routes with it")

    def test_a_long_subagent_result_gets_one_size_line(self):
        long_result = "fact\n" * 1500
        output = self.hook("agent-diff", cwd=str(self.home), tool_name="Agent", tool_use_id="toolu_x",
                           tool_response={"content": [{"type": "text", "text": long_result}]})
        self.assertIn("SUBAGENT RESULT: this result is 7k characters", output["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook("agent-diff", cwd=str(self.home), tool_name="Agent", tool_use_id="toolu_y",
                                    tool_response={"content": [{"type": "text", "text": "short"}]}))
        notification = ("<task-notification><tool-use-id>toolu_z</tool-use-id><status>completed</status>"
                        "<result>%s</result></task-notification>" % long_result)
        self.assertIn("SUBAGENT RESULT", self.context_of(notification))

    def test_page_hints_stop_after_three_per_session(self):
        page = {"tool_name": "Bash", "tool_input": {"command": "sed -n '1,500p' app.py"}}
        hinted = [self.hook("gate", cwd=str(self.home), **page) for _ in range(5)]
        self.assertEqual(sum(1 for output in hinted if output), 3)

    def test_whole_file_reads_get_a_hint_for_size_saved_output_and_repeats(self):
        project = make_temp_dir(self)
        big = write(project, "plan.md", "line\n" * 12000)
        medium = write(project, "calc.php", "<?php\n" * 4000)
        saved = write(project, "s1/tool-results/b7ylnu3gn.txt", "out\n" * 6000)
        write(project, ".knowledge/INDEX.md", "# index")

        def read(path, **extra):
            output = self.hook("read", cwd=str(project), tool_name="Read", tool_input=dict(file_path=str(path), **extra))
            return output["hookSpecificOutput"]["additionalContext"] if output else ""

        self.assertIn(".knowledge/build.py --search", read(big))
        self.assertIn("saved tool output", read(saved))
        self.assertEqual(read(big, offset=1, limit=200), "", "a ranged read needs no hint")
        self.assertEqual(read(medium), "")
        self.assertEqual(read(medium), "")
        self.assertIn("read whole 3 times", read(medium))
        self.assertEqual(read(write(project, "small.py", "x = 1\n")), "")

    def launch(self, tool_use_id, description="Read the spec", agent_id=None):
        """Write an Agent call to the transcript and run the PreToolUse hook for it; the decision or None."""
        tool_input = {"description": description, "prompt": "Goal: ..."}
        with self.transcript.open("a") as handle:
            handle.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": tool_use_id, "name": "Agent", "input": tool_input}]}}) + "\n")
        extra = {"agent_id": agent_id} if agent_id else {}
        output = self.hook("agent-start", cwd=str(self.home), tool_name="Agent", tool_use_id=tool_use_id,
                           tool_input=tool_input, **extra)
        return (output or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def model_hint_of(self, tool_input, **extra):
        output = self.hook("agent-start", cwd=str(self.home), tool_name="Agent", tool_use_id="toolu_m",
                           tool_input=tool_input, **extra)
        return (output or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_a_smaller_model_on_r2_r3_work_gets_a_model_hint(self):
        for prompt in ("task308: migration with tables runs, device_runs",
                       "task307: SecretRef `keychain:<name>`, never store secret values",
                       "Sửa phân quyền màn hình thanh toán"):
            with self.subTest(prompt=prompt):
                hint = self.model_hint_of({"prompt": prompt, "model": "sonnet"})
                self.assertIn("MODEL HINT", hint)
                self.assertIn("`model: sonnet`", hint)
                self.assertIn("without a `model` override", hint)
        self.assertIn("MODEL HINT", self.model_hint_of({"prompt": "add a payment refund", "model": "haiku"}))

    def test_the_model_hint_stays_quiet_without_a_smaller_model_or_r2_r3_words(self):
        self.assertEqual(self.model_hint_of({"prompt": "task308: migration for runs"}), "", "no override: main model")
        self.assertEqual(self.model_hint_of({"prompt": "task308: migration", "model": "opus"}), "")
        self.assertEqual(self.model_hint_of({"prompt": "rename the fee constant", "model": "sonnet"}), "")
        self.assertEqual(self.model_hint_of({"prompt": "add a migration", "model": "sonnet"}, agent_id="a1"), "",
                         "a subagent's own launch is not the main thread's model choice")

    def test_a_second_subagent_waits_for_the_plan_dialog(self):
        self.user_prompt("Chấm lại evidence no75 và viết summary")
        self.assertIsNone(self.launch("a1"), "one subagent needs no dialog")
        self.assertEqual(self.launch("a2"), "deny")
        self.use_tool("AskUserQuestion", questions=[{"question": "🤖 Subagent · E2E no75: chạy thế nào?"}])
        self.assertIsNone(self.launch("a3"))

    def test_a_batch_brief_asks_before_batch_one_and_notifications_keep_the_answer(self):
        self.user_prompt("Chạy E2E no75")
        self.assertEqual(self.launch("b1", "E2E no75 batch 1/3"), "deny")
        self.use_tool("AskUserQuestion", questions=[{"question": "🤖 Subagent · E2E no75: 3 batch hay 1 agent?"}])
        self.assertIsNone(self.launch("b2", "E2E no75 batch 1/3"))
        with self.transcript.open("a") as handle:
            handle.write(json.dumps({"type": "user", "message": {"role": "user", "content":
                                     "<task-notification>batch 1 done</task-notification>"}}) + "\n")
        self.assertIsNone(self.launch("b3", "E2E no75 batch 2/3"), "the answer covers the whole request")

    def test_a_prompt_that_chose_the_plan_and_subagents_themselves_are_not_asked(self):
        self.user_prompt("Đọc 3 module này, chạy song song nhé")
        self.launch("c1")
        self.assertIsNone(self.launch("c2"))
        self.user_prompt("Đọc tiếp 2 tài liệu")
        self.launch("d1", agent_id="sub1")
        self.assertIsNone(self.launch("d2", agent_id="sub1"))

    def test_evidence_images_are_read_from_output_and_raw_or_older_copies_are_denied_once(self):
        project = make_temp_dir(self)
        write(project, "evidence/no63_5/checklist.json", "{}")
        case = "evidence/no63_5/no63_5-TC01_main"
        framed = write(project, f"{case}/output/step01_list.png", "png")
        raw = write(project, f"{case}/raw/step01_list.webp", "webp")
        old_step = write(project, f"{case}/step02_total.png", "png")
        old_resized = write(project, f"{case}/ai/step02_total.png", "png")
        tester = write(project, f"{case}/IMG_0012.jpg", "jpg")
        elsewhere = write(project, "docs/screen.png", "png")

        def read(path):
            output = self.hook("read", cwd=str(project), tool_name="Read", tool_input={"file_path": str(path)})
            return output.get("hookSpecificOutput", {}) if output else {}

        self.assertEqual(read(framed), {}, "output/ holds the framed image the model judges, whole")
        self.assertEqual(read(tester), {}, "a tester's screenshot is judged as given")
        denied = read(raw)
        self.assertEqual(denied.get("permissionDecision"), "deny")
        self.assertIn(str(framed), denied["permissionDecisionReason"])
        for older in (old_step, old_resized):
            reason = read(older)["permissionDecisionReason"]
            self.assertIn("evidence prepare --case", reason)
            self.assertIn("output/", reason)
        self.assertEqual(read(raw), {}, "a second Read of the same file passes")
        self.assertEqual(read(elsewhere), {}, "images outside an evidence task are not touched")


if __name__ == "__main__":
    unittest.main()


class WindowsCompatibilityTest(unittest.TestCase):
    """What a Windows host sends: UTF-8 JSON on a cp1252 console, backslash paths, a PowerShell tool."""

    def setUp(self):
        self.home = make_temp_dir(self)
        self.transcript = write(self.home, "session.jsonl", "")

    def raw_hook(self, sub, payload, console="cp1252"):
        env = home_env(self.home, PYTHONIOENCODING=console)
        env.pop("SKILL_GATE", None)
        env.pop("PYTHONUTF8", None)
        data = json.dumps(dict({"session_id": "w1", "transcript_path": str(self.transcript)}, **payload), ensure_ascii=False)
        completed = subprocess.run([sys.executable, str(GATE), sub], input=data.encode("utf-8"),
                                   capture_output=True, env=env, check=False, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = completed.stdout.decode("utf-8")
        return json.loads(output) if output.strip() else None

    def test_vietnamese_prompt_is_routed_on_a_cp1252_console(self):
        context = self.raw_hook("prompt", {"prompt": "Xóa các khảo sát test khỏi danh sách kết quả"})
        self.assertIn("change-database", context["hookSpecificOutput"]["additionalContext"])

    def test_deny_with_a_non_ascii_path_is_written_on_a_cp1252_console(self):
        self.raw_hook("prompt", {"prompt": "Sửa lỗi truy vấn"})
        decision = self.raw_hook("gate", {"tool_name": "Edit", "tool_input": {"file_path": "app/Trần/dịch_vụ.py",
                                                                              "new_string": "return []"}})
        self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_backslash_paths_in_skipped_folders_are_not_gated(self):
        self.raw_hook("prompt", {"prompt": "Sửa lỗi truy vấn"})
        for path in ("C:\\repo\\node_modules\\lib\\index.js", "C:\\repo\\.git\\hooks\\x.py",
                     "C:\\Users\\me\\AppData\\Local\\Temp\\claude\\scratchpad\\scratch.py"):
            self.assertIsNone(self.raw_hook("gate", {"tool_name": "Edit", "tool_input": {"file_path": path}}), path)

    def test_powershell_commands_are_gated_like_bash(self):
        self.raw_hook("prompt", {"prompt": "Sửa lỗi truy vấn"})
        decision = self.raw_hook("gate", {"tool_name": "PowerShell", "tool_input": {"command": "python -m pytest -q"}})
        self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("test-safely", decision["hookSpecificOutput"]["permissionDecisionReason"])

    def test_skill_read_by_a_windows_path_counts_as_loaded(self):
        loaded = set()
        line = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {
            "file_path": "C:\\Users\\me\\.claude\\skills\\code-style\\SKILL.md"}}]}}
        transcript = write(self.home, "read.jsonl", json.dumps(line) + "\n")
        skill_gate.scan_file(str(transcript), {}, loaded)
        self.assertIn("code-style", loaded)

    def test_settings_saved_with_a_bom_are_read(self):
        write(self.home, ".claude/settings.json",
              "\ufeff" + json.dumps({"enabledPlugins": {"superpowers@claude-plugins-official": True}}))
        env = home_env(self.home)
        completed = subprocess.run([sys.executable, "-c", ("import importlib.util,sys;"
                                    "s=importlib.util.spec_from_file_location('g',sys.argv[1]);g=importlib.util.module_from_spec(s);"
                                    "s.loader.exec_module(g);print(g.superpowers_enabled())"), str(GATE)],
                                   capture_output=True, text=True, encoding="utf-8", env=env, check=False)
        self.assertEqual(completed.stdout.strip(), "True", completed.stderr)


INSTALL = REPO_ROOT / "tools" / "skill-gate" / "install.py"
install_spec = importlib.util.spec_from_file_location("skill_gate_install", INSTALL)
gate_install = importlib.util.module_from_spec(install_spec)
install_spec.loader.exec_module(gate_install)


class HookCommandTest(unittest.TestCase):
    """The command written into settings.json must start Python on the user's OS."""

    def test_posix_command_is_unchanged(self):
        self.assertEqual(gate_install.hook_command("/home/a b/.claude/hooks/skill-gate.py", windows=False),
                         "python3 '/home/a b/.claude/hooks/skill-gate.py'")

    def test_windows_command_uses_the_py_launcher_and_double_quotes(self):
        command = gate_install.hook_command("C:\\Users\\First Last\\.claude\\hooks\\skill-gate.py",
                                            windows=True, py_launcher="C:\\Windows\\py.exe")
        self.assertEqual(command, 'py -3 "C:/Users/First Last/.claude/hooks/skill-gate.py"')
        self.assertNotIn("'", command, "cmd.exe does not understand single quotes")

    def test_windows_without_the_launcher_uses_the_installing_interpreter(self):
        command = gate_install.hook_command("C:\\h\\skill-gate.py", windows=True, py_launcher="",
                                            executable="C:\\Python313\\python.exe")
        self.assertEqual(command, '"C:/Python313/python.exe" "C:/h/skill-gate.py"')

    def test_shell_tools_on_windows_are_gated(self):
        matcher = gate_install.hook_entries("/h/skill-gate.py")["PreToolUse"][0]["matcher"]
        self.assertIn("PowerShell", matcher.split("|"))

    def test_reads_have_their_own_non_blocking_hook(self):
        read_group = gate_install.hook_entries("/h/skill-gate.py")["PreToolUse"][1]
        self.assertEqual(read_group["matcher"], "Read")
        self.assertTrue(read_group["hooks"][0]["command"].endswith(" read"))
