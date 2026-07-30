"""In-memory PlaybookBullet collection models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional

from ace_runtime.schemas import PlaybookBullet


class PlaybookCollection:
    """An in-memory, dict-backed ordered collection of PlaybookBullets.

    Provides get/add/update/delete operations plus iteration, section
    filtering, and token estimation.
    """

    def __init__(self, bullets: Optional[List[PlaybookBullet]] = None) -> None:
        self._bullets: Dict[str, PlaybookBullet] = {}
        if bullets is not None:
            for b in bullets:
                self._bullets[b.id] = b

    def get(self, bullet_id: str) -> Optional[PlaybookBullet]:
        """Retrieve a bullet by ID, or None."""
        return self._bullets.get(bullet_id)

    def add(self, bullet: PlaybookBullet) -> None:
        """Insert a single bullet (overwrites if ID exists)."""
        self._bullets[bullet.id] = bullet

    def update(self, bullet_id: str, **kwargs: str | int | List[str]) -> Optional[PlaybookBullet]:
        """Update fields on an existing bullet.

        Touches ``updated_at`` automatically.
        Returns the updated bullet, or None if not found.
        """
        bullet = self._bullets.get(bullet_id)
        if bullet is None:
            return None
        for key, value in kwargs.items():
            setattr(bullet, key, value)
        bullet.updated_at = datetime.now(timezone.utc).isoformat()
        return bullet

    def delete(self, bullet_id: str) -> bool:
        """Remove a bullet by ID. Returns True if it existed."""
        if bullet_id in self._bullets:
            del self._bullets[bullet_id]
            return True
        return False

    def clear(self) -> None:
        """Remove all bullets."""
        self._bullets.clear()

    def list_by_section(self, section: str) -> List[PlaybookBullet]:
        """Return all bullets belonging to *section*."""
        return [b for b in self._bullets.values() if b.section == section]

    def estimate_tokens(self) -> int:
        """Rough token estimate: 4 chars ≈ 1 token (OpenAI convention)."""
        total_chars = 0
        for b in self._bullets.values():
            total_chars += len(b.id) + len(b.section) + len(b.content)
        return total_chars // 4

    def __iter__(self) -> Iterator[PlaybookBullet]:
        return iter(self._bullets.values())

    def __len__(self) -> int:
        return len(self._bullets)