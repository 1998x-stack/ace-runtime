<p align="center">
  <h1 align="center">ACE Runtime</h1>
  <p align="center"><strong>Agentic Context Engineering — Evolving Contexts for Self-Improving Language Models</strong></p>
</p>

<p align="center">
  <a href="https://pypi.org/project/ace-runtime/"><img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
  <a href="https://arxiv.org/abs/2510.04618"><img src="https://img.shields.io/badge/arXiv-2510.04618-b31b1b" alt="arXiv 2510.04618"></a>
</p>

> 中文一句话：ACE（Agentic Context Engineering，Agent 化上下文工程）是一套让 LLM agent「不调权重、只靠演进上下文库（playbook）来自我提升」的框架——通过生成→评估→反思→策展→确定性合并的闭环，让 agent 在推理时反复读取不断自愈的知识库。源自 Stanford / SambaNova / UC Berkeley 的论文（ICLR 2026）。

---

## What is ACE?

> 中文要点：核心是 playbook（结构化知识库，agent 推理时读取）——分离线（批量学习）与在线（实时学习）两种模式。

**Agentic Context Engineering (ACE)** is a framework for building self-improving LLM agents. Instead of fine-tuning model weights, ACE maintains a **playbook** — an evolving collection of structured knowledge bullets that the agent reads at inference time. Through a closed loop of generation, evaluation, reflection, and curation, the playbook grows and refines itself over time, enabling the agent to accumulate experience without weight updates.

ACE was introduced in the paper [*Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models*](https://arxiv.org/abs/2510.04618), published at ICLR 2026 by researchers from Stanford, SambaNova, and UC Berkeley.

### Key Concepts

| Concept | Description |
|---|---|
| **Playbook** | A curated knowledge base of structured bullets (strategies, rules, patterns, error diagnoses) consumed by the agent via context. |
| **Bullet** | An atomic unit of knowledge with content, section, reliability score, and usage statistics. |
| **Generator** | Uses the playbook to solve tasks by retrieving relevant bullets as context. |
| **Reflector** | Analyses completed tasks and tags each used bullet as helpful / harmful / neutral. |
| **Curator** | On task failure, proposes delta operations (ADD/UPDATE/DELETE/MERGE) to improve the playbook. |
| **Delta** | A versioned changeset of playbook modifications, applied deterministically. |
| **Offline ACE** | Batch learning over a training set — like compiling a system manual from experience. |
| **Online ACE** | Continuous learning — each task run updates the playbook in real time. |

---

## Architecture

```
                    ┌──────────────────────────────────────┐
                    │            TASKS (JSONL)              │
                    └─────────┬────────────────────────────┘
                              │
                    ┌─────────▼──────────┐
                    │  1. GENERATOR      │
                    │  (LLM + Playbook   │
                    │   → Trajectory)    │
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │  2. EVALUATOR      │
                    │  (Ground truth     │
                    │   or error check)  │
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │  3. REFLECTOR      │
                    │  (Credit assign    │
                    │   + root cause)    │
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │  4. CURATOR        │
                    │  (If failed →      │
                    │   propose Delta)   │
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │  5. DETERMINISTIC  │
                    │     MERGE          │
                    │  (Apply delta,     │
                    │   prune, dedup)    │
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │  PLAYBOOK STORE    │
                    │  (Versioned JSONL) │
                    └────────────────────┘
```

### Pipeline Flow

1. **Generator** receives a task, retrieves relevant bullets from the playbook, constructs a prompt, and calls the LLM to produce a trajectory.
2. **Evaluator** checks the trajectory against ground truth (offline) or for error markers (online).
3. **Reflector** reviews every trajectory — successful or not — and assigns helpful/harmful/neutral tags to each used bullet.
4. **Curator** (only on failure) produces a structured Delta containing operations to add, update, delete, or merge bullets.
5. **Merge** applies the Delta deterministically, then the playbook is optionally pruned to a token budget and deduplicated.
6. **PlaybookStore** persists the active playbook as JSONL and snapshots versions for rollback.

---

## Quick Start

### Installation

```bash
pip install ace-runtime
```

Or install with extras for the full feature set:

```bash
pip install "ace-runtime[all]"
```

### Initialize Data Directory

```bash
ace init --data-dir ./ace_data
```

This creates the directory structure:

```
ace_data/
├── active.jsonl            # Active playbook (JSONL)
├── usage_stats.json        # Usage statistics
├── playbook/
│   ├── versions/           # Version snapshots
│   └── embeddings/         # Embedding cache
├── trajectories/
├── feedback/
├── reflections/
├── deltas/
├── rejected_deltas/
└── evaluation/
```

### Prepare Your Tasks

Create a JSONL file with `task` and `type` fields:

```jsonl
{"task": "Write a Python function to compute Fibonacci numbers", "type": "coding"}
{"task": "Explain the CAP theorem in one paragraph", "type": "explanation"}
```

Optional ground truth file:

```jsonl
{"task": "Write a Python function to compute Fibonacci numbers", "ground_truth": "def fib(n): ..."}
```

### Run Offline Training

```bash
export ANTHROPIC_API_KEY="sk-..."
ace offline \
  --tasks tasks.jsonl \
  --ground-truth ground_truth.jsonl \
  --epochs 3 \
  --model claude-sonnet-4-20250514 \
  --data-dir ./ace_data
```

### Run an Online Step

```bash
ace online \
  --task "Write a Python function for binary search" \
  --model claude-sonnet-4-20250514 \
  --data-dir ./ace_data
```

### Check Status

```bash
ace status --data-dir ./ace_data
```

Default output:

```
Data directory: ./ace_data
Bullets:        23
Token estimate: 18400
Snapshots:      3
Sections:       4

  coding: 12 bullets
  explanation: 8 bullets
  strategy: 2 bullets
  formula: 1 bullet

  total_calls: 150
  avg_score: 0.78
```

---

## CLI Reference

### `ace init`

Initialise the ACE data directory structure.

| Option | Default | Description |
|---|---|---|
| `--data-dir` | `./ace_data` | Data directory path |

### `ace offline`

Run offline training epochs over a batch of tasks.

| Option | Required | Default | Description |
|---|---|---|---|
| `--tasks` | ✓ | — | Path to tasks JSONL file |
| `--ground-truth` | | `None` | Path to ground truth JSONL file |
| `--epochs` | | `1` | Number of training epochs |
| `--api-key` | | `""` | Anthropic API key (or `ANTHROPIC_API_KEY` env var) |
| `--model` | | `claude-sonnet-4-20250514` | Model name |
| `--budget` | | `8000` | Playbook budget tokens |
| `--dedup` | | `0.9` | Deduplication threshold |
| `--data-dir` | | `./ace_data` | Data directory |
| `--prompt-path` | | `prompts/default.txt` | Prompt template path |

### `ace online`

Run a single online learning step.

| Option | Required | Default | Description |
|---|---|---|---|
| `--task` | ✓ | — | Task string |
| `--type` | | `""` | Task type |
| `--api-key` | | `""` | Anthropic API key (or `ANTHROPIC_API_KEY` env var) |
| `--model` | | `claude-sonnet-4-20250514` | Model name |
| `--data-dir` | | `./ace_data` | Data directory |
| `--prompt-path` | | `prompts/default.txt` | Prompt template path |

### `ace status`

Show playbook statistics.

| Option | Default | Description |
|---|---|---|
| `--data-dir` | `./ace_data` | Data directory |

### `ace version-history`

List all playbook versions with bullet counts.

| Option | Default | Description |
|---|---|---|
| `--data-dir` | `./ace_data` | Data directory |

---

## Configuration

ACE uses `ACEConfig` with Pydantic v2 field validation. Configuration can be passed programmatically via the Python API or via the CLI options that map directly to config fields.

| Parameter | Type | Default | Range | Description |
|---|---|---|---|---|
| `playbook_budget_tokens` | `int` | `8000` | ≥ 1 | Maximum tokens for the entire playbook |
| `max_steps_per_run` | `int` | `25` | ≥ 1 | Maximum steps per trajectory |
| `model` | `str` | `claude-sonnet-4-20250514` | — | LLM model identifier |
| `verbose` | `bool` | `False` | — | Enable verbose logging |
| `data_dir` | `str` | `./ace_data` | — | Data directory |
| `prune_recency_weight` | `float` | `0.3` | [0, 1] | Recency vs reliability weight for pruning |
| `prune_utility_threshold` | `float` | `0.1` | [0, 1] | Minimum utility to retain a bullet |
| `dedup_threshold` | `float` | `0.9` | [0, 1] | Jaccard similarity threshold for dedup |

---

## The Harness Lineage / 家族关系

`ace-runtime` 与 harness 家族互补而非竞争：harness 提供「执行循环 + 工具」等**机制基础设施**，ACE 提供「agent 的长期记忆如何通过闭环自我改进」的**上下文工程**能力：

| 成员 | 关注点 | 与 ace-runtime 的关系 |
|------|--------|------------------------|
| `tiny/mid/effective-harness` | 执行循环 / 工具 / 编排 | ace 可接入其中：运行时注入 playbook 演进的知识 |
| `ralph-loop` / `loop-runner` | 自治验证循环 | ace 的「生成→评估→反思→策展」与这些循环呼应；ace 把「学什么」产品化 |
| **ace-runtime** | 自改进上下文 | --- 本仓库（playbook / bullet / delta / offline+online） |

> 定位：本仓库是**研究导向**（arXiv 2510.04618）的上下文工程运行时，非通用执行 harness。

## Project Structure

```
ace-runtime/
├── ace_runtime/                # Core packages
│   ├── __init__.py             # Version
│   ├── cli.py                  # Click CLI (init, offline, online, status, version-history)
│   ├── config.py               # ACEConfig Pydantic
│   ├── schemas.py              # Core Pydantic v2 schemas (Bullet, Delta, Trajectory, etc.)
│   │
│   ├── core/                   # Pipeline agents
│   │   ├── __init__.py
│   │   ├── generator.py        # Generator — produces trajectories
│   │   ├── reflector.py        # Reflector — credit assignment
│   │   ├── curator.py          # Curator — proposes Delta operations
│   │   ├── merge.py            # Deterministic merge for Delta
│   │   └── pipeline.py         # Offline/online pipeline orchestrator
│   │
│   ├── evaluation/
│   │   ├── __init__.py
│   │   ├── evaluator.py        # Task evaluation (GT exact match / error detection)
│   │   └── metrics.py          # Reliability and safety scoring
│   │
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract BaseLLM interface
│   │   └── anthropic.py        # Anthropic (Claude) provider
│   │
│   ├── playbook/
│   │   ├── __init__.py
│   │   ├── models.py           # PlaybookCollection (in-memory dict-backed)
│   │   ├── store.py            # PlaybookStore (JSONL + version manager)
│   │   ├── retrieval.py        # Relevance scoring and ranking
│   │   ├── dedup.py            # Jaccard/embedding deduplication
│   │   └── pruning.py          # Recency-reliability utility pruning
│   │
│   ├── store/
│   │   ├── __init__.py
│   │   ├── file_store.py       # JSONLStore, JSONStore primitives
│   │   └── version.py          # VersionManager for playbook snapshots
│   │
├── prompts/                    # Prompt templates
│   ├── generator.md
│   ├── reflector.md
│   └── curator.md
│
├── tests/                      # Test suite
│   ├── test_core.py
│   ├── test_llm.py
│   ├── test_pipeline.py
│   ├── test_playbook_tools.py
│   ├── test_schemas.py
│   └── test_storage.py
│
├── setup.py                    # Packaging (setuptools)
├── .python-version            # Python 3.10
├── .gitignore
├── LICENSE                     # MIT
└── README.md                   # This file
```

---

## Programmatic Python API

Beyond the CLI, ACE can be used directly from Python:

```python
from ace_runtime.config import ACEConfig
from ace_runtime.core.pipeline import ace_offline_epoch, run_online_step
from ace_runtime.llm.anthropic import AnthropicLLM

# Configuration
config = ACEConfig(
    playbook_budget_tokens=8000,
    max_steps_per_run=25,
    dedup_threshold=0.9,
)

# LLM provider
llm = AnthropicLLM(
    api_key="sk-ant-...",
    model="claude-sonnet-4-20250514",
)

# Offline epoch
tasks = [
    ("Write a Python function for binary search", "coding"),
    ("Explain the CAP theorem", "explanation"),
]

stats = ace_offline_epoch(
    llm=llm,
    tasks=tasks,
    config=config,
    playbook_dir="./ace_data",
    prompt_path="prompts/default.txt",
    dedup_threshold=0.9,
    run_id_prefix="my-run",
)

print(f"Accuracy: {stats['accuracy']:.2%}")
print(f"Playbook size: {stats['playbook_size']}")
print(f"Version: {stats['version']}")

# Online step
stats = run_online_step(
    llm=llm,
    task_str="Write a function for quicksort",
    task_type="python",
    config=config,
    playbook_dir="./ace_data",
    prompt_path="prompts/default.txt",
)
```

For a custom LLM provider, implement the `BaseLLM` abstract class:

```python
from ace_runtime.llm.base import BaseLLM

class MyLLM(BaseLLM):
    def generate(self, prompt: str) -> str:
        # Your LLM call
        return ...

    def generate_json(self, prompt: str) -> dict:
        # Your structured JSON extraction
        return ...
```

---

## Citation

If you use ACE in your research, please cite the paper:

```bibtex
@article{ace2025,
  author    = {Xieming and others},
  title     = {Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models},
  journal   = {arXiv preprint arXiv:2510.04618},
  year      = {2025},
  url       = {https://arxiv.org/abs/2510.04618}
}
```

---

## License

This project is released under the [MIT License](LICENSE).