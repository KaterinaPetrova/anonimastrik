import json
import os
from dataclasses import dataclass
from typing import Optional

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")


@dataclass
class Target:
    chat_id: int
    thread_id: int


class ConfigStore:
    def __init__(self, path: str = CONFIG_PATH):
        self.path = path
        # Ensure directory exists
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def save_target(self, chat_id: int, thread_id: int) -> None:
        data = {"chat_id": chat_id, "thread_id": thread_id}
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def clear(self) -> None:
        if os.path.exists(self.path):
            os.remove(self.path)

    def load_target(self) -> Optional[Target]:
        if not os.path.exists(self.path):
            return None
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return Target(chat_id=int(data["chat_id"]), thread_id=int(data["thread_id"]))
        except Exception:
            return None
