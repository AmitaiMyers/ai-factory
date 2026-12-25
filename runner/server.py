"""HTTP API the dashboard talks to. Every /api route needs the runner token."""

import asyncio
import json
import os
import platform
import re
import secrets
import socket
import time
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents import PERMISSION_MODES, RUNNING, Agent, AgentStore
from config import Config

VERSION = "1.0.0"
DASHBOARD_DIST = Path(__file__).resolve().parent.parent / "dashboard" / "dist"
# Arguments that reach Claude Code's command line. On Windows that line can pass through cmd.exe,
# so only plain names are accepted (prompts and role text go through stdin and a file instead).
MODEL_PATTERN = re.compile(r"[A-Za-z0-9._:\-\[\]]*")
TOOL_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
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


def sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def create_app(config: Config, store: AgentStore, claude_version: str) -> FastAPI:
    app = FastAPI(title="AI Factory runner", version=VERSION)
    root = Path(config.root).resolve()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        # Chrome asks before a public page (GitHub Pages) calls an address on a private network (Tailscale).
        allow_private_network=True,
    )

    def require_token(request: Request) -> None:
        header = request.headers["authorization"] if "authorization" in request.headers else ""
        if not secrets.compare_digest(header.encode(), f"Bearer {config.token}".encode()):
            raise HTTPException(401, "Wrong or missing token. Pair this device again from the runner.")

    def agent_or_404(agent_id: str) -> Agent:
        if not store.has(agent_id):
            raise HTTPException(404, "No agent with this id.")
        return store.get(agent_id)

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
        if not body.prompt.strip():
            raise HTTPException(400, "Write what the agent should do.")
        if body.permission_mode not in PERMISSION_MODES:
            raise HTTPException(400, f"Permission mode must be one of {', '.join(PERMISSION_MODES)}.")
        if not MODEL_PATTERN.fullmatch(body.model.strip()):
            raise HTTPException(400, "A model name can only have letters, digits and . _ - : [ ].")
        bad_tools = [tool for tool in body.disallowed_tools if not TOOL_NAME_PATTERN.fullmatch(tool)]
        if bad_tools:
            raise HTTPException(400, f"Not a tool name: {', '.join(bad_tools)}.")
        cwd = folder_in_root(body.cwd)
        return store.start(
            body.prompt,
            str(cwd),
            body.permission_mode,
            body.model.strip(),
            preset=body.preset,
            append_system_prompt=body.append_system_prompt,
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

    app.include_router(api)

    if DASHBOARD_DIST.is_dir():
        # The same dashboard, served by the runner itself, for use without GitHub Pages.
        app.mount("/", StaticFiles(directory=DASHBOARD_DIST, html=True), name="dashboard")

    return app
