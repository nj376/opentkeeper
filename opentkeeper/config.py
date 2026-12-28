"""Settings local to this Mac, kept outside the synchronized root folder."""

import json
import os
from pathlib import Path

from .core.files import read_bytes, write_bytes

DEFAULTS = {
    "root": None, "language": "fr", "theme": "light", "text_size": "normal", "paused": [],
    "check_updates": True, "last_check": None, "latest": None, "hidden_update": None,
    "day_hours": 8,  # hours in a working day, to show a total in days
    "mini": False, "on_top": True,  # on_top only applies to the mini mode
}


class Config:
    def __init__(self, folder=None):
        folder = folder or os.environ.get("OPENTKEEPER_CONFIG_DIR") or (
            Path.home() / "Library" / "Application Support" / "OpenTKeeper"
        )
        self.path = Path(folder) / "config.json"
        try:
            saved = json.loads(read_bytes(self.path) or b"{}")
        except ValueError:
            saved = {}  # only preferences: start again from the defaults
        self.values = DEFAULTS | (saved if isinstance(saved, dict) else {})

    def __getitem__(self, key):
        return self.values[key]

    def set(self, **changes):
        if all(self.values.get(k) == v for k, v in changes.items()):
            return
        self.values |= changes
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.values, ensure_ascii=False, indent=2) + "\n"
        write_bytes(self.path, text.encode("utf-8"))
