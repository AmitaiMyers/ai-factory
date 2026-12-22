"""Runs cloud/run_agent.py against a fake GitHub API and the fake Claude used by the runner tests."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[2]
SCRIPT = REPO_DIR / "cloud" / "run_agent.py"
FAKE_CLAUDE = REPO_DIR / "runner" / "tests" / "fake_claude.py"


class FakeGitHub(BaseHTTPRequestHandler):
    calls: list[tuple[str, str, dict | None]] = []

    def _reply(self, status: int, payload) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self) -> dict | None:
        length = int(self.headers["Content-Length"]) if "Content-Length" in self.headers else 0
        payload = json.loads(self.rfile.read(length)) if length else None
        assert self.headers["Authorization"] == "Bearer feed-token"
        FakeGitHub.calls.append((self.command, self.path, payload))
        return payload

    def do_GET(self):
        self._record()
        self._reply(200, [])

    def do_POST(self):
        self._record()
        self._reply(201, {"number": 3} if self.path.endswith("/issues") else {"id": 42})

    def do_PATCH(self):
        self._record()
        self._reply(200, {"id": 42})

    def log_message(self, *args):
        pass


def run_agent(tmp_path: Path, prompt: str) -> tuple[subprocess.CompletedProcess, list]:
    FakeGitHub.calls = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "claude").symlink_to(FAKE_CLAUDE)
    (tmp_path / "workspace").mkdir()
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "GITHUB_API_URL": f"http://127.0.0.1:{server.server_port}",
        "GITHUB_REPOSITORY": "me/ai-factory",
        "GITHUB_RUN_ID": "77",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
        "FEED_TOKEN": "feed-token",
        "AGENT_ID": "abc123",
        "AGENT_PROMPT": prompt,
        "AGENT_MODE": "bypassPermissions",
        "AGENT_MODEL": "",
        "AGENT_REPO": "",
        "AGENT_PRESET": "bug-fixer",
        "AGENT_SYSTEM_PROMPT": "You are fixing one bug.",
        "AGENT_DISALLOWED_TOOLS": "",
        "AGENT_WORKDIR": str(tmp_path / "workspace"),
        "AGENT_LOG": str(tmp_path / "events.jsonl"),
    }
    result = subprocess.run([sys.executable, str(SCRIPT)], env=environment, capture_output=True, text=True, timeout=60)
    server.shutdown()
    return result, FakeGitHub.calls


def last_feed(calls: list) -> dict:
    body = [payload for method, _, payload in calls if method == "PATCH"][-1]["body"]
    assert body.startswith("<!-- ai-factory:abc123 -->")
    return json.loads(body.split("```json\n", 1)[1].rsplit("\n```", 1)[0])


def test_publishes_feed_and_finishes(tmp_path):
    result, calls = run_agent(tmp_path, "write the docs")
    assert result.returncode == 0, result.stderr
    methods = [(method, path.split("?")[0]) for method, path, _ in calls]
    assert methods[:3] == [
        ("GET", "/repos/me/ai-factory/issues"),
        ("POST", "/repos/me/ai-factory/issues"),
        ("POST", "/repos/me/ai-factory/issues/3/comments"),
    ]
    feed = last_feed(calls)
    assert feed["status"] == "done"
    assert feed["result"] == "Done: write the docs"
    assert feed["turns"] == 2
    assert feed["preset"] == "bug-fixer"
    assert feed["run_url"] == "https://github.com/me/ai-factory/actions/runs/77"
    assert feed["events"][0]["data"] == {"type": "factory", "subtype": "prompt", "text": "write the docs"}
    assert feed["events"][-1]["data"]["subtype"] == "exit"
    assert (tmp_path / "events.jsonl").read_text().count("\n") >= 5
    assert "done" in (tmp_path / "summary.md").read_text()


def test_failed_agent_fails_the_job(tmp_path):
    result, calls = run_agent(tmp_path, "please fail")
    assert result.returncode == 1
    assert last_feed(calls)["status"] == "failed"
