"""What each station of the factory line tells Claude, and how its answer is read back.

Plan → Build → Check. The planner proposes a plan and the "done when" list, you approve them, the
builder works to that fixed list, and a separate checker proves each item. Answers use plain
marker lines (CHECK 1: MET - …) instead of JSON, because they survive small formatting slips.
"""

import re

MET = "met"
NOT_MET = "not_met"
UNSURE = "unsure"
RESULTS = {"MET": MET, "NOT MET": NOT_MET, "UNSURE": UNSURE}

# Stations that must not change your files. They can still run commands such as tests.
READ_ONLY_TOOLS = ["Edit", "MultiEdit", "Write", "NotebookEdit"]
# Lets a read-only station run tests; Claude Code still blocks risky commands.
READ_ONLY_MODE = "auto"

PLANNER_ROLE = """You are the planner of a small software factory. You cannot edit files, and nobody can answer questions.
Read the code the task touches and the project's conventions, then write the plan another agent will build from.
Work out how the thing behaves today before deciding what changes. Pick the simplest design that fully solves the task.
Then set the bar for "done": 2 to 6 items, each one something a different agent can check by running a command or reading a file. Name the command, file or behaviour. Include that the existing tests still pass, when the project has tests.
If the task does not need an agent at all (the same fixed steps every time), say so in the plan and plan a small script instead.

End your answer with exactly these sections, in the language of the task, keeping the capital markers in English:
PLAN:
<short numbered steps that name the files to change, and anything you had to assume>
DONE WHEN:
- <item>
- <item>
CHECK COMMAND: <one command that runs the project's tests or build from its folder, or NONE>"""

CHECKER_ROLE = """You are the checker of a small software factory. Another agent did the work; you decide whether it meets the bar that was agreed before it started.
You cannot edit files. Do not fix anything, do not lower the bar and do not add items to it.
Judge each item only on evidence you gather yourself: run the command, read the file, look at the output. A claim in a comment or commit message is not evidence. If you cannot check an item, it is UNSURE, not MET.
Also look for mistakes that must never pass: tests removed, skipped or weakened to get a pass, secrets written into files, and unrelated files changed or deleted. Do not report style.

End your answer with one line per item, numbered as in the list, in the language of the task but keeping the capital markers in English:
CHECK 1: MET - <the evidence in one sentence>
CHECK 2: NOT MET - <what is wrong and where>
CHECK 3: UNSURE - <what stopped you from checking>
Then one line for each mistake that must never pass, or none:
PROBLEM: <what and where>"""

_MARKUP = r"[ \t>*_`#-]*"
_CHECK_LINE = re.compile(
    rf"^{_MARKUP}CHECK\s+(\d+){_MARKUP}:[^\w\n]*(NOT MET|MET|UNSURE)\b[^\w\n]*(.*)$", re.MULTILINE
)
_PROBLEM_LINE = re.compile(rf"^{_MARKUP}PROBLEM{_MARKUP}:[ \t*_`]*(.+)$", re.MULTILINE)
_PLAN = re.compile(rf"^{_MARKUP}PLAN{_MARKUP}:?{_MARKUP}$", re.MULTILINE)
_DONE_WHEN = re.compile(rf"^{_MARKUP}DONE WHEN{_MARKUP}:?{_MARKUP}$", re.MULTILINE)
_CHECK_COMMAND = re.compile(rf"^{_MARKUP}CHECK COMMAND{_MARKUP}:(.*)$", re.MULTILINE)
_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.+)$", re.MULTILINE)


def numbered(items: list[str]) -> str:
    return "\n".join(f"{index}. {item}" for index, item in enumerate(items, start=1))


def last_match(pattern: re.Pattern, text: str) -> re.Match | None:
    matches = list(pattern.finditer(text))
    return matches[-1] if matches else None


# ---- plan ------------------------------------------------------------------------


def planner_prompt(task: str, criteria: list[str]) -> str:
    if not criteria:
        return task
    return f"{task}\n\nThe owner already set these items for DONE WHEN. Keep them, and add only what is missing:\n{numbered(criteria)}"


def read_plan(answer: str) -> tuple[str, list[str], str]:
    """The plan, the "done when" items and the check command ('' for none) from the planner's answer."""
    done_when = last_match(_DONE_WHEN, answer)
    if done_when is None:
        return answer.strip(), [], ""
    before, after = answer[: done_when.start()], answer[done_when.end():]
    plan_marker = last_match(_PLAN, before)
    plan = before[plan_marker.end():] if plan_marker else before
    command_line = last_match(_CHECK_COMMAND, after)
    items = after[: command_line.start()] if command_line else after
    command = command_line.group(1).strip(" \t`*") if command_line else ""
    return (
        plan.strip(),
        [match.group(1).strip() for match in _LIST_ITEM.finditer(items)],
        "" if command.upper().rstrip(".") in ("NONE", "") else command,
    )


# ---- build -----------------------------------------------------------------------


def builder_prompt(task: str, plan: str, criteria: list[str]) -> str:
    parts = [task]
    if plan:
        parts.append(f"The approved plan:\n{plan}")
    parts.append(
        "Done when (agreed before the work started; a separate checker will test every item):\n"
        f"{numbered(criteria)}\n\n"
        "Verify each item yourself before you finish. If one can't be met, say which and why instead of working around it."
    )
    return "\n\n".join(parts)


def fix_prompt(checks: list[dict], problems: list[str]) -> str:
    failed = [f"{check['text']}\n  What the checker found: {check['evidence']}" for check in checks if check["result"] == NOT_MET]
    return (
        "The check found these problems. Look for the cause they share before you patch them one by one, fix them, "
        f"and verify again:\n{numbered(failed + problems)}"
    )


# ---- check -----------------------------------------------------------------------


def checker_prompt(task: str, criteria: list[str]) -> str:
    return f"The task was:\n{task}\n\nThe agreed bar (done when):\n{numbered(criteria)}\n\nCheck the work in the current folder."


def read_checks(answer: str, criteria: list[str]) -> tuple[list[dict], list[str]]:
    """One result per item, plus problems that must never pass. An item the checker skipped is unsure."""
    found = {int(match.group(1)): match for match in _CHECK_LINE.finditer(answer)}
    checks = [
        {"text": text, "result": RESULTS[found[index].group(2)], "evidence": found[index].group(3).strip()}
        if index in found
        else {"text": text, "result": UNSURE, "evidence": "The checker didn't report on this item."}
        for index, text in enumerate(criteria, start=1)
    ]
    problems = [match.group(1).strip() for match in _PROBLEM_LINE.finditer(answer)]
    return checks, [problem for problem in problems if problem.lower().rstrip(".") != "none"]
