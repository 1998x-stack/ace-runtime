### Task 8: CLI Interface

**Files:**
- Create: `ace_runtime/cli.py`

**Consumes:**
- ACEConfig from ace_runtime.config
- PlaybookStore from ace_runtime.playbook.store
- AnthropicLLM from ace_runtime.llm.anthropic (NOT `anthill`)
- ace_offline_epoch, run_online_step from ace_runtime.core.pipeline

**Commands:**

1. `ace init` — Create directory structure (playbook/versions, playbook/embeddings, trajectories/, feedback/, reflections/, deltas/, rejected_deltas/, evaluation/) and empty active.jsonl + usage_stats.json

2. `ace offline --tasks <file> [--ground-truth <file>] [--epochs N] [--api-key KEY] [--model M] [--budget N] [--dedup F]`
   - Load tasks from JSONL: {task, type}
   - Load ground truth JSONL
   - Create ACEConfig with `playbook_budget_tokens=budget`
   - Loop epochs, call ace_offline_epoch
   - Print: passed/total, accuracy%, bullets, version

3. `ace online --task <str> [--type TYPE] [--api-key KEY] [--model M]`
   - Single task, call run_online_step
   - Print: task, passed, score

4. `ace status` — Show bullets, token estimate, snapshots, sections

5. `ace version-history` — List all versions with bullet counts

**Critical rules:**
- Import `from ace_runtime.llm.anthropic import AnthropicLLM` (NOT `anthill`)
- Import `from ace_runtime.playbook.store import PlaybookStore`
- Config: `ACEConfig(playbook_budget_tokens=budget, dedup_threshold=dedup)` — NOT `token_budget=budget`
- CLI offline: call `ace_offline_epoch(...)`, print `stats['accuracy']`, `stats['playbook_size']`, `stats['version']`
- Get API key from `os.environ.get("ANTHROPIC_API_KEY", "")`
- Store method: `store.get_version_coll(vid)` NOT `store.get_version(vid)`
- The entry point is already in setup.py from Task 1

**No comprehensive test for CLI since it requires API key. The `ace init` and `ace status` commands can be tested without API.**