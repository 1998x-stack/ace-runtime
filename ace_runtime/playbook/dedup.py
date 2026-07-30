"""Deduplication engine for PlaybookBullets.

Uses Jaccard word-set similarity (plus optional sentence-transformer
embeddings if available) to detect near-duplicate content.
"""

from __future__ import annotations

from typing import List, Optional, Set

from ace_runtime.schemas import PlaybookBullet


class Deduplicator:
    """Detect duplicate PlaybookBullets using text-based similarity.

    Parameters
    ----------
    threshold : float
        Jaccard similarity threshold above which two bullets are
        considered duplicates (default 0.9).
    """

    def __init__(self, threshold: float = 0.9) -> None:
        self.threshold = threshold
        self._embedder: Optional[object] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_duplicate(self, new_bullet: PlaybookBullet, existing: PlaybookBullet) -> bool:
        """Return ``True`` if *new_bullet* is a duplicate of *existing*."""
        sim = self._jaccard_similarity(new_bullet.content, existing.content)
        if sim >= self.threshold:
            return True
        if self._embedder is not None:
            sim = self._embedding_similarity(new_bullet.content, existing.content)
            return sim >= self.threshold
        return False

    def dedup_collection(
        self,
        new_bullets: list[PlaybookBullet],
        existing: Optional[list[PlaybookBullet]] = None,
    ) -> list[PlaybookBullet]:
        """Filter out bullets from *new_bullets* that duplicate *existing*.

        Parameters
        ----------
        new_bullets : list[PlaybookBullet]
            Incoming bullets to be filtered.
        existing : list[PlaybookBullet] or None
            Previously known bullets to compare against. When ``None``
            no external deduplication is performed (but internal dedup
            among *new_bullets* still applies).

        Returns
        -------
        list[PlaybookBullet]
            Bullets that are not duplicates of any existing bullet.
        """
        known: list[PlaybookBullet] = list(existing) if existing else []

        result: list[PlaybookBullet] = []
        for nb in new_bullets:
            # Check against all known bullets (existing + already-passed new)
            dup = False
            for kn in known:
                if self.is_duplicate(nb, kn):
                    dup = True
                    break
            if not dup:
                known.append(nb)
                result.append(nb)

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _jaccard_similarity(self, a: str, b: str) -> float:
        """Word-set Jaccard similarity between two strings."""
        words_a = set(a.lower().split())
        words_b = set(b.lower().split())
        if not words_a and not words_b:
            return 1.0
        intersection = words_a & words_b
        union = words_a | words_b
        return len(intersection) / len(union)

    def _maybe_load_embedder(self) -> None:
        """Try to load ``sentence-transformers``; suppress if unavailable."""
        if self._embedder is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore[import-untyped]

            self._embedder = SentenceTransformer("all-MiniLM-L6-v2")
        except ImportError:
            self._embedder = None

    def _embedding_similarity(self, a: str, b: str) -> float:
        """Cosine similarity between embeddings of *a* and *b*.

        Lazily loads the embedder on first call.
        """
        self._maybe_load_embedder()
        if self._embedder is None:
            return 0.0
        emb = self._embedder._encode([a, b])  # type: ignore[union-attr]
        import numpy as np

        vec_a, vec_b = np.array(emb[0]), np.array(emb[1])
        dot = float(np.dot(vec_a, vec_b))
        norm = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
        return dot / norm if norm > 0 else 0.0