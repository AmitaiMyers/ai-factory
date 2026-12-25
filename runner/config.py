"""Runner settings, kept in ~/.ai-factory/config.json (outside the repo, never committed)."""

import json
import os
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_PORT = 8787
DEFAULT_ALLOWED_ORIGINS = ["https://amitaimyers.github.io", "http://localhost:5173"]


def factory_home() -> Path:
    """Folder that holds the config and the agents' history. Overridable for tests."""
    if "AI_FACTORY_HOME" in os.environ:
        return Path(os.environ["AI_FACTORY_HOME"])
    return Path.home() / ".ai-factory"


@dataclass
class Config:
    token: str
    root: str
    port: int
    allowed_origins: list[str]

    @property
    def agents_dir(self) -> Path:
        return factory_home() / "agents"

    @property
    def jobs_dir(self) -> Path:
        return factory_home() / "jobs"

    @property
    def playbook_path(self) -> Path:
        return factory_home() / "playbook.json"


def config_path() -> Path:
    return factory_home() / "config.json"


def _new_config() -> Config:
    return Config(
        token=secrets.token_urlsafe(32),
        root=str(Path.home()),
        port=DEFAULT_PORT,
        allowed_origins=list(DEFAULT_ALLOWED_ORIGINS),
    )


def load_or_create_config() -> Config:
    """Read the config, creating it with a fresh random token on first run."""
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        config = _new_config()
        save_config(config)
        return config

    # utf-8-sig also reads a file saved with a byte-order mark, as Windows PowerShell 5.1 writes it.
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    config = Config(
        token=data["token"],
        root=data["root"],
        port=data["port"],
        allowed_origins=data["allowed_origins"],
    )
    assert len(config.token) >= 24, "token in config.json is too short"
    assert Path(config.root).is_dir(), f"root folder in config.json does not exist: {config.root}"
    return config


def save_config(config: Config) -> None:
    path = config_path()
    path.write_text(json.dumps(asdict(config), indent=2), encoding="utf-8")
    path.chmod(0o600)


def set_root(config: Config, folder: str) -> Config:
    """Let agents work in folders under `folder` (saved, so it's needed once)."""
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"--root must be an existing folder, and this one doesn't exist: {root}")
    config.root = str(root)
    save_config(config)
    return config


def rotate_token(config: Config) -> Config:
    config.token = secrets.token_urlsafe(32)
    save_config(config)
    return config
