#!/usr/bin/env python3
"""Skill gate: make Claude load the right skills with the Skill tool, at the right time.

Skills are routed by WHAT THE DEVELOPER ASKS FOR, never by class names or file contents:
  - the request  - the user's prompt (accent-insensitive Vietnamese + English) decides the domain and
                   superpowers skills; a code edit additionally needs the base edit skills (BASE_EDIT)
  - the command  - running tests, a database CLI or a commit needs test-safely / change-database / review-code
The skills' own descriptions carry Vietnamese triggers too, so Claude matches them natively; the
hooks are the safety net. They set a floor: Claude still loads whatever else the task touches.

Subcommands (hook payload JSON on stdin):
  prompt    UserPromptSubmit  -> route the request; tell Claude which skills it touches
  gate      PreToolUse        -> deny code edits / test, DB, commit commands until routed skills are loaded; a
                                 shell command that prints a large page, file or diff gets a one-line read hint
  read      PreToolUse Read   -> read hint for a whole large file, a saved tool output or a file read again; an
                                 E2E evidence image outside <case>/output/ is denied once (E2E-018)
  skill     PreToolUse Skill  -> deny a subagent dev-orchestrate, delegate-subagent and the planning skills
  agent-start PreToolUse Agent/Task -> record the repository state a subagent starts from; deny a second subagent
                                 (or a `batch N/M` brief) until the user picked the plan in a dialog (DLG-006);
                                 a MODEL HINT when a haiku/sonnet brief names DB, secret, auth or money work
  agent-diff  PostToolUse Agent/Task -> name the files a foreground subagent changed and the diff to review by risk,
                                 and flag a result over 4k characters; a background subagent gets the same when its
                                 <task-notification> arrives
  subagent  SubagentStart     -> tell a subagent to load its own skills
  compact   SessionStart      -> after compaction: soft reminder (loaded skills stay valid)
  stop      Stop              -> block finishing a request whose skills were neither loaded nor validly skipped, or a
                                 "Skills applied" list naming skills that were never loaded (once per stop); skills
                                 that only govern changing code are not asked for a turn that changed no code
  handoff-prompt UserPromptSubmit           -> record the request in <project>/.devskills/handoff.md
  handoff-save   Stop, PreCompact, SessionEnd -> refresh that file: git state, skills, the reply's key lines
  handoff-start  SessionStart               -> prune old gate state; point a new session at the project's open work
  The handoff commands run even with SKILL_GATE=off; DEVSKILLS_HANDOFF=off turns them off.
  handoff-start also rebuilds a STALE .knowledge index in a detached `knowledge-refresh <root>` process, only when
  .knowledge/build.py equals the installed generator; DEVSKILLS_KNOWLEDGE_AUTO=off turns that off.
  It creates a missing index the same way. The first code edit asks for a missing docs/project-brief.md
  (DEVSKILLS_BRIEF_AUTO=off).

The prompt hook also asks Claude to offer /compact or /clear once each time the context passes another
700k tokens; env SKILL_GATE_COMPACT_AT=<tokens> changes the step, 0 turns the hint off.

Inside a subagent (payload with agent_id) the gate asks only for the skills of the action itself: routing and the
main request's areas were handled by the main thread, whose brief names the domain skills (DLG-003). Only the
subagent's own Skill calls count, because a fresh subagent never holds the main thread's skill content.

No command does anything in the suite's own repository (is_own_source).
Escape hatch: env SKILL_GATE=off, or `touch ~/.claude/state/skill-gate/disabled`.
Every error path fails open (never blocks the user because the hook itself broke).
"""
import glob
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import unicodedata

HOME = os.path.expanduser("~")
STATE_DIR = os.path.join(HOME, ".claude", "state", "skill-gate")

ALL_SKILLS = [
    "dev-orchestrate", "discover-codebase", "design-change", "change-database",
    "design-api", "implement-backend", "implement-frontend", "verify-ui",
    "design-reliability", "review-performance", "review-security", "test-safely",
    "design-infrastructure", "write-maintainable-code", "code-style", "index-project-knowledge",
    "review-code", "e2e-evidence", "task-spec", "code-documentation", "delegate-subagent",
]
BASE_EDIT = ["dev-orchestrate", "discover-codebase", "write-maintainable-code", "code-style"]

# superpowers process skills, combined with devskills: dev-orchestrate routes first, then the process
# skill (how to work), then the domain skills (what rules apply), then verification before handover.
SP_DEBUG = "superpowers:systematic-debugging"
SP_BRAINSTORM = "superpowers:brainstorming"
SP_TDD = "superpowers:test-driven-development"
SP_PLAN = "superpowers:writing-plans"
SP_VERIFY = "superpowers:verification-before-completion"
SP_RECEIVE_REVIEW = "superpowers:receiving-code-review"
SUPERPOWERS = [SP_DEBUG, SP_BRAINSTORM, SP_TDD, SP_PLAN, SP_VERIFY, SP_RECEIVE_REVIEW]

# These skills have their own verification or evidence phase.
AFTER_WORK = {"verify-ui", "review-code", "e2e-evidence", SP_VERIFY}
BUSINESS_AREAS = {"change-database", "implement-backend", "design-api", "design-reliability", "review-security"}
STOP_REQUIRED = BUSINESS_AREAS | {"dev-orchestrate", "design-infrastructure", "test-safely", "verify-ui", "e2e-evidence"}
# Skills whose rules govern only changing code or running tests. Measured over one month of the user's sessions:
# about 360 Stop blocks, most for these skills on turns that only answered, researched or reported; each block
# re-sent the whole context (about 250k tokens) once more. A turn without a code edit, test, DB or commit
# command, or delegated work, is not asked for them at Stop.
CHANGE_ONLY = set(BASE_EDIT[2:]) | {"review-code", "test-safely", SP_TDD, SP_VERIFY}
# Suggested when a request starts, never a reason to block Stop. Measured 2026-11-02 to 2026-12-22: 442 Stop blocks,
# 52 led to a skill load; replayed on the prompts since 2026-12-02, these two generic process skills lead the blocks
# that remained. test-safely and review-code, which hold the rules for changed code, stay required.
STOP_SUGGESTED = {SP_TDD, SP_VERIFY}
# Every dialog the gate asks for offers this answer: the user ends the request there, with no further work.
STOP_OPTION = "Không làm gì nữa"
STOP_OPTION_RULE = ("Last option: \"%s\" (in the user's language); if picked, do nothing more and end the turn"
                    % STOP_OPTION)


def superpowers_enabled():
    """True when the superpowers plugin is enabled in the user's Claude Code settings.

    Its skills are required only then: requiring a skill that cannot be loaded would block every edit.
    """
    try:
        with open(os.path.join(HOME, ".claude", "settings.json"), encoding="utf-8-sig") as fh:
            plugins = json.load(fh).get("enabledPlugins") or {}
    except Exception:
        return False
    return any(name.split("@")[0] == "superpowers" and on is True for name, on in plugins.items())

CODE_EXT = {
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".py", ".kt",
    ".kts", ".java", ".swift", ".dart", ".go", ".rs", ".php", ".rb", ".cs", ".sql",
    ".css", ".scss", ".html", ".gradle", ".tf",
}
SKIP_PARTS = (
    "/.claude/", "/.devskills/", "/.knowledge/", "/node_modules/", "/.git/",
    "/.playwright-mcp/", "/private/tmp/", "/tmp/", "/scratchpad/", "/build/", "/dist/",
    "/.next/", "/graphify-out/", "/.codegraph/",
    "/tools/skill-gate/",  # the gate's own source holds the patterns below and would match itself
)


def portable_path(path):
    """Lowercase path with forward slashes, so SKIP_PARTS also match Windows paths (C:\\repo\\node_modules\\…)."""
    return (path or "").replace("\\", "/").lower()

# --------------------------------------------------------------------------- 1. the request
# Keywords are matched on accent-folded lowercase text ("Xóa dữ liệu" -> "xoa du lieu"), so they are
# written without accents. Multi-word keywords avoid folded collisions ("bang" = table/equal, "trang"
# = page/state), which is why several areas list phrases instead of single words.
PROMPT_AREAS = {
    "change-database": [
        # Deleting or listing records is a data change even when nobody says "database" (dev-orchestrate's
        # own example: "delete test surveys from the result list").
        "danh sach", "nhap du lieu", "xuat du lieu", "bao cao",
        "thong ke", "re:(them|xoa|doi|sua)\\s+cot",
        "database", "db", "csdl", "co so du lieu", "du lieu", "data", "sql", "query", "truy van", "migration",
        "migrate", "schema", "bang du lieu", "table", "cot du lieu", "column", "index", "khoa ngoai",
        "khoa chinh", "foreign key", "transaction", "lock", "deadlock", "ban ghi", "record",
        "xoa du lieu", "xoa ban ghi", "backup", "restore", "sao luu", "khoi phuc", "room db", "prisma", "orm",
        "crud", "sqlite", "postgres", "mysql", "mongodb", "redis",
        "khoa ban ghi", "toan ven du lieu", "chi muc", "phan trang du lieu", "connection pool",
        "rollback", "upsert", "soft delete", "nang cap schema",
    ],
    "design-api": [
        "api", "endpoint", "webhook", "rest", "graphql", "openapi", "swagger", "route", "status code", "idempotent", "idempotency", "phan trang", "pagination",
        "request body", "response body", "http header", "ma loi", "hop dong api",
    ],
    "implement-backend": [
        "api", "backend", "back end", "server", "may chu", "service", "job", "batch", "cron", "scheduler",
        "worker", "upload", "tai len", "xu ly nen", "background", "chay ngam", "dong bo", "sync",
        "nghiep vu", "business logic", "controller", "handler", "middleware", "hangfire", "celery",
    ],
    "implement-frontend": [
        "re:trang(?!\\s+thai)", "setting", "cai dat", "dieu khoan", "gioi thieu", "app", "ung dung",
        "apk", "ipa", "aab",
        "man hinh", "giao dien", "ui", "ux", "screen", "page", "trang web", "trang chu", "component", "form",
        "nut", "button", "layout", "responsive", "dark mode", "theme", "css", "mobile", "android", "ios",
        "compose", "swiftui", "react", "nextjs", "next js", "vue", "widget", "lockscreen", "man hinh khoa",
        "hien thi", "menu", "dialog", "popup", "tab", "icon", "font", "mau sac", "animation", "web",
        "vo layout", "vo giao dien", "xuong dong", "tran chu", "can le", "khoang cach", "co chu",
        "loading state", "empty state", "error state", "accessibility", "a11y", "tablet", "tailwind",
    ],
    "verify-ui": [
        "kiem tra ui", "kiem tra giao dien", "kiem tra responsive", "review ui", "review ux", "review giao dien",
        "review man hinh", "review layout", "ui review", "ux review", "visual review", "check ui", "inspect ui",
        "chup man hinh", "chup anh ui", "screenshot", "visual regression", "vo layout", "vo giao dien", "tran chu",
    ],
    "design-reliability": [
        "re:google\\s+driv\\w*", "drive", "backup", "sao luu", "khoi phuc", "restore", "upload", "tai len",
        "retry", "thu lai", "timeout", "het thoi gian", "queue", "hang doi", "outbox", "fallback",
        # Not "push" alone: in the user's requests it is git's ("commit + push + install").
        "thanh toan", "payment", "email", "sms", "web push", "notification", "thong bao", "nhac nho", "reminder",
        "google drive", "firebase", "external", "ben thu ba", "third party", "goi api", "ket noi",
        # Duplicate effects only: "trùng lặp" / "duplicate" alone is usually duplicated code (write-maintainable-code).
        "mat ket noi", "offline", "dong bo", "sync", "chay hai lan", "tao trung", "ghi trung",
        "duplicate request", "duplicate payment", "duplicate charge", "duplicate message", "duplicate job",
        "gui trung", "chay trung", "mat mang", "dut ket noi", "thu lai tu dong", "circuit breaker",
        "partial failure", "compensation", "dead letter",
    ],
    "review-security": [
        "bao mat", "security", "dang nhap", "login", "logout", "dang ky", "signup", "auth", "mat khau",
        # "token" alone is usually the LLM's ("ôtis ưu token"): it counts only next to an auth word.
        "access token", "refresh token", "api token", "bearer token",
        "re:tokens?\\b.*\\b(?:dang\\s+nhap|login|auth\\w*|xac\\s+thuc|jwt|bearer|oauth|refresh|api|session|phien|csrf|cookie)",
        "re:(?:dang\\s+nhap|login|auth\\w*|xac\\s+thuc|jwt|bearer|oauth|refresh|api|session|phien|csrf|cookie)\\b.*\\btokens?",
        "password", "phan quyen", "quyen", "permission", "role", "phien dang nhap", "session token", "cookie", "cors", "xss",
        "injection", "secret", "api key", "ma hoa", "encrypt", "du lieu ca nhan", "privacy", "oauth", "jwt",
        "xac thuc", "xac quyen", "kiem soat truy cap", "authorization", "authentication", "csrf",
        "ssrf", "rate limit", "multi tenant", "multi-tenant", "tenant isolation", "path traversal",
    ],
    "review-performance": [
        "cham", "slow", "hieu nang", "performance", "toi uu", "optimize", "memory", "bo nho", "leak",
        "cache", "n+1", "thread", "async", "lag", "giat", "treo", "hang", "cpu", "tai nhanh",
        "ro ri bo nho", "ton bo nho", "qua tai", "nghen", "thread pool", "connection pool",
        "latency", "throughput", "bottleneck", "profiling",
    ],
    "test-safely": [
        "test", "kiem thu", "e2e", "unit test", "playwright", "tdd", "mock", "seed", "chay test",
        "viet test", "regression", "fixture",
        "kiem chung", "tai hien", "reproduce", "repro", "smoke test", "integration test", "snapshot test",
    ],
    "task-spec": [
        # A ticket's written plan from its requirement, not code work itself.
        "require.md", "plan.html", "sub task", "sub_tasks", "subtask", "tao spec", "viet spec", "write spec",
        "chia task", "break task", "estimate task",
        r"re:(?:plan|ke hoach|spec|dac ta)\s+(?:(?:cho|for)\s+)?(?:ticket|task)",
    ],
    "write-maintainable-code": [
        "docstring", "jsdoc", "tsdoc", "phpdoc", "javadoc", "godoc", "kdoc", "xml doc", "doc comment",
        "viet comment", "them comment", "sua comment", "comment code", "chu thich", "tai lieu code",
        "document code", "code documentation", "refactor", "code sach", "de bao tri", "code trung lap",
    ],
    "code-style": [
        "dat ten", "doi ten bien", "doi ten ham", "naming", "coding style", "code style", "convention", "lambda",
    ],
    "e2e-evidence": [
        # Running or verifying a test checklist with screenshots per step. Writing an E2E suite is test-safely;
        # A screenshot to judge a layout is verify-ui.
        "chay e2e", "run e2e", "verify e2e", "teste2e", "test e2e", "chay playwright", "run playwright",
        "tao checklist", "create checklist",
        "test thu cong", "manual test", "chup anh tung step", "chup anh tung buoc",
        "chup man hinh tung step", "chup man hinh tung buoc", "screenshot tung step", "test theo checklist",
        "danh gia ok", "ok hay ng", "ok/ng",
    ],
    "design-change": [
        "thiet ke", "design", "de xuat", "proposal", "phuong an", "kha thi", "feasibility", "ke hoach", "plan",
        "spec", "dac ta", "estimate", "uoc luong", "kien truc", "architecture", "adr", "backlog",
        "danh gia anh huong", "impact", "tac dong", "anh huong",
        "chia task", "giai phap", "tradeoff", "trade-off", "decision memo", "technical proposal",
    ],
    "review-code": [
        "review", "ra soat", "pull request", "merge request", "diff", "commit", "truoc khi merge",
        "tu review", "kiem tra code", "code review", "truoc khi ban giao",
    ],
    "index-project-knowledge": [
        # Project documents, not product features ("tạo pdf" is a feature): only words that name the docs.
        "tai lieu", "docs", "specs", "requirement", "yeu cau du an", "dac ta yeu cau", "file thiet ke",
        "knowledge index", "index tai lieu", "tai lieu du an", "file excel", "file word", "file pdf",
    ],
    "discover-codebase": [
        "tim trong code", "tim code", "doc code", "doc source", "xem code", "code nay chay", "codebase",
        "luong hien tai", "trace flow", "trace code",
    ],
    "design-infrastructure": [
        "terraform", "aws", "gcp", "vpc", "subnet", "iam", "rds", "ec2", "kubernetes", "k8s", "cloudformation",
        "ha tang", "infrastructure", "cloud sql",
        "security group", "cloud run", "cloudformation", "pulumi", "bucket", "ecs", "gke",
    ],
}
# Verbs that make a prompt a piece of work (not a question about something). Without one the
# areas are only suggested; with one they are required by the end of the request.
WORK_WORDS = [
    "them", "sua", "fix", "trien khai", "implement", "viet", "tao", "xay dung", "build", "code",
    # Not "lam" alone: "làm sao" / "để làm gì" ask how/why. Only imperative uses count.
    "lam di", "lam luon", "lam tiep", "lam lai", "lam giup", "hay lam",
    "refactor", "xoa", "doi", "thay doi", "change", "update", "cap nhat", "nang cap", "chuyen", "tich hop",
    "integrate", "add", "remove", "review", "ra soat", "test", "kiem thu", "kiem tra", "thiet ke", "design",
    "de xuat", "phan tich", "analyze", "danh gia", "uoc luong", "estimate", "spec", "ke hoach", "plan",
    "toi uu", "optimize", "debug", "commit", "deploy", "port", "ho tro", "bo sung", "gop", "tach",
    # Requests phrased as wishes or needs ("nên có", "cần", "muốn", "giúp") are work too.
    # Not "can"/"nen" alone: "ko cần" (no need) and "nên không" are questions, not requests.
    "nen co", "nen them", "can them", "can sua", "muon", "giup", "yeu cau", "chinh sua", "hien thi", "rename",
    "kiem chung", "tai hien", "reproduce", "repro", "chay", "run", "chup", "screenshot", "check", "verify",
    "doc", "read", "tim", "find", "xem", "inspect", "trace", "len plan", "write", "create", "document",
]
# Phrases removed before matching because a keyword inside them means something else
# ("chính sách bảo mật" is a privacy-policy page, not security work).
IGNORED_PHRASES = re.compile(r"chinh\s+sach\s+bao\s+mat|privacy\s+policy|trang\s+thai")
# Phrases removed for one area only when they name work owned by another skill.
AREA_IGNORED_PHRASES = {
    "review-code": re.compile(r"\breview\s+(?:lai\s+)?(?:giao\s+dien|ui|ux|man\s+hinh|layout)\b|\b(?:ui|ux|visual)\s+review\b"),
    "change-database": re.compile(
        r"\bindex\s+(?:(?:cho|for)\s+)?(?:tai\s+lieu|docs)\b|\bknowledge\s+index\b"
        r"|\b(?:data|du\s+lieu)\s+(?:tu|cua|from|of)\s+claude(?:\s+code)?\b"),
    "index-project-knowledge": re.compile(r"\btai\s+lieu\s+code\b"),
    # LLM tokens ("tiết kiệm token", "token usage", "prompt tokens") are a cost topic, not authentication.
    # From the user's own requests: "tối ưu ở đây là về token/context agent", "tối ưu token quota".
    "review-security": re.compile(
        r"\b(?:tiet\s+kiem|ton|ngon|so|dem|luong|het|giam|toi\s+uu|save|saving|reduce|fewer|count)\s+(?:\w+\s+){0,2}tokens?\b"
        r"|\btokens?\s+(?:usage|budget|count|limit|cost|quota|agent|llm|claude)\b"
        r"|\b(?:llm|model|prompt|context|output|input|agent)\s+tokens?\b|\btokens?\s*/\s*context\b|\bcontext\s*/\s*tokens?\b"),
}
BUILD_WORDS = [
    "them", "sua", "fix", "trien khai", "implement", "viet", "tao", "xay dung", "build",
    "lam di", "lam luon", "lam tiep", "lam lai", "lam giup", "hay lam",
    "refactor", "xoa", "doi", "thay doi", "cap nhat", "nang cap", "tich hop", "add", "remove", "toi uu",
    "port", "bo sung", "gop", "tach", "write", "create", "rename", "document",
]
# Process signals for superpowers. A bug report is work even when phrased as a question ("vì sao ... ko được").
BUG_WORDS = [
    "bug", "sua loi", "bi loi", "gap loi", "bao loi", "loi khi", "fix", "crash", "khong chay", "ko chay",
    "khong duoc", "ko duoc", "ko dc", "khong hoat dong", "ko hoat dong", "sai", "fail", "failed", "failing",
    "error", "exception", "debug", "broken", "hong", "khong hien", "ko hien", "tra ve sai", "bi sai",
    # Not "vì sao" / "tại sao" alone: users ask why about designs and choices far more than about failures.
]
FEATURE_WORDS = [
    "chuc nang", "tinh nang", "feature", "y tuong", "xay dung", "tao moi", "app moi", "man hinh moi",
    "trang moi", "phien ban", "version", "co the them",
]
PLAN_WORDS = ["ke hoach", "plan", "lo trinh", "roadmap", "nhieu buoc", "spec", "dac ta", "backlog", "chia task"]
REVIEW_FEEDBACK_WORDS = [
    "review comment", "nhan xet", "gop y", "feedback", "reviewer", "codex review", "ket qua review",
    "comment tren pr", "sua theo review",
]


def fold(text):
    """Lowercase, đ -> d, strip accents: 'Xóa dữ liệu' -> 'xoa du lieu'."""
    text = (text or "").lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _words_re(words):
    """One regex for a keyword list; an entry starting with 're:' is a raw regex, the rest are literal."""
    def one(word):
        return word[3:] if word.startswith("re:") else re.escape(word).replace(r"\ ", r"\s+")
    alternatives = "|".join(one(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(r"(?<![a-z0-9])(" + alternatives + r")(?![a-z0-9])")


# A request phrased as a confirmation question ("chỉ sửa UI ... đúng ko", "đã sửa xong?") asks about work,
# it does not order it; an imperative marker ("... đi", "giúp", "hãy") turns it back into a request.
QUESTION_PHRASES = (
    r"(dung\s+(ko|khong)|phai\s+(ko|khong)|chua|xong|nghia\s+la\s+sao|la\s+sao|de\s+lam\s+gi|lam\s+gi|la\s+gi"
    r"|o\s+dau|the\s+nao|ra\s+sao|bao\s+nhieu|roi\s+chu|dung\s+chu|nua\s+(ko|khong))"
    r"(\s+(vay|a|nhi|ha|the|day|z|ha|chu))*")
QUESTION_TAIL_RE = re.compile(QUESTION_PHRASES + r"\W*$")
# The same phrase right before a "?" anywhere: "... là sao nhỉ? subagent" is a question with a topic tag after it.
QUESTION_MARK_RE = re.compile(r"(?<![a-z0-9])" + QUESTION_PHRASES + r"\s*\?")
IMPERATIVE_RE = re.compile(r"(?<![a-z0-9])(di|giup|hay|vui\s+long|nhe|luon|please)(?![a-z0-9])")
# A prompt that ends as a question ("… ko?", "… ?") asks about work. It orders a code change only with an imperative
# marker, a polite "có thể … ko?" or an action verb that opens a clause. The areas it names apply either way.
QUESTION_END_RE = re.compile(r"(?:\?|(?<![a-z0-9])(?:ko|khong))\W*$")
POLITE_REQUEST_RE = re.compile(r"\b(?:co\s+the|can\s+you|could\s+you)\b")
AUDIT_QUESTION_RE = re.compile(
    r"^(?:check|kiem\s+tra|ra\s+soat|xem|doc|inspect|review|read)\b.*?"
    r"(?:\bxem\s+co\b|\bxem\b[^?]*\b(?:ko|khong)\b|\bwhether\b|\bif\b[^?]*\b(?:can|could|possible)\b)"
)
EXPLICIT_ACTION_RE = re.compile(
    r"(?:^|[,.!?;\n]|\b(?:roi|sau\s+do|va|then|and)\b|\bneu\b[^,.!?;\n]*?\bthi\b)\s*"
    r"(?:(?:hay|please|giup\s+toi)\s+)?"
    r"(?:sua|fix|trien\s+khai|implement|them|add|xoa|remove|doi|rename|cap\s+nhat|update|"
    r"toi\s+uu|optimize|viet|write|chay|run|tao|create)\b"
)
DOC_TYPO_RE = re.compile(
    r"^(?:(?:hay|please)\s+)?(?:sua|fix|correct)\s+(?:(?:a|the)\s+)?"
    r"(?:typos?|loi\s+chinh\s+ta)\s+(?:trong|in)\s+\x60?[^\s\x60]+\.md\x60?[.!]?\s*$"
)
NON_EDIT_RE = re.compile(
    r"\b(?:khong|ko|do\s+not|don['’]t|without)\s+(?:sua|thay\s+doi|edit|modify|fix|change)\b"
    r"|\b(?:review|ra\s+soat)\s+(?:cac\s+)?thay\s+doi\b"
)
LOCAL_RENAME_RE = re.compile(
    r"(?:(?:hay|please)\s+)?(?:sua\s+typo\s+trong\s+ten\s+bien|"
    r"doi\s+ten\s+(?:mot\s+)?bien\s+(?:noi\s+bo|cuc\s+bo)|"
    r"rename\s+(?:a|one|the)\s+local\s+variable(?:\s+in\s+a\s+(?:python\s+)?function)?)[.!]?"
)
# Claude Code wraps pasted text as <pasted_content id="…">…</pasted_content id="…">. A pasted checklist, log or
# document names many areas and imperatives that are not the user's request, so only the user's own words are
# routed; the pasted text is routed only when the message contains nothing else.
PASTED_RE = re.compile(r'<pasted_content id="([^"]*)">(.*?)</pasted_content id="\1">', re.DOTALL)
# The harness delivers background-task results and reminders as user-turn messages. Their text (tool output,
# agent reports) is not a request: routing it would replace the user's real requirement with keywords from logs.
SYSTEM_BLOCK_RE = re.compile(r"<(task-notification|system-reminder)>.*?</\1>", re.DOTALL)


def without_system_blocks(prompt):
    return SYSTEM_BLOCK_RE.sub(" ", prompt or "")


def own_words(prompt):
    """The user's own text of a prompt, or the pasted text when the user wrote nothing besides it."""
    own = PASTED_RE.sub(" ", without_system_blocks(prompt))
    if own.strip():
        return own
    return " ".join(m.group(2) for m in PASTED_RE.finditer(without_system_blocks(prompt)))

PROMPT_AREA_RES = {skill: _words_re(words) for skill, words in PROMPT_AREAS.items()}
WORK_RE = _words_re(WORK_WORDS)
BUILD_RE = _words_re(BUILD_WORDS)
BUG_RE = _words_re(BUG_WORDS)
FEATURE_RE = _words_re(FEATURE_WORDS)
PLAN_RE = _words_re(PLAN_WORDS)
REVIEW_FEEDBACK_RE = _words_re(REVIEW_FEEDBACK_WORDS)
PLAN_REQUEST_RE = re.compile(
    r"^(?:(?:hay|please|giup|vui\s+long)\s+)?(?:"
    r"(?:(?:len|lap|viet|tao|write|create(?:\s+a)?)\s+)?(?:ke\s+hoach|plan|spec|dac\s+ta|roadmap|backlog)|"
    r"chia\s+task|phan\s+tich\s+yeu\s+cau|(?:estimate|uoc\s+luong)\s+task)\b"
)
DOC_READ_RE = re.compile(r"^(?:doc|read|xem|open|tim|find)\s+(?:(?:the|file)\s+)*(?:spec|plan\.html|require\.md)\b")
FOLLOW_UP_RE = _words_re(["lam di", "lam luon", "lam tiep", "sua luon di", "tiep tuc", "go ahead", "continue"])
# From the user's own requests: research ("nghiên cứu các repo … có thể tối ưu được nữa ko") asks for findings, not
# edits, unless an explicit action follows a conjunction ("…, rồi sửa luôn").
RESEARCH_RE = re.compile(
    r"^(?:(?:hay|please|giup(?:\s+toi)?)\s+)?(?:nghien\s+cuu|tim\s+hieu|khao\s+sat|research|investigate)\b")
# A clarification sent while a request runs ("tóm lại mục đích …", "tối ưu ở đây là …") continues that request and
# adds what its own words touch.
CLARIFY_RE = re.compile(r"^(?:tom\s+lai|y\s+(?:toi|minh)\s+la|nghia\s+la|muc\s+dich)\b|\bo\s+day\s+(?:la|nghia\s+la)\b")
ARTIFACT_ONLY_RE = re.compile(r"\b(?:tao|create|build|cap\s+nhat|update)\s+(?:(?:a|the)\s+)?(?:checklist|(?:knowledge\s+)?index)\b")
TEST_AUTHORING_RE = re.compile(r"\b(?:viet|write|them|add)\s+(?:(?:them|cac|an?|some)\s+)*(?:test|e2e|unit\s+test)\b")
TEST_EXECUTION_RE = re.compile(r"\b(?:chay|run|verify)\s+(?:(?:lai|the)\s+)*(?:test|e2e|playwright)\b")
DATA_DELETE_RE = _words_re([
    (r"re:(?:xoa|delete)\s+(?:(?:cac|all|the)\s+)*(?:khao\s+sat|surveys?|du\s+lieu|records?|"
     r"nguoi\s+dung|users?|khach\s+hang|customers?|don\s+hang|orders?)"),
])
DOC_REQUEST_RE = re.compile(
    r"\b(?:them|viet|bo\s+sung|add|write)\s+(?:(?:them|cac|an?|more)\s+)*"
    r"(?:comment[s]?|docstring[s]?|chu\s+thich|ghi\s+chu|jsdoc|tsdoc|phpdoc|javadoc|kdoc)\b"
)


# New material to read or work to run beside the main thread: delegate-subagent (DLG-001) keeps it out of the
# main context. Advice only: it never blocks an edit.
DELEGATION_RE = re.compile(
    r"\b(?:doc|read|phan\s+tich|analy[sz]e|tom\s+tat|summari[sz]e|tong\s+hop|doi\s+chieu|kiem\s+tra|ra\s+soat|"
    r"check|review|so\s+sanh|compare)\s+"
    r"(?:lai\s+)?(?:(?:toan\s+bo|het|tat\s+ca|ca|all|the\s+whole|whole|entire|cac|nhieu)\s+)+"
    r"(?:folder|thu\s+muc|tai\s+lieu|docs?|documents?|source|repo|module|files?|spec|log|task|man\s+hinh|api|endpoint)"
    r"|\b(?:tom\s+tat|summari[sz]e)\s+(?:(?:the|cac)\s+)?(?:folder|thu\s+muc|tai\s+lieu|documents?|docs|files?|spec|log)"
    r"|\b(?:doc|read)\s+(?:(?:file|them)\s+)?(?:tai\s+lieu|spec|excel|pdf|word)"
    r"|\b(?:tim|find|liet\s+ke|list)\s+(?:moi|tat\s+ca|het|all|every)\b"
    r"|\bsong\s+song\b|\bchay\s+nen\b|\bo\s+nen\b|\bin\s+parallel\b|\bin\s+the\s+background\b"
    r"|\bsub\s*-?\s*agents?\b|\btach\s+agent\b|\bdelegate\b"
)
DELEGATION_HINT = (
    "\nFor large reads or independent runs, load delegate-subagent (if available). Small lookups stay in the main thread. "
    "Use scripts or background commands for deterministic work. Group work that needs a subagent by related material "
    "(at most 3 in parallel, never one per item). Start fresh for self-contained work, resume the same agent for "
    "follow-up, and fork only when most of the parent conversation is needed (DLG-001..004). Announce each launch "
    "as `▶ Session <what> · model <m> · effort <e>` and each return as `✔ Session <what> · model <m> · effort <e> · "
    "<result>` (effort `default` = not passed)."
)


def area_text(skill, text):
    """The request text one area is matched against, without the phrases another skill owns."""
    ignored = AREA_IGNORED_PHRASES.get(skill)
    if ignored is None:
        return text
    return ignored.sub(" ", text)


def route_prompt(prompt):
    """Read a user request into routing signals.

    areas: domain skills whose keywords occur; work: it asks for work, not only a question;
    build: the work changes code; bug / feature / plan / review_feedback: which process applies.
    """
    text = fold(own_words(prompt)).strip()
    if text.startswith("[request interrupted"):
        text = ""  # Claude Code's own marker, not a request
    matched = IGNORED_PHRASES.sub(" ", text)
    edit_text = NON_EDIT_RE.sub(" ", text)
    bug = bool(BUG_RE.search(edit_text))
    asks_only = bool(QUESTION_TAIL_RE.search(text) or QUESTION_MARK_RE.search(text)) and not IMPERATIVE_RE.search(text)
    audit_question = bool(AUDIT_QUESTION_RE.search(text) and not EXPLICIT_ACTION_RE.search(edit_text))
    asks_only = asks_only or audit_question
    areas = [skill for skill, pattern in PROMPT_AREA_RES.items() if pattern.search(area_text(skill, matched))]
    if audit_question and AREA_IGNORED_PHRASES["review-security"].search(matched):
        performance_text = re.sub(r"\b(?:toi\s+uu|optimize)\b", " ", matched)
        if "review-performance" in areas and not PROMPT_AREA_RES["review-performance"].search(performance_text):
            areas.remove("review-performance")
    plan_only = bool(PLAN_REQUEST_RE.search(text))
    writes_tests = bool(TEST_AUTHORING_RE.search(text))
    runs_tests = bool(TEST_EXECUTION_RE.search(text))
    artifact_only = bool(ARTIFACT_ONLY_RE.search(text)) and set(areas) <= {"e2e-evidence", "index-project-knowledge"}
    document_typo = bool(DOC_TYPO_RE.fullmatch(text))
    research = bool(RESEARCH_RE.search(text)) and not EXPLICIT_ACTION_RE.search(edit_text)
    asks_about_work = bool(QUESTION_END_RE.search(text)) and not (
        IMPERATIVE_RE.search(text) or POLITE_REQUEST_RE.search(text) or EXPLICIT_ACTION_RE.search(edit_text))
    build = bool(BUILD_RE.search(edit_text)) and not (
        plan_only or artifact_only or document_typo or research or asks_about_work)
    clarification = bool(CLARIFY_RE.search(text))

    if DELEGATION_RE.search(text):
        # Listed first so it is loaded before anything is read into the main context.
        areas.insert(0, "delegate-subagent")
    if DATA_DELETE_RE.search(text) and "change-database" not in areas:
        areas.append("change-database")
    if DOC_READ_RE.search(text):
        areas = [skill for skill in areas if skill not in {"task-spec", "design-change"}]
        areas.append("index-project-knowledge")
    if plan_only:
        areas = [skill for skill in areas if skill not in {"e2e-evidence", "verify-ui"}]
    if writes_tests and not runs_tests and "e2e-evidence" in areas:
        areas.remove("e2e-evidence")
    if "implement-frontend" in areas:
        visual_review = "verify-ui" in areas
        ui_e2e = "e2e-evidence" in areas and not plan_only
        asks_how_to_change = "lam sao" in text or "how to" in text
        if visual_review or ui_e2e or (not writes_tests and (build or asks_how_to_change)):
            areas.append("verify-ui")
        if (visual_review or ui_e2e or writes_tests) and (not build or writes_tests):
            areas.remove("implement-frontend")

    # A plan may describe future edits, tests and UI. Its output is the plan itself.
    if plan_only and "design-change" not in areas:
        areas.append("design-change")
    if (writes_tests or runs_tests or "e2e-evidence" in areas) and "test-safely" not in areas:
        areas.append("test-safely")
    documentation_only = bool(DOC_REQUEST_RE.search(text)) and areas == ["write-maintainable-code"]
    return {
        "areas": dedupe(areas),
        "work": ((bool(WORK_RE.search(text)) or bug or plan_only or bool(FOLLOW_UP_RE.search(text)) or clarification)
                 and not asks_only),
        "audit_question": audit_question,
        "build": build and not asks_only,
        "bug": bug,
        "feature": bool(FEATURE_RE.search(text)),
        "plan": plan_only or (bool(PLAN_RE.search(text)) and "design-change" in areas and "task-spec" in areas),
        "documentation": bool(DOC_REQUEST_RE.search(text)),
        "delegation": bool(DELEGATION_RE.search(text)),
        "documentation_only": documentation_only,
        "follow_up": bool(FOLLOW_UP_RE.fullmatch(text.rstrip(".!? ").removeprefix("ok "))),
        "clarification": clarification,
        "document_typo": document_typo,
        "local_rename": bool(build and LOCAL_RENAME_RE.fullmatch(text)),
        "review_feedback": bool(REVIEW_FEEDBACK_RE.search(text)),
    }


def skills_for_request(route, with_superpowers=False):
    """The full set a request needs by its end: dev-orchestrate's routing, plus superpowers' process skills."""
    areas = route["areas"]
    if route.get("document_typo"):
        return ["dev-orchestrate"]
    # Topic-free follow-ups inherit only when cmd_prompt recognizes a continuation.
    if route["follow_up"] or (not areas and not (route["work"] and route["build"])):
        return []
    req = ["dev-orchestrate"]
    if route["build"] or route["plan"] or route["bug"]:
        req.append("discover-codebase")
    req += areas
    if route["feature"] or route["plan"]:
        req.append("design-change")
    if route["build"]:
        req += ["write-maintainable-code", "code-style"]
        if not BUSINESS_AREAS.isdisjoint(areas):
            req.append("test-safely")
        req.append("review-code")
    process = []
    if with_superpowers:
        # A ticket's plan is task-spec's plan.html (ROUTE-002); brainstorming and writing-plans would write a
        # second design/plan file under docs/superpowers/.
        plan_owned_by_task_spec = "task-spec" in areas
        if route["bug"] and not route["plan"]:
            process.append(SP_DEBUG)
        elif route["feature"] and not plan_owned_by_task_spec:
            process.append(SP_BRAINSTORM)
        if route["plan"] and not plan_owned_by_task_spec:
            process.append(SP_PLAN)
        if route["review_feedback"]:
            process.append(SP_RECEIVE_REVIEW)
        if route["build"] and not route["documentation_only"] and not route["local_rename"]:
            req.append(SP_TDD)
        if route["build"] and not route["local_rename"]:
            req.append(SP_VERIFY)
    return dedupe(req[:1] + process + [s for s in req[1:] if s not in AFTER_WORK]
                  + [s for s in req[1:] if s in AFTER_WORK])


# --------------------------------------------------------------------------- 2. the command
TEST_CMD_RE = re.compile(
    r"\b(pytest|unittest|vitest|jest|mocha|playwright\s+test|(npm|pnpm|yarn|bun)\s+(run\s+)?test\w*|go\s+test"
    r"|cargo\s+test|gradlew?\s+[^|;&]*\b(test|connected\w*Test|check)\w*|xcodebuild\s+[^|;&]*\btest|phpunit"
    r"|rspec|dotnet\s+test|mvn\s+[^|;&]*\btest|ds\.py\s+run-tests)", re.IGNORECASE)
E2E_CMD_RE = re.compile(r"\b(?:playwright\s+test|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:e2e|test:e2e))\b", re.IGNORECASE)
DB_CMD_RE = re.compile(
    r"\b(psql|mysql|sqlite3|mongosh|redis-cli|prisma\s+(migrate|db)|manage\.py\s+(migrate|makemigrations|flush|dbshell)"
    r"|alembic|flyway|liquibase|knex\s+migrate|sequelize\s+db|artisan\s+(migrate|db))\b", re.IGNORECASE)
COMMIT_RE = re.compile(r"\bgit\s+commit\b")
_EXT_ALT = "|".join(sorted(e[1:] for e in CODE_EXT))
BASH_WRITE_RE = re.compile(r"(?:>>?|\btee\s+(?:-a\s+)?)\s*['\"]?([^\s'\";|&<>]+\.(?:%s))\b" % _EXT_ALT)
INPLACE_RE = re.compile(r"\b(sed\s+-i|perl\s+-[a-z]*i)")
# PowerShell writes: Set-Content/Add-Content/Out-File -Path x.py, or the positional path after the cmdlet.
POWERSHELL_WRITE_RE = re.compile(r"\b(?:set-content|add-content|out-file|new-item)\b[^|;]*?['\"]?([^\s'\";|&<>]+\.(?:%s))\b"
                                 % _EXT_ALT, re.IGNORECASE)
SHELL_TOOLS = ("Bash", "PowerShell")
CODE_TOKEN_RE = re.compile(r"['\"]?([^\s'\";|&<>]+\.(?:%s))\b" % _EXT_ALT)


# --------------------------------------------------------------------------- state + transcript
def read_payload():
    try:
        # Hosts send UTF-8; a Windows console code page (cp1252/cp932) must not decode it.
        return json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
    except Exception:
        return {}


def disabled():
    return os.environ.get("SKILL_GATE") == "off" or os.path.exists(os.path.join(STATE_DIR, "disabled"))


def emit(obj):
    sys.stdout.write(json.dumps(obj))  # ASCII escapes: safe on any console code page
    sys.exit(0)


def norm(name):
    return (name or "").split(":")[-1].strip()


def dedupe(items):
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def state_path(session_id):
    return os.path.join(STATE_DIR, re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown") + ".json")


def load_state(session_id):
    try:
        with open(state_path(session_id)) as fh:
            state = json.load(fh)
        # Older hook copies could persist code-documentation as a blocking requirement.
        for key in ("last_request", "request_required"):
            if key in state:
                state[key] = [skill for skill in state[key] if skill != "code-documentation"]
        return state
    except Exception:
        return {}


def save_state(session_id, st):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(state_path(session_id), "w", encoding="utf-8") as fh:
            json.dump(st, fh)
    except Exception:
        pass


def scan_file(path, offsets, loaded):
    """Incrementally scan a transcript; add skill names loaded via Skill tool or SKILL.md reads."""
    if not path or not os.path.exists(path):
        return
    start = offsets.get(path, 0)
    if start > os.path.getsize(path):
        start = 0
    with open(path, "rb") as fh:
        fh.seek(start)
        for raw in fh:
            if b'"Skill"' not in raw and b"SKILL.md" not in raw:
                continue
            try:
                d = json.loads(raw)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            content = d.get("message", {}).get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if part.get("type") != "tool_use":
                    continue
                inp = part.get("input") or {}
                if part.get("name") == "Skill":
                    loaded.add(norm(inp.get("skill")))
                elif part.get("name") in ("Read",) + SHELL_TOOLS:
                    for m in re.finditer(r"skills(?:/|\\\\)+([a-z-]+)(?:/|\\\\)+SKILL\.md", json.dumps(inp)):
                        loaded.add(m.group(1))
        offsets[path] = fh.tell()


def subagent_loaded_skills(p):
    """Skills a subagent loaded in its own transcript; None when that transcript cannot be found.

    Nothing is saved to the session state: the main thread's state must not gain skills only a subagent holds.
    """
    tp = p.get("transcript_path")
    sid = p.get("session_id") or ""
    if not tp:
        return None
    path = os.path.join(os.path.dirname(tp), sid, "subagents", "agent-%s.jsonl" % p.get("agent_id"))
    if not os.path.exists(path):
        return None
    loaded = set()
    try:
        scan_file(path, {}, loaded)
    except Exception:
        return None
    return loaded


def loaded_skills(p, st=None):
    sid = p.get("session_id") or ""
    st = st if st is not None else load_state(sid)
    offsets = st.get("offsets", {})
    loaded = set(st.get("loaded", []))
    tp = p.get("transcript_path")
    try:
        scan_file(tp, offsets, loaded)
        agent_id = p.get("agent_id")
        if agent_id and tp:
            scan_file(os.path.join(os.path.dirname(tp), sid, "subagents", "agent-%s.jsonl" % agent_id), offsets, loaded)
    except Exception:
        pass
    st["offsets"], st["loaded"] = offsets, sorted(loaded)
    save_state(sid, st)
    return loaded


# --------------------------------------------------------------------------- routing of an edit
def required_for(path, task=()):
    """Skills a code edit needs for the current request.

    Routing comes from the request (the prompt), never from class names or file contents; skills that
    belong after the work (verify-ui, review-code, verification) are left for the end of the request.
    """
    deferred = AFTER_WORK | {"delegate-subagent"}
    return dedupe(["dev-orchestrate"] + [s for s in task if s not in deferred] + BASE_EDIT[1:])


# Routing and tracing happened in the main thread before it delegated; a subagent repeating them pays the
# skills' tokens again in its own context (measured: 4-18 skill loads per subagent, about 2k tokens each).
MAIN_THREAD_ONLY = {"dev-orchestrate", "discover-codebase"}


def required_for_command(command, task=()):
    """Skills a Bash command needs by what it does; [] when it does nothing the gate cares about."""
    req = []
    e2e = E2E_CMD_RE.search(command)
    if e2e or TEST_CMD_RE.search(command):
        req += ["dev-orchestrate", "test-safely"]
        if e2e:
            req.extend(skill for skill in task if skill in {"e2e-evidence", "verify-ui"})
    if DB_CMD_RE.search(command):
        req += ["dev-orchestrate", "change-database"]
    if COMMIT_RE.search(command):
        req += ["dev-orchestrate", "review-code"]
    targets = [m.group(1) for m in BASH_WRITE_RE.finditer(command)]
    targets += [m.group(1) for m in POWERSHELL_WRITE_RE.finditer(command)]
    if INPLACE_RE.search(command):
        targets += [m.group(1) for m in CODE_TOKEN_RE.finditer(command)]
    for target in targets:
        if not any(part in portable_path(target) for part in SKIP_PARTS):
            req += required_for(target, task)
    return dedupe(req)


# --------------------------------------------------------------------------- hook commands
RULE = (
    "SKILL GATE: load dev-orchestrate first if it is not already loaded. Follow ROUTE-001/002 for process, domain, "
    "implementation and verification phases. Route from the current request and confirmed effects. "
    "Print `Skills: ...` before the first edit and list only loaded skills under `Skills applied`. "
    "For inapplicable inferred skills, report one line: `Skipped skill: <skill>[, <skill>] — <reason>`. "
    "Required safety skills and tool checks still apply. "
    "Load code-documentation for new code that needs documentation or when the user explicitly asks to add comments or docstrings, "
    "if the skill is available. Keep the comments in scope. For routine maintenance, follow write-maintainable-code. "
    "Use scripts for deterministic work. Delegate large new reads and independent work that needs judgment per "
    "delegate-subagent when available. Code edits and test/DB/commit commands are blocked until their skills are loaded."
)


# After the full RULE has been sent once in a session, later prompts get only this prefix.
RULE_REMINDER = "SKILL GATE (rules above still apply):"


def cmd_prompt(p):
    sid = p.get("session_id") or ""
    prompt = p.get("prompt") or ""
    st = load_state(sid)
    subagent_diffs = notified_subagent_diffs(prompt, st)
    if subagent_diffs:
        save_state(sid, st)
    if prompt.strip() and not without_system_blocks(prompt).strip():
        # Only harness notifications: keep the user's current requirement; name a finished subagent's changes.
        if subagent_diffs:
            emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": subagent_diffs}})
        return
    route = route_prompt(prompt)
    areas, is_work = route["areas"], route["work"]
    needed = skills_for_request(route, superpowers_enabled())
    if is_work and route["follow_up"]:
        # A follow-up such as "ok làm đi" / "sửa luôn đi" names no area: it continues the previous request.
        needed = st.get("last_request", [])
        areas = [s for s in needed if s in PROMPT_AREAS]
    elif is_work and route["clarification"]:
        needed = dedupe(st.get("last_request", []) + needed)
        areas = [s for s in needed if s in PROMPT_AREAS]
    if is_work:
        st["last_request"] = needed
    elif route["audit_question"]:
        st.pop("last_request", None)
    # Required by the end of THIS request only when it asks for work; a question gets a suggestion.
    st["request_required"] = needed if is_work else []
    first_prompt = not st.get("rule_sent")
    st["rule_sent"] = True
    save_state(sid, st)
    text = RULE if first_prompt else RULE_REMINDER
    if needed:
        loaded = loaded_skills(p, st)
        deferred = AFTER_WORK if route["build"] else set()
        initial = [s for s in needed if s not in deferred]
        todo = [s for s in initial if norm(s) not in loaded]
        later = [s for s in needed if s in deferred and norm(s) not in loaded]
        if areas and (todo or (later and is_work)):
            text += "\nThis request touches: %s." % ", ".join(areas)
        if todo:
            text += (" %s with the Skill tool before their phase, the ones the next step needs in one message: %s "
                     "(plus any skill actual scope requires). "
                     "Use the skipped-skill format for any inapplicable inferred skill." % ("Load" if is_work else "Likely load",
                                                                                ", ".join(todo)))
        if later and is_work:
            text += f"\nLoad at test or verification time: {', '.join(later)}."
        if is_work and route["build"] and "test-safely" not in needed and "test-safely" not in loaded:
            text += "\nLoad test-safely if you run tests."
    if is_work and route["documentation"]:
        text += "\nThis request explicitly adds code comments or docstrings. Load code-documentation if available."
    if route["delegation"] and not st.get("delegation_hint_sent"):
        text += DELEGATION_HINT
        st["delegation_hint_sent"] = True
        save_state(sid, st)
    hint = compact_hint(p.get("transcript_path"), st)
    if hint:
        text += hint
        save_state(sid, st)
    if subagent_diffs:
        text += "\n" + subagent_diffs
    if text == RULE_REMINDER:
        return  # nothing new to say for this prompt
    emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}})


# --------------------------------------------------------------------------- automatic style routing
# The code-style skill's runtime detects the file's language, its project root's frameworks and the
# repository's style tools; the gate passes that to Claude the first time a (root, language) is edited.
CODE_STYLE_DS_ENV = "DEVSKILLS_CODE_STYLE_DS"
STYLE_HINT_TIMEOUT_SECONDS = 8
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


AGENT_HOME_DIRS = (".claude", ".codex", ".agents")  # where an installed code-style skill is looked up, in order


def code_style_ds(cwd):
    """The code-style skill's ds.py: explicit override, project install, then user installs; None when absent."""
    candidates = [
        os.environ.get(CODE_STYLE_DS_ENV) or "",
        os.path.join(cwd or "", ".claude", "skills", "code-style", "scripts", "ds.py") if cwd else "",
    ]
    for agent_dir in AGENT_HOME_DIRS:
        candidates.append(os.path.join(HOME, agent_dir, "skills", "code-style", "scripts", "ds.py"))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def style_lookup_directory(path, cwd):
    """Where to run the lookup: the session directory when it contains the file, else the file's nearest folder."""
    if cwd and os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(cwd)) + os.sep):
        return cwd
    directory = os.path.dirname(os.path.abspath(path))
    while directory and not os.path.isdir(directory):
        directory = os.path.dirname(directory)
    return directory or None


def style_hint(p, path, st):
    """Context naming the style references for this file; None when already given for its root and language."""
    ds = code_style_ds(p.get("cwd"))
    lookup_directory = style_lookup_directory(path, p.get("cwd"))
    if not ds or not lookup_directory:
        return None
    completed = subprocess.run([sys.executable, ds, "style", "--path", os.path.abspath(path), "--json"],
                               cwd=lookup_directory, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=dict(os.environ, PYTHONUTF8="1"),
                               timeout=STYLE_HINT_TIMEOUT_SECONDS, check=False)
    if completed.returncode != 0:
        return None
    result = json.loads(completed.stdout)
    if not result.get("language"):
        return None
    hint_key = "%s|%s|%s" % (result.get("repository"), result["root"], result["language"])
    hinted = st.setdefault("style_hinted", [])
    if hint_key in hinted:
        return None
    hinted.append(hint_key)
    save_state(p.get("session_id") or "", st)
    references_dir = os.path.join(os.path.dirname(os.path.dirname(ds)), "references")
    frameworks = ", ".join(result["frameworks"]) or "none detected"
    text = ("CODE STYLE (auto-detected from the source): %s is %s in project root `%s` (frameworks: %s). "
            "Before writing it, read %s in %s and apply them." % (
                result["path"], result["language"], result["root"], frameworks,
                ", ".join(result["references"]), references_dir))
    if result.get("style_tools"):
        text += " The repository's own style tools win where they differ: %s." % ", ".join(result["style_tools"])
    return text


# --------------------------------------------------------------------------- Codex
# Codex edits files with apply_patch, whose tool_input.command is the patch text. Codex has no Skill tool and
# its transcript format is not a stable interface, so nothing is enforced there: the hook only adds the style
# references, as non-blocking context, the first time a (root, language) is patched in a session.
CODEX_STATE_DIR = os.path.join(HOME, ".codex", "state", "skill-gate")
PATCH_FILE_RE = re.compile(r"^\*\*\* (?:Add File|Update File|Move to): (.+?)\s*$", re.MULTILINE)


def patch_paths(command):
    """Files an apply_patch command writes: added, updated and the destination of a move; deletions are ignored."""
    return dedupe(PATCH_FILE_RE.findall(command or ""))


def cmd_codex_style(p):
    global STATE_DIR, AGENT_HOME_DIRS
    STATE_DIR = CODEX_STATE_DIR  # Codex sessions keep their own state, apart from Claude Code's.
    AGENT_HOME_DIRS = (".codex", ".agents", ".claude")  # and prefer the skill installed for Codex.
    if p.get("tool_name") != "apply_patch":
        return
    working_directory = p.get("cwd") or os.getcwd()
    st = load_state(p.get("session_id") or "")
    hints = []
    for patched_path in patch_paths((p.get("tool_input") or {}).get("command")):
        path = patched_path if os.path.isabs(patched_path) else os.path.join(working_directory, patched_path)
        lowered_path = portable_path(path)
        if any(part in lowered_path for part in SKIP_PARTS) or os.path.splitext(lowered_path)[1] not in CODE_EXT:
            continue
        hint = style_hint(p, path, st)
        if hint:
            hints.append(hint)
    if hints:
        emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "\n".join(hints)}})


def deny(reason):
    emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                 "permissionDecisionReason": reason}})


def cmd_gate(p):
    """PreToolUse: deny a code edit or a test/DB/commit command until its skills are loaded.

    The main thread needs the skills of its request plus those of the action. A subagent needs only the action's
    skills, loaded in its own transcript (falls back to the session's skills when that cannot be found).
    """
    ti = p.get("tool_input") or {}
    st = load_state(p.get("session_id") or "")
    in_subagent = bool(p.get("agent_id"))
    # A subagent's domain skills come from its brief (DLG-003); of the main request's routing it keeps only the
    # safety areas, so a brief that forgets change-database still cannot edit a query without it.
    task = subagent_safety_skills(st) if in_subagent else st.get("request_required", [])
    read_hint = ""
    if p.get("tool_name") in SHELL_TOOLS:
        command = ti.get("command") or ""
        req = required_for_command(command, task)
        what = "running this command"
        read_hint = shell_read_hint(command, p.get("cwd"), st)
        if read_hint:
            save_state(p.get("session_id") or "", st)
    else:
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        lp = portable_path(path)
        if not path or any(s in lp for s in SKIP_PARTS) or os.path.splitext(lp)[1] not in CODE_EXT:
            return
        req = required_for(path, task)
        what = "editing " + os.path.basename(path)
    loaded = None
    if in_subagent:
        req = [skill for skill in req if skill not in MAIN_THREAD_ONLY]
        loaded = subagent_loaded_skills(p)
    if not req:
        add_context(read_hint)
        return
    if loaded is None:
        loaded = loaded_skills(p, st)
    missing = [s for s in req if norm(s) not in loaded]
    if missing:
        deny("SKILL GATE: your request touches %s. Before %s, load with the Skill tool, all in one message, in this order: "
             "%s. Then state `Skills: ...` and retry." % (
                 ", ".join(s for s in req if s not in BASE_EDIT) or "code", what, ", ".join(missing)))
    if p.get("tool_name") not in EDIT_TOOLS:
        add_context(read_hint)
        return
    notes = [active_project_note(p, path, st), style_hint(p, path, st)]
    add_context("\n".join(note for note in notes if note))


def add_context(text):
    """Pass non-blocking context to Claude before the tool runs; nothing when there is no text."""
    if text:
        emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}})


# --------------------------------------------------------------------------- read hints
# Measured over one month of the user's sessions: Bash output was 75-90% of all tool output; `sed -n` pages alone
# were 5.1M characters (the 169 pages over 8k characters held 38%), whole diffs 0.2-0.35M per project, and the same
# 2,000+ line files were read whole 13-14 times while CodeGraph was called 6 times in 72 sessions. Whatever is read
# stays in the context and is re-sent on every later call, so the hook adds one line of advice; it never blocks.
READ_HINT_LIMIT = 3  # hints of one kind per session
PAGE_LINES_HINT = 200
BIG_READ_BYTES = 40_000
REREAD_BYTES = 15_000
REREAD_COUNT = 3
READ_COUNTS_KEPT = 200  # files tracked per session state, oldest dropped first
NOT_TEXT_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".ipynb"}
SED_RANGE_RE = re.compile(r"\bsed\s+-n\s+['\"]?(\d+)\s*,\s*(\d+)\s*p")
CAT_FILE_RE = re.compile(r"(?:^|[;&|]\s*)cat\s+(?!<<|-)['\"]?([^\s'\";&|<>]+)")
NARROW_PIPE_RE = re.compile(r"\|\s*(?:head|tail|grep|rg|wc|sed|awk|jq)\b")
DIFF_RE = re.compile(r"\bgit\s+(?:diff|show)\b")
DIFF_NARROW_RE = re.compile(r"--(?:stat|shortstat|numstat|name-only|name-status|quiet|exit-code)\b|\s--\s")
CODE_SEARCH_RE = re.compile(r"\bgrep\s+-[a-zA-Z]*r|\brg\s|\bsed\s+-n\b")
READ_HINTS = {
    "page": "READ HINT: this prints about %d lines, and they stay in the context for every later call. Read only the "
            "symbol you need (`codegraph_node`, or `grep -n` then a range under 200 lines) (CTX-005, CTX-010).",
    "file": "READ HINT: %s is %dk characters, and all of it stays in the context for every later call. %s (CTX-010).",
    "diff": "READ HINT: a whole diff stays in the context for every later call. Run `--stat` first, then diff only "
            "the files you need (CTX-010).",
    "codegraph": "READ HINT: this project has a CodeGraph index (.codegraph/). One `codegraph_explore` returns the "
                 "relevant symbols' source; use it before grep + sed loops (CTX-005).",
    "saved": "READ HINT: %s is a saved tool output of %dk characters. Read it with `grep -n`, `tail` or offset/limit, "
             "not whole (CTX-010).",
    "again": "READ HINT: %s has been read whole %d times in this session (%dk characters each). Read only the range "
             "you need with offset/limit or `grep -n` (CTX-010).",
}


def find_upwards(start, name, levels=6):
    """The directory at or above `start` that contains `name`; None when none within `levels`."""
    current = os.path.abspath(start or ".")
    for _ in range(levels):
        if os.path.exists(os.path.join(current, name)):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None


def take_read_hint(st, kind, limit=READ_HINT_LIMIT):
    """True, and counted in the session state, while hints of `kind` remain."""
    counts = st.setdefault("read_hints", {})
    if counts.get(kind, 0) >= limit:
        return False
    counts[kind] = counts.get(kind, 0) + 1
    return True


def file_size(path, cwd):
    """(absolute path, size in bytes); size 0 when the file is missing."""
    full = path if os.path.isabs(path) else os.path.join(cwd or ".", path)
    try:
        return full, os.path.getsize(full)
    except OSError:
        return full, 0


def whole_file_advice(full_path):
    if os.path.splitext(full_path)[1].lower() in CODE_EXT:
        return "Read the symbol you need with `codegraph_node`, or a range with offset/limit."
    # Only the project's own index: the advised command runs from the project folder.
    index_root = find_upwards(os.path.dirname(full_path), os.path.join(".knowledge", "INDEX.md"))
    if index_root and not is_workspace(index_root):
        return 'Find the passage with `python3 .knowledge/build.py --search "<terms>"` and read only the listed lines.'
    return "Read the part you need with offset/limit or `grep -n`."


def shell_read_hint(command, cwd, st):
    """One line per large read in a shell command (page, whole file, diff, search without CodeGraph); '' for none."""
    hints = []
    page = SED_RANGE_RE.search(command)
    page_lines = int(page.group(2)) - int(page.group(1)) + 1 if page else 0
    if page_lines > PAGE_LINES_HINT and take_read_hint(st, "page"):
        hints.append(READ_HINTS["page"] % page_lines)
    whole = CAT_FILE_RE.search(command)
    if whole and not NARROW_PIPE_RE.search(command):
        full, size = file_size(whole.group(1), cwd)
        if size > BIG_READ_BYTES and take_read_hint(st, "file"):
            hints.append(READ_HINTS["file"] % (os.path.basename(full), size // 1000, whole_file_advice(full)))
    if (DIFF_RE.search(command) and not DIFF_NARROW_RE.search(command) and not NARROW_PIPE_RE.search(command)
            and take_read_hint(st, "diff")):
        hints.append(READ_HINTS["diff"])
    if CODE_SEARCH_RE.search(command) and find_upwards(cwd, ".codegraph") and take_read_hint(st, "codegraph", 1):
        hints.append(READ_HINTS["codegraph"])
    return " ".join(hints)


# E2E evidence images (E2E-018): the model judges <case>/output/<name>, the framed step image whole at its captured
# size (the one the report shows), or a tester's screenshot as given. The first Read of a raw/ original, of an older
# run's step image left in the case folder or of its ai/ copy is denied with the output/ path or the command that
# moves it there; a second Read of the same file passes.
EVIDENCE_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
EVIDENCE_OUTPUT_DIR = "output"
EVIDENCE_RAW_DIR = "raw"
EVIDENCE_LEGACY_REVIEW_DIR = "ai"
EVIDENCE_CHECKLIST = "checklist.json"
EVIDENCE_STEP_IMAGE_RE = re.compile(r"^(?:step\d{2}(?:-\d{2})?[a-z]?|extra)_")
EVIDENCE_DENIED_KEPT = 200  # image paths remembered per session state, oldest dropped first
EVIDENCE_IMAGE_DENY = {
    "framed": "E2E-018: %s is not the image to judge. Open the framed step image instead, whole: %s.",
    "move": "E2E-018: %s is not the image to judge. Run `DS evidence prepare --case %s` (e2e-evidence; it moves an "
            "older run's step images into output/), then open %s/output/<name>, whole.",
}


def evidence_case_dir(full_path):
    """(case folder, sub folder name or "") of an E2E evidence image: <task>/<case>/x.png or one in its output/,
    raw/ or ai/ folder, where <task> holds checklist.json; (None, "") for any other image."""
    folder = os.path.dirname(full_path)
    folder_name = os.path.basename(folder)
    sub_folders = (EVIDENCE_OUTPUT_DIR, EVIDENCE_RAW_DIR, EVIDENCE_LEGACY_REVIEW_DIR)
    case_dir = os.path.dirname(folder) if folder_name in sub_folders else folder
    if not os.path.isfile(os.path.join(os.path.dirname(case_dir), EVIDENCE_CHECKLIST)):
        return None, ""
    return case_dir, folder_name if folder_name in sub_folders else ""


def framed_evidence_image(case_dir, image_name):
    """The output/ image with this stem (a raw/ original may be WebP while its step image is PNG), or None."""
    output_dir = os.path.join(case_dir, EVIDENCE_OUTPUT_DIR)
    stem = os.path.splitext(image_name)[0]
    try:
        names = sorted(os.listdir(output_dir))
    except OSError:
        return None
    return next((os.path.join(output_dir, name) for name in names if os.path.splitext(name)[0] == stem), None)


def deny_evidence_image_outside_output(p, full):
    """Deny the first Read of an evidence image that is not the one to judge (E2E-018); True when it was denied.

    Allowed: output/ images and a tester's screenshots in the case folder (names other than stepNN_/extra_).
    """
    case_dir, sub_folder = evidence_case_dir(full)
    name = os.path.basename(full)
    if case_dir is None or sub_folder == EVIDENCE_OUTPUT_DIR:
        return False
    if not sub_folder and not EVIDENCE_STEP_IMAGE_RE.match(name):
        return False
    sid = p.get("session_id") or ""
    st = load_state(sid)
    denied = st.setdefault("evidence_images_denied", [])
    if full in denied:
        return False  # asked twice: let it through
    denied.append(full)
    del denied[:-EVIDENCE_DENIED_KEPT]
    save_state(sid, st)
    framed = framed_evidence_image(case_dir, name)
    if framed and sub_folder == EVIDENCE_RAW_DIR:
        deny(EVIDENCE_IMAGE_DENY["framed"] % (name, framed))
    else:
        deny(EVIDENCE_IMAGE_DENY["move"] % (name, case_dir, case_dir))
    return True


def cmd_read(p):
    """PreToolUse Read: one line of advice for a whole large file, a saved tool output or a file read whole again;
    the first Read of an E2E evidence image outside output/ is denied (E2E-018)."""
    ti = p.get("tool_input") or {}
    path = ti.get("file_path") or ""
    if not path:
        return
    full, size = file_size(path, p.get("cwd"))
    if os.path.splitext(full)[1].lower() in EVIDENCE_IMAGE_EXT and deny_evidence_image_outside_output(p, full):
        return
    if ti.get("limit"):
        return
    if size <= REREAD_BYTES or os.path.splitext(full)[1].lower() in NOT_TEXT_EXT:
        return
    sid = p.get("session_id") or ""
    st = load_state(sid)
    counts = st.setdefault("read_counts", {})
    counts[full] = counts.pop(full, 0) + 1  # re-inserted, so the oldest file is dropped first
    while len(counts) > READ_COUNTS_KEPT:
        counts.pop(next(iter(counts)))
    name = os.path.basename(full)
    hint = ""
    if "/tool-results/" in portable_path(full):
        if take_read_hint(st, "saved"):
            hint = READ_HINTS["saved"] % (name, size // 1000)
    elif counts[full] >= REREAD_COUNT:
        if take_read_hint(st, "again"):
            hint = READ_HINTS["again"] % (name, counts[full], size // 1000)
    elif counts[full] == 1 and size > BIG_READ_BYTES and take_read_hint(st, "file"):
        hint = READ_HINTS["file"] % (name, size // 1000, whole_file_advice(full))
    save_state(sid, st)
    add_context(hint)


# --------------------------------------------------------------------------- subagent diff
# The main thread reviews what a subagent changed, not its whole report or the files it left alone (DLG-005,
# REV-009). Before an Agent/Task call the hook records the repository state; when the agent finishes (PostToolUse in
# the foreground, the <task-notification> of a background agent) it names the files that changed since then and
# the one `git diff` to review. No change, no repository or no tool_use_id: nothing is added.
AGENT_TOOLS = ("Agent", "Task")
AGENT_SNAPSHOTS_KEPT = 10
SNAPSHOT_FILES_MAX = 2000
DIFF_FILES_SHOWN = 15
NOTIFICATION_RE = re.compile(r"<task-notification>(.*?)</task-notification>", re.DOTALL)
NOTIFIED_TOOL_USE_RE = re.compile(r"<tool-use-id>([^<\s]+)</tool-use-id>")
NOTIFIED_RESULT_RE = re.compile(r"<result>(.*?)</result>", re.DOTALL)
# Measured: background results returned to the main thread had a median of 3.2k characters, p90 12.5k, max 26k,
# against a return contract of about 300 words; each stays in the main context for every later call.
RESULT_HINT_CHARS = 4000
RESULT_HINT = ("SUBAGENT RESULT: this result is %dk characters and stays in the context for every later call. Note only "
               "its conclusion and sources, and brief later subagents for at most 300 words (DLG-003).")


def repository_state(cwd):
    """(top, HEAD, {path: [status, size, mtime_ns]}) of the uncommitted files at `cwd`; None outside a repository."""
    top = git_output(cwd, "rev-parse", "--show-toplevel") if cwd and os.path.isdir(cwd) else None
    if not top:
        return None
    status = git_output(top, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if status is None:
        return None
    files, entries = {}, status.split("\0")
    index = 0
    while index < len(entries) and len(files) < SNAPSHOT_FILES_MAX:
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if code[0] in "RC":
            index += 1  # a rename is followed by its old path
        if any(part in portable_path("/" + path) for part in SKIP_PARTS):
            continue
        try:
            info = os.stat(os.path.join(top, path))
            files[path] = [code, info.st_size, info.st_mtime_ns]
        except OSError:
            files[path] = [code, None, None]  # deleted
    return top, git_output(top, "rev-parse", "HEAD") or "", files


# DLG-006: before more than one subagent works on one request, the user picks the plan in a dialog that compares
# it with a single agent (agents, model, estimated input tokens, peak context, risk). Each subagent pays about 33k
# of fixed context per model call, while one agent re-sends everything it read in every later call; which is
# cheaper depends on the work, so the user sees both numbers. Measured 2026-12-04: three E2E judge agents, 2.95M.
MULTI_AGENT_BATCH_RE = re.compile(r"\bbatch\s*\d+\s*/\s*(\d+)", re.IGNORECASE)
# Matched on fold(): the typed prompt already chose the plan, so asking again is noise.
MULTI_AGENT_CHOSEN_RE = re.compile(
    r"\b(?:song song|parallel|(?:nhieu|multiple|many|several|\d+) (?:sub ?)?agents?|(?:1|mot|one|single) (?:sub ?)?agent"
    r"|chay (?:tren )?(?:1|mot) sub)\b")
TASK_NOTIFICATION_PREFIX = "<task-notification>"
MULTI_AGENT_DENY = (
    "DLG-006: this launch (%s) runs more than one subagent for this request, and the user has not picked the plan. Ask "
    "first with AskUserQuestion, title `🤖 Subagent · <what>`: one option per plan (the split you planned, and one "
    "agent or the main thread), each with agents, model, estimated input tokens, peak context and the main risk; "
    "the cheaper plan first as (Recommended). " + STOP_OPTION_RULE + ". Then launch the plan the user picked.")


def record_text(record):
    """The text of a user record, whether its content is a string or a list of text items."""
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text")
    return ""


def is_typed_prompt(record):
    """A prompt the user typed; a background agent's <task-notification> also starts a turn but is not one."""
    return is_turn_start(record) and not record_text(record).lstrip().startswith(TASK_NOTIFICATION_PREFIX)


def assistant_tool_uses(record):
    """The tool calls of an assistant record; empty for any other record."""
    if record.get("type") != "assistant":
        return []
    return [item for item in (record.get("message") or {}).get("content") or []
            if isinstance(item, dict) and item.get("type") == "tool_use"]


def scan_request(records, current_tool_use_id):
    """(subagent launches including the current one, question asked, typed prompt) from records newest first;
    the prompt is None when the records end before the user's last typed prompt."""
    launches, asked = set(), False
    for record in records:
        if is_typed_prompt(record):
            launches.discard(current_tool_use_id)
            return len(launches) + 1, asked, record_text(record)
        for item in assistant_tool_uses(record):
            if item.get("name") in DELEGATING_TOOLS:
                launches.add(item.get("id") or id(item))
            asked = asked or item.get("name") in QUESTION_TOOLS
    launches.discard(current_tool_use_id)
    return len(launches) + 1, asked, None


def request_agent_plan(tp, current_tool_use_id):
    """scan_request over the transcript since the user's last typed prompt; None when it cannot be read or the
    request is longer than the largest scan (never block on a guess).

    Task notifications do not end the scan, so batch 2/3 launched after batch 1 returned still sees the dialog
    the user answered before batch 1. The call being checked counts once, whether or not the host has written it
    to the transcript yet.
    """
    try:
        size = os.path.getsize(tp)
        for scan_bytes in TURN_SCAN_BYTES:
            launches, asked, prompt = scan_request(turn_records_newest_first(tp, size, scan_bytes), current_tool_use_id)
            if prompt is not None or scan_bytes >= size:
                return launches, asked, prompt or ""
    except OSError:
        return None
    return None


def deny_unplanned_multi_agent(p):
    """Deny a subagent launch that makes this request multi-agent before the user picked the plan; True if denied."""
    if p.get("agent_id") or not p.get("transcript_path"):
        return False  # a subagent's own call, or no transcript to judge from
    plan = request_agent_plan(p["transcript_path"], p.get("tool_use_id"))
    if plan is None:
        return False
    launches, asked, prompt = plan
    tool_input = p.get("tool_input") or {}
    batch = MULTI_AGENT_BATCH_RE.search("%s %s" % (tool_input.get("description") or "", tool_input.get("prompt") or ""))
    batch_total = int(batch.group(1)) if batch else 0
    if asked or MULTI_AGENT_CHOSEN_RE.search(fold(prompt)) or (launches < 2 and batch_total < 2):
        return False
    reason = batch.group(0) if batch_total >= 2 else "subagent %d" % launches
    deny(MULTI_AGENT_DENY % reason)
    return True


# DLG-002, SPEC-011: R2/R3 work (DB, secrets, auth, money) runs on the session's own model, a subagent launched
# without a `model` override. Measured 2026-12-04: a plan without risk metadata let the main thread send a
# migration, a secret store and a secret binding to sonnet subagents; the secret type came back never wiped from
# memory. The rule was written down already, so the hook reminds at launch time. It never blocks: read-only work,
# review and E2E judging on a smaller model stay legitimate.
SMALLER_MODELS = ("haiku", "sonnet")
# Matched on fold(); word starts only, so `SecretRef` and `migrations` match while `author` does not.
R2_R3_BRIEF_RE = re.compile(
    r"\b(migrat\w*|transaction\w*|secret\w*|keychain|credential\w*|password\w*|authenticat\w*|authoriz\w*"
    r"|permission\w*|payment\w*|refund\w*|payout\w*|billing|thanh toan|phan quyen|mat khau|bao mat)")
MODEL_HINT = (
    "MODEL HINT: this brief names `%s` and the launch uses `model: %s`. A subagent that edits DB, secrets, auth or "
    "money code (R2/R3) runs on the session's own model: launch it without a `model` override (DLG-002, SPEC-011). "
    "If this one edits such code, stop it and relaunch, or say in one line why %s is enough. Read-only work, review "
    "and E2E judging may stay on %s.")


def model_risk_hint(p):
    """The MODEL HINT for a main-thread launch on a smaller model whose brief names R2/R3 work; "" otherwise."""
    if p.get("agent_id"):
        return ""  # a subagent's own launch is not the main thread's model choice
    tool_input = p.get("tool_input") or {}
    model = (tool_input.get("model") or "").strip().lower()
    if model not in SMALLER_MODELS:
        return ""
    found = R2_R3_BRIEF_RE.search(fold("%s %s" % (tool_input.get("description") or "", tool_input.get("prompt") or "")))
    return MODEL_HINT % (found.group(1), model, model, model) if found else ""


def record_agent_snapshot(p):
    """Save the repository state a subagent starts from, so agent-diff can name only the files it changed."""
    tool_use_id = p.get("tool_use_id")
    state = repository_state(p.get("cwd")) if tool_use_id else None
    if not state:
        return
    sid = p.get("session_id") or ""
    st = load_state(sid)
    snapshots = st.setdefault("agent_snapshots", {})
    snapshots[tool_use_id] = {"top": state[0], "head": state[1], "files": state[2]}
    while len(snapshots) > AGENT_SNAPSHOTS_KEPT:
        snapshots.pop(next(iter(snapshots)))
    save_state(sid, st)


def cmd_agent_start(p):
    """PreToolUse Agent/Task: deny an unplanned second subagent (DLG-006), record the repository state the subagent
    starts from, and remind when R2/R3 work goes to a smaller model (DLG-002)."""
    if deny_unplanned_multi_agent(p):
        return
    record_agent_snapshot(p)
    add_context(model_risk_hint(p))


def subagent_diff_text(snapshot):
    """One line naming what changed since `snapshot`, refreshing it for a resumed agent; '' when nothing changed."""
    state = repository_state(snapshot["top"])
    if not state:
        return ""
    _, head, files = state
    before, head_before = snapshot["files"], snapshot["head"]
    changed = sorted(path for path in set(before) | set(files) if before.get(path) != files.get(path))
    committed = bool(head_before) and head != head_before
    snapshot.update(head=head, files=files)  # a resumed agent reports only what it changes next
    if not changed and not committed:
        return ""
    text = "SUBAGENT DIFF: the subagent's changes are all you review now, not its whole report or unchanged files."
    if changed:
        shown = changed[:DIFF_FILES_SHOWN]
        new = [path for path in shown if files.get(path, [""])[0] == "??"]
        tracked = [path for path in shown if path not in new]
        more = " (+%d more, see `git status`)" % (len(changed) - len(shown)) if len(changed) > len(shown) else ""
        text += " Changed since it started: %s%s." % (", ".join(shown), more)
        if tracked:
            text += (" Review by risk: R0/R1 `git diff --stat`, then the task's Verify and tests, the full diff only on "
                     "a mismatch; R2/R3 the full `git diff -- %s`." % " ".join(shlex.quote(path) for path in tracked))
        if new:
            text += " Read the new files: %s." % ", ".join(new)
    if committed:
        text += " It also committed: `git diff --stat %s..%s` (the full diff for R2/R3)." % (head_before[:12], head[:12])
    return text + " Use review-code before relying on it or continuing (DLG-005, REV-009)."


def response_text(response):
    """The text a foreground Agent/Task call returned to the main thread."""
    if isinstance(response, str):
        return response
    if isinstance(response, dict):
        response = response.get("content") or response.get("result") or ""
        if isinstance(response, str):
            return response
    if isinstance(response, list):
        return "\n".join(item.get("text", "") for item in response if isinstance(item, dict))
    return ""


def finished_agent_notes(tool_use_id, result, st):
    """The diff line and, for a long result, the size line of one finished subagent; [] when neither applies."""
    notes = []
    snapshot = st.get("agent_snapshots", {}).get(tool_use_id or "")
    if snapshot:
        notes.append(subagent_diff_text(snapshot))
    if len(result) > RESULT_HINT_CHARS and take_read_hint(st, "result"):
        notes.append(RESULT_HINT % (len(result) // 1000))
    return [note for note in notes if note]


def cmd_agent_diff(p):
    """PostToolUse Agent/Task: notes on a foreground subagent; a background one is checked on its notification."""
    response = p.get("tool_response")
    if isinstance(response, dict) and (response.get("isAsync") or response.get("status") == "async_launched"):
        return
    sid = p.get("session_id") or ""
    st = load_state(sid)
    notes = finished_agent_notes(p.get("tool_use_id"), response_text(response), st)
    save_state(sid, st)
    if notes:
        emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n".join(notes)}})


def notified_subagent_diffs(prompt, st):
    """Notes for the background subagents whose <task-notification> is in this prompt."""
    notes = []
    for block in NOTIFICATION_RE.findall(prompt):
        tool_use_id = NOTIFIED_TOOL_USE_RE.search(block)
        result = NOTIFIED_RESULT_RE.search(block)
        notes += finished_agent_notes(tool_use_id and tool_use_id.group(1), result.group(1) if result else "", st)
    return "\n".join(notes)


# Routing, planning and delegation stay with the main thread (DLG-003). Measured on 12/2026: 30 of 32 implementer
# subagents loaded dev-orchestrate although their brief and the gate said not to, because the always-loaded rule
# starts with it; each load stays in the subagent's context for about 30 calls.
NEVER_IN_SUBAGENT = {"dev-orchestrate", "delegate-subagent", "brainstorming", "writing-plans"}


def cmd_skill(p):
    """PreToolUse Skill: deny a subagent the skills that route, plan or delegate."""
    if not p.get("agent_id"):
        return
    skill = norm((p.get("tool_input") or {}).get("skill"))
    if skill in NEVER_IN_SUBAGENT:
        deny("SKILL GATE: a subagent never loads %s: the main thread already routed, planned and delegated this work "
             "(DLG-003). Load only the skills your brief's `Skills:` line names, or those the gate asks for." % skill)


# Skills of the main request that a subagent's code edits still need: data, contracts, server logic, external effects
# and security. Process and UI skills stay with the brief, which keeps a subagent to about 4 skill loads.
SUBAGENT_SAFETY_AREAS = BUSINESS_AREAS


def subagent_safety_skills(st):
    """The main request's safety skills, in its routing order."""
    return [skill for skill in st.get("request_required", []) if skill in SUBAGENT_SAFETY_AREAS]


def cmd_subagent(p):
    safety = subagent_safety_skills(load_state(p.get("session_id") or ""))
    safety_note = (" This request touches %s: code edits are also blocked until they are loaded." % ", ".join(safety)
                   if safety else "")
    emit({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": (
        "SKILL GATE: fresh subagents do not inherit loaded skill content. A read-only task (read, search, summarize) that "
        "edits nothing and runs no test, database or commit command needs none: keep your context for the task. "
        "Otherwise load, all in one message before working, exactly the skills your brief's `Skills:` line names; "
        "without that line, only the domain skills of what you touch (code edits: write-maintainable-code and "
        "code-style; tests: test-safely; database: change-database). Code edits and test/DB/commit commands are "
        "blocked until they are loaded. "
        "Routing, planning and delegation stay with the main thread: never load dev-orchestrate or "
        "process skills such as brainstorming, writing-plans and delegate-subagent. "
        "Code lookup (CTX-005): with codegraph_* MCP tools or a .codegraph/ index, start with one codegraph_explore; "
        "grep/Read only to confirm a detail or before editing exact lines. Report only skills you actually loaded."
        + safety_note)}})


def cmd_compact(p):
    # Soft reminder only: loaded skills stay "loaded" for the gate after compaction.
    if (p.get("source") or "") != "compact":
        return
    # The summary may drop the rule and hints sent earlier: send them again on the next prompt.
    sid = p.get("session_id") or ""
    st = load_state(sid)
    st.pop("rule_sent", None)
    st.pop("delegation_hint_sent", None)
    st.pop("compact_hint_step", None)
    save_state(sid, st)
    emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": (
        "SKILL GATE: context was compacted. Skills already loaded stay valid for the gate; if you no longer "
        "remember a skill's rules for the area you are working on, re-invoke it with the Skill tool.")}})


# Every model call re-sends the whole conversation, so a long session costs more per call than the work it does:
# The hint offers /compact or /clear at each threshold step. The hook cannot run either command.
# Measured on long main sessions: 800-930k tokens, mostly retained thinking; an idle cache expiry re-wrote up to
# 892k tokens in one call. The user chose one hint per 700k tokens (CTX-010).
COMPACT_HINT_STEP_TOKENS = 700_000
TRANSCRIPT_TAIL_BYTES = 400_000


def last_context_tokens(tp):
    """Tokens sent with the latest model call (input + cache read + cache write); 0 when unknown."""
    if not tp or not os.path.exists(tp):
        return 0
    with open(tp, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        fh.seek(max(0, fh.tell() - TRANSCRIPT_TAIL_BYTES))
        lines = fh.read().splitlines()
    for raw in reversed(lines):
        if b'"usage"' not in raw:
            continue
        try:
            usage = json.loads(raw).get("message", {}).get("usage") or {}
        except Exception:
            continue
        tokens = (usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
                  + usage.get("cache_creation_input_tokens", 0))
        if tokens:
            return tokens
    return 0


def compact_hint(tp, st):
    """One line asking Claude to offer /compact or /clear, once per COMPACT_HINT_STEP_TOKENS step; updates st."""
    try:
        step_tokens = int(os.environ.get("SKILL_GATE_COMPACT_AT", COMPACT_HINT_STEP_TOKENS))
    except ValueError:
        step_tokens = COMPACT_HINT_STEP_TOKENS
    tokens = last_context_tokens(tp)
    step = tokens // step_tokens if step_tokens > 0 else 0
    if step < 1 or step <= st.get("compact_hint_step", 0):
        return ""
    st["compact_hint_step"] = step
    return ("\nCONTEXT: about %dk tokens are re-sent on every call. Before other work, ask the user with the "
            "interactive question tool. Question: one line, `🧠 Context · %dk tokens: what next?`; put the reason as a "
            "`-` list in the option previews, never in the question line. Options in this order: continue; "
            "\"I will run `/compact`\" to keep working on this task; \"I will run `/clear`\" before a new one. "
            "%s. Say "
            "that one of them helps before stepping away (an idle cache expiry writes the whole context again). "
            "You cannot run either command: on compact or clear, stop and wait for the user. No such tool: "
            "one line at the start of your reply instead (CTX-010)."
            % (tokens // 1000, tokens // 1000, STOP_OPTION_RULE))


def last_assistant_text(tp):
    with open(tp, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        fh.seek(max(0, fh.tell() - 400000))
        lines = fh.read().splitlines()
    for raw in reversed(lines):
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if d.get("type") == "assistant":
            c = d.get("message", {}).get("content")
            if isinstance(c, list):
                text = "\n".join(x.get("text", "") for x in c if x.get("type") == "text")
                if text:
                    return text
    return ""


# Delegated work may edit code in the subagent's own transcript, so it counts as a change.
DELEGATING_TOOLS = ("Agent", "Task", "Workflow")
# Tail sizes read while looking for the turn's start; a turn longer than the last one counts as changed.
TURN_SCAN_BYTES = (1_000_000, 8_000_000, 64_000_000)


def is_turn_start(record):
    """A prompt the user typed (or a slash command): not a tool result, skill body, hook note or compaction summary."""
    if record.get("type") != "user" or record.get("isMeta") or record.get("isCompactSummary"):
        return False
    content = (record.get("message") or {}).get("content")
    if isinstance(content, list):
        return not any(isinstance(item, dict) and item.get("type") == "tool_result" for item in content)
    return isinstance(content, str)


def tool_use_changes_code(name, tool_input):
    """True when a tool call edits a code file, runs a test/DB/commit command or delegates work."""
    if name in DELEGATING_TOOLS:
        return True
    if name in SHELL_TOOLS:
        return bool(required_for_command(tool_input.get("command") or ""))
    if name in EDIT_TOOLS:
        path = portable_path(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        return bool(path) and not any(s in path for s in SKIP_PARTS) and os.path.splitext(path)[1] in CODE_EXT
    return False


def record_changes_code(record):
    """True when an assistant record holds a tool call that changes code."""
    if record.get("type") != "assistant":
        return False
    return any(isinstance(item, dict) and item.get("type") == "tool_use"
               and tool_use_changes_code(item.get("name"), item.get("input") or {})
               for item in (record.get("message") or {}).get("content") or [])


def turn_records_newest_first(tp, size, scan_bytes):
    """The parsed records in the last `scan_bytes` of the transcript, newest first."""
    with open(tp, "rb") as fh:
        fh.seek(max(0, size - scan_bytes))
        lines = fh.read().splitlines()
    if scan_bytes < size:
        lines = lines[1:]  # the first line may start mid-record
    for raw in reversed(lines):
        try:
            yield json.loads(raw)
        except ValueError:
            continue


def turn_has(tp, record_matches):
    """Whether a record of the turn since the user's last prompt matches; True when the transcript cannot tell.

    Both callers read True as the safe answer: keep the code-change requirements, or skip the dialog block.
    """
    try:
        size = os.path.getsize(tp)
        for scan_bytes in TURN_SCAN_BYTES:
            for record in turn_records_newest_first(tp, size, scan_bytes):
                if is_turn_start(record):
                    return False
                if record_matches(record):
                    return True
            if scan_bytes >= size:
                return False  # the whole transcript is one turn without a match
    except OSError:
        return True  # unreadable transcript
    return True  # the turn is longer than the largest scan


def turn_changed_code(tp):
    """Whether the turn since the user's last prompt changed code; True when the transcript cannot tell (fail safe)."""
    return turn_has(tp, record_changes_code)


# How a reply reports its skills. "Skills applied: a (RULE-001), b" claims use. A clause that says a skill was not used
# ("Skipped skill: a, b — reason", "Không nạp a vì …") explains, and is no claim unless a rule ID follows the name.
# Measured up to 2026-12-24: 88 of 91 blocks for unloaded claims hit such an explanation.
SKILL_NAME = r"(?:superpowers:[a-z-]+|[a-z]+(?:-[a-z]+)+)(?![\w-])"
SKIPPED_SKILL_RE = re.compile(
    r"\bskipped skills?\b[\s:*_`]*(%s(?:[\s*_`]*(?:,|/|\band\b|\bvà\b)[\s*_`]*%s)*)([^\r\n]*)"
    % (SKILL_NAME, SKILL_NAME), re.IGNORECASE)
NAME_WITH_RULE_RE = re.compile(r"(%s)[\s`*:(—–-]*[A-Z][A-Z0-9]*-\d{3}" % SKILL_NAME)
NOT_USED_RE = re.compile(r"\b(?:skip(?:ped)?|bo qua|khong|ko|chua|not|no|without|\w+n['’]t)\b")  # matched on fold()
BRACKETS_RE = re.compile(r"\([^()\r\n]*\)")
CLAUSE_END_RE = re.compile(r"[\r\n]+|(?<=[.!?;。])\s+")


def skipped_skills(text):
    """Skills named by `Skipped skill: <skill>[, <skill>] — <reason>`, without prefix; no reason means no skip."""
    skipped = set()
    for names, reason in SKIPPED_SKILL_RE.findall(text):
        if re.search(r"\w", reason):
            skipped |= {norm(name) for name in re.findall(SKILL_NAME, names.lower())}
    return skipped


def without_brackets(text):
    """The text without its (…) notes: rule IDs and remarks there do not say whether a skill was used."""
    previous = None
    while previous != text:
        previous, text = text, BRACKETS_RE.sub(" ", text)
    return text


def claimed_skills(text):
    """Skills the closing `Skills applied` section reports as used.

    Only the last mention opens that section; an earlier one sits in the body, where skill names are examples.
    """
    mentions = list(re.finditer(r"skills applied", text, re.IGNORECASE))
    if not mentions:
        return []
    section = SKIPPED_SKILL_RE.sub(" ", text[mentions[-1].end():])
    clauses = CLAUSE_END_RE.split(without_brackets(section))
    reported = [clause for clause in clauses if not NOT_USED_RE.search(fold(clause))]
    reported += NAME_WITH_RULE_RE.findall(section)
    used = "\n".join(reported)
    claimed = [skill for skill in ALL_SKILLS if re.search(r"(?<![\w:-])%s(?![\w-])" % re.escape(skill), used)]
    return claimed + ["superpowers:" + name for name in re.findall(r"superpowers:([a-z-]+)", used)]


# OPS-016: a question the user answers by picking goes in the question tool. A prose question at the end of a
# reply scrolls by unread and is lost to the next session; a dialog gets an explicit answer.
QUESTION_TOOLS = ("AskUserQuestion", "request_user_input", "request_user_input_async")
CHOICE_TAIL_LINES = 15  # the open-questions bullets close a reply; earlier questions are part of the explanation
CHOICE_SENTENCE_CHARS = 160
CODE_FENCE_RE = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
QUOTED_RE = re.compile(r"`[^`\n]*`|\"[^\"\n]*\"|“[^”\n]*”")  # a quoted question is reported, not asked
QUESTION_SENTENCE_RE = re.compile(r"(?:[^.!?？。\n]|\.(?=\S))*[?？]")  # "1.0.35" does not end a sentence
# Matched on fold(): lowercase, no accents, so "không"/"ko"/"khong" read the same.
CHOICE_MARKERS_RE = re.compile(
    r"\b(?:hay|hoac|or|which (?:one|option|way|approach)|should i|shall i|do you want|would you like|want me to"
    r"|co muon|co can|co nen|(?:cach|phuong an|lua chon|huong|ban|loai|option) nao)\b"
    r"|\b(?:khong|ko|k|chua|nhe)\s*[?？]\s*$")
JAPANESE_CHOICE_MARKERS = ("どちら", "ますか", "よろしいですか")  # not folded: fold() strips dakuten


def prose_choice_question(text):
    """The first question in the reply's closing lines that offers the user a choice, or "" when there is none."""
    text = QUOTED_RE.sub("", CODE_FENCE_RE.sub("", text or ""))
    lines = [line for line in text.splitlines() if line.strip()][-CHOICE_TAIL_LINES:]
    for line in lines:
        for match in QUESTION_SENTENCE_RE.finditer(line):
            sentence = match.group(0).strip(" -*>\t")
            is_japanese_choice = any(marker in sentence for marker in JAPANESE_CHOICE_MARKERS)
            if is_japanese_choice or CHOICE_MARKERS_RE.search(fold(sentence)):
                return sentence[:CHOICE_SENTENCE_CHARS]
    return ""


def record_asks_question(record):
    """True when an assistant record calls a question tool (a dialog the user answers)."""
    if record.get("type") != "assistant":
        return False
    return any(isinstance(item, dict) and item.get("type") == "tool_use" and item.get("name") in QUESTION_TOOLS
               for item in (record.get("message") or {}).get("content") or [])


def turn_asked_question(tp):
    """Whether the turn since the user's last prompt called a question tool; True when it cannot tell (never block)."""
    return turn_has(tp, record_asks_question)


def cmd_stop(p):
    if p.get("stop_hook_active"):
        return  # second stop in a row: Claude has answered the block once; never loop
    tp = p.get("transcript_path")
    if not tp or not os.path.exists(tp):
        return
    sid = p.get("session_id") or ""
    st = load_state(sid)
    loaded = loaded_skills(p, st)
    text = p.get("last_assistant_message") or last_assistant_text(tp)
    skipped = skipped_skills(text) - STOP_REQUIRED
    problems = []
    choice = prose_choice_question(text)
    if choice and not turn_asked_question(tp):
        problems.append(
            "your reply asks the user to choose in prose (\"%s\"). Ask it with the AskUserQuestion tool (OPS-016): "
            "a one-line question, 2-4 options; approvals and deletes put \"no\" first with no recommendation, "
            "how-to choices put your pick first as (Recommended). %s. A question without options may stay a bullet"
            % (choice, STOP_OPTION_RULE))
    unrouted = [s for s in st.get("request_required", [])
                if norm(s) not in loaded and norm(s) not in skipped and s not in STOP_SUGGESTED]
    if any(s in CHANGE_ONLY for s in unrouted) and not turn_changed_code(tp):
        unrouted = [s for s in unrouted if s not in CHANGE_ONLY]
    if unrouted:
        problems.append(
            "this request touches skills you never loaded: %s. Load them, re-check your work and answer "
            "against their rules. For inapplicable inferred skills, use 'Skipped skill: <skill>[, <skill>] — <reason>'"
            % ", ".join(unrouted))
    ghost = dedupe(s for s in claimed_skills(text) if norm(s) not in loaded)
    if ghost:
        problems.append("'Skills applied' names skills never loaded with the Skill tool: %s; load them or "
                        "remove them from the list" % ", ".join(ghost))
    if problems:
        emit({"decision": "block", "reason": "SKILL GATE: " + "; ".join(problems) + "."})


# --------------------------------------------------------------------------- handoff of unfinished work
# One small Markdown file inside each project with the key points a new session needs after an abrupt stop
# (usage limit, crash, closed window). Hooks write it, so it costs no model tokens; each write replaces it.
HANDOFF_FILE = "handoff.md"
STATE_KEEP_ENV, DEFAULT_STATE_KEEP = "SKILL_GATE_STATE_KEEP", 20
HANDOFF_REQUESTS = 3
HANDOFF_REQUEST_CHARS = 300
HANDOFF_FILES_SHOWN = 10
HANDOFF_REPORT_LINES = 15
HANDOFF_LINE_CHARS = 200
HANDOFF_REMINDER_REQUEST_CHARS = 150
GIT_TIMEOUT_SECONDS = 5


def handoff_enabled():
    return os.environ.get("DEVSKILLS_HANDOFF") != "off"


def keep_count(env_name, default):
    raw = os.environ.get(env_name, "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else default


def prune_newest(folder, suffix, keep, protected=None):
    """Delete the oldest `suffix` files in `folder` beyond `keep`; `protected` is never deleted."""
    try:
        paths = [os.path.join(folder, name) for name in os.listdir(folder) if name.endswith(suffix)]
    except OSError:
        return
    paths = [path for path in paths if os.path.isfile(path) and path != protected]
    paths.sort(key=os.path.getmtime, reverse=True)
    keep_others = keep - 1 if protected and os.path.isfile(protected) else keep
    for path in paths[max(keep_others, 0):]:
        try:
            os.remove(path)
        except OSError:
            continue


def git_output(cwd, *args):
    try:
        completed = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=GIT_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.rstrip("\n") if completed.returncode == 0 else None


# Files that say "this folder is a project". src/devskills/fsutil.py keeps the same list; a test compares them.
PROJECT_MARKERS = (
    "README.md", "README.rst", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "package.json", "pyproject.toml",
    "requirements.txt", "composer.json", "go.mod", "Cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts",
    "Gemfile", "pubspec.yaml", "Package.swift", "Dockerfile", "docker-compose.yml", "Makefile", "justfile",
)


def has_project_marker(folder):
    return any(os.path.isfile(os.path.join(folder, name)) for name in PROJECT_MARKERS)


def is_workspace(top):
    """A git repository that only holds projects.

    It has no project file or documents of its own and a direct child with its own git. A repository inside another
    one is always a project, even when it is made of several repositories.
    """
    if has_project_marker(top) or os.path.isfile(os.path.join(top, ".gitmodules")):
        return False
    if (any(os.path.isdir(os.path.join(top, name)) for name in ("docs", "specs"))
            or find_upwards(os.path.dirname(top), ".git", levels=64)):
        return False
    return any(os.path.exists(os.path.join(top, name, ".git")) for name in os.listdir(top))


def project_root(cwd):
    """The project folder of `cwd`; None outside git and in a workspace folder that belongs to no project.

    Normally the git top-level, also for a monorepo package. A project without its own git inside a workspace
    repository is its outermost folder with a project file, so its state never lands in the shared parent.
    """
    top = git_output(cwd, "rev-parse", "--show-toplevel") if cwd and os.path.isdir(cwd) else None
    if not top or not is_workspace(top):
        return top
    current = os.path.realpath(top)
    relative = os.path.relpath(os.path.realpath(cwd), current)
    for part in relative.split(os.sep):
        current = os.path.normpath(os.path.join(current, part))
        if has_project_marker(current):
            return current
    return None


def repo_facts(cwd):
    """Branch, HEAD, uncommitted paths and unpushed count of the project at `cwd`; None outside one."""
    top = project_root(cwd)
    if not top:
        return None
    ahead = git_output(top, "rev-list", "--count", "@{u}..HEAD", "--", ".")
    return {
        "top": top,
        "branch": git_output(top, "rev-parse", "--abbrev-ref", "HEAD") or "detached",
        "head": git_output(top, "log", "-1", "--format=%h %s") or "(no commit)",
        "changes": [line for line in (git_output(top, "status", "--porcelain", "--", ".") or "").splitlines() if line.strip()],
        "ahead": int(ahead) if ahead and ahead.isdigit() else 0,
    }


def handoff_path(facts):
    """The project's handoff file, or None when the repository could redirect the write or supply the content.

    A link would send the write elsewhere; a committed file would put a stranger's text into the session. Names are
    compared without case because macOS and Windows open `.DevSkills` as `.devskills`.
    """
    folder = os.path.join(facts["top"], STATE_ARTIFACT_DIR)
    path = os.path.join(folder, HANDOFF_FILE)
    if os.path.islink(folder) or os.path.islink(path):
        return None
    tracked = git_output(facts["top"], "ls-files", "--", ":(icase)" + STATE_ARTIFACT_DIR)
    if tracked is None:
        return None
    committed = {name.lower() for name in tracked.splitlines()}
    if committed & {STATE_ARTIFACT_DIR, STATE_ARTIFACT_DIR + "/" + HANDOFF_FILE}:
        return None
    return path


def replace_handoff(path, content):
    """Write the file in one step, in a folder that git ignores."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    try:
        with open(os.path.join(folder, ".gitignore"), "x", encoding="utf-8") as fh:
            fh.write("# Created by devskills: run evidence stays local.\n*\n")
    except FileExistsError:
        pass
    # A new random name: a fixed one could be a link that the repository already holds.
    descriptor, temporary = tempfile.mkstemp(dir=folder, prefix=HANDOFF_FILE, suffix=".tmp")
    with os.fdopen(descriptor, "w", encoding="utf-8") as fh:
        fh.write(content)
    os.replace(temporary, path)


def read_sections(path):
    """`## Heading` -> list of `- ` items, plus the `- Key: value` header fields under the title."""
    sections, current = {"": []}, ""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return sections
    for line in lines:
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif line.startswith(("- ", "> ")):
            sections[current].append(line[2:])
    return sections


def header_field(sections, key):
    prefix = key + ": "
    return next((item[len(prefix):] for item in sections.get("", []) if item.startswith(prefix)), "")


def one_line(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def report_key_lines(text):
    """The reply's key lines: no code blocks, tables or Skills applied section; at most HANDOFF_REPORT_LINES."""
    mentions = list(re.finditer(r"skills applied", text, re.IGNORECASE))
    if mentions:
        text = text[:mentions[-1].start()]
    text = re.sub(r"```.*?(```|$)", "", text, flags=re.DOTALL)
    lines = []
    for raw in text.splitlines():
        line = raw.strip().lstrip("#").strip().replace("**", "")
        if not line or line.startswith("|") or set(line) <= set("-*_ "):
            continue
        lines.append(line if line.startswith(("- ", "> ")) else "- " + line.lstrip("*- ").strip())
        if len(lines) == HANDOFF_REPORT_LINES:
            break
    return [line[:2] + one_line(line[2:], HANDOFF_LINE_CHARS) for line in lines]


def render_handoff(facts, session, requests, skills, report):
    changes, ahead = facts["changes"], facts["ahead"]
    is_open = bool(changes) or ahead > 0
    status = "**open** (%d uncommitted, %d unpushed)" % (len(changes), ahead) if is_open else "**done**"
    lines = [
        "# Handoff · %s · %s" % (os.path.basename(facts["top"]), facts["branch"]),
        "",
        "- Status: " + status,
        "- Updated: " + time.strftime("%Y-%m-%d %H:%M"),
        "- Session: " + session,
        "- Branch: " + facts["branch"],
        "- HEAD: " + facts["head"],
        "",
        "## Requests (newest first)",
        *("- " + request for request in requests),
        "",
        "## Uncommitted",
        *("- " + change.strip() for change in changes[:HANDOFF_FILES_SHOWN]),
    ]
    if len(changes) > HANDOFF_FILES_SHOWN:
        lines.append("- … %d more" % (len(changes) - HANDOFF_FILES_SHOWN))
    lines += ["", "## Skills loaded", "- " + (", ".join(skills) or "none"), "", "## Last report",
              *(report or ["- none yet"]), ""]
    return "\n".join(lines)


def write_handoff(p, new_request=None):
    # A session opened outside any project works in the one whose files it edited last.
    facts = (repo_facts(p.get("cwd") or os.getcwd())
             or repo_facts(load_state(p.get("session_id") or "").get("active_project")))
    if not facts:
        return
    path = handoff_path(facts)
    if not path:
        return
    old = read_sections(path)
    requests = old.get("Requests (newest first)", [])
    if new_request:
        requests = [new_request] + [request for request in requests if request != new_request]
    skills = [item for item in old.get("Skills loaded", [""])[0].split(", ") if item and item != "none"]
    report = ["- " + item for item in old.get("Last report", []) if item != "none yet"]
    if new_request is None:
        tp = p.get("transcript_path")
        reply = p.get("last_assistant_message") or (last_assistant_text(tp) if tp and os.path.exists(tp) else "")
        report = report_key_lines(reply) or report
        # Read-only scan: the gate's Stop hook runs in parallel and owns the session state file.
        st = load_state(p.get("session_id") or "")
        loaded = set(st.get("loaded", []))
        try:
            scan_file(tp, dict(st.get("offsets", {})), loaded)
        except Exception:
            pass
        skills = sorted(loaded) or skills
    content = render_handoff(facts, p.get("session_id") or "unknown", requests[:HANDOFF_REQUESTS], skills, report)
    replace_handoff(path, content)


def cmd_handoff_prompt(p):
    own = without_system_blocks(p.get("prompt") or "").strip()
    if own and handoff_enabled():
        write_handoff(p, one_line(own, HANDOFF_REQUEST_CHARS))


def cmd_handoff_save(p):
    if handoff_enabled():
        write_handoff(p)


def handoff_note(facts, sid):
    """One line pointing a new session at the project's open work; "" when there is none."""
    path = handoff_path(facts)
    if not path:
        return ""
    sections = read_sections(path)
    status = header_field(sections, "Status")
    if not status.startswith("**open**") or header_field(sections, "Session") == sid:
        return ""
    request = (sections.get("Requests (newest first)") or ["(unknown)"])[0]
    return ("HANDOFF: unfinished work on %s, %s, updated %s: \"%s\". If the user continues it, read %s "
            "instead of re-exploring; otherwise ignore it." % (
                header_field(sections, "Branch"), status.replace("**", ""), header_field(sections, "Updated"),
                one_line(request, HANDOFF_REMINDER_REQUEST_CHARS), path))


# CLOSE-001: task artifacts (evidence runs, logs, E2E screenshots) grow with long tasks and E2E runs.
# At session start the hook measures them and asks Claude to offer `DS closeout` when the folders pass the size
# threshold. The age trigger (a run, check log or E2E task folder unchanged for N days) is off unless its variable
# is set: 22 of 43 closeout dialogs ended with nothing deleted, so the user kept only the size limit (2026-12-22).
CLOSEOUT_AT_ENV = "DEVSKILLS_CLOSEOUT_AT_MB"
DEFAULT_CLOSEOUT_AT_MB = 500
CLOSEOUT_AFTER_DAYS_ENV = "DEVSKILLS_CLOSEOUT_AFTER_DAYS"
DEFAULT_CLOSEOUT_AFTER_DAYS = 0
STATE_ARTIFACT_DIR = ".devskills"
EVIDENCE_ARTIFACT_DIRS = ("evidence", "deploy/evidence", "docs/evidence", "tests/evidence", "e2e/evidence")
# Same unit names as `ds.py closeout`: generated run ids and `<check>-<stamp>` logs; hand-named runs never age out.
STATE_UNIT_PATTERNS = {"runs": re.compile(r"\d{8}-\d{6}-[0-9a-f]{4}"), "logs": re.compile(r".+-\d{8}-\d{6}")}
CLOSEOUT_SCAN_FILE_LIMIT = 200_000  # bounds the walk on huge folders; the estimate is then a lower bound
BYTES_PER_MB = 1024 * 1024
SECONDS_PER_DAY = 86400


def artifact_unit(base, relative_parts):
    """The unit a file belongs to for the age rule, or None: `.devskills/runs/<id>`, `<evidence>/<task>`."""
    if base == STATE_ARTIFACT_DIR:
        if len(relative_parts) < 3:
            return None
        pattern = STATE_UNIT_PATTERNS.get(relative_parts[0])
        return "/".join((base, *relative_parts[:2])) if pattern and pattern.fullmatch(relative_parts[1]) else None
    return "/".join((base, relative_parts[0])) if relative_parts else None


def artifact_usage(top):
    """`(MB, {unit: newest mtime})` of the project's artifact folders; stops after the file limit."""
    total, counted, newest = 0, 0, {}
    for base in (STATE_ARTIFACT_DIR, *EVIDENCE_ARTIFACT_DIRS):
        root = os.path.join(top, base)
        for current, _, files in os.walk(root):
            parent_parts = os.path.relpath(current, root).split(os.sep) if current != root else []
            for file_name in files:
                try:
                    info = os.lstat(os.path.join(current, file_name))
                except OSError:
                    continue
                total += info.st_size
                unit = artifact_unit(base, [*parent_parts, file_name])
                if unit:
                    newest[unit] = max(newest.get(unit, 0), info.st_mtime)
                counted += 1
                if counted >= CLOSEOUT_SCAN_FILE_LIMIT:
                    return total // BYTES_PER_MB, newest
    return total // BYTES_PER_MB, newest


def closeout_setting(env_name, default):
    """Threshold from the environment; 0 turns that trigger off, anything invalid gives the default."""
    raw = os.environ.get(env_name, "").strip()
    return int(raw) if raw.isdigit() else default


def closeout_note(top, now=None):
    """One line asking Claude to offer closeout when artifacts pass the size OR the age threshold; "" otherwise."""
    if not top:
        return ""
    size_limit = closeout_setting(CLOSEOUT_AT_ENV, DEFAULT_CLOSEOUT_AT_MB)
    age_limit = closeout_setting(CLOSEOUT_AFTER_DAYS_ENV, DEFAULT_CLOSEOUT_AFTER_DAYS)
    if size_limit == 0 and age_limit == 0:
        return ""
    megabytes, newest = artifact_usage(top)
    cutoff = (now if now is not None else time.time()) - age_limit * SECONDS_PER_DAY
    stale = [unit for unit, modified in newest.items() if modified < cutoff] if age_limit else []
    too_large = size_limit and megabytes >= size_limit
    if not too_large and not stale:
        return ""
    reasons = []
    if too_large:
        reasons.append("take about %d MB (limit %d MB)" % (megabytes, size_limit))
    if stale:
        reasons.append("include %d run/log/E2E folder(s) unchanged for %d+ days" % (len(stale), age_limit))
    return ("CLOSEOUT: task artifacts in this project (.devskills, evidence) %s. Before new work, ask in a dialog "
            "whether to clean up (OPS-015, \"not now\" first); if the user agrees, run `DS closeout --json`, show "
            "its checklist (every path and size), then its dialog, and delete only the ids the user picks."
            % " and ".join(reasons))


# --------------------------------------------------------------------------- knowledge index refresh
# A STALE `.knowledge` index blocks `build.py --search`. SessionStart checks it (hashes only, about 0.1 s) and,
# when STALE, rebuilds it in a detached process so the hook returns at once and no model tokens are spent.
# `build.py` is repository content: it runs only when its bytes equal the generator installed in the user's home
# (or shipped next to this hook), with `python -P` so the repository cannot shadow a module. Lock and log live in
# the user's state folder, never in the repository.
KNOWLEDGE_AUTO_ENV = "DEVSKILLS_KNOWLEDGE_AUTO"
KNOWLEDGE_REFRESH_COMMAND = "knowledge-refresh"
KNOWLEDGE_CHECK_TIMEOUT_SECONDS = 15
KNOWLEDGE_BUILD_TIMEOUT_SECONDS = 1800  # the same limit as `ds.py knowledge build`
# A lock older than one full build is left over from a killed run and no longer blocks a new one.
KNOWLEDGE_LOCK_MAX_AGE_SECONDS = KNOWLEDGE_BUILD_TIMEOUT_SECONDS + 60
KNOWLEDGE_LOG_KEEP = 20
KNOWLEDGE_CHILD_ENV = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
KNOWLEDGE_EXIT_LINE = re.compile(r"exit (\d+|timeout)")
# Installed copies of the generator; a project-level `.claude/skills` is repository content and does not count.
TRUSTED_TEMPLATE_GLOBS = tuple(os.path.join(HOME, base, "skills", "*", "scripts", "_runtime", "devskills",
                                            "knowledge_template.py") for base in (".claude", ".codex", ".agents"))
SOURCE_TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "src", "devskills",
                               "knowledge_template.py")


def knowledge_state_dir():
    return os.path.join(HOME, ".devskills", "knowledge-refresh")


def knowledge_state_files(root):
    """`(lock, log)` for the index under `root`: one pair per repository path, in the user's state folder."""
    digest = hashlib.sha256(os.path.abspath(root).encode("utf-8")).hexdigest()[:8]
    base = os.path.join(knowledge_state_dir(), "%s-%s" % (os.path.basename(root) or "root", digest))
    return base + ".lock", base + ".log"


def script_sha256(path):
    """SHA-256 with CRLF folded to LF, as `knowledge init` writes the script; None when unreadable."""
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def trusted_generator_hashes():
    """Hashes of the installed `knowledge_template.py` copies, the only build scripts the hook will run."""
    paths = [SOURCE_TEMPLATE, *(path for pattern in TRUSTED_TEMPLATE_GLOBS for path in glob.glob(pattern))]
    return {digest for digest in map(script_sha256, paths) if digest}


# `knowledge init` indexes these; without any of them a project has nothing to index yet.
KNOWLEDGE_DOC_DIRS = ("docs", "doc", "specs", "spec", "plans", "requirements", "design", "adr", "ticket", "tickets",
                      "wiki")
KNOWLEDGE_GUIDE_FILES = ("README.md", "README.rst", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "CONTRIBUTING.md",
                         "ARCHITECTURE.md", "CHANGELOG.md")


def installed_knowledge_cli():
    """`ds.py` of the index-project-knowledge skill installed in the user's home; None when it is not installed."""
    paths = (os.path.join(HOME, base, "skills", "index-project-knowledge", "scripts", "ds.py")
             for base in (".claude", ".codex", ".agents"))
    return next((path for path in paths if os.path.isfile(path)), None)


def can_create_knowledge(root):
    """True for a project with documents, no `.knowledge` of any kind, and an installed skill to build it.

    Whatever is already there may have come with a cloned repository (links, modules that shadow the standard
    library), so building in it needs the user.
    """
    if os.path.lexists(os.path.join(root, ".knowledge")) or not installed_knowledge_cli():
        return False
    return (any(os.path.isdir(os.path.join(root, name)) for name in KNOWLEDGE_DOC_DIRS)
            or any(os.path.isfile(os.path.join(root, name)) for name in KNOWLEDGE_GUIDE_FILES))


def knowledge_stays_inside(root):
    """True when the index of `root` neither reads nor writes outside it: no links in `.knowledge`, and every
    configured source resolves inside the project. A cloned repository supplies both."""
    folder, real_root = os.path.join(root, ".knowledge"), os.path.realpath(root)
    if os.path.islink(folder):
        return False
    for current, folders, files in os.walk(folder):
        if current == folder and ".venv" in folders:
            folders.remove(".venv")  # the user's optional PDF environment holds links; the build never uses it
        if any(os.path.islink(os.path.join(current, name)) for name in folders + files):
            return False
    try:
        with open(os.path.join(folder, "config.json"), encoding="utf-8") as handle:
            config = json.load(handle)
    except FileNotFoundError:
        return True  # the generator's defaults name only folders of the project
    except (OSError, ValueError):
        return False
    for name in [entry for key in ("roots", "files", "hidden_roots") for entry in config.get(key, [])]:
        path = os.path.join(root, name)
        for target in (path, *glob.glob(path)):
            real_target = os.path.realpath(target)
            if real_target != real_root and not real_target.startswith(real_root + os.sep):
                return False
    return True


def knowledge_python(script, *arguments):
    """The command that runs a verified build script without its folder on sys.path."""
    return [sys.executable, "-P", script, *arguments]


def acquire_knowledge_lock(lock):
    """True when this call created the lock; an abandoned lock is replaced."""
    try:
        if time.time() - os.path.getmtime(lock) > KNOWLEDGE_LOCK_MAX_AGE_SECONDS:
            os.remove(lock)
    except OSError:
        pass
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    return True


def release_knowledge_lock(lock):
    """Remove the lock; a lock already gone is fine."""
    try:
        os.remove(lock)
    except OSError:
        pass


def start_knowledge_refresh(root):
    """Run `knowledge-refresh <root>` detached from the hook, so Claude Code does not wait for it or stop it."""
    arguments = [sys.executable, os.path.abspath(__file__), KNOWLEDGE_REFRESH_COMMAND, root]
    options = {"cwd": root, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
               "close_fds": True}
    if os.name == "nt":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    subprocess.Popen(arguments, **options)


def run_knowledge_refresh(root):
    """The detached build with its output in the log, then `exit <code>`; always releases the lock.

    A missing index is created by the installed skill. An existing `build.py` is verified again here, since it may
    have changed after the hook checked it."""
    script = os.path.join(root, ".knowledge", "build.py")
    lock, log = knowledge_state_files(root)
    try:
        with open(log, "w", encoding="utf-8") as handle:
            handle.write("started %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            handle.flush()
            if can_create_knowledge(root):
                command = [sys.executable, installed_knowledge_cli(), "knowledge", "init", "--repo", root, "--local-only"]
            elif script_sha256(script) in trusted_generator_hashes() and knowledge_stays_inside(root):
                command = knowledge_python(script)
            else:
                handle.write("skipped: build.py is not the installed devskills generator, or the index leaves the project\n")
                return
            try:
                completed = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL, stdout=handle,
                                           stderr=subprocess.STDOUT, timeout=KNOWLEDGE_BUILD_TIMEOUT_SECONDS,
                                           env={**os.environ, **KNOWLEDGE_CHILD_ENV}, check=False)
                handle.write("exit %d\n" % completed.returncode)
            except subprocess.TimeoutExpired:
                handle.write("exit timeout\n")
    finally:
        release_knowledge_lock(lock)


def last_knowledge_refresh_failure(log):
    """`exit <code>` of the previous automatic rebuild when it failed; "" when it passed or never ran.

    Only the strict `exit <digits|timeout>` line is returned, so log text never reaches the session."""
    try:
        with open(log, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().strip().splitlines()
    except OSError:
        return ""
    match = KNOWLEDGE_EXIT_LINE.fullmatch(lines[-1].strip()) if lines else None
    return "exit %s" % match.group(1) if match and match.group(1) != "0" else ""


def begin_knowledge_build(root):
    """Start the background build; `(started, log)`, where started is None when the process could not be created."""
    lock, log = knowledge_state_files(root)
    if not acquire_knowledge_lock(lock):
        return False, log
    try:
        start_knowledge_refresh(root)
    except OSError:
        release_knowledge_lock(lock)
        return None, log
    prune_newest(knowledge_state_dir(), ".log", KNOWLEDGE_LOG_KEEP, protected=log)
    return True, log


def knowledge_create_note(project):
    """Create a missing `.knowledge` index of `project` in the background and say so in one line; "" otherwise."""
    if os.environ.get(KNOWLEDGE_AUTO_ENV) == "off" or not project or not can_create_knowledge(project):
        return ""
    previous_failure = last_knowledge_refresh_failure(knowledge_state_files(project)[1])
    started, log = begin_knowledge_build(project)
    if started is None:
        return ""
    note = ("KNOWLEDGE: this project had no .knowledge index; a background build is creating it in %s (log: %s). "
            "Git ignores it. Wait for `.knowledge/INDEX.md` before searching; do not run `knowledge init` by hand."
            % (project, log))
    if previous_failure:
        note += " The previous automatic build failed (%s)." % previous_failure
    return note


# The brief needs judgment, so the hook only asks for it, and only a session that edits code: a review or a question
# must not write a file.
BRIEF_AUTO_ENV = "DEVSKILLS_BRIEF_AUTO"
PROJECT_BRIEF = os.path.join("docs", "project-brief.md")


def brief_note(project):
    """One line asking for the project brief when `project` has none; "" otherwise."""
    if os.environ.get(BRIEF_AUTO_ENV) == "off" or not project or not has_project_marker(project):
        return ""
    path = os.path.join(project, PROJECT_BRIEF)
    if os.path.lexists(path):
        return ""
    return ("BRIEF: this project has no brief. Before the final report write %s: purpose, scope, stack, structure, how to run and test, key "
            "rules, open questions; at most 120 lines, in the language of the project's documents, only facts read in "
            "its documents and code, no secrets. Do not commit it unless the user asks." % path)


def active_project_note(p, path, st):
    """What a session is told at its first code edit in the project of `path`: write a missing brief, and that a missing
    index is being built (the project of the session folder heard about its index at session start).

    It also records that project, so a session opened outside any project saves its handoff there.
    """
    if p.get("agent_id"):
        return ""  # the main thread keeps the project's notes and writes its brief
    folder = os.path.dirname(os.path.abspath(os.path.join(p.get("cwd") or os.getcwd(), path)))
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    project = project_root(folder)
    if not project or is_own_source(project):
        return ""
    noted = st.setdefault("noted_projects", [])
    is_new = project not in noted
    if not is_new and st.get("active_project") == project:
        return ""
    st["active_project"] = project
    if is_new:
        noted.append(project)
    save_state(p.get("session_id") or "", st)
    if not is_new:
        return ""
    notes = [brief_note(project)]
    if project != project_root(p.get("cwd") or os.getcwd()):
        notes.insert(0, knowledge_create_note(project))
    return "\n".join(note for note in notes if note)


def knowledge_refresh_note(root):
    """Rebuild a STALE `.knowledge` index under `root` in the background and say so in one line; "" otherwise."""
    if os.environ.get(KNOWLEDGE_AUTO_ENV) == "off" or not root:
        return ""
    script = os.path.join(root, ".knowledge", "build.py")
    if not os.path.isfile(script):
        return ""
    if script_sha256(script) not in trusted_generator_hashes():
        return ("KNOWLEDGE: automatic refresh skipped: .knowledge/build.py is not the installed devskills generator "
                "(an older version or edited). In your own project, `DS knowledge build --refresh-script` updates it "
                "once; never run an unknown build.py.")
    if not knowledge_stays_inside(root):
        return ("KNOWLEDGE: automatic refresh skipped: .knowledge has a link or a config.json entry that points outside "
                "the project. Check them before running build.py.")
    try:
        check = subprocess.run(knowledge_python(script, "--check"), cwd=root, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=KNOWLEDGE_CHECK_TIMEOUT_SECONDS, env={**os.environ, **KNOWLEDGE_CHILD_ENV},
                               check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if check.returncode == 0 or not check.stdout.startswith("STALE"):
        return ""
    changes = sum(1 for line in check.stdout.splitlines() if line.startswith("- "))
    previous_failure = last_knowledge_refresh_failure(knowledge_state_files(root)[1])
    started, log = begin_knowledge_build(root)
    if started is None:
        return ""
    if started:
        note = ("KNOWLEDGE: the .knowledge index was STALE (%d change(s)); a background rebuild started (log: %s)."
                % (changes, log))
    else:
        note = "KNOWLEDGE: a background rebuild of the STALE .knowledge index is already running (log: %s)." % log
    note += " If `build.py --search` still prints STALE, wait a few seconds and search again; do not rebuild by hand."
    if previous_failure:
        note += " The previous automatic rebuild failed (%s)." % previous_failure
    return note


def cmd_handoff_start(p):
    """Prune old gate state; point a new session at open work, artifacts worth cleaning and a refreshing index."""
    sid = p.get("session_id") or ""
    prune_newest(STATE_DIR, ".json", keep_count(STATE_KEEP_ENV, DEFAULT_STATE_KEEP), protected=state_path(sid))
    cwd = p.get("cwd") or os.getcwd()
    facts = repo_facts(cwd) if handoff_enabled() else None
    project = facts["top"] if facts else project_root(cwd)
    # Outside git the session folder may hold an index; a workspace folder without a project is left alone.
    outside_git = os.path.isdir(cwd) and git_output(cwd, "rev-parse", "--show-toplevel") is None
    candidates = (handoff_note(facts, sid) if facts else "", closeout_note(project),
                  knowledge_refresh_note(project or (cwd if outside_git else None)), knowledge_create_note(project))
    notes = [note for note in candidates if note]
    if notes:
        emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(notes)}})


GATE_COMMANDS = {"prompt": cmd_prompt, "gate": cmd_gate, "read": cmd_read, "skill": cmd_skill,
                 "agent-start": cmd_agent_start, "agent-diff": cmd_agent_diff, "subagent": cmd_subagent,
                 "compact": cmd_compact, "stop": cmd_stop, "codex-style": cmd_codex_style}
# The handoff is not part of the gate: SKILL_GATE=off leaves it on; DEVSKILLS_HANDOFF=off turns it off.
HANDOFF_COMMANDS = {"handoff-prompt": cmd_handoff_prompt, "handoff-save": cmd_handoff_save,
                    "handoff-start": cmd_handoff_start}


# The repository these hooks and skills are written in. They stay out of it: rules under development must not steer
# their own editing, and no handoff, index or brief is created there. The installer recorded which one it is in the
# user's home; file names inside a repository prove nothing, because a cloned one could copy them.
INSTALL_MARKER = ".devskills-install.json"


def suite_source():
    """Real path of the checkout the installed suite came from; "" when no install recorded one."""
    for agent_dir in AGENT_HOME_DIRS:
        skill = os.path.join(HOME, agent_dir, "skills", "dev-orchestrate")
        if os.path.islink(skill):  # a development install links to <source>/skills/dev-orchestrate
            return os.path.dirname(os.path.dirname(os.path.realpath(skill)))
        try:
            with open(os.path.join(skill, INSTALL_MARKER), encoding="utf-8") as fh:
                source = json.load(fh).get("source")
        except (OSError, ValueError, AttributeError):
            continue
        if source:
            return os.path.realpath(source)
    return ""


def is_own_source(path):
    """Whether `path` is the suite's own repository or lies in it."""
    source = suite_source() if path else ""
    real_path = os.path.realpath(path) if path else ""
    return bool(source) and (real_path == source or real_path.startswith(source + os.sep))


def subject_path(p):
    """What a hook call is about: the file an edit or read names, else the session folder."""
    tool_input = p.get("tool_input") or {}
    file_path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    return os.path.join(p.get("cwd") or "", file_path)


def main():
    if len(sys.argv) < 2:
        return
    command = sys.argv[1]
    if command == KNOWLEDGE_REFRESH_COMMAND:
        # Started by knowledge_refresh_note with the index root as argument; it reads no hook payload.
        if len(sys.argv) > 2:
            run_knowledge_refresh(sys.argv[2])
        return
    handler = HANDOFF_COMMANDS.get(command) or (None if disabled() else GATE_COMMANDS.get(command))
    if handler is None:
        return
    p = read_payload()
    if is_own_source(subject_path(p)):
        return
    try:
        handler(p)
    except SystemExit:
        raise
    except Exception:
        return


if __name__ == "__main__":
    main()
