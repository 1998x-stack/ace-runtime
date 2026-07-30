# Task 8 Report: CLI Interface

## Summary

Created `ace_runtime/cli.py` with 5 Click-based CLI commands:
- `init` — directory structure setup
- `offline` — offline epoch training
- `online` — single online step
- `status` — playbook statistics
- `version-history` — version listing with bullet counts

## Implementation Details

### `ace init`
- Creates 8 subdirectories under `--data-dir` (default `./ace_data`)
- Creates empty `active.jsonl` and `usage_stats.json`
- Idempotent: `mkdir -p` and conditional file creation

### `ace offline`
- Loads tasks from JSONL (`{task, type}` per line)
- Optional ground truth JSONL support via `--ground-truth`
- Accepts `--epochs`, `--api-key`, `--model`, `--budget`, `--dedup`
- Uses `ACEConfig(playbook_budget_tokens=budget, dedup_threshold=dedup)` per naming rules
- Calls `ace_offline_epoch(...)` and prints `stats['accuracy']`, `stats['playbook_size']`, `stats['version']`

### `ace online`
- Single task via `--task` and `--type`
- Calls `run_online_step(...)` and prints task, passed, score

### `ace status`
- Shows bullets count, token estimate, snapshot count, sections breakdown
- Also displays any persisted usage stats

### `ace version-history`
- Lists all versions from `store.list_versions()`
- Shows bullet count per version via `store.get_version_coll(vid)`

### Naming Compliance
- Import: `from ace_runtime.llm.anthropic import AnthropicLLM` (not `anthill`) ✅
- Import: `from ace_runtime.playbook.store import PlaybookStore` ✅
- Config: `ACEConfig(playbook_budget_tokens=budget, dedup_threshold=dedup)` ✅
- CLI offline: calls `ace_offline_epoch(...)` and prints `stats['accuracy']`, `stats['playbook_size']`, `stats['version']` ✅
- API key: `os.environ.get("ANTHROPIC_API_KEY", "")` fallback ✅
- Store method: `store.get_version_coll(vid)` (not `get_version`) ✅
- Entry point: `ace=ace_runtime.cli:cli` in setup.py (from Task 1) ✅

## Verification

### CLI tests (no API key required)
```
$ python -m ace_runtime.cli init --data-dir /tmp/ace-test-cli
ACE data directory initialized at /tmp/ace-test-cli
  Created 8 directories
  Created empty active.jsonl
  Created empty usage_stats.json

$ python -m ace_runtime.cli status --data-dir /tmp/ace-test-cli
Data directory: /tmp/ace-test-cli
Bullets:        0
Token estimate: 0
Snapshots:      0
Sections:       0

$ python -m ace_runtime.cli version-history --data-dir /tmp/ace-test-cli
No versions found.
```

### Regression tests: 62 passed, 0 failed

## Files Changed
- `ace_runtime/cli.py` — created (271 lines)

## Commit
`7e9f515` feat: CLI (init, offline, online, status, version-history)