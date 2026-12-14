# Brief — skeleton

Paste as the Agent tool's `prompt`. Fill every angle bracket. A fresh context sees this and nothing else: no history, no "as discussed".

---

TASK: <one sentence, imperative> (ticket <ID>, unit <n>/<total>)

CONTEXT: <only what this agent needs to decide correctly; 3 lines max>

READ:
- <path> — <why>

WRITE (only these):
- <path> — <shape: code module with tests, markdown report, JSON, commit on branch <name>>

CONSTRAINTS:
- <project rule that applies, with its CLAUDE.md section>

ACCEPTANCE:
- <checkable: command that passes, file that exists, number reached>

DO NOT:
- <the wrong turn this role tends to take>
- Expand scope beyond WRITE. Other units own the rest.

If a required input is missing or contradictory, stop and report it as the blocker. Do not invent it.

Write your work to the path(s) above. Return ONLY this JSON, no prose:
{"agent":"<name>","status":"done|blocked|partial",
 "artifacts":["<path>"],
 "findings":["<decision-relevant fact, max 20 words>"],
 "defects":[{"sev":"high|med|low","what":"","where":""}],
 "blocker":"<what stopped you, or null>",
 "next":"<what you'd do next, or null>"}

---

Sizing check: if this brief is longer than the work, do the work yourself.
