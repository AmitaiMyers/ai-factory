"""House rules and version numbers for the ready agents, kept in ~/.ai-factory/playbook.json.

A ready agent's instructions are its built-in role prompt (sent by the dashboard) plus your house
rules (kept here, so every device shares them). Each distinct set of instructions gets the next
version number, so every job's result can be traced to the exact instructions behind it.
"""

import hashlib
import json
import threading
import time
from pathlib import Path

RULES_HEADING = "House rules from the owner, learned from earlier jobs. Follow all of them:"


def with_rules(role_prompt: str, rules: str) -> str:
    return "\n\n".join(part for part in (role_prompt, f"{RULES_HEADING}\n{rules}" if rules else "") if part)


class Playbook:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def all(self) -> dict[str, dict]:
        """Per ready agent: its rules and its versions, oldest first."""
        with self._lock:
            return json.loads(json.dumps(self._entries))

    def set_rules(self, preset: str, rules: str) -> dict:
        assert preset, "only ready agents have house rules"
        with self._lock:
            entry = self._entry(preset)
            entry["rules"] = rules.strip()
            self._save()
            return dict(entry)

    def instructions(self, preset: str, role_prompt: str) -> tuple[str, int]:
        """The full instructions for a ready agent and their version number (0 for a custom agent)."""
        if not preset:
            return role_prompt, 0
        with self._lock:
            entry = self._entry(preset)
            full = with_rules(role_prompt, entry["rules"])
            fingerprint = hashlib.sha256(full.encode("utf-8")).hexdigest()[:16]
            for version in entry["versions"]:
                if version["fingerprint"] == fingerprint:
                    return full, version["number"]
            number = len(entry["versions"]) + 1
            entry["versions"].append(
                {"number": number, "fingerprint": fingerprint, "rules": entry["rules"], "created_at": time.time()}
            )
            self._save()
            return full, number

    def _entry(self, preset: str) -> dict:
        if preset not in self._entries:
            self._entries[preset] = {"rules": "", "versions": []}
        return self._entries[preset]

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._entries, indent=2, ensure_ascii=False), encoding="utf-8")
