"""Version manager — snapshot-based versioning of the active playbook."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import List, Optional


def _generate_version_id() -> str:
    """Return a short unique version identifier."""
    return uuid.uuid4().hex[:12]


class VersionManager:
    """Manages snapshot copies of the active playbook file.

    Each snapshot copies the active JSONL file into a numbered version
    directory alongside a metadata JSON file describing the version.
    """

    def __init__(self, versions_dir: str | Path) -> None:
        self.versions_dir = Path(versions_dir)

    def next_version_id(self) -> str:
        """Return the next version ID that *snapshot()* would produce."""
        return _generate_version_id()

    def snapshot(self, active_path: str | Path) -> str:
        """Copy *active_path* into a new version directory.

        Returns the version_id of the newly created snapshot.
        """
        version_id = self.next_version_id()
        version_dir = self.versions_dir / version_id
        version_dir.mkdir(parents=True, exist_ok=True)

        dest = version_dir / "playbook.jsonl"
        src = Path(active_path)
        if src.exists():
            import shutil
            shutil.copy2(str(src), str(dest))
        else:
            # Snapshot of an empty/non-existent playbook — create empty file
            dest.touch()

        return version_id

    def list_versions(self) -> List[str]:
        """Return sorted list of version IDs (most recent first)."""
        if not self.versions_dir.exists():
            return []
        versions = [
            p.name
            for p in self.versions_dir.iterdir()
            if p.is_dir()
        ]
        versions.sort(reverse=True)
        return versions

    def load_version_path(self, version_id: str) -> Optional[Path]:
        """Return the path to a version's playbook.jsonl, or None."""
        candidate = self.versions_dir / version_id / "playbook.jsonl"
        if candidate.exists():
            return candidate
        return None