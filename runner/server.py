"""HTTP API the dashboard talks to. Every /api route needs the runner token."""

import asyncio
import json
import os
import platform
import re
import secrets
import socket
import time
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents import PERMISSION_MODES, RUNNING, Agent, AgentStore
from config import Config
from jobs import MAX_AUTO_FIXES, Job, JobError, JobLine, JobSetup
from playbook import Playbook

VERSION = "1.1.0"
DASHBOARD_DIST = Path(__file__).resolve().parent.parent / "dashboard" / "dist"
# Arguments that reach Claude Code's command line. On Windows that line can pass through cmd.exe,
# so only plain names are accepted (prompts and role text go through stdin and a file instead).
MODEL_PATTERN = re.compile(r"[A-Za-z0-9._:\-\[\]]*")
TOOL_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
PRESET_PATTERN = re.compile(r"[a-z][a-z0-9-]{0,63}")
STREAM_POLL_SECONDS = 0.3
HEARTBEAT_SECONDS = 15


class StartRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    cwd: str
    permission_mode: str = "auto"
    model: str = ""
    preset: str = Field(default="", max_length=64)
    append_system_prompt: str = Field(default="", max_length=20_000)
    disallowed_tools: list[str] = Field(default_factory=list, max_length=50)


class MessageRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)


class JobRequest(BaseModel):
    """JobSetup as the dashboard sends it. An idea may leave everything but the prompt for later."""

    prompt: str = Field(min_length=1, max_length=100_000)
    cwd: str = ""
    preset: str = Field(default="", max_length=64)
    role_prompt: str = Field(default="", max_length=20_000)
    disallowed_tools: list[str] = Field(default_factory=list, max_length=50)
    permission_mode: str = "auto"
    model: str = ""
    criteria: list[str] = Field(default_factory=list, max_length=20)
    check_command: str = Field(default="", max_length=1_000)
    auto_fixes: int = Field(default=1, ge=0, le=MAX_AUTO_FIXES)
    needs_judgment: bool | None = None
    is_ready: bool | None = None


class SendBackRequest(BaseModel):
    note: str = Field(min_length=1, max_length=20_000)


class RulesRequest(BaseModel):
    rules: str = Field(max_length=10_000)


def sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def create_app(config: Config, store: AgentStore, line: JobLine, playbook: Playbook, claude_version: str) -> FastAPI:
    app = FastAPI(title="AI Factory runner", version=VERSION)
    root = Path(config.root).resolve()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        # Chrome asks before a public page (GitHub Pages) calls an address on a private network (Tailscale).
        allow_private_network=True,
    )

    @app.exception_handler(JobError)
    def job_error(_request: Request, error: JobError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    def require_token(request: Request) -> None:
        header = request.headers["authorization"] if "authorization" in request.headers else ""
        if not secrets.compare_digest(header.encode(), f"Bearer {config.token}".encode()):
            raise HTTPException(401, "Wrong or missing token. Pair this device again from the runner.")

    def agent_or_404(agent_id: str) -> Agent:
        if not store.has(agent_id):
            raise HTTPException(404, "No agent with this id.")
        return store.get(agent_id)

    def job_or_404(job_id: str) -> Job:
        if not line.has(job_id):
            raise HTTPException(404, "No job with this id.")
        return line.get(job_id)

    def require_own_agent(agent: Agent) -> None:
        """A job's agents move only with their job, so its evidence always matches the work."""
        if agent.job_id and line.has(agent.job_id):
            raise HTTPException(409, "This agent works for a job. Open the job to continue or remove it.")

    def check_claude_options(prompt: str, permission_mode: str, model: str, disallowed_tools: list[str]) -> None:
        if not prompt.strip():
            raise HTTPException(400, "Write what the agent should do.")
        if permission_mode not in PERMISSION_MODES:
            raise HTTPException(400, f"Permission mode must be one of {', '.join(PERMISSION_MODES)}.")
        if not MODEL_PATTERN.fullmatch(model.strip()):
            raise HTTPException(400, "A model name can only have letters, digits and . _ - : [ ].")
        bad_tools = [tool for tool in disallowed_tools if not TOOL_NAME_PATTERN.fullmatch(tool)]
        if bad_tools:
            raise HTTPException(400, f"Not a tool name: {', '.join(bad_tools)}.")

    def job_setup(body: JobRequest) -> JobSetup:
        check_claude_options(body.prompt, body.permission_mode, body.model, body.disallowed_tools)
        fields = body.model_dump()
        fields["cwd"] = str(folder_in_root(body.cwd)) if body.cwd else ""
        fields["model"] = body.model.strip()
        fields["criteria"] = [item.strip() for item in body.criteria if item.strip()]
        fields["check_command"] = body.check_command.strip()
        return JobSetup(**fields)

    def folder_in_root(path: str) -> Path:
        target = (Path(path).expanduser() if path else root).resolve()
        if not target.is_relative_to(root):
            raise HTTPException(400, f"Folder must be inside {root}.")
        if not target.is_dir():
            raise HTTPException(400, f"Not a folder: {target}")
        return target

    api = APIRouter(prefix="/api", dependencies=[Depends(require_token)])

    @api.get("/health")
    def health() -> dict:
        running = sum(1 for agent in store.all() if agent.status == RUNNING)
        return {
            "ok": True,
            "version": VERSION,
            "hostname": socket.gethostname(),
            "platform": platform.system(),
            "root": str(root),
            "claude_version": claude_version,
            "running": running,
            "permission_modes": list(PERMISSION_MODES),
        }

    @api.get("/folders")
    def folders(path: str = "") -> dict:
        target = folder_in_root(path)
        dirs = [
            {
                "name": entry.name,
                "path": entry.path,
                "is_git": os.path.exists(os.path.join(entry.path, ".git")),
            }
            for entry in os.scandir(target)
            if entry.is_dir() and not entry.name.startswith(".")
        ]
        dirs.sort(key=lambda item: item["name"].lower())
        return {
            "path": str(target),
            "parent": str(target.parent) if target != root else None,
            "root": str(root),
            "is_git": os.path.exists(target / ".git"),
            "dirs": dirs[:500],
        }

    @api.get("/agents")
    def list_agents() -> list[dict]:
        return [agent.summary() for agent in store.all()]

    @api.post("/agents", status_code=201)
    def start_agent(body: StartRequest) -> dict:
        check_claude_options(body.prompt, body.permission_mode, body.model, body.disallowed_tools)
        cwd = folder_in_root(body.cwd)
        instructions, _version = playbook.instructions(body.preset, body.append_system_prompt)
        return store.start(
            body.prompt,
            str(cwd),
            body.permission_mode,
            body.model.strip(),
            preset=body.preset,
            append_system_prompt=instructions,
            disallowed_tools=body.disallowed_tools,
        ).summary()

    @api.get("/agents/{agent_id}")
    def get_agent(agent_id: str) -> dict:
        agent = agent_or_404(agent_id)
        return {"agent": agent.summary(), "events": store.events_after(agent_id, 0)}

    @api.post("/agents/{agent_id}/messages")
    def send_message(agent_id: str, body: MessageRequest) -> dict:
        agent = agent_or_404(agent_id)
        if agent.status == RUNNING:
            raise HTTPException(409, "The agent is still working. Wait for it to finish or stop it first.")
        require_own_agent(agent)
        if not agent.session_id:
            raise HTTPException(409, "This agent never started a Claude session, so it can't be continued.")
        return store.send(agent_id, body.prompt).summary()

    @api.post("/agents/{agent_id}/stop")
    def stop_agent(agent_id: str) -> dict:
        agent = agent_or_404(agent_id)
        if agent.status != RUNNING:
            raise HTTPException(409, "The agent is not running.")
        return store.stop(agent_id).summary()

    @api.delete("/agents/{agent_id}", status_code=204)
    def delete_agent(agent_id: str) -> None:
        agent = agent_or_404(agent_id)
        if agent.status == RUNNING:
            raise HTTPException(409, "Stop the agent before removing it.")
        require_own_agent(agent)
        store.delete(agent_id)

    @api.get("/agents/{agent_id}/stream")
    async def stream(agent_id: str, request: Request, after: int = 0) -> StreamingResponse:
        agent_or_404(agent_id)

        async def generate():
            cursor = after
            last_summary: dict = {}
            last_send = time.monotonic()
            while store.has(agent_id) and not await request.is_disconnected():
                for event in store.events_after(agent_id, cursor):
                    yield sse("agent-event", event)
                    cursor = event["seq"] + 1
                    last_send = time.monotonic()
                summary = store.get(agent_id).summary()
                if summary != last_summary:
                    yield sse("agent", summary)
                    last_summary = summary
                    last_send = time.monotonic()
                if time.monotonic() - last_send > HEARTBEAT_SECONDS:
                    yield ": keep-alive\n\n"
                    last_send = time.monotonic()
                await asyncio.sleep(STREAM_POLL_SECONDS)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---- the factory line ----------------------------------------------------------

    @api.get("/jobs")
    def list_jobs() -> list[dict]:
        return [line.summary(job) for job in line.all()]

    @api.post("/jobs", status_code=201)
    def add_job(body: JobRequest) -> dict:
        return line.summary(line.create(job_setup(body)))

    @api.get("/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        return line.summary(job_or_404(job_id))

    @api.put("/jobs/{job_id}")
    def update_job(job_id: str, body: JobRequest) -> dict:
        job_or_404(job_id)
        return line.summary(line.update(job_id, job_setup(body)))

    @api.post("/jobs/{job_id}/send-back")
    def send_job_back(job_id: str, body: SendBackRequest) -> dict:
        job_or_404(job_id)
        if not body.note.strip():
            raise HTTPException(400, "Say what is wrong, so the builder can fix it.")
        return line.summary(line.send_back(job_id, body.note.strip()))

    def add_job_action(name: str, action: Callable[[str], Job]) -> None:
        def run(job_id: str) -> dict:
            job_or_404(job_id)
            return line.summary(action(job_id))

        api.add_api_route(f"/jobs/{{job_id}}/{name}", run, methods=["POST"], name=f"{name}_job")

    for name, action in (
        ("plan", line.plan),
        ("build", line.build),
        ("accept", line.accept),
        ("retry", line.retry),
        ("stop", line.stop),
    ):
        add_job_action(name, action)

    @api.delete("/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str) -> None:
        job_or_404(job_id)
        line.delete(job_id)

    @api.get("/playbook")
    def get_playbook() -> dict:
        return playbook.all()

    @api.put("/playbook/{preset}")
    def set_rules(preset: str, body: RulesRequest) -> dict:
        if not PRESET_PATTERN.fullmatch(preset):
            raise HTTPException(400, "Not a ready agent.")
        return playbook.set_rules(preset, body.rules)

    app.include_router(api)

    if DASHBOARD_DIST.is_dir():
        # The same dashboard, served by the runner itself, for use without GitHub Pages.
        app.mount("/", StaticFiles(directory=DASHBOARD_DIST, html=True), name="dashboard")

    return app
