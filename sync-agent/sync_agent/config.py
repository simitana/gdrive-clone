from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class FolderMapping:
    local: Path
    remote: str


@dataclass
class AgentConfig:
    base_url: str
    email: str
    password: str
    poll_interval_seconds: float
    state_db_path: Path
    folders: list[FolderMapping]


def load_config(path: str) -> AgentConfig:
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    api = raw["api"]
    folders = [
        FolderMapping(
            local=Path(entry["local"]).expanduser().resolve(),
            remote=entry.get("remote", "/").strip("/"),
        )
        for entry in raw["folders"]
    ]

    return AgentConfig(
        base_url=api["base_url"].rstrip("/"),
        email=api["email"],
        password=api["password"],
        poll_interval_seconds=float(raw.get("poll_interval_seconds", 5)),
        state_db_path=Path(raw.get("state_db_path", "~/.local/share/drive-sync-agent/state.db")).expanduser(),
        folders=folders,
    )
