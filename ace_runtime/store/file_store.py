"""JSONL/JSON file-backed stores for ACE Runtime."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, TypeVar

from pydantic import BaseModel

from ace_runtime.schemas import PlaybookBullet

T = TypeVar("T", bound=BaseModel)


class JSONLStore:
    """Append-only JSONL store for PlaybookBullet records.

    Reads, appends, and rewrites a newline-delimited JSON file where
    each line is a JSON-serialized PlaybookBullet.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _ensure_parent(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def read_all(self) -> List[PlaybookBullet]:
        """Return every bullet currently persisted."""
        if not self.path.exists():
            return []
        bullets: List[PlaybookBullet] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    bullets.append(PlaybookBullet.model_validate_json(stripped))
        return bullets

    def append(self, bullet: PlaybookBullet) -> None:
        """Append a single bullet as a new JSONL line."""
        self._ensure_parent()
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(bullet.model_dump_json() + "\n")

    def append_batch(self, bullets: List[PlaybookBullet]) -> None:
        """Append multiple bullets in a single open/write cycle."""
        self._ensure_parent()
        with self.path.open("a", encoding="utf-8") as fh:
            for bullet in bullets:
                fh.write(bullet.model_dump_json() + "\n")

    def write_all(self, bullets: List[PlaybookBullet]) -> None:
        """Overwrite the entire file with the given bullets."""
        self._ensure_parent()
        with self.path.open("w", encoding="utf-8") as fh:
            for bullet in bullets:
                fh.write(bullet.model_dump_json() + "\n")

    def _ensure_path(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()


class JSONStore:
    """JSON dict store — reads/writes a single JSON object to a file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def read(self) -> Dict[str, Any]:
        """Read and return the JSON dict, or empty dict if missing."""
        if not self.path.exists():
            return {}
        with self.path.open("r", encoding="utf-8") as fh:
            return dict(json.load(fh))

    def write(self, data: Dict[str, Any]) -> None:
        """Serialize *data* as JSON and write to the file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)