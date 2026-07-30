# ACE Runtime — Production Implementation Design

**Date**: 2026-07-30
**Status**: Approved for implementation

## 1. Purpose

Implement the full ACE (Agentic Context Engineering) runtime as a production-quality Python package. The system enables a fixed LLM to continuously improve its task performance by evolving an external, structured, versioned Playbook through a closed-loop pipeline.

## 2. Architecture

```
Generator (w/ Playbook) → Evaluator → Reflector → Curator → DeterministicMerge → Versioned Playbook
```

Three LLM roles (Generator, Reflector, Curator) plus a deterministic merge engine. The Evaluator is pluggable — can use ground truth, automated tests, environment signals, or user feedback.

## 3. Directory Structure (final)

```
/workspace/data/xieming/other-codes/ACE/
├── ace_runtime/
│   ├── __init__.py
│   ├── schemas.py                     # Pydantic v2 models for all data types
│   ├── config.py                      # Runtime configuration
│   ├── cli.py                         # Click CLI: offline + online modes
│   ├── playbook/
│   │   ├── __init__.py
│   │   ├── models.py                  # PlaybookBullet, PlaybookCollection
│   │   ├── store.py                   # JSONL storage, version manager, usage stats
│   │   ├── retrieval.py               # Tag-based + semantic bullet retrieval
│   │   ├── dedup.py                   # Embedding + fallback deduplication
│   │   └── pruning.py                 # Utility-score pruning
│   ├── core/
│   │   ├── __init__.py
│   │   ├── generator.py               # Generator loop
│   │   ├── reflector.py               # Reflection analysis
│   │   ├── curator.py                 # Delta proposal
│   │   ├── merge.py                   # Deterministic merge
│   │   └── pipeline.py                # Offline + online orchestrators
│   ├── evaluation/
│   │   ├── __init__.py
│   │   ├── evaluator.py               # Pluggable evaluator
│   │   └── metrics.py                  # Reliability, utility scoring
│   ├── store/
│   │   ├── __init__.py
│   │   ├── file_store.py              # JSONL/JSON persistent storage
│   │   └── version.py                 # Immutable snapshots, rollback
│   └── llm/
│       ├── __init__.py
│       ├── base.py                    # Abstract BaseLLM interface
│       └── anthropic.py              # Anthropic Claude provider
├── prompts/
│   ├── generator.md
│   ├── reflector.md
│   └── curator.md
├── docs/
│   └── superpowers/specs/
│       └── 2026-07-30-ace-runtime-design.md
├── README.md
└── setup.py
```

### Runtime directory (per experiment)

```
ace_runtime/
├── playbook/
│   ├── active.jsonl                 # Current live playbook
│   ├── versions/                    # Immutable snapshots: v001.jsonl, v002.jsonl, ...
│   ├── embeddings/                  # Cached embeddings for bullets
│   └── usage_stats.json            # Aggregated per-bullet usage stats
├── trajectories/                    # Generator execution traces
├── feedback/                        # Raw evaluator feedback
├── reflections/                     # Reflector output log
├── deltas/                          # Curator deltas (applied)
├── rejected_deltas/                  # Curator deltas (rejected by validation)
├── evaluation/                       # Evaluator score history
└── prompts/                         # Prompt files (loaded at runtime)
```

## 4. Key Schemas

### PlaybookBullet
- `id: str` — unique ID with prefix hint (e.g. `api-pagination-00042`)
- `section: str` — section name (api_usage, strategies, code_templates, pitfalls, verification)
- `content: str` — the rule/strategy/code
- `helpful: int` — accumulated helpful votes
- `harmful: int` — accumulated harmful votes
- `neutral: int` — accumulated neutral votes
- `task_types: list[str]` — task domains this bullet applies to
- `source_run_ids: list[str]` — run IDs that generated or modified this bullet
- `tags: list[str]` — free-form tags for retrieval
- `created_at: str` (ISO 8601)
- `updated_at: str` (ISO 8601)
- `.reliability` → (helpful + 1) / (total + 2), Laplace smoothing

### DeltaOperation
- `type: Literal["ADD", "UPDATE", "DELETE", "MERGE"]`
- `section: str | None` — for ADD
- `id: str | None` — for UPDATE/DELETE/MERGE
- `content: str | None` — new or updated content
- `merge_ids: list[str]` — IDs to merge (for MERGE type)

### Trajectory
- `run_id: str`, `task: str`, `steps: list[Step]`, `answer: str`
- `used_bullet_ids: list[str]`, `started_at`, `finished_at`

### Reflection
- `task_id: str`, `trajectory_id: str`
- `bullet_tags: dict[str, str]` — `{"bullet_id": "helpful"|"harmful"|"neutral"}`
- `root_cause: str`, `lesson: str`, `correct_approach: str`
- `confidence: float` (0.0–1.0)

## 5. Pipeline

### Offline ACE
```
TaskSet → for each task:
  1. Retrieve relevant bullets
  2. Generator.run(task, bullets) → trajectory
  3. Evaluator.evaluate(task, trajectory) → feedback
  4. Reflector.run(...) → reflection
  5. Update usage stats
  6. Curator.run(playbook, reflection) → delta
  7. Validate delta
  8. Deterministic merge → new version
Repeat N epochs, save best version per validation score.
```

### Online ACE
```
For each incoming task:
  → Same flow as offline, but uses natural execution feedback (no ground truth)
  → Single pass (no epoch iterations)
```

## 6. Prompts

Three prompts stored as Markdown in `prompts/`. Each structured for high-reliability output:
- Generator.md: task + playbook → trajectory + bullet IDs
- Reflector.md: task + trajectory + feedback → root cause + bullet tags + lesson
- Curator.md: playbook + reflection → delta operations (ADD/UPDATE/DELETE only)

## 7. Exemption Justifications for This Document

No code files — pure specification. Exempt from TDD requirement.