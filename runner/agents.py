"""Starts Claude Code agents in headless mode and keeps each agent's live event stream.

Each agent is one Claude Code session. The first prompt starts it with
`claude -p --output-format stream-json`; every follow-up resumes the same session
with `--resume <session_id>`. Every line Claude prints is kept as an event, in memory
for live streaming and in ~/.ai-factory/agents/<id>.jsonl so history survives restarts.
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

PERMISSION_MODES = ("plan", "acceptEdits", "auto", "bypassPermissions")

RUNNING = "running"
DONE = "done"
FAILED = "failed"
STOPPED = "stopped"

TITLE_LENGTH = 80
ACTIVITY_LENGTH = 140
# After a polite stop (SIGINT lets Claude Code end its turn cleanly), force-stop after this long.
STOP_GRACE_SECONDS = 10
TOOL_TARGET_KEYS = ("file_path", "path", "command", "pattern", "url", "query", "description", "prompt")


@dataclass
class Agent:
    id: str
    title: str
    prompt: str
    cwd: str
    permission_mode: str
    model: str
    status: str
    created_at: float
    updated_at: float
    session_id: str = ""
    cost_usd: float = 0.0
    turns: int = 0
    last_activity: str = ""
    error: str = ""
    # Ready agents (dashboard presets) add a role prompt and may block tools, e.g. edits for a reviewer.
    preset: str = ""
    append_system_prompt: str = ""
    disallowed_tools: list[str] = field(default_factory=list)
    # The factory job this agent works for ('' when you started it on its own).
    job_id: str = ""

    def summary(self) -> dict:
        return asdict(self)


def one_line(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def tool_target(tool_input: dict) -> str:
    """The one argument that tells a person what a tool call is about."""
    for key in TOOL_TARGET_KEYS:
        if key in tool_input and isinstance(tool_input[key], str):
            return tool_input[key]
    return ""


def describe_event(data: dict) -> str:
    """A short line for the agent card: what the agent did last. Empty if nothing worth showing."""
    if data["type"] == "assistant":
        blocks = data["message"]["content"]
        if not blocks:
            return ""
        last = blocks[-1]
        if last["type"] == "text":
            return one_line(last["text"], ACTIVITY_LENGTH)
        if last["type"] == "tool_use":
            target = tool_target(last["input"])
            return one_line(f"{last['name']} {target}".strip(), ACTIVITY_LENGTH)
        if last["type"] == "thinking":
            return "Thinking…"
    if data["type"] == "result" and "result" in data and isinstance(data["result"], str):
        return one_line(data["result"], ACTIVITY_LENGTH)
    return ""


def factory_event(subtype: str, **fields) -> dict:
    """Events the runner adds itself (your prompts, exits, stderr), shaped like Claude's own."""
    return {"type": "factory", "subtype": subtype, **fields}


def process_group_options() -> dict:
    """Popen options that let a process be stopped together with everything it started."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def force_stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        # Kill the whole tree (cmd.exe wrapper, node, and any command Claude started).
        # A non-zero exit only means the process ended on its own in the meantime.
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)


class AgentStore:
    def __init__(self, agents_dir: Path, claude_path: str):
        self.agents_dir = agents_dir
        self.claude_path = claude_path
        self.agents: dict[str, Agent] = {}
        self._events: dict[str, list[dict]] = {}
        self._processes: dict[str, subprocess.Popen] = {}
        self._stop_requested: set[str] = set()
        self._result_errors: set[str] = set()
        self._lock = threading.Lock()
        # Called after an agent ends, once its status and last event are saved (see jobs.py).
        self.on_finish: Callable[[Agent], None] = lambda agent: None
        self.agents_dir.mkdir(parents=True, exist_ok=True)
        self._load_history()

    # ---- persistence -------------------------------------------------------------

    def _meta_path(self, agent_id: str) -> Path:
        return self.agents_dir / f"{agent_id}.json"

    def _events_path(self, agent_id: str) -> Path:
        return self.agents_dir / f"{agent_id}.jsonl"

    def _system_prompt_path(self, agent_id: str) -> Path:
        return self.agents_dir / f"{agent_id}.system.md"

    def _save_meta(self, agent: Agent) -> None:
        self._meta_path(agent.id).write_text(json.dumps(agent.summary()), encoding="utf-8")

    def _load_history(self) -> None:
        for meta_path in sorted(self.agents_dir.glob("*.json")):
            agent = Agent(**json.loads(meta_path.read_text(encoding="utf-8")))
            events_path = self._events_path(agent.id)
            lines = events_path.read_text(encoding="utf-8").splitlines() if events_path.exists() else []
            self._events[agent.id] = [json.loads(line) for line in lines if line]
            self.agents[agent.id] = agent
            if agent.status == RUNNING:
                agent.status = STOPPED
                agent.error = "The runner restarted while this agent was running."
                self._save_meta(agent)

    # ---- reading -----------------------------------------------------------------

    def all(self) -> list[Agent]:
        with self._lock:
            return sorted(self.agents.values(), key=lambda agent: agent.created_at, reverse=True)

    def has(self, agent_id: str) -> bool:
        return agent_id in self.agents

    def get(self, agent_id: str) -> Agent:
        return self.agents[agent_id]

    def events_after(self, agent_id: str, after: int) -> list[dict]:
        """Events with seq >= after."""
        with self._lock:
            return self._events[agent_id][after:]

    def final_text(self, agent_id: str) -> str:
        """Claude's answer at the end of its latest turn ('' if it never got that far)."""
        for event in reversed(self.events_after(agent_id, 0)):
            data = event["data"]
            if data["type"] == "factory" and data["subtype"] == "prompt":
                return ""
            if data["type"] == "result" and "result" in data and isinstance(data["result"], str):
                return data["result"]
        return ""

    # ---- actions -----------------------------------------------------------------

    def start(
        self,
        prompt: str,
        cwd: str,
        permission_mode: str,
        model: str,
        preset: str = "",
        append_system_prompt: str = "",
        disallowed_tools: list[str] | None = None,
        job_id: str = "",
    ) -> Agent:
        assert prompt.strip(), "prompt is empty"
        assert permission_mode in PERMISSION_MODES, f"unknown permission mode {permission_mode}"
        assert Path(cwd).is_dir(), f"not a folder: {cwd}"
        now = time.time()
        agent = Agent(
            id=uuid.uuid4().hex[:12],
            title=one_line(next(line for line in prompt.splitlines() if line.strip()), TITLE_LENGTH),
            prompt=prompt,
            cwd=cwd,
            permission_mode=permission_mode,
            model=model,
            status=RUNNING,
            created_at=now,
            updated_at=now,
            preset=preset,
            append_system_prompt=append_system_prompt,
            disallowed_tools=list(disallowed_tools or []),
            job_id=job_id,
        )
        with self._lock:
            self.agents[agent.id] = agent
            self._events[agent.id] = []
        self._launch(agent, prompt)
        return agent

    def send(self, agent_id: str, prompt: str) -> Agent:
        """Continue the same Claude session with a follow-up message."""
        agent = self.agents[agent_id]
        assert prompt.strip(), "prompt is empty"
        assert agent.status != RUNNING, "agent is still running"
        assert agent.session_id, "agent has no session to continue"
        agent.status = RUNNING
        agent.error = ""
        self._launch(agent, prompt)
        return agent

    def stop(self, agent_id: str) -> Agent:
        agent = self.agents[agent_id]
        assert agent.status == RUNNING, "agent is not running"
        process = self._processes[agent_id]
        self._stop_requested.add(agent_id)
        # SIGINT ends Claude's turn cleanly so the session can be resumed; SIGTERM would leave it unfinished.
        self._signal(process, signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT)
        timer = threading.Timer(STOP_GRACE_SECONDS, force_stop, args=(process,))
        timer.daemon = True
        timer.start()
        return agent

    @staticmethod
    def _signal(process: subprocess.Popen, sig: int) -> None:
        if sys.platform == "win32":
            process.send_signal(sig)
        else:
            os.killpg(process.pid, sig)

    def delete(self, agent_id: str) -> None:
        agent = self.agents[agent_id]
        assert agent.status != RUNNING, "stop the agent before deleting it"
        with self._lock:
            del self.agents[agent_id]
            del self._events[agent_id]
        self._meta_path(agent_id).unlink()
        for path in (self._events_path(agent_id), self._system_prompt_path(agent_id)):
            if path.exists():
                path.unlink()

    def stop_all(self) -> None:
        for agent in self.all():
            if agent.status == RUNNING:
                self.stop(agent.id)

    # ---- process handling --------------------------------------------------------

    def _command(self, agent: Agent) -> list[str]:
        command = [
            self.claude_path,
            "-p",
            "--output-format", "stream-json",
            "--verbose",
            "--permission-mode", agent.permission_mode,
        ]
        if agent.model:
            command += ["--model", agent.model]
        if agent.append_system_prompt:
            # Passed as a file, not as text: on Windows `claude` is often claude.cmd, and cmd.exe
            # cuts arguments at line breaks and treats < > & | as commands.
            command += ["--append-system-prompt-file", str(self._system_prompt_path(agent.id))]
        if agent.disallowed_tools:
            command += ["--disallowedTools", ",".join(agent.disallowed_tools)]
        if agent.session_id:
            command += ["--resume", agent.session_id]
        return command

    def _launch(self, agent: Agent, prompt: str) -> None:
        self._stop_requested.discard(agent.id)
        self._result_errors.discard(agent.id)
        self._record(agent, factory_event("prompt", text=prompt))
        if agent.append_system_prompt:
            self._system_prompt_path(agent.id).write_text(agent.append_system_prompt, encoding="utf-8")
        # The prompt goes in on stdin, so a prompt that starts with "-" is never read as a flag.
        process = subprocess.Popen(
            self._command(agent),
            cwd=agent.cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            **process_group_options(),
        )
        process.stdin.write(prompt)
        process.stdin.close()
        self._processes[agent.id] = process
        stderr_thread = threading.Thread(target=self._pump_stderr, args=(agent, process), daemon=True)
        stderr_thread.start()
        threading.Thread(target=self._pump_stdout, args=(agent, process, stderr_thread), daemon=True).start()

    def _pump_stdout(self, agent: Agent, process: subprocess.Popen, stderr_thread: threading.Thread) -> None:
        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue
            data = json.loads(line) if line.startswith("{") else factory_event("output", text=line)
            self._record(agent, data)
        stderr_thread.join()
        self._finish(agent, process.wait())

    def _pump_stderr(self, agent: Agent, process: subprocess.Popen) -> None:
        for raw_line in process.stderr:
            line = raw_line.rstrip()
            if line:
                self._record(agent, factory_event("stderr", text=line))

    def _apply(self, agent: Agent, data: dict) -> None:
        """Update the agent's summary fields from one of Claude's events."""
        if data["type"] == "system" and "session_id" in data:
            agent.session_id = data["session_id"]
        if data["type"] == "result":
            if "session_id" in data:
                agent.session_id = data["session_id"]
            if "total_cost_usd" in data:
                agent.cost_usd += data["total_cost_usd"]
            if "num_turns" in data:
                agent.turns += data["num_turns"]
            if "is_error" in data and data["is_error"]:
                self._result_errors.add(agent.id)
        activity = describe_event(data)
        if activity:
            agent.last_activity = activity

    def _record(self, agent: Agent, data: dict) -> None:
        with self._lock:
            events = self._events[agent.id]
            event = {"seq": len(events), "at": time.time(), "data": data}
            events.append(event)
            self._apply(agent, data)
            agent.updated_at = event["at"]
            with self._events_path(agent.id).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event) + "\n")
            self._save_meta(agent)

    def _finish(self, agent: Agent, return_code: int) -> None:
        if agent.id in self._stop_requested:
            status = STOPPED
        elif return_code == 0 and agent.id not in self._result_errors:
            status = DONE
        else:
            status = FAILED
        with self._lock:
            agent.status = status
            if status == FAILED and not agent.error:
                agent.error = f"Claude Code exited with code {return_code}."
            del self._processes[agent.id]
        self._record(agent, factory_event("exit", code=return_code, status=status))
        self.on_finish(agent)
