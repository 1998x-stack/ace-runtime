# Task 7 Report: Pipeline Orchestration — Evaluator, Metrics, Offline/Online Loops

## Summary

Implemented the ACE learning cycle with full pipeline orchestration. All 62 tests pass with zero regressions (47 original + 15 new).

## Files Created

| File | Description |
|------|-------------|
| `ace_runtime/evaluation/evaluator.py` | `Evaluator` class — evaluates trajectory answers against ground truth (exact match) or checks for ERROR prefix |
| `ace_runtime/evaluation/metrics.py` | `bullet_reliability_score()`, `delta_safety_score()`, `compute_delta_safety()` |
| `ace_runtime/evaluation/__init__.py` | Package exports for `Evaluator`, `bullet_reliability_score`, `delta_safety_score`, `compute_delta_safety` |
| `ace_runtime/core/pipeline.py` | `ace_offline_epoch()`, `run_online_step()`, `_apply_bullet_tags()` helper |
| `tests/test_pipeline.py` | 15 tests across 3 test classes |

## Key Design Decisions

1. **Rule compliance**: All 10 critical rules from the brief/Momus review are followed:
   - `Generator` imported correctly (not `Generatorid`)
   - `Deduplicator` imported correctly (not `Deduplicate`)
   - `Evaluator` imported correctly (not `Evaluatortype`)
   - `config.playbook_budget_tokens` used correctly
   - `store.snapshot()` used correctly (not `create_snapshot()`)
   - Reflector runs on EVERY outcome, not just failures
   - Curator + merge only on failures
   - Task loop variable is `task_str, task_type_str` — passed with `task_type=[task_type_str]` if truthy
   - `playbook_dir` and `prompt_path` are explicit params (config doesn't have them)
   - Stats dict uses `accuracy`, `playbook_size`, `version`

- **`_apply_bullet_tags()`** is a standalone helper that handles both dict and string tag formats
- **`ace_offline_epoch()`** includes the full ACE cycle: Generate → Evaluate → Reflect → (on failure) Curate + Merge → Prune → Dedup → Snapshot
- **`run_online_step()`** is a simplified single-task variant that always saves and snapshots

## Test Coverage (15 tests)

| Class | Tests | Coverage |
|-------|-------|----------|
| `TestEvaluator` | 5 | no GT pass, no GT error, GT pass, GT fail, error tracking |
| `TestMetrics` | 5 | bullet reliability, delta safety delete, delta safety mixed, compute safety, empty delta |
| `TestPipeline` | 5 | offline epoch basic, offline epoch failure, online step pass, online step error, apply_bullet_tags helper |

## Full Suite Results

```
tests/ - 62 passed in 0.13s
```