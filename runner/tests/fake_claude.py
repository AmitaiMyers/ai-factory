#!/usr/bin/env python3
"""Stands in for `claude -p --output-format stream-json` in tests. Prints the same event shapes.

For the factory line it plays each station: the planner drafts a plan, the builder writes built.txt and
clears "broken.txt" only when it's told to fix something, and the checker fails item 1 while broken.txt exists.
"""

import json
import sys
import time
import uuid
from pathlib import Path


def emit(event: dict) -> None:
    print(json.dumps(event), flush=True)


def station_answer(role: str, prompt: str) -> str:
    broken = Path("broken.txt")
    if "You are the planner" in role:
        return "Looked around.\nPLAN:\n1. Change built.txt\nDONE WHEN:\n- built.txt exists\n- tests pass\nCHECK COMMAND: NONE"
    if "You are the checker" in role:
        first = "NOT MET - broken.txt is there" if broken.exists() else "MET - built.txt is there"
        return f"**CHECK 1:** {first}\nCHECK 2: UNSURE - no tests here"
    if "Done when (agreed" in prompt:
        Path("built.txt").write_text("built", encoding="utf-8")
    if "found these problems" in prompt or "really fix it" in prompt:
        broken.unlink()
    return f"Done: {prompt.strip()}"


def main() -> None:
    args = sys.argv[1:]
    if args == ["--version"]:
        print("0.0.0 (fake Claude Code)")
        return
    assert "-p" in args and "stream-json" in args and "--verbose" in args, args
    session_id = args[args.index("--resume") + 1] if "--resume" in args else str(uuid.uuid4())
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    prompt = sys.stdin.read()
    emit({"type": "system", "subtype": "init", "session_id": session_id, "cwd": ".", "model": "fake"})
    role = ""
    if "--append-system-prompt-file" in args:
        role = Path(args[args.index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8")
        emit({"type": "assistant", "session_id": session_id, "message": {"content": [
            {"type": "text", "text": "ROLE:" + role}]}})
    emit({"type": "assistant", "session_id": session_id, "message": {"content": [
        {"type": "tool_use", "id": "tool_1", "name": "Read", "input": {"file_path": "README.md"}}]}})
    emit({"type": "user", "session_id": session_id, "message": {"content": [
        {"type": "tool_result", "tool_use_id": "tool_1", "content": "hello"}]}})
    if "sleep" in prompt and "You are the" not in role:
        time.sleep(30)
    print("warning: fake stderr line", file=sys.stderr, flush=True)
    answer = station_answer(role, prompt)
    emit({"type": "assistant", "session_id": session_id, "message": {"content": [{"type": "text", "text": answer}]}})
    failed = "please fail" in prompt
    emit({"type": "result", "subtype": "error_during_execution" if failed else "success", "is_error": failed,
          "session_id": session_id, "total_cost_usd": 0.01, "num_turns": 2, "result": answer})
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
