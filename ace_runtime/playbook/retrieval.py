"""Bullet retrieval — score and rank bullets by relevance to a query."""

from __future__ import annotations

from typing import List, Optional

from ace_runtime.schemas import PlaybookBullet
from .models import PlaybookCollection


def _score_bullet(
    bullet: PlaybookBullet,
    task: str,
    task_type: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> float:
    """Score a single bullet's relevance to the retrieval query.

    Scoring components:
      - Section → task_type exact match: +2.0
      - Tag overlap (Jaccard-style): up to +1.0
      - Content keyword token overlap: up to +1.0
      - Reliability bonus: +0.5 * bullet.reliability
    """
    score = 0.0

    # Section → task_type match
    if task_type and bullet.section == task_type:
        score += 2.0

    # Tag overlap
    if tags and bullet.tags:
        overlap = len(set(tags) & set(bullet.tags))
        union = len(set(tags) | set(bullet.tags))
        if union > 0:
            score += 1.0 * (overlap / union)

    # Content keyword match — tokenize on whitespace/lowercase
    task_words = set(task.lower().split())
    content_words = set(bullet.content.lower().split())
    if task_words and content_words:
        keyword_overlap = len(task_words & content_words)
        keyword_union = len(task_words | content_words)
        if keyword_union > 0:
            score += 1.0 * (keyword_overlap / keyword_union)

    # Reliability bonus
    score += 0.5 * bullet.reliability

    return score


def retrieve_bullets(
    collection: PlaybookCollection,
    task: str,
    task_type: Optional[str] = None,
    tags: Optional[List[str]] = None,
    max_bullets: int = 10,
    min_reliability: float = 0.0,
) -> list[PlaybookBullet]:
    """Retrieve the *max_bullets* most relevant bullets from *collection*.

    Each bullet is scored via :func:`_score_set_content`, then filtered by
    ``min_reliability`` and returned in descending-score order.
    """
    scored: list[tuple[float, PlaybookBullet]] = []

    for bullet in collection:
        if bullet.reliability < min_reliability:
            continue

        s = _score_bullet(bullet, task, task_type=task_type, tags=tags)
        scored.append((s, bullet))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = scored[:max_bullets]
    return [b for _, b in top]