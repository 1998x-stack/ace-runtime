# Task 6 Report: Core Pipeline — Generator, Reflector, Curator, Deterministic Merge

## Status: ✅ Complete

## Files Created

| File | Lines | Purpose |
|------|-------|---------|
| `ace_runtime/core/generator.py` | 58 | `Generator` — reads prompt templates, retrieves bullets, calls LLM → `Trajectory` |
| `ace_runtime/core/reflector.py` | 57 | `Reflector` — analyses trajectory + evaluation → `Reflection` with bullet tags |
| `ace_runtime/core/curator.py` | 53 | `Curator` — turns reflection into `Delta` operations |
| `ace_runtime/core/merge.py` | 79 | `deterministic_merge()` + `validate_delta()` — pure functions, no LLM |
| `ace_runtime/core/__init__.py` | 12 | Package exports: all 3 classes + 2 functions |
| `tests/test_core.py` | 193 | 11 tests (6 brief-required + 5 extras) |

## Test Results

```
47 passed in 0.11s
```

### Core tests (11 total):
| Test | Status | Notes |
|------|--------|-------|
| `test_merge_add` | ✅ | ADD inserts bullet, auto-generates `python-00003` ID |
| `test_merge_update` | ✅ | UPDATE modifies content on existing bullet |
| `test_merge_delete` | ✅ | DELETE removes bullet, count drops to 2 |
| `test_validate_invalid_update` | ✅ | UPDATE to non-existent ID returns False |
| `test_validate_valid_add` | ✅ | ADD with section+content returns True |
| `test_validate_invalid_merge` | ✅ | MERGE with <2 IDs returns False |
| `test_generator_error_handling` | ✅ | FileNotFound → `answer="ERROR: ..."` |
| `test_reflector_run` | ✅ | Returns correct reflection fields via mock LLM |
| `test_curator_run` | ✅ | Returns Delta from mock LLM JSON |
| `test_next_id_increments` | ✅ | Jumps from `00001,00003` → `00004` |
| `test_next_id_empty_section` | ✅ | Empty section → `rust-00001` |

## Architecture Details

### Generator
- `__init__(llm, prompt_path, max_steps)` — stores references
- `run(task, playbook, task_type=None, max_bullets=5)` — reads template, calls `retrieve_bullets(collection=playbook, task=task, task_type=task_type or "", ...)`, substitutes `{task}` and `{bullets}`, calls LLM
- Catches exceptions → `answer="ERROR: {e}"` trajectory

### Reflector
- `__init__(llm, prompt_path)` 
- `run(task_traj, evaluation, playbook)` — substitutes `{task}`, `{trajectory}`, `{feedback}`, `{used_bullets}` → calls `llm.generate_json()`

### Curator
- `__init__(llm, prompt_path, run_id)`
- `run(reflection, playbook)` — substitutes `{playbook}` and `{reflection}` → deserialises `DeltaOperation` list into `Delta`

### deterministic_merge
- Deep-copies playbook, then applies operations in order
- Supports: `ADD`, `UPDATE`, `DELETE`, `MERGE`
- `_next_id(collection, section)` — scans existing IDs, returns `{section}-{N+1:05d}`
- MERGE: combines content from 2+ bullets, creates new bullet, deletes originals

### validate_delta
- Returns `bool`: checks UPDATE/DELETE targets exist, ADD has section+content, MERGE has ≥2 IDs

## Critical Rules Verified
- ✅ `task_type` parameter (NOT `collection_type`) in `retrieve_bullets()`
- ✅ `delta.operations` used directly (no `isinstance(delta, Delta)` branch)
- ✅ `validate_delta` exported in `core/__init__.py`
- ✅ Reflector docstring says "tag bullets" not "tag me"