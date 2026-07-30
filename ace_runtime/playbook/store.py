"""PlaybookStore — orchestrator for playbook persistence, versioning, and stats."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from ace_runtime.playbook.models import PlaybookBullet, PlaybookCollection
from ace_runtime.store.file_store import JSONLStore, JSONStore
from ace_runtime.store.version import VersionManager


class PlaybookStore:
    """Orchestrates the active playbook JSONL store, version manager,
    usage-stats JSON store, and embeddings directory.

    Directory layout under *playbook_dir*:

        playbook_dir/
            active.jsonl          # Active playbook (JSONL)
            versions/             # VersionManager snapshots
            usage_stats.json      # JSONStore usage statistics
            embeddings/           # Reserved for future embedding storage
    """

    def __init__(self, playbook_dir: str | Path) -> None:
        self._playbook_dir = Path(playbook_dir)

        self.active_store = JSONLStore(self._playbook_dir / "active.jsonl")
        self.version_mgr = VersionManager(self._playbook_dir / "versions")
        self.usage_store = JSONStore(self._playbook_dir / "usage_stats.json")
        self._embeddings_dir = self._playbook_dir / "embeddings"

    # ------------------------------------------------------------------
    # Collection helpers
    # ------------------------------------------------------------------

    def load_active(self) -> PlaybookCollection:
        """Read the active JSONL into an in-memory PlaybookCollection."""
        return PlaybookCollection(self.active_store.read_all())

    def save_active(self, coll: PlaybookCollection) -> None:
        """Persist an entire PlaybookCollection as the active playbook."""
        self.active_store.write_all(list(coll))

    # ------------------------------------------------------------------
    # Snapshot (delegates to VersionManager)
    # ------------------------------------------------------------------

    def snapshot(self) -> str:
        """Snapshot the current active playbook file.

        Returns the version_id of the new snapshot.
        """
        return self.version_mgr.snapshot(self.active_store.path)

    # ------------------------------------------------------------------
    # Version retrieval
    # ------------------------------------------------------------------

    def get_version_coll(self, version_id: str) -> Optional[PlaybookCollection]:
        """Load a specific version as a PlaybookCollection.

        Returns None if the version does not exist.
        """
        vpath = self.version_mgr.load_version_path(version_id)
        if vpath is None:
            return None
        loader = JSONLStore(vpath)
        return PlaybookCollection(loader.read_all())

    def list_versions(self) -> List[str]:
        """List available version IDs (most recent first)."""
        return self.version_mgr.list_versions()

    # ------------------------------------------------------------------
    # Usage stats
    # ------------------------------------------------------------------

    def read_usage_stats(self) -> dict:
        """Return the persisted usage statistics dict."""
        return self.usage_store.read()

    def write_usage_stats(self, data: dict) -> None:
        """Persist usage statistics."""
        self.usage_store.write(data)

    @property
    def embeddings_dir(self) -> Path:
        """Path to the embeddings storage directory (created on access)."""
        self._embeddings_dir.mkdir(parents=True, exist_ok=True)
        return self._embeddings_dir