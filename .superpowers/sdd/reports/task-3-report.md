# Task 3 Report: Retrieval, Dedup, Pruning

**Status:** ✅ Complete

## Files created/modified

| File | Action | Description |
|------|--------|-------------|
| `ace_runtime/playbook/retrieval.py` | Created | `retrieve_bullets()` + `_score_bullet()` — relevance scoring by section→task_type match, tag overlap, keyword Jaccard, reliability bonus |
| `ace_runtime/playbook/dedup.py` | Created | `Deduplicator` class — Jaccard word-set similarity, optional `sentence-transformers` embedding fallback, `is_duplicate()` + `dedup_collection()` |
| `ace_runtime/playbook/pruning.py` | Created | `bullet_utility()` (recency × reliability weighted by `prune_recency_weight`) and `prune_playbook()` (keeps top-utility, returns new `PlaybookCollection`) |
| `ace_runtime/playbook/__init__.py` | Modified | Exports `retrieve_bullets`, `Deduplicator`, `bullet_utility`, `prune_playbook` |
| `ace_runtime/config.py` | Modified | Added `prune_recency_weight`, `prune_utility_threshold`, `dedup_threshold` fields |
| `tests/test_playbook_tools.py` | Created | 13 tests (10 required + 3 extra) |

## Naming compliance (Momus-critical)

- ✅ Class `Deduplicator` (not `Deduplicate`)
- ✅ Method `dedup_collection()` (not `dedup()`)
- ✅ `config.prune_recency_weight` (not `config.get(...)` — ACEConfig is BaseModel)
- ✅ `bullet_utility()` uses `config.prune_recency_weight` and `config.prune_utility_threshold`
- ✅ `prune_playbook()` returns `PlaybookCollection` (not list)

## Test results

All **34/34 tests pass** (0.09s):

**New tests (13):**
- 4 `TestJaccardSimilarity` — identical, partial-overlap, no-overlap, both-empty
- 1 `test_no_overlap_jaccard` — explicit zero-overlap
- 1 `test_dedup_same_content` — filters duplicate by threshold
- 1 `test_dedup_different_content` — keeps all when no dups
- 1 `test_retrieve_by_task_type` — section→task_type scoring
- 1 `test_retrieve_reliability_filter` — `min_reliability` exclusion
- 1 `test_bullet_utility_positive` — positive float, verified formula
- 1 `test_prune_removes_low_utility` — old low-utility removed
- 1 `test_prune_noop_under_limit` — no-op when below budget
- 1 `test_is_duplicate_detection` — `is_duplicate()` boolean check

**Existing tests (21):** all pass unchanged (7 schemas + 13 storage + 1 CLI placeholder)