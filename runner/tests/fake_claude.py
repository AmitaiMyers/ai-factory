#!/usr/bin/env python3
"""Stands in for `claude -p --output-format stream-json` in tests. Prints the same event shapes."""

import json
import sys
import time
import uuid


def emit(event: dict) -> None:
    print(json.dumps(event), flush=True)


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
    if "--append-system-prompt-file" in args:
        with open(args[args.index("--append-system-prompt-file") + 1], encoding="utf-8") as role_file:
            emit({"type": "assistant", "session_id": session_id, "message": {"content": [
                {"type": "text", "text": "ROLE:" + role_file.read()}]}})
    emit({"type": "assistant", "session_id": session_id, "message": {"content": [
        {"type": "tool_use", "id": "tool_1", "name": "Read", "input": {"file_path": "README.md"}}]}})
    emit({"type": "user", "session_id": session_id, "message": {"content": [
        {"type": "tool_result", "tool_use_id": "tool_1", "content": "hello"}]}})
    if "sleep" in prompt:
        time.sleep(30)
    print("warning: fake stderr line", file=sys.stderr, flush=True)
    emit({"type": "assistant", "session_id": session_id, "message": {"content": [
        {"type": "text", "text": f"Done: {prompt.strip()}"}]}})
    failed = "fail" in prompt
    emit({"type": "result", "subtype": "error_during_execution" if failed else "success", "is_error": failed,
          "session_id": session_id, "total_cost_usd": 0.01, "num_turns": 2, "result": f"Done: {prompt.strip()}"})
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
