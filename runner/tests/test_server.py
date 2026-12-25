import time

from agents import AgentStore, describe_event

from conftest import FAKE_CLAUDE


def wait_for_status(client, agent_id, wanted, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        agent = client.get(f"/api/agents/{agent_id}").json()["agent"]
        if agent["status"] == wanted:
            return agent
        time.sleep(0.1)
    raise AssertionError(f"agent never reached {wanted}, last status {agent['status']}")


def test_rejects_missing_or_wrong_token(factory):
    client, _, _ = factory
    assert client.get("/api/health", headers={"Authorization": ""}).status_code == 401
    assert client.get("/api/health", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/api/health").json()["claude_version"] == "fake 1.0"


def test_lists_folders_inside_root_only(factory):
    client, _, work = factory
    listing = client.get("/api/folders").json()
    assert [d["name"] for d in listing["dirs"]] == ["other", "project"]
    assert [d["is_git"] for d in listing["dirs"]] == [False, True]
    assert listing["parent"] is None
    assert client.get("/api/folders", params={"path": str(work.parent)}).status_code == 400


def test_agent_runs_to_done_and_keeps_history(factory):
    client, _, work = factory
    response = client.post("/api/agents", json={"prompt": "\nfix the tests", "cwd": str(work / "project")})
    assert response.status_code == 201
    agent_id = response.json()["id"]
    assert response.json()["title"] == "fix the tests"

    agent = wait_for_status(client, agent_id, "done")
    assert agent["session_id"]
    assert agent["turns"] == 2
    assert agent["last_activity"] == "Done: fix the tests"

    events = client.get(f"/api/agents/{agent_id}").json()["events"]
    kinds = [(e["data"]["type"], e["data"]["subtype"] if "subtype" in e["data"] else None) for e in events]
    assert kinds[0] == ("factory", "prompt")
    assert ("result", "success") in kinds
    assert ("factory", "stderr") in kinds
    assert kinds[-1] == ("factory", "exit")
    assert [e["seq"] for e in events] == list(range(len(events)))


def test_follow_up_resumes_same_session(factory):
    client, _, work = factory
    agent_id = client.post("/api/agents", json={"prompt": "first", "cwd": str(work)}).json()["id"]
    first = wait_for_status(client, agent_id, "done")
    assert client.post(f"/api/agents/{agent_id}/messages", json={"prompt": "second"}).status_code == 200
    second = wait_for_status(client, agent_id, "done")
    assert second["session_id"] == first["session_id"]
    assert second["turns"] == 4


def test_failed_result_marks_agent_failed(factory):
    client, _, work = factory
    agent_id = client.post("/api/agents", json={"prompt": "please fail", "cwd": str(work)}).json()["id"]
    agent = wait_for_status(client, agent_id, "failed")
    assert "exited with code 1" in agent["error"]


def test_stop_then_delete(factory):
    client, _, work = factory
    agent_id = client.post("/api/agents", json={"prompt": "sleep a while", "cwd": str(work)}).json()["id"]
    assert client.delete(f"/api/agents/{agent_id}").status_code == 409
    assert client.post(f"/api/agents/{agent_id}/stop").status_code == 200
    wait_for_status(client, agent_id, "stopped", timeout=25)
    assert client.delete(f"/api/agents/{agent_id}").status_code == 204
    assert client.get("/api/agents").json() == []


def test_rejects_bad_requests(factory):
    client, _, work = factory
    assert client.post("/api/agents", json={"prompt": "  ", "cwd": str(work)}).status_code == 400
    assert client.post("/api/agents", json={"prompt": "x", "cwd": str(work), "permission_mode": "yolo"}).status_code == 400
    assert client.post("/api/agents", json={"prompt": "x", "cwd": "/"}).status_code == 400
    assert client.get("/api/agents/missing").status_code == 404


def test_stream_sends_events_and_status(factory):
    client, _, work = factory
    agent_id = client.post("/api/agents", json={"prompt": "hello", "cwd": str(work)}).json()["id"]
    wait_for_status(client, agent_id, "done")
    seen = []
    with client.stream("GET", f"/api/agents/{agent_id}/stream", params={"after": 2}) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        for line in response.iter_lines():
            seen.append(line)
            if line == "event: agent":
                break
    assert "event: agent-event" in seen
    assert not any('"seq": 0' in line or '"seq": 1,' in line for line in seen)


def test_history_survives_restart(factory):
    client, store, work = factory
    agent_id = client.post("/api/agents", json={"prompt": "remember me", "cwd": str(work)}).json()["id"]
    wait_for_status(client, agent_id, "done")
    reloaded = AgentStore(store.agents_dir, FAKE_CLAUDE)
    assert reloaded.get(agent_id).status == "done"
    assert len(reloaded.events_after(agent_id, 0)) == len(store.events_after(agent_id, 0))


def test_describe_event_for_cards():
    tool = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": "npm test"}}]}}
    assert describe_event(tool) == "Bash npm test"
    assert describe_event({"type": "user", "message": {"content": []}}) == ""


def test_ready_agent_role_and_blocked_tools_reach_claude(factory):
    client, store, work = factory
    response = client.post("/api/agents", json={
        "prompt": "review my changes",
        "cwd": str(work),
        "preset": "code-reviewer",
        "append_system_prompt": "You are reviewing code changes.",
        "disallowed_tools": ["Edit", "Write"],
    })
    assert response.status_code == 201
    assert response.json()["permission_mode"] == "auto"
    agent = store.get(response.json()["id"])
    command = store._command(agent)
    assert "--append-system-prompt" not in command
    assert command[command.index("--disallowedTools") + 1] == "Edit,Write"
    assert command[command.index("--permission-mode") + 1] == "auto"
    wait_for_status(client, agent.id, "done")
    reloaded = AgentStore(store.agents_dir, FAKE_CLAUDE)
    assert reloaded.get(agent.id).preset == "code-reviewer"
    assert reloaded.get(agent.id).disallowed_tools == ["Edit", "Write"]


def test_role_prompt_with_special_characters_reaches_claude_intact(factory):
    """Line breaks and < > & | " % would break on Windows if they went through cmd.exe as arguments."""
    client, _, work = factory
    role = 'Line one\nBranch ai-factory/<topic> & pipe | "quoted" 100% ^caret\nשלום'
    agent_id = client.post("/api/agents", json={
        "prompt": "do it\nwith two lines & <symbols>",
        "cwd": str(work),
        "append_system_prompt": role,
    }).json()["id"]
    wait_for_status(client, agent_id, "done")
    events = client.get(f"/api/agents/{agent_id}").json()["events"]
    texts = [block["text"] for e in events if e["data"]["type"] == "assistant"
             for block in e["data"]["message"]["content"] if block["type"] == "text"]
    assert "ROLE:" + role in texts
    assert "Done: do it\nwith two lines & <symbols>" in texts


def test_rejects_model_or_tool_names_that_could_break_the_command_line(factory):
    client, _, work = factory
    bad_model = client.post("/api/agents", json={"prompt": "x", "cwd": str(work), "model": "opus & calc"})
    assert bad_model.status_code == 400
    bad_tool = client.post("/api/agents", json={"prompt": "x", "cwd": str(work), "disallowed_tools": ["Edit|x"]})
    assert bad_tool.status_code == 400
    good = client.post("/api/agents", json={"prompt": "x", "cwd": str(work), "model": "claude-opus-5-5[1m]"})
    assert good.status_code == 201
