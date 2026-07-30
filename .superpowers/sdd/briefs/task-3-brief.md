### Task 3: Retrieval, Dedup, Pruning

**Files:**
- Create: `ace_runtime/playbook/retrieval.py`
- Create: `ace_runtime/playbook/dedup.py`
- Create: `ace_runtime/playbook/pruning.py`
- Test: `tests/test_playbook_tools.py`

**Consumes:** `PlaybookCollection`, `PlaybookBullet` (from schemas.py), `ACEConfig` (from config.py)

**Produces:** `retrieve_bullets()`, `Deduplicator`, `prune_playbook()`, `bullet_utility()`

**Key classes/functions:**

1. `retrieve_bullets(collection, task, task_type, tags, max_bullets, min_reliability)` in retrieval.py — scoring by section→task_type match, tag overlap, content keyword match, reliability bonus. See full code in plan.

2. `Deduplicator(threshold=0.9)` in dedup.py:
   - `_jaccard_similarity(a, b)` — word-set overlap
   - `_maybe_load_embedder()` — try sentence-transformers, fallback None
   - `is_duplicate(new_bullet, existing)`, `dedup_collection(new_bullets, existing)`
   - Class name: **Deduplicator** (NOT Deduplicate)

3. `bullet_utility(bullet, config, age)` in pruning.py — use `config.prune_recency_weight` and `config.prune_utility_threshold` (NOT `config.get(...)` — ACEConfig is BaseModel).
4. `prune_playbook(collection, max_bullets, config)` — returns PlaybookCollection

**Tests (test_playbook_tools.py):** 10 tests covering: Jaccard sim, no-overlap, dedup same content, dedup different content, retrieve by task_type, retrieve reliability filter, bullet_utility positive, prune removes low-utility, prune noop under limit

**Critical naming:** `Deduplicator` (not Deduplicate, not Deduplication). Method `dedup_collection()` (not `dedup()`).