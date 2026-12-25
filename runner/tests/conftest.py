import sys
import tempfile
from pathlib import Path

import pytest

RUNNER_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUNNER_DIR))

FAKE_CLAUDE_SCRIPT = Path(__file__).resolve().parent / "fake_claude.py"


def _fake_claude_command() -> str:
    """On Windows, wrap the fake in a .cmd like npm's claude.cmd, so tests cross cmd.exe as real runs do."""
    if sys.platform != "win32":
        return str(FAKE_CLAUDE_SCRIPT)
    wrapper = Path(tempfile.mkdtemp()) / "claude.cmd"
    wrapper.write_text(f'@"{sys.executable}" "{FAKE_CLAUDE_SCRIPT}" %*\r\n', encoding="utf-8")
    return str(wrapper)


FAKE_CLAUDE = _fake_claude_command()


@pytest.fixture
def factory(tmp_path, monkeypatch):
    """A runner app wired to the fake Claude, with its own home and a work folder."""
    from fastapi.testclient import TestClient

    from agents import AgentStore
    from config import load_or_create_config, save_config
    from jobs import JobLine
    from playbook import Playbook
    from server import create_app

    monkeypatch.setenv("AI_FACTORY_HOME", str(tmp_path / "home"))
    work = tmp_path / "work"
    (work / "project" / ".git").mkdir(parents=True)
    (work / "other").mkdir()
    config = load_or_create_config()
    config.root = str(work)
    save_config(config)
    store = AgentStore(config.agents_dir, FAKE_CLAUDE)
    playbook = Playbook(config.playbook_path)
    line = JobLine(config.jobs_dir, store, playbook)
    client = TestClient(create_app(config, store, line, playbook, "fake 1.0"))
    client.headers["Authorization"] = f"Bearer {config.token}"
    yield client, store, work
    line.stop_commands()
    store.stop_all()
