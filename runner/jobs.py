"""The factory line: takes one job from idea to your go / no-go.

    idea → planning → plan_ready → building → checking → decide → accepted
                      (you approve)    ↑__________|       (you decide)
                                     automatic fixes

Each station is an ordinary agent (see agents.py). When an agent finishes, the line moves the job on
by itself, so it keeps going with every dashboard closed. Jobs live in ~/.ai-factory/jobs/<id>.json.
"""

import json
import subprocess
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

import stations
from agents import DONE, RUNNING, STOPPED, TITLE_LENGTH, Agent, AgentStore, force_stop, one_line, process_group_options
from playbook import Playbook

IDEA = "idea"
PLANNING = "planning"
PLAN_READY = "plan_ready"
BUILDING = "building"
CHECKING = "checking"
DECIDE = "decide"
ACCEPTED = "accepted"
STUCK = "stuck"

WORKING_STAGES = (PLANNING, BUILDING, CHECKING)
EDITABLE_STAGES = (IDEA, PLAN_READY)
MAX_AUTO_FIXES = 3
COMMAND_TIMEOUT_SECONDS = 15 * 60
COMMAND_OUTPUT_TAIL = 4_000
STUCK_REASON_LENGTH = 400


class JobError(Exception):
    """The job can't do that right now. The message is for the person using the dashboard."""


@dataclass
class JobSetup:
    """What you decide about a job. Fixed once the build starts, so the bar can't move."""

    prompt: str
    cwd: str = ""
    preset: str = ""
    role_prompt: str = ""
    disallowed_tools: list[str] = field(default_factory=list)
    permission_mode: str = "auto"
    model: str = ""
    criteria: list[str] = field(default_factory=list)
    # Runs before the checker. Costs no Claude usage, and a failure skips the checker.
    check_command: str = ""
    auto_fixes: int = 1
    # The two checkpoints for an idea; None until you answer.
    needs_judgment: bool | None = None
    is_ready: bool | None = None


@dataclass
class Job:
    id: str
    title: str
    setup: JobSetup
    stage: str
    created_at: float
    updated_at: float
    plan: str = ""
    agent_version: int = 0
    planner_id: str = ""
    builder_id: str = ""
    checker_id: str = ""
    checks: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    fixes_used: int = 0
    send_backs: list[str] = field(default_factory=list)
    stuck_stage: str = ""
    error: str = ""
    history: list[dict] = field(default_factory=list)


def title_of(prompt: str) -> str:
    return one_line(next(line for line in prompt.splitlines() if line.strip()), TITLE_LENGTH)


def checks_summary(checks: list[dict], problems: list[str]) -> str:
    met = sum(1 for check in checks if check["result"] == stations.MET)
    summary = f"{met} of {len(checks)} met"
    return f"{summary}, {len(problems)} other problem{'s' if len(problems) != 1 else ''}" if problems else summary


class JobLine:
    def __init__(self, jobs_dir: Path, store: AgentStore, playbook: Playbook):
        self.jobs_dir = jobs_dir
        self.store = store
        self.playbook = playbook
        self.jobs: dict[str, Job] = {}
        self._commands: dict[str, subprocess.Popen] = {}
        self._lock = threading.RLock()
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._load()
        store.on_finish = self._agent_finished

    # ---- persistence -------------------------------------------------------------

    def _path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def _load(self) -> None:
        for path in sorted(self.jobs_dir.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            job = Job(**{**data, "setup": JobSetup(**data["setup"])})
            self.jobs[job.id] = job
            if job.stage in WORKING_STAGES:
                self._get_stuck(job, "The runner restarted while this job was working.")

    def _save(self, job: Job) -> None:
        job.updated_at = time.time()
        self._path(job.id).write_text(json.dumps(asdict(job), ensure_ascii=False), encoding="utf-8")

    # ---- reading -----------------------------------------------------------------

    def all(self) -> list[Job]:
        with self._lock:
            return sorted(self.jobs.values(), key=lambda job: job.created_at, reverse=True)

    def has(self, job_id: str) -> bool:
        return job_id in self.jobs

    def get(self, job_id: str) -> Job:
        return self.jobs[job_id]

    def summary(self, job: Job) -> dict:
        """The job plus what its current agent is doing."""
        agent_id = self._current_agent_id(job)
        working = job.stage in WORKING_STAGES
        if not working:
            activity = ""
        elif job.id in self._commands:
            activity = f"Running {job.setup.check_command}"
        else:
            activity = self.store.get(agent_id).last_activity if agent_id else ""
        return {**asdict(job), "agent_id": agent_id if working else "", "activity": activity}

    @staticmethod
    def _current_agent_id(job: Job) -> str:
        return {PLANNING: job.planner_id, BUILDING: job.builder_id, CHECKING: job.checker_id}[job.stage] if job.stage in WORKING_STAGES else ""

    # ---- your actions --------------------------------------------------------------

    def create(self, setup: JobSetup) -> Job:
        now = time.time()
        job = Job(id=uuid.uuid4().hex[:12], title=title_of(setup.prompt), setup=setup, stage=IDEA, created_at=now, updated_at=now)
        with self._lock:
            self.jobs[job.id] = job
            self._log(job, "Added")
        return job

    def update(self, job_id: str, setup: JobSetup) -> Job:
        with self._lock:
            job = self.jobs[job_id]
            self._require(job, EDITABLE_STAGES, "The build has started, so the task and its done-when list are fixed now.")
            job.setup = setup
            job.title = title_of(setup.prompt)
            self._save(job)
            return job

    def plan(self, job_id: str) -> Job:
        with self._lock:
            job = self.jobs[job_id]
            self._require(job, EDITABLE_STAGES, "This job is past planning.")
            self._require_folder(job)
            self._start_planner(job)
            return job

    def build(self, job_id: str) -> Job:
        with self._lock:
            job = self.jobs[job_id]
            self._require(job, EDITABLE_STAGES, "This job is already past its start.")
            if not job.setup.criteria:
                raise JobError('Add at least one "done when" item first, or let the planner draft them.')
            self._require_folder(job)
            self._require_free_folder(job)
            self._start_builder(job)
            return job

    def send_back(self, job_id: str, note: str) -> Job:
        with self._lock:
            job = self.jobs[job_id]
            self._require(job, (DECIDE,), "Only a finished job can be sent back.")
            self._require_free_folder(job)
            job.send_backs.append(note)
            job.fixes_used = 0
            self._log(job, "You sent it back", note)
            self._continue_builder(job, note)
            return job

    def accept(self, job_id: str) -> Job:
        with self._lock:
            job = self.jobs[job_id]
            if not (job.stage == STUCK and job.stuck_stage == CHECKING):
                self._require(job, (DECIDE,), "Only a finished job can be accepted.")
            evidence = checks_summary(job.checks, job.problems) if job.checks else "without a finished check"
            self._move(job, ACCEPTED, "You accepted it", evidence)
            return job

    def retry(self, job_id: str) -> Job:
        """Pick a stuck job up at the station where it stopped."""
        with self._lock:
            job = self.jobs[job_id]
            self._require(job, (STUCK,), "This job isn't stuck.")
            self._require_free_folder(job)
            if job.stuck_stage == PLANNING:
                self._start_planner(job)
            elif job.stuck_stage == CHECKING:
                self._start_check(job)
            elif self.store.get(job.builder_id).session_id:
                self._continue_builder(job, "You were interrupted. Continue where you left off and finish the task.")
            else:
                self._start_builder(job)
            return job

    def stop(self, job_id: str) -> Job:
        with self._lock:
            job = self.jobs[job_id]
            self._require(job, WORKING_STAGES, "This job isn't working right now.")
            if job.id in self._commands:
                force_stop(self._commands.pop(job.id))
                self._get_stuck(job, "You stopped it.")
            elif self.store.get(self._current_agent_id(job)).status == RUNNING:
                self.store.stop(self._current_agent_id(job))
            else:
                raise JobError("This step just finished. Try again in a moment.")
            return job

    def delete(self, job_id: str) -> None:
        with self._lock:
            job = self.jobs[job_id]
            if job.stage in WORKING_STAGES:
                raise JobError("Stop the job before removing it.")
            for agent_id in (agent.id for agent in self.store.all() if agent.job_id == job_id):
                self.store.delete(agent_id)
            del self.jobs[job_id]
            self._path(job_id).unlink()

    def stop_commands(self) -> None:
        for process in list(self._commands.values()):
            force_stop(process)

    # ---- guards ------------------------------------------------------------------

    @staticmethod
    def _require(job: Job, stages: tuple[str, ...], message: str) -> None:
        if job.stage not in stages:
            raise JobError(message)

    @staticmethod
    def _require_folder(job: Job) -> None:
        if not job.setup.cwd:
            raise JobError("Pick the folder this job works in first.")

    def _require_free_folder(self, job: Job) -> None:
        """Two builds in one folder would overwrite each other's work and confuse the checker."""
        for other in self.jobs.values():
            if other.id != job.id and other.stage in (BUILDING, CHECKING) and other.setup.cwd == job.setup.cwd:
                raise JobError(f'"{other.title}" is already working in this folder. Wait for it or stop it first.')

    # ---- moving along the line ------------------------------------------------------

    def _log(self, job: Job, text: str, detail: str = "") -> None:
        job.history.append({"at": time.time(), "text": text, "detail": detail})
        self._save(job)

    def _move(self, job: Job, stage: str, text: str, detail: str = "") -> None:
        job.stage = stage
        job.error = ""
        job.stuck_stage = ""
        self._log(job, text, detail)

    def _get_stuck(self, job: Job, reason: str) -> None:
        job.stuck_stage = job.stage
        job.stage = STUCK
        job.error = one_line(reason, STUCK_REASON_LENGTH)
        self._log(job, "Stopped", job.error)

    def _start_read_only(self, job: Job, prompt: str, role: str, station: str) -> Agent:
        return self.store.start(
            prompt,
            job.setup.cwd,
            stations.READ_ONLY_MODE,
            job.setup.model,
            preset=station,
            append_system_prompt=role,
            disallowed_tools=stations.READ_ONLY_TOOLS,
            job_id=job.id,
        )

    def _start_planner(self, job: Job) -> None:
        prompt = stations.planner_prompt(job.setup.prompt, job.setup.criteria)
        job.planner_id = self._start_read_only(job, prompt, stations.PLANNER_ROLE, "planner").id
        self._move(job, PLANNING, "Planning started")

    def _start_builder(self, job: Job) -> None:
        setup = job.setup
        instructions, job.agent_version = self.playbook.instructions(setup.preset, setup.role_prompt)
        job.builder_id = self.store.start(
            stations.builder_prompt(setup.prompt, job.plan, setup.criteria),
            setup.cwd,
            setup.permission_mode,
            setup.model,
            preset=setup.preset,
            append_system_prompt=instructions,
            disallowed_tools=setup.disallowed_tools,
            job_id=job.id,
        ).id
        self._move(job, BUILDING, "Build started")

    def _continue_builder(self, job: Job, message: str) -> None:
        if not self.store.get(job.builder_id).session_id:
            raise JobError("The builder never started a Claude session, so it can't continue. Start a new job.")
        self.store.send(job.builder_id, message)
        self._move(job, BUILDING, "Build continued")

    def _start_check(self, job: Job) -> None:
        job.checks = []
        job.problems = []
        if job.setup.check_command:
            job.checker_id = ""
            self._start_command(job)
        else:
            self._start_checker(job)

    def _start_checker(self, job: Job) -> None:
        prompt = stations.checker_prompt(job.setup.prompt, job.setup.criteria)
        job.checker_id = self._start_read_only(job, prompt, stations.CHECKER_ROLE, "checker").id
        self._move(job, CHECKING, "Checking against your list")

    def _start_command(self, job: Job) -> None:
        # Your own command, run by your own shell, as if you typed it in the job's folder.
        process = subprocess.Popen(
            job.setup.check_command,
            shell=True,
            cwd=job.setup.cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **process_group_options(),
        )
        self._commands[job.id] = process
        self._move(job, CHECKING, "Running the check command", job.setup.check_command)
        threading.Thread(target=self._wait_for_command, args=(job, process), daemon=True).start()

    def _wait_for_command(self, job: Job, process: subprocess.Popen) -> None:
        started = time.monotonic()
        timer = threading.Timer(COMMAND_TIMEOUT_SECONDS, force_stop, args=(process,))
        timer.daemon = True
        timer.start()
        output, _ = process.communicate()
        timer.cancel()
        timed_out = time.monotonic() - started >= COMMAND_TIMEOUT_SECONDS
        with self._lock:
            if job.id not in self._commands or self._commands[job.id] is not process:
                return  # you stopped it meanwhile
            del self._commands[job.id]
            if timed_out:
                self._get_stuck(job, f"The check command ran longer than {COMMAND_TIMEOUT_SECONDS // 60} minutes.")
            elif process.returncode == 0:
                self._log(job, "Check command passed", job.setup.check_command)
                self._start_checker(job)
            else:
                evidence = f"Exit code {process.returncode}.\n{output.strip()[-COMMAND_OUTPUT_TAIL:]}"
                failed = {"text": f"{job.setup.check_command} passes", "result": stations.NOT_MET, "evidence": evidence}
                self._judge(job, [failed], [])

    def _judge(self, job: Job, checks: list[dict], problems: list[str]) -> None:
        """Send clear failures back to the builder while automatic fixes are left; then it's your call."""
        job.checks = checks
        job.problems = problems
        summary = checks_summary(checks, problems)
        needs_fix = bool(problems) or any(check["result"] == stations.NOT_MET for check in checks)
        if needs_fix and job.fixes_used < job.setup.auto_fixes:
            job.fixes_used += 1
            self._log(job, f"Check found problems, fixing automatically ({job.fixes_used} of {job.setup.auto_fixes})", summary)
            self._continue_builder(job, stations.fix_prompt(checks, problems))
        else:
            self._move(job, DECIDE, "Checked, your call", summary)

    def _agent_finished(self, agent: Agent) -> None:
        if not agent.job_id or agent.job_id not in self.jobs:
            return
        with self._lock:
            job = self.jobs[agent.job_id]
            if job.stage not in WORKING_STAGES or agent.id != self._current_agent_id(job):
                return
            answer = self.store.final_text(agent.id)
            if agent.status == STOPPED:
                self._get_stuck(job, "You stopped it.")
            elif agent.status != DONE:
                self._get_stuck(job, answer or agent.error)
            elif job.stage == PLANNING:
                job.plan, criteria, command = stations.read_plan(answer)
                job.setup.criteria = criteria or job.setup.criteria
                job.setup.check_command = job.setup.check_command or command
                self._move(job, PLAN_READY, "Plan ready for you", f"{len(job.setup.criteria)} done-when items")
            elif job.stage == BUILDING:
                self._log(job, "Build finished")
                self._start_check(job)
            else:
                self._judge(job, *stations.read_checks(answer, job.setup.criteria))
