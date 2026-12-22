#!/usr/bin/env python3
"""Runs one cloud agent inside GitHub Actions and publishes its live feed.

Claude Code runs headless with stream-json output. Every few seconds the latest events
are written into one comment on the repo's "AI Factory agent feed" issue, which the
dashboard reads. The full event log is also saved as a workflow artifact.

Standard library only, so the workflow needs no pip install.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

FEED_LABEL = "ai-factory-feed"
PUBLISH_SECONDS = 8
MAX_COMMENT_CHARS = 60_000
MAX_STRING_CHARS = 4_000
SYSTEM_NOTE = (
    "You are running unattended inside a GitHub Actions job started from the AI Factory dashboard. "
    "Nobody can answer questions, so make reasonable choices and say what you chose. "
    "The repository is in the current folder (or the folder is empty when no repository was given). "
    "If you change code in a git repository and the work should be kept, commit it to a new branch "
    "named ai-factory/<short-topic>, push it, and open a pull request with `gh pr create` when GH_TOKEN is set. "
    "End with a short summary of what you did."
)


def env(name: str) -> str:
    assert name in os.environ, f"missing environment variable {name}"
    return os.environ[name]


def optional_env(name: str) -> str:
    return os.environ[name] if name in os.environ else ""


def github(method: str, path: str, token: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(f"{env('GITHUB_API_URL')}{path}", data=data, method=method)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"null")


def feed_issue_number(repo: str, token: str) -> int:
    found = github("GET", f"/repos/{repo}/issues?labels={FEED_LABEL}&state=all&per_page=1", token)
    if found:
        return found[0]["number"]
    created = github("POST", f"/repos/{repo}/issues", token, {
        "title": "AI Factory agent feed",
        "body": "Each comment here is the live feed of one cloud agent, written by the dashboard's "
                "workflow. The dashboard reads these comments; you don't need to.",
        "labels": [FEED_LABEL],
    })
    return created["number"]


def shorten(value):
    """Trim long strings (file contents, tool output) so the feed fits in one comment."""
    if isinstance(value, str):
        return value if len(value) <= MAX_STRING_CHARS else value[:MAX_STRING_CHARS] + f"… [{len(value) - MAX_STRING_CHARS} more characters]"
    if isinstance(value, list):
        return [shorten(item) for item in value]
    if isinstance(value, dict):
        return {key: shorten(item) for key, item in value.items()}
    return value


class Feed:
    """The agent's state and events, plus the comment that mirrors them."""

    def __init__(self, repo: str, token: str, meta: dict):
        self.repo = repo
        self.token = token
        self.meta = meta
        self.events: list[dict] = []
        self.lock = threading.Lock()
        self.version = 0
        self.published_version = -1
        issue = feed_issue_number(repo, token)
        comment = github("POST", f"/repos/{repo}/issues/{issue}/comments", token, {"body": self.body()})
        self.comment_id = comment["id"]

    def add(self, data: dict) -> None:
        with self.lock:
            self.events.append({"seq": len(self.events), "at": time.time(), "data": shorten(data)})
            self.meta["updated_at"] = time.time()
            self.version += 1

    def set(self, **fields) -> None:
        with self.lock:
            self.meta.update(fields, updated_at=time.time())
            self.version += 1

    def body(self) -> str:
        events = list(self.events)
        dropped = 0
        while True:
            state = {**self.meta, "dropped": dropped, "events": events}
            body = (
                f"<!-- ai-factory:{self.meta['id']} -->\n"
                f"**{self.meta['title']}** · {self.meta['status']}\n\n"
                f"<details><summary>Live feed for the dashboard</summary>\n\n"
                f"```json\n{json.dumps(state, separators=(',', ':'))}\n```\n</details>\n"
            )
            if len(body) <= MAX_COMMENT_CHARS or len(events) <= 2:
                return body
            # Keep your prompt (first event), drop the oldest tenth of the rest.
            cut = max(1, len(events) // 10)
            events = events[:1] + events[1 + cut:]
            dropped += cut

    def publish(self) -> None:
        with self.lock:
            if self.version == self.published_version:
                return
            body = self.body()
            version = self.version
        github("PATCH", f"/repos/{self.repo}/issues/comments/{self.comment_id}", self.token, {"body": body})
        self.published_version = version


def publish_loop(feed: Feed, stop: threading.Event) -> None:
    while not stop.wait(PUBLISH_SECONDS):
        feed.publish()


def claude_command(mode: str, model: str, role_prompt: str, disallowed_tools: str) -> list[str]:
    claude = shutil.which("claude")
    assert claude, "Claude Code is not installed in this job"
    system_prompt = f"{SYSTEM_NOTE}\n\n{role_prompt}" if role_prompt else SYSTEM_NOTE
    command = [claude, "-p", "--output-format", "stream-json", "--verbose",
               "--permission-mode", mode, "--append-system-prompt", system_prompt]
    if model:
        command += ["--model", model]
    if disallowed_tools:
        command += ["--disallowedTools", disallowed_tools]
    return command


def child_env() -> dict:
    """Claude gets your agent token (if any) as GH_TOKEN, never the feed token."""
    environment = {key: value for key, value in os.environ.items() if key not in ("GITHUB_TOKEN", "FEED_TOKEN")}
    agent_token = optional_env("AGENT_GH_TOKEN")
    if agent_token:
        environment["GH_TOKEN"] = agent_token
    return environment


def main() -> None:
    repo = env("GITHUB_REPOSITORY")
    prompt = env("AGENT_PROMPT")
    mode = env("AGENT_MODE")
    model = optional_env("AGENT_MODEL")
    role_prompt = optional_env("AGENT_SYSTEM_PROMPT")
    disallowed_tools = optional_env("AGENT_DISALLOWED_TOOLS")
    workdir = Path(env("AGENT_WORKDIR"))
    log_path = Path(env("AGENT_LOG"))
    assert prompt.strip(), "the prompt is empty"
    title = " ".join(next(line for line in prompt.splitlines() if line.strip()).split())[:80]

    feed = Feed(repo, env("FEED_TOKEN"), {
        "id": env("AGENT_ID"),
        "title": title,
        "prompt": prompt,
        "repo": optional_env("AGENT_REPO"),
        "mode": mode,
        "model": model,
        "preset": optional_env("AGENT_PRESET"),
        "status": "running",
        "run_id": int(env("GITHUB_RUN_ID")),
        "run_url": f"{env('GITHUB_SERVER_URL')}/{repo}/actions/runs/{env('GITHUB_RUN_ID')}",
        "started_at": time.time(),
        "updated_at": time.time(),
        "session_id": "",
        "cost_usd": 0.0,
        "turns": 0,
        "result": "",
    })
    feed.add({"type": "factory", "subtype": "prompt", "text": prompt})

    stop = threading.Event()
    publisher = threading.Thread(target=publish_loop, args=(feed, stop), daemon=True)
    publisher.start()

    process = subprocess.Popen(claude_command(mode, model, role_prompt, disallowed_tools), cwd=workdir, env=child_env(),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace", bufsize=1)
    process.stdin.write(prompt)
    process.stdin.close()

    result_is_error = False
    with log_path.open("w", encoding="utf-8") as log:
        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue
            log.write(line + "\n")
            print(line, flush=True)
            data = json.loads(line) if line.startswith("{") else {"type": "factory", "subtype": "output", "text": line}
            feed.add(data)
            if data["type"] == "system" and "session_id" in data:
                feed.set(session_id=data["session_id"])
            if data["type"] == "result":
                result_is_error = "is_error" in data and data["is_error"]
                feed.set(
                    cost_usd=data["total_cost_usd"] if "total_cost_usd" in data else 0.0,
                    turns=data["num_turns"] if "num_turns" in data else 0,
                    result=data["result"] if "result" in data and isinstance(data["result"], str) else "",
                )

    return_code = process.wait()
    status = "done" if return_code == 0 and not result_is_error else "failed"
    feed.add({"type": "factory", "subtype": "exit", "code": return_code, "status": status})
    feed.set(status=status)
    stop.set()
    publisher.join()
    feed.publish()

    summary_path = optional_env("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write(f"### {title}\n\nStatus: **{status}**\n\n{feed.meta['result']}\n")
    sys.exit(0 if status == "done" else 1)


if __name__ == "__main__":
    main()
