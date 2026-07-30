### Task 6: Core Pipeline — Generator, Reflector, Curator, Deterministic Merge

**Files:**
- Create: `ace_runtime/core/__init__.py`
- Create: `ace_runtime/core/generator.py`
- Create: `ace_runtime/core/reflector.py`
- Create: `ace_runtime/core/curator.py`
- Create: `ace_runtime/core/merge.py`
- Test: `tests/test_core.py`

**Consumes:**
- `BaseLLM` from ace_runtime.llm.base
- `PlaybookCollection` from ace_runtime.playbook.models
- `PlaybookBullet, Trajectory, Step, Reflection, EvaluationResult, Delta, DeltaOperation` from ace_runtime.schemas
- `retrieve_bullets` from ace_runtime.playbook.retrieval

**Produces:** `Generator`, `Reflector`, `Curator`, `deterministic_merge()`, `validate_delta()`

**Key classes:**

1. **`Generator`** (generator.py):
   - `__init__(self, llm: BaseLLM, prompt_path, max_steps)`
   - `run(self, task, playbook, task_type=None, max_bullets=5) -> Trajectory`
   - Reads prompt template from file, replaces `{bullets}` and `{task}`
   - Passes task_type correctly as `task_type` parameter to `retrieve_bullets()`
   - Catches exceptions, returns Trajectory with answer=`"ERROR: {e}"`

2. **`Reflector`** (reflector.py):
   - `__init__(self, llm: BaseLLM, prompt_path)`
   - `run(self, task_traj: Trajectory, evaluation: EvaluationResult, playbook: PlaybookCollection) -> Reflection`
   - Replaces `{task}`, `{trajectory}`, `{feedback}`, `{used_bullets}` in prompt template

3. **`Curator`** (curator.py):
   - `__init__(self, llm: BaseLLM, prompt_path, run_id)`
   - `run(self, reflection: Reflection, playbook: PlaybookCollection) -> Delta`
   - Replaces `{playbook}` and `{reflection}` in prompt template

4. **`deterministic_merge`** (merge.py):
   - Pure function, no LLM calls
   - Creates deep copy of playbook, applies each operation
   - `_next_id(collection, section)` generates IDs like `{prefix}-{N+1:05d}`
   - MERGE operation: combine content of merge_ids, assign new ID, delete originals

5. **`validate_delta(delta, playbook)`**: returns bool, checks UPDATE/DELETE targets exist, ADD has section+content, MERGE has 2+ IDs

**Tests (test_core.py):** 6 tests: merge add, merge update, merge delete, invalid update validate, valid add validate, invalid merge validate

**Critical:** Code in generator must use `task_type` parameter to call `retrieve_bullets(..., task_type=task_type or [], ...)` — NOT `collection_type`.