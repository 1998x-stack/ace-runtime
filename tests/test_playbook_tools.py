"""Tests for playbook retrieval, dedup, and pruning modules."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from ace_runtime.config import ACEConfig
from ace_runtime.playbook.dedup import Deduplicator
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.pruning import bullet_utility, prune_playbook
from ace_runtime.playbook.retrieval import retrieve_bullets
from ace_runtime.schemas import PlaybookBullet


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _make_bullet(
    bid: str,
    section: str = "general",
    content: str = "test bullet",
    tags: list[str] | None = None,
    helpful: int = 0,
    harmful: int = 0,
    neutral: int = 0,
    created_at: str | None = None,
) -> PlaybookBullet:
    return PlaybookBullet(
        id=bid,
        section=section,
        content=content,
        tags=tags or [],
        helpful=helpful,
        harmful=harmful,
        neutral=neutral,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
    )


def _future_ts(days_ago: int) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return dt.isoformat()


# ------------------------------------------------------------------
# Test 1 — Jaccard similarity
# ------------------------------------------------------------------

class TestJaccardSimilarity:
    """Verify _jaccard_similarity calculations."""

    def test_identical_strings(self) -> None:
        dedup = Deduplicator()
        sim = dedup._jaccard_similarity("the quick brown fox", "the quick brown fox")
        assert sim == 1.0

    def test_partial_overlap(self) -> None:
        dedup = Deduplicator()
        sim = dedup._jaccard_similarity("the quick brown fox", "the lazy dog")
        # {the} / {the, quick, brown, fox, lazy, dog} = 1/6 ≈ 0.1667
        assert abs(sim - 1 / 6) < 1e-9

    def test_no_overlap(self) -> None:
        dedup = Deduplicator()
        sim = dedup._jaccard_similarity("alpha beta", "gamma delta")
        assert sim == 0.0

    def test_both_empty(self) -> None:
        dedup = Deduplicator()
        sim = dedup._jaccard_similarity("", "")
        assert sim == 1.0


# ------------------------------------------------------------------
# Test 2 — No overlap (separate test per brief: "no-overlap")
# ------------------------------------------------------------------

def test_no_overlap_jaccard() -> None:
    """Explicit no-overlap assertion for Jaccard."""
    dedup = Deduplicator()
    assert dedup._jaccard_similarity("abc def", "ghi jkl") == 0.0


# ------------------------------------------------------------------
# Test 3 — Dedup same content
# ------------------------------------------------------------------

def test_dedup_same_content() -> None:
    """Deduplicator.dedup_collection filters out bullets with identical content."""
    dedup = Deduplicator(threshold=0.9)
    existing = [_make_bullet("b1", content="the quick brown fox")]
    new = [
        _make_bullet("b2", content="the quick brown fox"),
        _make_bullet("b3", content="completely different content here"),
    ]
    result = dedup.dedup_collection(new, existing)
    assert len(result) == 1
    assert result[0].id == "b3"


# ------------------------------------------------------------------
# Test 4 — Dedup different content
# ------------------------------------------------------------------

def test_dedup_different_content() -> None:
    """Deduplicator.dedup_collection keeps all bullets when nothing resembles existing."""
    dedup = Deduplicator(threshold=0.9)
    existing = [_make_bullet("b1", content="the quick brown fox")]
    new = [
        _make_bullet("b2", content="completely unrelated content here"),
        _make_bullet("b3", content="some other distinct topic"),
    ]
    result = dedup.dedup_collection(new, existing)
    assert len(result) == 2


# ------------------------------------------------------------------
# Test 5 — Retrieve by task_type
# ------------------------------------------------------------------

def test_retrieve_by_task_type() -> None:
    """retrieve_bullets scores section→task_type match higher than non-match."""
    coll = PlaybookCollection([
        _make_bullet("b1", section="debug", content="common issue"),
        _make_bullet("b2", section="generation", content="common issue"),
    ])
    result = retrieve_bullets(coll, task="common issue", task_type="debug")
    assert len(result) >= 1
    assert result[0].id == "b1"


# ------------------------------------------------------------------
# Test 6 — Retrieve reliability filter
# ------------------------------------------------------------------

def test_retrieve_reliability_filter() -> None:
    """retrieve_bullets excludes bullets below min_reliability."""
    coll = PlaybookCollection([
        _make_bullet("b1", section="s1", content="hello", helpful=1, harmful=9),
        _make_bullet("b2", section="s1", content="hello", helpful=9, harmful=1),
    ])
    # b1 reliability = (1+1)/(10+2) = 2/12 ≈ 0.1667
    # b2 reliability = (9+1)/(10+2) = 10/12 ≈ 0.8333
    result = retrieve_bullets(coll, task="hello", min_reliability=0.5)
    assert len(result) == 1
    assert result[0].id == "b2"


# ------------------------------------------------------------------
# Test 7 — bullet_utility positive
# ------------------------------------------------------------------

def test_bullet_utility_positive() -> None:
    """bullet_utility returns a positive float for a recent, reliable bullet."""
    config = ACEConfig(prune_recency_weight=0.3)
    bullet = _make_bullet("b1", content="test", helpful=5, harmful=1)
    utility = bullet_utility(bullet, config, age=3600.0)  # 1 hour old
    assert utility > 0.0
    # recency_factor = exp(-3600/86400) ≈ 0.959
    # utility = 0.3*0.959 + 0.7*(6/12) = 0.2877 + 0.35 = 0.6377
    # reliability = (5+1)/(5+1+0+2) = 6/8 = 0.75
    expected = 0.3 * math.exp(-3600 / 86400) + 0.7 * 0.75
    assert abs(utility - expected) < 1e-9


# ------------------------------------------------------------------
# Test 8 — Prune removes low-utility
# ------------------------------------------------------------------

def test_prune_removes_low_utility() -> None:
    """prune_playbook keeps only top-utility bullets when over limit."""
    config = ACEConfig(prune_recency_weight=0.3)
    old = _future_ts(days_ago=100)
    recent = datetime.now(timezone.utc).isoformat()

    bullets = [
        _make_bullet("old1", content="old", helpful=0, harmful=0, created_at=old),
        _make_bullet("old2", content="old", helpful=0, harmful=0, created_at=old),
        _make_bullet("new1", content="new", helpful=5, harmful=0, created_at=recent),
    ]
    coll = PlaybookCollection(bullets)
    pruned = prune_playbook(coll, max_bullets=2, config=config)
    assert len(pruned) == 2
    # new1 should survive (recent + high reliability)
    assert pruned.get("new1") is not None


# ------------------------------------------------------------------
# Test 9 — Prune noop under limit
# ------------------------------------------------------------------

def test_prune_noop_under_limit() -> None:
    """prune_playbook returns the full collection when size ≤ max_bullets."""
    config = ACEConfig()
    coll = PlaybookCollection([
        _make_bullet("b1"),
        _make_bullet("b2"),
    ])
    pruned = prune_playbook(coll, max_bullets=5, config=config)
    assert len(pruned) == 2
    assert pruned.get("b1") is not None
    assert pruned.get("b2") is not None


# ------------------------------------------------------------------
# Test 10 — Deduplicator is_duplicate
# ------------------------------------------------------------------

def test_is_duplicate_detection() -> None:
    """Deduplicator.is_duplicate identifies near-identical content."""
    dedup = Deduplicator(threshold=0.9)
    a = _make_bullet("a", content="the quick brown fox jumps over the lazy dog")
    b = _make_bullet("b", content="the quick brown fox jumps over the lazy dog")
    c = _make_bullet("c", content="something completely unrelated here")
    assert dedup.is_duplicate(a, b) is True
    assert dedup.is_duplicate(a, c) is False