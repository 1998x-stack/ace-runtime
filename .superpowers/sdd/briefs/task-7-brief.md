### Task 7: Pipeline Orchestration (Offline/Online Loops, Evaluator, Metrics)

**Files:**
- Create: `ace_runtime/core/pipeline.py`
- Create: `ace_runtime/evaluation/__init__.py`
- Create: `ace_runtime/evaluation/evaluator.py`
- Create: `ace_runtime/evaluation/metrics.py`
- Test: `tests/test_pipeline.py`

**Consumes:**
- Generator, Reflector, Curator, deterministic_merge, validate_delta from ace_runtime.core
- PlaybookCollection, PlaybookStore from ace_runtime.playbook
- BaseLLM from ace_runtime.llm.base
- Trajectory, EvaluationResult, Reflection, Delta, DeltaOperation from ace_runtime.schemas
- ACEConfig from ace_runtime.config
- Deduplicator from ace_runtime.playbook.dedup
- prune_playbook from ace_runtime.playbook.pruning
- Evaluator from ace_runtime.evaluation

**Key components:**

1. `Evaluator` (evaluation/evaluator.py):
   - `__init__(self, ground_truth_fn=None)`
   - `evaluate(self, task, trajectory, ground_truth=None) -> EvaluationResult`
   - If ground_truth provided: exact match comparison, score 1.0 or 0.0
   - If no ground truth: check if answer starts with "ERROR"

2. `evaluation/__init__.py` exporting: `Evaluator`, `bullet_reliability_score`, `delta_safety_score`, `compute_delta_safety`

3. `bullet_reliability_score(bullet)` and `delta_safety_score(delta, playbook_bullets)` and `compute_delta_safety(delta, bullet_count)` in metrics.py

4. `pipeline.py` — TWO functions:

**`ace_offline_epoch(llm, tasks, config, ground_truth_fn, dedup_threshold, run_id_prefix) -> dict`:**
- Load playbook from PlaybookStore
- For each (task_str, task_type_str) in tasks:
  - Generator.run() → trajectory
  - Evaluator.evaluate() → eval_result
  - Increment total_passed if passed
  - **Reflector.run() on EVERY iteration** (both success and failure — paper requirement, see _apply_bullet_tags helper)
  - Update bullet tags via helper
  - Only Curator + merge on failures
- After loop: prune if over `config.playbook_budget_tokens`, dedup entire playbook
- Snapshot, return stats dict with accuracy, playbook_size, version

**`run_online_step(llm, task_str, task_type, config) -> dict`:**
- Same general flow but single task, no ground truth, always save+snapshot

**`_apply_bullet_tags(playbook, bullet_tags)` helper** — increments helpful/harmful/neutral counters

**Critical:**
- Import `Generator` NOT `Generatorid`. Import from `ace_runtime.core.generator` not `ace_runtime.core`.
- Import `Deduplicator` from `ace_runtime.playbook.dedup` (NOT `Deduplicate`)
- Use `config.playbook_budget_tokens` (NOT `config.token_budget`)
- Use `store.snapshot()` (NOT `create_snapshot()`)
- Import `Evaluator` NOT `Evaluatortype`
- Pipeline always calls reflector on ALL outcomes (paper requirement)

**Tests (test_pipeline.py):** 7 tests covering: evaluator no GT, evaluator with GT, evaluator GT fail, evaluator error track, reliability score, delta safety delete, compute delta safety