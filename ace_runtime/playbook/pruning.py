"""Playbook pruning — reduce collection size to a budget."""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import List

from ace_runtime.config import ACEConfig
from ace_runtime.schemas import PlaybookBullet

from .models import PlaybookCollection


def _parse_ts(ts: str) -> datetime:
    """Parse ISO-8601 timestamp, handling possible trailing ``Z``."""
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    return datetime.fromisoformat(ts)


def bullet_utility(bullet: PlaybookBullet, config: ACEConfig, age: float) -> float:
    """Compute a utility score for *bullet* given its *age* in seconds.

    The utility balances recency (weighted by ``config.prune_recency_weight``)
    against a *reliability* baseline:

        utility = recency_weight * recency_factor + (1 - recency_weight) * reliability

    where ``recency_factor = exp(-age / 86_400)`` (one-day half-life).
    """
    recency_weight = config.prune_recency_weight
    recency_factor = math.exp(-age / 86_400.0)
    return recency_weight * recency_factor + (1 - recency_weight) * bullet.reliability


def prune_playbook(
    collection: PlaybookCollection,
    max_bullets: int,
    config: ACEConfig,
) -> PlaybookCollection:
    """Reduce *collection* to at most *max_bullets* retaining the highest-utility bullets.

    If the collection is already at or under the limit, the whole
    collection is returned unchanged.

    Returns
    -------
    PlaybookCollection
        A **new** collection (the original is not mutated).
    """
    if len(collection) <= max_bullets:
        return PlaybookCollection(list(collection))

    now = datetime.now(timezone.utc)

    scored: list[tuple[float, PlaybookBullet]] = []
    for bullet in collection:
        try:
            created = _parse_ts(bullet.created_at)
        except (ValueError, TypeError):
            created = now
        age = (now - created).total_seconds()
        utility = bullet_utility(bullet, config, age)
        scored.append((utility, bullet))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    keep = [b for _, b in scored[:max_bullets]]
    return PlaybookCollection(keep)