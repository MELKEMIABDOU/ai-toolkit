"""Journal JSONL : une ligne par tour de boucle, pour déboguer et mesurer."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class JsonlJournal:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, record: dict[str, Any]) -> None:
        line = {"time": datetime.now(UTC).isoformat(timespec="seconds"), **record}
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
