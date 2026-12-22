# Interactive approval dialogs (OPS-013)

Use this when OPS-011, OPS-012 or another operation requires approval that the conversation does not already cover. Keep the operation pending until the user explicitly approves its exact actions and targets. Ordinary authorized local work does not need this dialog.

## Presentation

Use the host's supported interactive approval/question UI instead of only writing a warning in prose. On the current Codex surface, `request_user_input_async` can present this question; on other hosts use an available tool whose contract permits approval requests. Never invent a tool or use one that forbids approval requests. Native command-permission dialogs remain controlled by the host and its session policy: do not change permissions or manufacture a command failure to force one.

Give the dialog a short title in the user's language: one Unicode icon, the action and the environment when known. If the tool has no separate heading field, put that title on the first line of its question and the details below. Use its actual schema; do not invent `icon`, `logo` or `title` fields. The icon is text rendered by the host; no image download is needed.

| Action | Example short title (Vietnamese) |
| --- | --- |
| Cloud inspection | ☁️ Xem AWS · DEV |
| Database read/schema/plan | 🗄️ Đọc DB · STG |
| Data deletion | 🗑️ Xóa dữ liệu · PRD |
| Backup/export | 💾 Backup DB · STG |
| Configuration/write | ⚙️ Đổi cấu hình · DEV |
| Deployment | 🚀 Deploy · STG |

Below the title show the exact command/query or tool action, account/profile, server/environment, database/resource, purpose and risks/costs as applicable.

**Layout: the question is one line, the details are a list.** Question fields usually render as a single line (newlines collapse), so a list written there reads as one long line.
- Question: the short title and one short question only, e.g. `🗄️ Đọc DB · STG: cho phép đúng thao tác này?`.
- Details: a `-` list, one fact per line (`- Thao tác: …`, `- Đích: …`, `- Rủi ro: …`).
- Where the details go: each option's `preview` when the tool has one (Claude Code `AskUserQuestion`, single-select); otherwise the reply text right before the dialog (multi-select, Codex, other hosts).
- Option descriptions: one short line each. Label unknown details; never connect to discover them before approval. Redact secrets. Keep one question for one action or an explicitly listed batch. Do not combine approval with unrelated preferences or offer blanket permission.

Offer a clear refusal and a scoped approval, such as `Từ chối` and `Cho phép đúng thao tác này`. Put refusal first when the UI preselects the first choice. Selection is not submission: only an explicit submitted answer, or a clear matching reply in chat, grants approval. Do not use a preselected approval or mark approval as recommended.

## Other decisions asked in a dialog (OPS-015)

The same dialog rules (short title, details, "no" first, silence is no) apply to decisions that change what gets done. A line in prose scrolls by unread; a dialog gets an explicit answer.

| Decision | Short title | Options, "no" first | Details below the title |
| --- | --- | --- | --- |
| Work beyond the request (CTX-007, AGENT-012) | ➕ Mở rộng phạm vi · <area> | `Chỉ làm đúng yêu cầu` / `Làm thêm: <exact extra work>` | files and behavior it adds, why it is needed, risk of leaving it |
| Data repair script for damage a bug left (local DB) | 🛠️ Sửa dữ liệu · local | `Chỉ chạy dry-run` / `Chạy thật trên DB local` | the script, the rows it changes (dry-run count), backup or undo |
| Closeout of task artifacts (CLOSE-001) | 🧹 Dọn dẹp · local | `Keep everything` / one option per category | checklist of every path and size, why each category is safe |
| Context budget (CTX-010) | 🧠 Context · <N>k tokens | continue / `I will run /compact` / `I will run /clear` / `Không làm gì nữa` | why: every call re-sends the context |

- A repair script on a non-local database stays OPS-012 + OPS-013 (`🗄️ Sửa dữ liệu · STG`).
- No answer: continue only the work already in scope; never start the extra work or the real run.
- Suggestions that change nothing now (a theme, a library, a convention doc) stay in the report's next actions, not in a dialog.

## Choice questions asked in a dialog (OPS-016)

A question the user answers by picking goes in the question tool, never only in prose. This adds no questions: only the ones a reply would end with anyway move into the dialog.

- **Choice:** 2–4 concrete answers, e.g. "fill the 2 cells from the Portal or leave them blank?", "Japanese time or device time?".
- **Yes/no on an action:** delete, overwrite, commit, push, run a command, keep or drop a file.
- One dialog per reply, at most 4 questions; the question line stays one line, details go in option previews.
- **Last option: `Không làm gì nữa`** (in the user's language), so at most 3 real answers. If picked: no more work, no follow-up question, end the turn with one line on the current state.
  - It differs from "no", which refuses one action while the rest of the request goes on.
  - The closeout list needs none: `Keep everything` already means that.

Two kinds, by what the answer does:

| Kind | Examples | Order of options | Recommendation |
| --- | --- | --- | --- |
| Approval or risk | delete, overwrite, commit, push, cloud, DB, scope (OPS-013/015) | "no" first | **never**: no `(Recommended)` on the approving option |
| How to do it | which format, which value source, which order | the agent's pick first, labelled `(Đề xuất)` / `(Recommended)` | **yes**: one line why, `preview` shows the difference |

- The host adds a free-text "Other" answer, so the options need not cover everything.
- Stays a prose bullet: a question without options ("send a screenshot", "what is the value on the Portal?") and information the user needs no answer for.
- Never invent options to fit the tool; never ask what the request, the code or a sensible default already answers.
- Claude Code's Stop hook blocks once a final reply whose last lines ask a choice question in prose while the turn called no question tool.

## Example tool payload

Synthetic example only; the command is not executed. The reply right before the dialog lists the details:

```markdown
- Thao tác: `psql --host db.stg.example.invalid --dbname demo --command 'SELECT 1;'`
- Đích: STG / demo, database ngoài local
- Mục đích: kiểm tra kết nối
- Rủi ro: truy cập DB STG và tiêu thụ tài nguyên
```

For `request_user_input_async` the short title and question form the question string:

```json
{
  "questions": [
    {
      "title": "🗄️ Đọc DB · STG: cho phép đúng thao tác này?",
      "options": ["Từ chối", "Cho phép đúng thao tác này"]
    }
  ]
}
```

## Pending, denied and unavailable states

- An asynchronous question returns before the user answers. Its tool result is not approval. Keep the question pending and continue only independent offline work; if none remains, tell the user you are waiting and end the turn without executing or queuing the operation.
- A refusal, dismissed/cancelled dialog, no answer, elapsed time, unavailable tool or tool failure grants no permission. Ambiguous or edited consent must be clarified. Re-check that the answer covers the exact listed actions and targets; changes require another approval.
- If no suitable interactive tool exists, say that the popup is unavailable in this host/session, show the same icon/title and operation details in chat, and wait for explicit consent. Never silently downgrade to execution.
- A preview must say it is a preview and must not execute a real cloud/remote DB action, even if the user clicks approval in the preview. Preview approval is not authorization for later operations.

## Evidence and limitations

This reference instructs the agent to request an interactive confirmation. It does not install a deterministic command interception hook, alter the host's approval policy or customize native dialog chrome/logos. A successful question-tool call proves that a request was sent; actual rendering and user response require separate evidence. Offline package/installer checks do not prove future agent compliance or native UI behavior.
