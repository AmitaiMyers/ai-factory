import json
import sys
import time

import stations
from agents import AgentStore
from config import load_or_create_config
from jobs import JobLine
from playbook import Playbook

from conftest import FAKE_CLAUDE

PASSING = f'"{sys.executable}" -c "print(1)"'
FAILING = f'"{sys.executable}" -c "raise SystemExit(3)"'
SLEEPING = f'"{sys.executable}" -c "import time; time.sleep(30)"'


def add_job(client, folder, **fields):
    response = client.post("/api/jobs", json={"prompt": "make it", "cwd": str(folder), **fields})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def act(client, job_id, action, body=None):
    response = client.post(f"/api/jobs/{job_id}/{action}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def wait_for_stage(client, job_id, wanted, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["stage"] == wanted:
            return job
        time.sleep(0.1)
    raise AssertionError(f"job never reached {wanted}, last stage {job['stage']}: {job['error']}")


def test_job_goes_from_idea_through_plan_build_and_check_to_accepted(factory):
    client, store, work = factory
    folder = work / "project"
    job_id = add_job(client, folder, preset="feature-builder", role_prompt="Build it.")
    assert client.get(f"/api/jobs/{job_id}").json()["stage"] == "idea"

    act(client, job_id, "plan")
    planned = wait_for_stage(client, job_id, "plan_ready")
    assert planned["plan"] == "1. Change built.txt"
    assert planned["setup"]["criteria"] == ["built.txt exists", "tests pass"]
    assert planned["setup"]["check_command"] == ""

    act(client, job_id, "build")
    checked = wait_for_stage(client, job_id, "decide")
    assert (folder / "built.txt").exists()
    assert [check["result"] for check in checked["checks"]] == ["met", "unsure"]
    assert checked["agent_version"] == 1

    for station_id in (checked["planner_id"], checked["checker_id"]):
        assert store.get(station_id).disallowed_tools == stations.READ_ONLY_TOOLS
    assert act(client, job_id, "accept")["stage"] == "accepted"


def test_a_failed_check_is_fixed_once_automatically_then_it_is_your_call(factory):
    client, _, work = factory
    folder = work / "project"
    (folder / "broken.txt").write_text("x", encoding="utf-8")
    fixed = add_job(client, folder, criteria=["it works", "tests pass"], auto_fixes=1)
    act(client, fixed, "build")
    job = wait_for_stage(client, fixed, "decide")
    assert job["fixes_used"] == 1
    assert job["checks"][0]["result"] == "met"

    (folder / "broken.txt").write_text("x", encoding="utf-8")
    strict = add_job(client, folder, criteria=["it works", "tests pass"], auto_fixes=0)
    act(client, strict, "build")
    job = wait_for_stage(client, strict, "decide")
    assert job["checks"][0] == {"text": "it works", "result": "not_met", "evidence": "broken.txt is there"}

    act(client, strict, "send-back", {"note": "really fix it"})
    job = wait_for_stage(client, strict, "decide")
    assert job["checks"][0]["result"] == "met"
    assert job["send_backs"] == ["really fix it"]


def test_check_command_runs_first_and_a_failure_skips_the_checker(factory):
    client, _, work = factory
    failing = add_job(client, work / "project", criteria=["it works"], check_command=FAILING, auto_fixes=0)
    act(client, failing, "build")
    job = wait_for_stage(client, failing, "decide")
    assert job["checks"][0]["result"] == "not_met"
    assert "Exit code 3" in job["checks"][0]["evidence"]
    assert job["checker_id"] == ""

    passing = add_job(client, work / "project", criteria=["it works"], check_command=PASSING)
    act(client, passing, "build")
    assert wait_for_stage(client, passing, "decide")["checker_id"]


def test_the_bar_is_fixed_once_the_build_starts(factory):
    client, _, work = factory
    no_bar = add_job(client, work / "project")
    assert client.post(f"/api/jobs/{no_bar}/build").status_code == 409
    changed = {"prompt": "make it", "cwd": str(work / "project"), "criteria": ["new bar"]}
    assert client.put(f"/api/jobs/{no_bar}", json=changed).json()["setup"]["criteria"] == ["new bar"]
    act(client, no_bar, "build")
    wait_for_stage(client, no_bar, "decide")
    assert client.put(f"/api/jobs/{no_bar}", json=changed).status_code == 409
    assert client.post(f"/api/jobs/{no_bar}/send-back", json={"note": " "}).status_code == 400


def test_one_build_per_folder_and_stop_then_retry(factory):
    client, _, work = factory
    first = add_job(client, work / "project", criteria=["it works"], check_command=SLEEPING)
    second = add_job(client, work / "project", criteria=["it works"])
    act(client, first, "build")
    refused = client.post(f"/api/jobs/{second}/build")
    assert refused.status_code == 409 and "already working in this folder" in refused.json()["detail"]
    assert client.delete(f"/api/jobs/{first}").status_code == 409
    wait_for_stage(client, first, "checking")
    stopped = act(client, first, "stop")
    assert (stopped["stage"], stopped["stuck_stage"]) == ("stuck", "checking")
    act(client, first, "retry")
    wait_for_stage(client, first, "checking")
    act(client, first, "stop")
    act(client, first, "accept")
    assert client.delete(f"/api/jobs/{first}").status_code == 204
    act(client, second, "build")
    wait_for_stage(client, second, "decide")


def test_stopped_build_can_be_retried_and_failures_say_why(factory):
    client, _, work = factory
    slow = add_job(client, work / "project", prompt="sleep a while", criteria=["it works"])
    building = act(client, slow, "build")
    assert building["agent_id"] == building["builder_id"]
    time.sleep(1)
    act(client, slow, "stop")
    assert wait_for_stage(client, slow, "stuck", timeout=25)["stuck_stage"] == "building"
    act(client, slow, "retry")
    wait_for_stage(client, slow, "decide")

    failing = add_job(client, work / "project", prompt="please fail", criteria=["it works"])
    act(client, failing, "build")
    assert "please fail" in wait_for_stage(client, failing, "stuck")["error"]


def test_a_jobs_agents_only_move_with_the_job(factory):
    client, _, work = factory
    job_id = add_job(client, work / "project", criteria=["it works"])
    act(client, job_id, "build")
    builder = wait_for_stage(client, job_id, "decide")["builder_id"]
    assert client.post(f"/api/agents/{builder}/messages", json={"prompt": "more"}).status_code == 409
    assert client.delete(f"/api/agents/{builder}").status_code == 409
    assert client.delete(f"/api/jobs/{job_id}").status_code == 204
    assert client.get("/api/agents").json() == []


def test_house_rules_reach_the_agent_and_make_a_new_version(factory):
    client, store, work = factory
    start = {"prompt": "x", "cwd": str(work), "preset": "bug-fixer", "append_system_prompt": "Fix bugs."}
    plain = client.post("/api/agents", json=start).json()
    assert plain["append_system_prompt"] == "Fix bugs."
    client.put("/api/playbook/bug-fixer", json={"rules": "- Never touch the lockfile"})
    ruled = client.post("/api/agents", json=start).json()
    assert "Fix bugs." in ruled["append_system_prompt"] and "Never touch the lockfile" in ruled["append_system_prompt"]
    versions = client.get("/api/playbook").json()["bug-fixer"]["versions"]
    assert [version["number"] for version in versions] == [1, 2]
    assert client.put("/api/playbook/..x", json={"rules": ""}).status_code == 400


def test_jobs_survive_a_restart(factory):
    client, store, work = factory
    job_id = add_job(client, work / "project", criteria=["it works"], check_command=SLEEPING)
    act(client, job_id, "build")
    wait_for_stage(client, job_id, "checking")
    config = load_or_create_config()
    reloaded = JobLine(config.jobs_dir, AgentStore(config.agents_dir, FAKE_CLAUDE), Playbook(config.playbook_path))
    job = reloaded.get(job_id)
    assert (job.stage, job.stuck_stage) == ("stuck", "checking")
    assert "restarted" in job.error
    act(client, job_id, "stop")


def test_agents_saved_by_the_previous_version_still_load(factory):
    client, store, work = factory
    agent = client.post("/api/agents", json={"prompt": "old", "cwd": str(work)}).json()
    deadline = time.time() + 10
    while store.get(agent["id"]).status == "running" and time.time() < deadline:
        time.sleep(0.1)
    path = store.agents_dir / f"{agent['id']}.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    del saved["job_id"]
    path.write_text(json.dumps(saved), encoding="utf-8")
    assert AgentStore(store.agents_dir, FAKE_CLAUDE).get(agent["id"]).job_id == ""


def test_reads_answers_with_small_formatting_slips():
    checks, problems = stations.read_checks(
        "Report\n- **CHECK 1: MET** — ran `npm test`: 12 passed\n### CHECK 3: ❌ NOT MET - login.ts:4 returns null\nPROBLEM: none\n**PROBLEM:** a test was skipped",
        ["a", "b", "c"],
    )
    assert [check["result"] for check in checks] == ["met", "unsure", "not_met"]
    assert checks[0]["evidence"] == "ran `npm test`: 12 passed"
    assert problems == ["a test was skipped"]

    plan, criteria, command = stations.read_plan(
        "## PLAN:\n1. שינוי\n\n**DONE WHEN:**\n1. The page loads\n* Tests pass\n\n**CHECK COMMAND:** `npm test`"
    )
    assert (plan, criteria, command) == ("1. שינוי", ["The page loads", "Tests pass"], "npm test")
    assert stations.read_plan("Just prose") == ("Just prose", [], "")
