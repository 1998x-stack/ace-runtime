### Task 1: Project Scaffolding + Core Schemas

**Files:**
- Create: `ace_runtime/__init__.py`
- Create: `ace_runtime/schemas.py`
- Create: `ace_runtime/config.py`
- Create: `setup.py`
- Test: `tests/test_schemas.py`

**Produces:** `PlaybookBullet`, `DeltaOperation`, `Trajectory`, `Step`, `Reflection`, `EvaluationResult`, `ACEConfig` — all Pydantic v2 models

#### Key Code

**setup.py:**
```python
from setuptools import setup, find_packages
setup(
    name="ace-runtime",
    version="0.1.0",
    packages=find_packages(),
    install_requires=["pydantic>=2.0", "click>=8.0"],
    extras_require={
        "anthropic": ["anthropic>=0.40"],
        "embeddings": ["sentence-transformers>=2.2"],
        "all": ["anthropic>=0.40", "sentence-transformers>=2.2", "pytest>=7.0"],
    },
    entry_points={
        "console_scripts": ["ace=ace_runtime.cli:cli"],
    },
    python_requires=">=3.10",
)
```

**Config:** See plan for `ACEConfig` (use `playbook_budget_tokens`, NOT `token_budget`. Access via `.` attribute, not `.get()`).

**Schema classes to implement (all in schemas.py):**
- `PlaybookBullet` with: id, section, content, helpful/harmful/neutral ints (0 default), task_types list, source_run_ids list, tags list, created_at str, updated_at str. Property `reliability` → (helpful+1)/(total+2).
- `PlaybookVersion` with version_id, bullet_count, total_tokens_estimate, created_at, parent_version, run_id
- `DeltaOperation` with type (Literal["ADD","UPDATE","DELETE","MERGE"]), section, id, content, merge_ids, reason
- `Delta` with operations list, run_id, created_at
- `Step` with action, input, output, tool_calls list[dict], observation, started_at, finished_at
- `Trajectory` with run_id, task, task_type, steps list, answer, used_bullet_ids list, started_at, finished_at
- `Reflection` with run_id, task, trajectory_id, bullet_tags dict[str, BulletTag], root_cause, lesson, correct_approach, confidence float (0-1), created_at
- `EvaluationResult` with run_id, task, score float (0-1), passed bool, feedback, ground_truth, created_at

All use `datetime.now(timezone.utc).isoformat()` for defaults. Use `_utc_now()` helper.
No `__future__` imports for `Self` type annotation (3.10 compat).

**Tests (test_schemas.py):** 8 tests covering:
- bullet defaults (reliability=0.5), bullet reliability calculation, DeltaOperation ADD/UPDATE, trajectory defaults, reflection defaults, evaluation result, step timestamps