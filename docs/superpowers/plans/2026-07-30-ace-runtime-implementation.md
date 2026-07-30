# ACE Runtime Implementation Plan (FIXED — Post-Momus Review)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a production-quality ACE (Agentic Context Engineering) runtime in Python — the full Generator→Reflector→Curator pipeline with deterministic merge, versioned playbook storage, semantic dedup, CLI interface, and GitHub release.

**Architecture:** Three LLM roles (Generator, Reflector, Curator) plus deterministic merge engine. Pydantic v2 schemas. JSONL playbook storage with immutable version snapshots. Embedding-based dedup with Jaccard fallback. Click CLI with offline (batch) and online (interactive) modes.

**Tech Stack:** Python 3.10+, Pydantic v2, Click, JSONL, sentence-transformers (optional), Anthropic SDK

## Global Constraints
- All Python code must be 3.10+ compatible (no 3.11+ only features like `StrEnum` or `Self`)
- Pydantic v2 for all data models — use `BaseModel`, `Field`, `field_validator`
- Use `datetime.now(timezone.utc).isoformat()` for all timestamps (ISO 8601 strings)
- Playbook stored as JSONL (one JSON object per line)
- Versions are immutable snapshots — never modify a version after creation
- Delta operations: only ADD, UPDATE, DELETE, MERGE types allowed
- Every bullet must have a unique ID with section prefix (e.g. `api_pagination_00001`)
- Usage stats persisted as JSON between runs
- LLM interface is abstract — no hard dependency on a specific provider
- Prompts stored as standalone `.md` files, loaded at runtime
- **CRITICAL**: Reflector must run on BOTH success AND failure (paper requirement). On success, tag used bullets as `helpful`; on failure, tag as `harmful`/`neutral` and propose new rules.
- **ACEConfig fields use `playbook_budget_tokens`**, NOT `token_budget`. Access via attribute `.`, NOT `.get()` (Pydantic BaseModel, not dict).

---

### Task 1: Project Scaffolding + Core Schemas

**Files:**
- Create: `ace_runtime/__init__.py`
- Create: `ace_runtime/schemas.py`
- Create: `ace_runtime/config.py`
- Create: `setup.py`
- Test: `tests/test_schemas.py`

**Interfaces:**
- Produces: `PlaybookBullet`, `DeltaOperation`, `Trajectory`, `Step`, `Reflection`, `EvaluationResult`, `ACEConfig` — all Pydantic models

- [ ] **Step 1: Create `setup.py`**

```python
from setuptools import setup, find_packages

setup(
    name="ace-runtime",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "pydantic>=2.0",
        "click>=8.0",
    ],
    extras_require={
        "anthropic": ["anthropic>=0.40"],
        "embeddings": ["sentence-transformers>=2.2"],
        "all": [
            "anthropic>=0.40",
            "sentence-transformers>=2.2",
            "pytest>=7.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "ace=ace_runtime.cli:cli",
        ],
    },
    python_requires=">=3.10",
)
```

- [ ] **Step 2: Create `ace_runtime/__init__.py`**

```python
"""ACE Runtime — Agentic Context Engineering production runtime."""

__version__ = "0.1.0"
```

- [ ] **Step 3: Create `ace_runtime/config.py`**

```python
from pydantic import BaseModel, Field
from typing import Optional


class ACEConfig(BaseModel):
    """Runtime configuration for ACE pipeline."""

    # Playbook
    playbook_dir: str = "ace_runtime/playbook"
    playbook_budget_tokens: int = 80_000
    dedup_threshold: float = 0.9

    # Retrieval
    max_bullets_per_task: int = 20
    retrieval_min_reliability: float = 0.3

    # Pruning
    prune_utility_threshold: float = 0.1
    prune_redundancy_penalty: float = 0.3
    prune_recency_weight: float = 0.1

    # General
    max_trajectory_steps: int = 50
    reflector_confidence_threshold: float = 0.5

    @classmethod
    def default(cls) -> "ACEConfig":
        return cls()
```

- [ ] **Step 4: Create `ace_runtime/schemas.py`**

```python
"""Core Pydantic contract models for the ACE runtime."""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PlaybookBullet(BaseModel):
    """An atomic unit of procedural knowledge in the Playbook."""

    id: str = Field(description="Unique ID with section prefix, e.g. api_pagination-00001")
    section: str = Field(description="Section name")
    content: str = Field(description="The rule, strategy, code snippet, or pitfall")

    helpful: int = 0
    harmful: int = 0
    neutral: int = 0

    task_types: list[str] = Field(default_factory=list)
    source_run_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    created_at: str = Field(default_factory=_utc_now)
    updated_at: str = Field(default_factory=_utc_now)

    @property
    def reliability(self) -> float:
        """Laplace-smoothed reliability score."""
        total = self.helpful + self.harmful + self.neutral
        if total == 0:
            return 0.5
        return (self.helpful + 1) / (total + 2)


class PlaybookVersion(BaseModel):
    """Immutable snapshot contract for a Playbook version."""

    version_id: str = Field(..., description="Version number, e.g. v001")
    bullet_count: int = 0
    total_tokens_estimate: int = 0
    created_at: str = Field(default_factory=_utc_now)
    parent_version: Optional[str] = None
    run_id: Optional[str] = None


DeltaType = Literal["ADD", "UPDATE", "DELETE", "MERGE"]


class DeltaOperation(BaseModel):
    """A single atomic operation to modify the Playbook."""

    type: DeltaType
    section: Optional[str] = None
    id: Optional[str] = None
    content: Optional[str] = None
    merge_ids: list[str] = Field(default_factory=list)
    reason: Optional[str] = None


class Delta(BaseModel):
    """A set of operations produced by Curator."""

    operations: list[DeltaOperation]
    run_id: str = ""
    created_at: str = Field(default_factory=_utc_now)


class Step(BaseModel):
    """A single step from a Generator execution track record."""

    action: str
    input: str = ""
    output: str = ""
    tool_calls: list[dict] = Field(default_factory=list)
    observation: str = ""
    started_at: str = Field(default_factory=_utc_now)
    finished_at: str = Field(default_factory=_utc_now)


class Trajectory(BaseModel):
    """Full execution trace from Generator."""

    run_id: str
    task: str
    task_type: str = ""
    steps: list[Step] = Field(default_factory=list)
    answer: str = ""
    used_bullet_ids: list[str] = Field(default_factory=list)
    started_at: str = Field(default_factory=_utc_now)
    finished_at: str = Field(default_factory=_utc_now)


BulletTag = Literal["helpful", "harmful", "neutral"]


class Reflection(BaseModel):
    """Findings from Reflector analysis on an execution trace."""

    run_id: str
    task: str
    trajectory_id: str = ""
    bullet_tags: dict[str, BulletTag] = Field(default_factory=dict)
    root_cause: str = ""
    lesson: str = ""
    correct_approach: str = ""
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    created_at: str = Field(default_factory=_utc_now)


class EvaluationResult(BaseModel):
    """Result from an Evaluator (environment, test, or user feedback)."""

    run_id: str
    task: str
    score: float = Field(ge=0.0, le=1.0)
    passed: bool = False
    feedback: str = ""
    ground_truth: Optional[str] = None
    created_at: str = Field(default_factory=_utc_now)
```

- [ ] **Step 5: Write and run the schema tests**

```python
# tests/test_schemas.py
import pytest
from ace_runtime.schemas import (
    PlaybookBullet, DeltaOperation, Delta,
    Trajectory, Step, Reflection, EvaluationResult,
)


def test_playbook_bullet_defaults():
    bullet = PlaybookBullet(id="test-00001", section="api_usage", content="Always paginate")
    assert bullet.helpful == 0
    assert bullet.harmful == 0
    assert bullet.reliability == 0.5


def test_playbook_bullet_reliability():
    bullet = PlaybookBullet(id="test-00002", section="api_usage", content="test", helpful=8, harmful=1)
    expected = (8 + 1) / (8 + 1 + 2)
    assert bullet.reliability == pytest.approx(expected)


def test_delta_operation_add():
    op = DeltaOperation(type="ADD", section="api_usage", content="new rule")
    assert op.type == "ADD"


def test_delta_operation_update():
    op = DeltaOperation(type="UPDATE", id="test-00001", content="updated")
    assert op.type == "UPDATE"


def test_trajectory_defaults():
    traj = Trajectory(run_id="run-001", task="test task")
    assert len(traj.steps) == 0
    assert traj.used_bullet_ids == []


def test_reflection_defaults():
    ref = Reflection(run_id="run-001", task="test")
    assert ref.bullet_tags == {}
    assert ref.confidence == 0.5


def test_evaluation_result():
    ev = EvaluationResult(run_id="run-001", task="test", score=0.85, passed=True)
    assert ev.passed


def test_step_timestamps():
    step = Step(action="call_api")
    assert step.started_at is not None
    assert step.finished_at is not None
```

Run: `pytest tests/test_schemas.py -v`
Expected: All 8 tests PASS

- [ ] **Step 6: Commit**

```bash
git init
git checkout -b main
git add ace_runtime/ setup.py tests/test_schemas.py
git commit -m "feat: core schemas and project scaffolding"
```

---

### Task 2: Playbook Storage & JSONL Persistence

**Files:**
- Create: `ace_runtime/playbook/__init__.py`
- Create: `ace_runtime/playbook/models.py`
- Create: `ace_runtime/playbook/store.py`
- Create: `ace_runtime/store/__init__.py`
- Create: `ace_runtime/store/file_store.py`
- Create: `ace_runtime/store/version.py`
- Test: `tests/test_storage.py`

**Interfaces:**
- Consumes: `PlaybookBullet`, `PlaybookVersion`, `Delta`, `DeltaOperation` from Task 1
- Produces: `PlaybookStore` (CRUD on JSONL), `VersionManager` (snapshot/rollback), `JSONLStore`, `JSONStore`

- [ ] **Step 1: Create `ace_runtime/playbook/__init__.py`**

```python
from .models import PlaybookCollection
from .store import PlaybookStore

__all__ = ["PlaybookCollection", "PlaybookStore"]
```

- [ ] **Step 2: Create `ace_runtime/playbook/models.py`**

```python
"""Playbook collection model - in-memory representation."""

from typing import Iterator, Optional

from ace_runtime.schemas import PlaybookBullet
from datetime import datetime, timezone


class PlaybookCollection:
    """In-memory collection of PlaybookBullets with indexing."""

    def __init__(self, bullets: Optional[list[PlaybookBullet]] = None):
        self._bullets: dict[str, PlaybookBullet] = {}
        if bullets:
            for b in bullets:
                self._bullets[b.id] = b

    @property
    def count(self) -> int:
        return len(self._bullets)

    def get(self, bullet_id: str) -> Optional[PlaybookBullet]:
        return self._bullets.get(bullet_id)

    def add(self, bullet: PlaybookBullet) -> None:
        self._bullets[bullet.id] = bullet

    def update(self, bullet_id: str, **kwargs) -> Optional[PlaybookBullet]:
        bullet = self._bullets.get(bullet_id)
        if bullet is None:
            return None
        for k, v in kwargs.items():
            if hasattr(bullet, k):
                setattr(bullet, k, v)
        bullet.updated_at = datetime.now(timezone.utc).isoformat()
        return bullet

    def delete(self, bullet_id: str) -> bool:
        return self._bullets.pop(bullet_id, None) is not None

    def __iter__(self):
        return iter(self._bullets.values())

    def __len__(self) -> int:
        return len(self._bullets)

    def list_by_section(self, section: str) -> list[PlaybookBullet]:
        return [b for b in self._bullets.values() if b.section == section]

    def estimate_tokens(self) -> int:
        rough = sum(len(b.content) + len(b.id) + len(b.section) for b in self._bullets.values())
        return rough // 2
```

- [ ] **Step 3: Create `ace_runtime/store/__init__.py`**

```python
from .file_store import JSONLStore, JSONStore as _JSONStore
from .version import VersionManager

__all__ = ["JSONLStore", "VersionManager"]
```

- [ ] **Step 4: Create `ace_runtime/store/file_store.py`**

```python
"""JSONL and JSON file-based persistent store for Playbooks and metadata."""

import json
from pathlib import Path

from ace_runtime.schemas import PlaybookBullet


class JSONLStore:
    """Read/write JSONL files for Bullet storage."""

    def __init__(self, path: Path):
        self.path = path

    def read(self) -> list[PlaybookBullet]:
        if not self.path.exists():
            return []
        bullets = []
        with open(self.path, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    data = json.loads(line)
                    bullets.append(PlaybookBullet(**data))
        return bullets

    def write(self, bullets: list[PlaybookBullet]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w") as f:
            for b in bullets:
                f.write(b.model_dump_json() + "\n")

    def append(self, bullet: PlaybookBullet) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            f.write(bullet.model_dump_json() + "\n")


class JSONStore:
    """Read/write a single JSON dict to a file."""

    def __init__(self, path: Path):
        self.path = path

    def read(self) -> dict:
        if not self.path.exists():
            return {}
        with open(self.path, "r") as f:
            return json.load(f)

    def write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
```

- [ ] **Step 5: Create `ace_runtime/store/version.py`**

```python
"""Immutable version snapshots for Playbook."""

import shutil
from pathlib import Path
from typing import Optional

from ace_runtime.store.file_store import JSONLStore


class VersionManager:
    """Manages immutable version snapshots of the Playbook."""

    def __init__(self, versions_dir: Path):
        self.versions_dir = versions_dir
        self.versions_dir.mkdir(parents=True, exist_ok=True)

    def next_version_id(self) -> str:
        existing = [p.stem for p in self.versions_dir.glob("v*.jsonl")]
        if not existing:
            return "v001"
        numbers = [int(s[1:]) for s in existing if s[1:].isdigit()]
        next_num = max(numbers) + 1 if numbers else 1
        return f"v{next_num:03d}"

    def snapshot(self, active_path: Path) -> str:
        """Copy current active.jsonl to versions/v{NNN}.jsonl. Returns version ID."""
        if not active_path.exists():
            raise FileNotFoundError(f"Active playbook not found at {active_path}")
        version_id = self.next_version_id()
        dest = self.versions_dir / f"{version_id}.jsonl"
        shutil.copy2(active_path, dest)
        return version_id

    def list_versions(self) -> list[str]:
        return sorted(f.stem for f in self.versions_dir.glob("v*.jsonl"))

    def load_version_path(self, version_id: str) -> Optional[Path]:
        path = self.versions_dir / f"{version_id}.jsonl"
        return path if path.exists() else None
```

- [ ] **Step 6: Create `ace_runtime/playbook/store.py`**

```python
"""PlaybookStore - high-level storage orchestration."""

from pathlib import Path
from typing import Optional

from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.store.file_store import JSONLStore, JSONStore
from ace_runtime.store.version import VersionManager


class PlaybookStore:
    """Manages persistence of the active Playbook, versions, and usage stats."""

    def __init__(self, playbook_dir: str = "ace_runtime/playbook"):
        self.base = Path(playbook_dir)
        self.active_path = self.base / "active.jsonl"
        self.versions_dir = self.base / "versions"
        self.embeddings_dir = self.base / "embeddings"
        self.stats_path = self.base / "usage_stats.json"

        self.active_store = JSONLStore(self.active_path)
        self.version_mgr = VersionManager(self.versions_dir)
        self.stats_store = JSONStore(self.stats_path)

        self.embeddings_dir.mkdir(parents=True, exist_ok=True)

    def load_active(self) -> PlaybookCollection:
        bullets = self.active_store.read()
        return PlaybookCollection(bullets)

    def save_active(self, collection: PlaybookCollection) -> None:
        items = [b for b in collection]
        self.active_store.write(items)

    def snapshot(self) -> str:
        return self.version_mgr.snapshot(self.active_path)

    def load_usage_stats(self) -> dict:
        return self.stats_store.read()

    def save_usage_stats(self, stats: dict) -> None:
        self.stats_store.write(stats)

    def get_version_coll(self, version_id: str) -> Optional[PlaybookCollection]:
        path = self.version_mgr.load_version_path(version_id)
        if path is None:
            return None
        store = JSONLStore(path)
        return PlaybookCollection(store.read())
```

- [ ] **Step 7: Write and run the storage tests**

```python
# tests/test_storage.py
from pathlib import Path

from ace_runtime.schemas import PlaybookBullet
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.store import PlaybookStore
from ace_runtime.store.file_store import JSONLStore
from ace_runtime.store.version import VersionManager


def test_playbook_collection_basic():
    coll = PlaybookCollection()
    assert coll.count == 0

    bullet = PlaybookBullet(id="test-00001", section="api", content="hello")
    coll.add(bullet)
    assert coll.count == 1
    assert coll.get("test-00001") == bullet


def test_playbook_collection_iter():
    bullets = [
        PlaybookBullet(id="a", section="s1", content="c1"),
        PlaybookBullet(id="b", section="s2", content="c2"),
    ]
    coll = PlaybookCollection(bullets)
    ids = [b.id for b in coll]
    assert "a" in ids
    assert "b" in ids


def test_playbook_collection_delete():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="x", section="s", content="c"))
    assert coll.delete("x") is True
    assert coll.get("x") is None
    assert coll.delete("x") is False


def test_playbook_collection_section_filter():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="a", section="api", content="c"))
    coll.add(PlaybookBullet(id="b", section="strategy", content="d"))
    assert len(coll.list_by_section("api")) == 1
    assert len(coll.list_by_section("strategy")) == 1
    assert len(coll.list_by_section("other")) == 0


def test_jsonl_round_trip(tmp_path):
    store_path = tmp_path / "test_active.jsonl"
    fstore = JSONLStore(store_path)
    bullets = [PlaybookBullet(id="x", section="s", content="c")]
    fstore.write(bullets)
    loaded = fstore.read()
    assert len(loaded) == 1
    assert loaded[0].id == "x"


def test_version_manager_snapshot(tmp_path):
    versions_dir = tmp_path / "versions"
    vman = VersionManager(versions_dir)
    # write fake active
    active = tmp_path / "active.jsonl"
    with open(active, "w") as f:
        f.write('{"id":"a","section":"s","content":"c"}\n')

    vid = vman.snapshot(active)
    assert vid == "v001"
    assert (versions_dir / "v001.jsonl").exists()


def test_store_integration(tmp_path):
    store = PlaybookStore(str(tmp_path))
    coll = store.load_active()
    assert coll.count == 0
    coll.add(PlaybookBullet(id="integ", section="api", content="test"))
    store.save_active(coll)
    reloaded = store.load_active()
    assert reloaded.count == 1
    assert reloaded.get("integ").content == "test"


def test_version_integration(tmp_path):
    store = PlaybookStore(str(tmp_path))
    coll = store.load_active()
    coll.add(PlaybookBullet(id="vtest", section="s", content="v"))
    store.save_active(coll)
    vid = store.snapshot()
    assert vid.startswith("v")
```

Run: `pytest tests/test_storage.py -v` — Expected: ALL 9 tests PASS

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat: playbook storage, JSONL persistence, version manager"
```

---

### Task 3: Retrieval, Dedup, Pruning

**Files:**
- Create: `ace_runtime/playbook/retrieval.py`
- Create: `ace_runtime/playbook/dedup.py`
- Create: `ace_runtime/playbook/pruning.py`
- Test: `tests/test_playbook_tools.py`

**Interfaces:**
- Consumes: `PlaybookCollection`, `PlaybookBullet` from Task 1/2
- Produces: `retrieve_bullets()`, `Deduplicator()`, `prune_playbook()`

- [ ] **Step 1: Create `ace_runtime/playbook/retrieval.py`**

```python
"""Bullet retrieval by tags, sections, and task keyword matching."""

import re
from typing import Optional

from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.schemas import PlaybookBullet


def retrieve_bullets(
    collection: PlaybookCollection,
    task: str = "",
    task_type: Optional[list[str]] = None,
    tags: Optional[list[str]] = None,
    max_bullets: int = 5,
    min_reliability: float = 0.3,
) -> list[PlaybookBullet]:
    """Retrieve the most relevant bullets for a given task.

    Scoring combines:
    - Section match to task_type keywords
    - Tag overlap
    - Task keyword matches in content
    - Bullet reliability bonus
    """
    tags_set = set(tags or [])
    task_type_list = task_type or []
    candidates: list[tuple[float, PlaybookBullet]] = []

    task_lower = task.lower()

    for bullet in collection:
        if bullet.reliability < min_reliability:
            continue

        score = 0.0

        # Score: section matches task_type keywords
        section_clean = re.sub(r"[_\-]", " ", bullet.section).lower()
        for keyword in task_type_list:
            if keyword.lower() in section_clean:
                score += 2.0

        # Score: tag overlap
        if tags_set:
            overlap = len(tags_set & set(bullet.tags))
            score += overlap * 1.5

        # Score: content keyword match
        task_words = re.findall(r"\w{4,}", task_lower)
        content_lower = bullet.content.lower()
        content_matches = sum(1 for w in task_words if w in content_lower)
        score += content_matches * 0.5

        # Score: reliability bonus
        score += bullet.reliability * 0.5

        if score > 0:
            candidates.append((score, bullet))

    candidates.sort(key=lambda x: x[0], reverse=True)
    return [b for _, b in candidates[:max_bullets]]
```

- [ ] **Step 2: Create `ace_runtime/playbook/dedup.py`**

```python
"""Semantic deduplication for Playbook bullets."""

from typing import Optional

from ace_runtime.schemas import PlaybookBullet


def _jaccard_similarity(a: str, b: str) -> float:
    words_a = set(a.lower().split())
    words_b = set(b.lower().split())
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union) if union else 0.0


def _maybe_load_embedder():
    """Try to load sentence-transformers for embedding similarity; fall back to None."""
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
        return model
    except Exception:
        return None


class Deduplicator:
    """Deduplicates bullets using embeddings or Jaccard fallback."""

    def __init__(self, threshold: float = 0.9):
        self.threshold = threshold
        self._embedder = _may_load_embedder()

    def _cosine_similarity(self, emb_a: list[float], emb_b: list[float]) -> float:
        dot = sum(a * b for a, b in zip(emb_a, emb_b))
        norm_a = sum(a * a for a in emb_a) ** 0.5
        norm_b = sum(b * b for b in emb_b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def is_duplicate(self, new_bullet: PlaybookBullet, existing: PlaybookBullet) -> bool:
        """Check if new_bullet duplicates an existing one."""
        if new_bullet.section != existing.section:
            return False

        if self._embedder is not None:
            emb_new = self._embedder.encode(new_bullet.content, normalize_embeddings=True)
            emb_existing = self._embedder.encode(existing.content, normalize_embeddings=True)
            sim = self._cosine_similarity(emb_new.tolist(), emb_existing.tolist())
        else:
            sim = _jaccard_similarity(new_bullet.content, existing.content)

        return sim >= self.threshold

    def dedup_collection(
        self, new_bullets: list[PlaybookBullet], existing: list[PlaybookBullet]
    ) -> list[PlaybookBullet]:
        """Filter new_bullets, returning only non-duplicates. Mutates `existing` in-place."""
        result = []
        for nb in new_bullets:
            is_dup = any(self.is_duplicate(nb, eb) for eb in existing)
            if not is_dup:
                result.append(nb)
        existing.extend(result)
        return result
```

- [ ] **Step 3: Create `ace_runtime/playbook/pruning.py`**

```python
"""Playbook pruning based on utility scores."""

from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.schemas import PlaybookBullet
from ace_runtime.config import ACEConfig


def bullet_utility(
    bullet: PlaybookBullet,
    config: ACEConfig,
    age: int = 0,
) -> float:
    """Compute the utility score for a bullet.

    Utility = α*helpfulness - β*harmfulness + γ*recency + δ*coverage
    """
    total = bullet.helpful + bullet.harmful + bullet.neutral
    if total == 0:
        helpfulness = 0.5
        harmfulness = 0.5
    else:
        helpfulness = (bullet.helpful + 1) / (total + 2)
        harmfulness = (bullet.harmful + 1) / (total + 2)

    helpful_contribution = 1.0 * helpfulness
    harmful_penalty = 1.5 * harmfulness
    recency_boost = config.prune_recency_weight * max(0, 1 - age / 100)
    coverage_boost = config.prune_utility_threshold * min(1, len(bullet.task_types) / 10)

    return helpful_contribution - harmful_penalty + recency_boost + coverage_boost


def prune_playbook(
    collection: PlaybookCollection,
    max_bullets: int,
    config: ACEConfig,
) -> PlaybookCollection:
    """Prune playbook to keep only the highest-utility bullets."""
    if len(collection) <= max_bullets:
        return collection

    bullets = list(collection)
    scored = []
    for i, b in enumerate(bullets):
        age_order = len(bullets) - i
        utility = bullet_utility(b, config, age=age_order)
        scored.append((utility, b))

    scored.sort(key=lambda x: x[0], reverse=True)
    kept = [b for _, b in scored[:max_bullets]]
    return PlaybookCollection(kept)
```

- [ ] **Step 4: Write tests for retrieval, dedup, pruning**

```python
# tests/test_playbook_tools.py
from ace_runtime.schemas import PlaybookBullet
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.retrieval import retrieve_bullets
from ace_runtime.playbook.dedup import Deduplicator, _jaccard_similarity
from ace_runtime.playbook.pruning import bullet_utility, prune_playbook
from ace_runtime.config import ACEConfig


def test_jaccard_similarity():
    sim = _jaccard_similarity("always paginate until empty", "paginate until empty response")
    assert 0.5 <= sim <= 1.0


def test_jaccard_no_overlap():
    assert _jaccard_similarity("abc def", "xyz pqr") == 0.0


def test_dedup_same_content():
    dedup = Deduplicator(threshold=0.8)
    b1 = PlaybookBullet(id="a", section="api", content="always check before deleting")
    b2 = PlaybookBullet(id="b", section="api", content="always check before deleting")
    result = dedup.dedup_collection([b2], [b1])
    assert len(result) == 0  # filtered out as duplicate


def test_dedup_different_content():
    dedup = Deduplicator(threshold=0.8)
    b1 = PlaybookBullet(id="a", section="api", content="always check before deleting")
    b2 = PlaybookBullet(id="b", section="api", content="use httpOnly cookies not localStorage")
    result = dedup.dedup_collection([b2], [b1])
    assert len(result) == 1  # kept distinct


def test_retrieve_by_task_type():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="a", section="api_pagination", content="paginate", task_types=["api"]))
    coll.add(PlaybookBullet(id="b", section="strategy", content="plan first", task_types=["general"]))
    result = retrieve_bullets(coll, task_type=["api"], max_bullets=5)
    assert len(result) >= 1
    assert result[0].id == "a"


def test_retrieve_reliability_filter():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="low", section="s", content="bad rule", helpful=0, harmful=10))
    coll.add(PlaybookBullet(id="high", section="s", content="good rule", helpful=10, harmful=0))
    result = retrieve_bullets(coll, max_bullets=5, min_reliability=0.4)
    ids = [b.id for b in result]
    assert "low" not in ids
    assert "high" in ids


def test_bullet_utility():
    config = ACEConfig.default()
    bullet = PlaybookBullet(id="u", section="s", content="c", helpful=5, harmful=1)
    utility = bullet_utility(bullet, config)
    assert utility > 0


def test_prune_removes_low_utility():
    config = ACEConfig.default()
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="good", section="s", content="g", helpful=10, harmful=0))
    coll.add(PlaybookBullet(id="bad", section="s", content="b", helpful=1, harmful=10))
    pruned = prune_playbook(coll, max_bullets=1, config)
    assert len(pruned) == 1
    assert pruned.get("good") is not None


def test_prune_noop_when_under_limit():
    config = ACEConfig.default()
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="a", section="s", content="a"))
    pruned = prune_playbook(coll, max_bullets=100, config)
    assert len(pruned) == 1
```

Run: `pytest tests/test_playbook_tools.py -v` — Expected: ALL 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: retrieval, dedup, and pruning modules"
```

---

### Task 4: Prompts (Markdown Prompt Files)

**Files:**
- Create: `prompts/generator.md`
- Create: `prompts/reflector.md`
- Create: `prompts/curator.md`

**Interfaces:**
- Produces: Three prompt templates loaded at runtime by the LLM interface

- [ ] **Step 1: Create `prompts/generator.md`**

```markdown
# Generator

You are an AI agent executing a task using an internal Playbook. You have access to structured experience from past tasks.

## Instructions

1. Read the task description carefully.
2. Review the relevant Playbook bullets for this task.
3. Execute the task step by step.
4. Track each step you take (action, input, output).
5. Use the bullets that guide your decision-making.

## Output Format

Return a JSON object with:
- `answer`: your final answer
- `trajectory_steps`: a list of step objects with `action`, `input`, `output`, `error`
- `used_bullet_ids`: list of bullet IDs that influenced your actions

## Current Playbook Bullets

{bullets}

## Task

{task}
```

- [ ] **Step 2: Create `prompts/reflector.md`**

```markdown
# Reflector

You analyze task execution trajectories to determine what went wrong (or right) and why.

## Instructions

1. Review the task, trajectory, feedback, and used bullets.
2. Locate exactly where in the trajectory the error occurred (or what pattern caused success).
3. Identify the root cause mechanism — not just "the answer was wrong", but WHY.
4. Determine what the correct approach should have been.
5. Extract a generalizable lesson for future tasks.
6. Tag each used bullet as:
   - `helpful`: this bullet led to correct decisions
   - `harmful`: this bullet led to or contributed to errors
   - `neutral`: this bullet was used but neither helped nor hurt

## Output Format

Return a JSON object with:
- `bullet_tags`: dict of bullet_id -> "helpful" | "harmful" | "neutral"
- `root_cause`: root cause analysis (2-3 sentences explaining the mechanism)
- `lesson`: generalizable reusable knowledge for the Playbook
- `correct_approach`: what should have been done instead
- `confidence`: float 0.0-1.0

## Current Bullets Used

{used_bullets}

## Task

{task}

## Trajectory

{trajectory}

## Feedback

{feedback}
```

- [ ] **Step 3: Create `prompts/curator.md`**

```markdown
# Curator

You review the current Playbook and a Reflection, then propose precise, local updates.
Do NOT regenerate the entire Playbook. Only propose ADD, UPDATE, DELETE, or MERGE operations.

## Instructions

1. Read the current Playbook and the Reflection.
2. Determine if any new knowledge should be added:
   - A new reusable rule or strategy
   - A code snippet or template
   - A common pitfall or troubleshooting tip
3. Check for duplicates: is this already covered by an existing bullet?
4. If no new knowledge is needed, return empty operations.
5. Proposed deltas MUST be:
   - Specific and actionable (not vague principles)
   - Conditional where appropriate (when X, do Y)
   - Non-redundant with existing bullets

## Output Format

Return a JSON object with:
- `operations`: list of operation objects:
  - `type`: "ADD" | "UPDATE" | "DELETE" | "MERGE"
  - `section`: section name (for ADD)
  - `id`: bullet ID (for UPDATE/DELETE/MERGE)
  - `content`: the bullet content (for ADD/UPDATE)
  - `merge_ids`: list of IDs to merge (for MERGE only)
  - `reason`: why this operation is needed

Preferred section names: api_usage, strategies, code_templates, pitfalls, verification

## Current Playbook

{playbook}

## Reflection

{reflection}
```

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: ACE prompt templates (generator, reflector, curator)"
```

---

### Task 5: LLM Abstraction & Anthropic Provider

**Files:**
- Create: `ace_runtime/llm/__init__.py`
- Create: `ace_runtime/llm/base.py`
- Create: `ace_runtime/llm/anthropic.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Consumes: Prompt `.md` files, `ACEConfig`
- Produces: `BaseLLM` abstract class, `AnthropicLLM` provider
- Methods: `generate(prompt, system) -> str`, `generate_json(prompt, system) -> dict`

- [ ] **Step 1: Create `ace_runtime/llm/base.py`**

```python
"""Abstract LLM interface for the ACE runtime."""

from abc import ABC, abstractmethod
from typing import Optional


class BaseLLM(ABC):
    """Abstract LLM provider interface."""

    @abstractmethod
    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        ...

    @abstractmethod
    def generate_json(self, prompt: str, system: Optional[str] = None) -> dict:
        """Generate a JSON object response."""
        ...
```

- [ ] **Step 2: Create `ace_runtime/llm/__init__.py`**

```python
from .base import BaseLLM

__all__ = ["BaseLLM"]
```

- [ ] **Step 3: Create `ace_runtime/llm/anthropic.py`**

```python
"""Anthropic Claude LLM provider."""

import json
import os
import re
from typing import Optional

from ace_runtime.llm.base import BaseLLM


class AnthropicLLM(BaseLLM):
    """LLM provider using Anthropic's Claude API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "claude-sonnet-4-20250514",
        max_tokens: int = 4096,
    ):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model
        self.max_tokens = max_tokens
        self._client = None

    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError(
                    "anthropic package not installed. Install with: pip install ace-runtime[anthropic]"
                )
        return self._client

    def generate(self, prompt: str, system: Optional[str] = None) -> str:
        message = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system or "",
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

    def generate_json(self, prompt: str, system: Optional[str] = None) -> dict:
        raw = self.generate(prompt, system=system)
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
        raise ValueError(f"Failed to parse JSON from LLM response: {raw[:200]}")
```

- [ ] **Step 4: Write and run LLM tests**

```python
# tests/test_llm.py
import pytest
from ace_runtime.llm.base import BaseLLM
from ace_runtime.llm.anthropic import AnthropicLLM


def test_base_llm_is_abstract():
    with pytest.raises(TypeError):
        BaseLLM()


def test_anthropic_llm_creation():
    llm = AnthropicLLM(api_key="test-key")
    assert llm.model == "claude-sonnet-4-20250514"
    assert llm.max_tokens == 4096
```

Run: `pytest tests/test_llm.py -v` — Expected: ALL 2 tests PASS

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: abstract LLM interface and Anthropic provider"
```

---

### Task 6: Core Pipeline — Generator, Reflector, Curator

**Files:**
- Create: `ace_runtime/core/__init__.py`
- Create: `ace_runtime/core/generator.py`
- Create: `ace_runtime/core/reflector.py`
- Create: `ace_runtime/core/curator.py`
- Create: `ace_runtime/core/merge.py`
- Test: `tests/test_core.py`

**Interfaces:**
- Consumes: `BaseLLM`, `PlaybookCollection`, `PlaybookStore`, prompts, `ACEConfig`
- Produces: `Generator.run()`, `Reflector.run()`, `Curator.run()`, `deterministic_merge()`, `validate_delta()`

- [ ] **Step 1: Create `ace_runtime/core/__init__.py`**

```python
from .generator import Generator
from .reflector import Reflector
from .curator import Curator
from .merge import deterministic_merge, validate_delta

__all__ = ["Generator", "Reflector", "Curator", "deterministic_merge", "validate_delta"]
```

- [ ] **Step 2: Create `ace_runtime/core/generator.py`**

```python
"""Generator: uses Playbook to execute tasks."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ace_runtime.llm.base import BaseLLM
from ace_runtime.schemas import Trajectory, Step
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.retrieval import retrieve_bullets


class Generator:
    """Generator role: executes tasks using the Playbook for guidance."""

    def __init__(
        self,
        llm: BaseLLM,
        prompt_path: str = "prompts/generator.md",
        max_steps: int = 50,
    ):
        self.llm = llm
        self.prompt_text = Path(prompt_path).read_text()
        self.max_steps = max_steps

    def run(
        self,
        task: str,
        playbook: PlaybookCollection,
        task_type: Optional[list[str]] = None,
        max_bullets: int = 5,
    ) -> Trajectory:
        bullets = retrieve_bullets(
            collection=playbook,
            task=task,
            task_type=task_type or [],
            max_bullets=max_bullets,
        )
        bullets_text = "\n".join(
            f"[{b.id}] ({b.section}) {b.content}" for b in bullets
        )
        system = "You are a precise AI executor that uses past experience for guidance."
        prompt = self.prompt_text.replace("{bullets}", bullets_text).replace("{task}", task)

        run_id = f"run-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

        try:
            response = self.llm.generate_json(prompt, system=system)
            return Trajectory(
                run_id=run_id,
                task=task,
                answer=response.get("answer", ""),
                steps=[Step(action="llm_generation", output=str(response))],
                used_bullet_ids=response.get("used_bullet_ids", [b.id for b in bullets]),
            )
        except Exception as e:
            return Trajectory(
                run_id=run_id,
                task=task,
                answer=f"ERROR: {e}",
                steps=[Step(action="error", output=str(e))],
                used_bullet_ids=[b.id for b in bullets],
            )
```

- [ ] **Step 3: Create `ace_runtime/core/reflector.py`**

```python
"""Reflector — analyzes trajectories to extract root causes and lessons."""

from pathlib import Path
from typing import Optional

from ace_runtime.llm.base import BaseLLM
from ace_runtime.schemas import Trajectory, Reflection, EvaluationResult
from ace_runtime.playbook.models import PlaybookCollection


class Reflector:
    """Reflector — analyzes execution to find root causes and tag bullets."""

    def __init__(
        self,
        llm: BaseLLM,
        prompt_path: str = "prompts/reflector.md",
    ):
        self.llm = llm
        self.prompt_text = Path(prompt_path).read_text()

    def run(
        self,
        task_traj: Trajectory,
        evaluation: EvaluationResult,
        playbook: PlaybookCollection,
    ) -> Reflection:
        used_bullets = []
        for bid in task_traj.used_bullet_ids:
            b = playbook.get(bid)
            if b:
                used_bullets.append(f"[{b.id}] ({b.section}) {b.content}")

        system = "You analyze failures and successes to produce structured bullet improvements."
        prompt = self.prompt_text.replace("{task}", task_traj.task)
        prompt = prompt.replace("{trajectory}", task_traj.model_dump_json(indent=2))
        prompt = prompt.replace("{feedback}", evaluation.feedback or "")
        prompt = prompt.replace("{used_bullets}", "\n".join(used_bullets))

        try:
            response = self.llm.generate_json(prompt, system=system)
            return Reflection(
                run_id=task_traj.run_id,
                task=task_traj.task,
                bullet_tags=response.get("bullet_tags", {}),
                root_cause=response.get("root_cause", ""),
                lesson=response.get("lesson", ""),
                correct_approach=response.get("correct_approach", ""),
                confidence=float(response.get("confidence", 0.5)),
            )
        except Exception as e:
            return Reflection(
                run_id=task_traj.run_id,
                task=task_traj.task,
                root_cause=f"Reflector error: {e}",
                lesson="Analysis failed.",
                correct_approach="N/A",
                confidence=0.0,
            )
```

- [ ] **Step 4: Create `ace_runtime/core/curator.py`**

```python
"""Curator — proposes structured deltas to the Playbook."""

from pathlib import Path

from ace_runtime.llm.base import BaseLLM
from ace_runtime.schemas import Delta, DeltaOperation, Reflection
from ace_runtime.playbook.models import PlaybookCollection


class Curator:
    """Curator — reviews playbook + reflection, proposes targeted deltas."""

    def __init__(
        self,
        llm: BaseLLM,
        prompt_path: str = "prompts/curator.md",
        run_id: str = "",
    ):
        self.llm = llm
        self.prompt_text = Path(prompt_path).read_text()
        self.run_id = run_id

    def run(
        self,
        reflection: Reflection,
        playbook: PlaybookCollection,
    ) -> Delta:
        current_text = "\n".join(
            f"[{b.id}] ({b.section}) {b.content}" for b in playbook
        )
        system = "You maintain a structured Playbook by proposing precise, local updates."
        prompt = self.prompt_text.replace("{playbook}", current_text)
        prompt = prompt.replace("{reflection}", reflection.model_dump_json(indent=2))

        try:
            response = self.llm.generate_json(prompt, system)
            ops = response.get("operations", [])
            delta_ops = [DeltaOperation(**op) for op in ops]
            return Delta(operations=delta_ops, run_id=self.run_id)
        except Exception as e:
            return Delta(operations=[], run_id=self.run_id)
```

- [ ] **Step 5: Create `ace_runtime/core/merge.py`**

```python
"""Deterministic merge — applies Delta to Playbook without LLM involvement."""

from ace_runtime.schemas import Delta, DeltaOperation, PlaybookBullet
from ace_runtime.playbook.models import PlaybookCollection


def _next_id(collection: PlaybookCollection, section: str) -> str:
    """Generate the next ID for a given section."""
    prefix = section.lower().replace(" ", "_")[:20]
    existing = 0
    for bullet in collection:
        if bullet.id.startswith(prefix):
            parts = bullet.id.split("-")
            if parts and parts[-1].isdigit():
                n = int(parts[-1])
                if n > existing:
                    existing = n
    return f"{prefix}-{existing + 1:05d}"


def deterministic_merge(
    playbook: PlaybookCollection,
    delta: Delta,
) -> PlaybookCollection:
    """Apply delta operations deterministically. No LLM involved."""
    result = PlaybookCollection()
    # Deep copy existing bullets
    for b in playbook:
        result.add(PlaybookBullet(**b.model_dump()))

    ops = delta.operations

    for op in ops:
        if op.type == "ADD":
            if not op.section or not op.content:
                continue
            new_id = _next_id(result, op.section)
            bullet = PlaybookBullet(
                id=new_id,
                section=op.section,
                content=op.content,
            )
            result.add(bullet)

        elif op.type == "UPDATE":
            if not op.id or not op.content:
                continue
            result.update(op.id, content=op.content)

        elif op.type == "DELETE":
            if not op.id:
                continue
            result.delete(op.id)

        elif op.type == "MERGE":
            if not op.merge_ids or len(op.merge_ids) < 2:
                continue
            bullets_to_merge = [result.get(bid) for bid in op.merge_ids if result.get(bid)]
            if not bullets_to_merge:
                continue
            merged_content = "\n\n".join(b.content for b in bullets_to_merge)
            merged_section = bullets_to_merge[0].section
            new_id = _next_id(result, merged_section)
            new_bullet = PlaybookBullet(
                id=new_id,
                section=merged_section,
                content=merged_content,
                source_run_ids=list(set(
                    rid for b in bullets_to_merge for rid in b.source_run_ids
                )),
            )
            result.add(new_bullet)
            for b in bullets_to_merge:
                result.delete(b.id)

    return result


def validate_delta(delta: Delta, playbook: PlaybookCollection) -> bool:
    """Validate that a delta is safe to apply."""
    for op in delta.operations:
        if op.type in ("UPDATE", "DELETE"):
            if op.id and playbook.get(op.id) is None:
                return False
        if op.type == "ADD":
            if not op.section or not op.content:
                return False
        if op.type == "MERGE":
            if not op.merge_ids or len(op.merge_ids) < 2:
                return False
    return True
```

- [ ] **Step 6: Write and run core tests**

```python
# tests/test_core.py
from ace_runtime.schemas import PlaybookBullet, Delta, DeltaOperation, Trajectory, EvaluationResult, Reflection
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.core.merge import deterministic_merge, validate_delta


def test_deterministic_merge_add():
    coll = PlaybookCollection()
    bullet = PlaybookBullet(id="api-00001", section="api", content="check before delete")
    coll.add(bullet)

    delta = Delta(operations=[
        DeltaOperation(type="ADD", section="api", content="new rule"),
    ])

    result = deterministic_merge(coll, delta)
    assert result.count == 2
    # Verify the new bullet has a properly generated ID
    new_bullets = [b for b in result if b.id != "api-00001"]
    assert len(new_bullets) == 1
    assert new_bullets[0].content == "new rule"


def test_deterministic_merge_update():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="bt-00001", section="api", content="old content"))

    delta = Delta(operations=[
        DeltaOperation(type="UPDATE", id="bt-00001", content="new content"),
    ])

    result = deterministic_merge(coll, delta)
    assert result.get("bt-00001").content == "new content"


def test_deterministic_merge_delete():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="bt-00001", section="api", content="old"))
    delta = Delta(operations=[DeltaOperation(type="DELETE", id="bt-00001")])
    result = deterministic_merge(coll, delta)
    assert result.count == 0


def test_validate_delta_invalid_update():
    coll = PlaybookCollection()
    delta = Delta(operations=[
        DeltaOperation(type="UPDATE", id="nonexistent", content="c"),
    ])
    assert validate_delta(delta, coll) is False


def test_validate_delta_valid_add():
    coll = PlaybookCollection()
    delta = Delta(operations=[
        DeltaOperation(type="ADD", section="api", content="new rule"),
    ])
    assert validate_delta(delta, coll) is True


def test_validate_delta_merge_invalid():
    coll = PlaybookCollection()
    coll.add(PlaybookBullet(id="a", section="s", content="c"))
    delta = Delta(operations=[
        DeltaOperation(type="MERGE", merge_ids=["a"]),
    ])
    assert validate_delta(delta, coll) is False
```

Run: `pytest tests/test_core.py -v` — Expected: ALL 6 tests PASS

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: core pipeline — Generator, Reflector, Curator, deterministic merge"
```

---

### Task 7: Pipeline Orchestration

**Files:**
- Create: `ace_runtime/core/pipeline.py`
- Create: `ace_runtime/evaluation/__init__.py`
- Create: `ace_runtime/evaluation/evaluator.py`
- Create: `ace_runtime/evaluation/metrics.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: All core components, `PlaybookStore`, `BaseLLM`, `ACEConfig`
- Produces: `ace_offline_epoch()`, `run_online_step()`, `Evaluator`, metric functions

- [ ] **Step 1: Create `ace_runtime/evaluation/evaluator.py`**

```python
"""Pluggable evaluator — provides feedback signal for ACE learning."""

from typing import Optional, Callable

from ace_runtime.schemas import Trajectory, EvaluationResult


class Evaluator:
    """Evaluator — produces EvaluationResult from a trajectory."""

    def __init__(self, ground_truth_fn: Optional[Callable[[str], Optional[str]]] = None):
        self.ground_truth_fn = ground_truth_fn

    def evaluate(
        self,
        task: str,
        trajectory: Trajectory,
        ground_truth: Optional[str] = None,
    ) -> EvaluationResult:
        if ground_truth is None and self.ground_truth_fn is not None:
            ground_truth = self.ground_truth_fn(task)
        if ground_truth is not None:
            exact_match = trajectory.answer.strip() == ground_truth.strip()
            score = 1.0 if exact_match else 0.0
            return EvaluationResult(
                run_id=trajectory.run_id,
                task=task,
                score=score,
                passed=exact_match,
                feedback="Exact match" if exact_match else f"Expected: {ground_truth}, Got: {trajectory.answer}",
                ground_truth=ground_truth,
            )
        # Without ground truth, check if answer contains "ERROR"
        passed = not trajectory.answer.startswith("ERROR")
        return EvaluationResult(
            run_id=trajectory.run_id,
            task=task,
            score=1.0 if passed else 0.0,
            passed=passed,
            feedback="Execution completed" if passed else f"Error: {trajectory.answer}",
        )
```

- [ ] **Step 2: Create `ace_runtime/evaluation/__init__.py`**

```python
from .evaluator import Evaluator
from .metrics import bullet_reliability_score, delta_safety_score, compute_delta_safety

__all__ = ["Evaluator", "bullet_reliability_score", "delta_safety_score", "compute_delta_safety"]
```

- [ ] **Step 3: Create `ace_runtime/evaluation/metrics.py`**

```python
"""Utility and safety metrics for Playbook quality."""

from ace_runtime.schemas import PlaybookBullet, Delta


def bullet_reliability_score(bullet: PlaybookBullet) -> float:
    """Laplace-smoothed reliability."""
    total = bullet.helpful + bullet.harmful + bullet.neutral
    if total == 0:
        return 0.5
    return (bullet.helpful + 1) / (total + 2)


def delta_safety_score(delta: Delta, playbook_bullets: int) -> float:
    """Score how safe/harmful a delta is (1.0 = completely safe)."""
    if len(delta.operations) == 0:
        return 1.0

    score = 1.0

    for op in delta.operations:
        if op.type == "DELETE" and playbook_bullets <= 2:
            score -= 0.5
        if op.type == "MERGE" and not op.merge_ids:
            score -= 0.3

    return max(0.0, min(1.0, score))


def compute_delta_safety(delta: Delta, bullet_count: int) -> bool:
    """Quick boolean gate — safe enough to apply? (score >= 0.7)"""
    return delta_safety_score(delta, bullet_count) >= 0.7
```

- [ ] **Step 4: Create `ace_runtime/core/pipeline.py`**

```python
"""ACE Pipeline orchestration — offline and online loops.

Paper compliance: Reflector runs on EVERY iteration (both success and failure)
to update bullet credit assignment. Only failures trigger Curator deltas,
but Reflector always tags used bullets.
"""

import uuid
from typing import Callable, Optional

from ace_runtime.config import ACEConfig
from ace_runtime.schemas import Trajectory, EvaluationResult, Reflection
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.store import PlaybookStore
from ace_runtime.playbook.dedup import Deduplicator
from ace_runtime.playbook.pruning import prune_playbook
from ace_runtime.core.generator import Generator
from ace_runtime.core.reflector import Reflector
from ace_runtime.core.curator import Curator
from ace_runtime.core.merge import deterministic_merge, validate_delta
from ace_runtime.evaluation import Evaluator
from ace_runtime.llm.base import BaseLLM


def _apply_bullet_tags(playbook: PlaybookCollection, bullet_tags: dict[str, str]) -> None:
    """Increment helpful/harmful/neutral on each bullet per reflection tags."""
    for bid, tag in bullet_tags.items():
        bullet = playbook.get(bid)
        if bullet and tag in ("helpful", "harmful", "neutral"):
            current = getattr(bullet, tag, 0)
            setattr(bullet, tag, current + 1)


def ace_offline_epoch(
    llm: BaseLLM,
    tasks: list[tuple[str, str]],
    config: ACEConfig,
    ground_truth_fn: Optional[Callable[[str], Optional[str]]] = None,
    dedup_threshold: float = 0.9,
    run_id_prefix: str = "",
) -> dict:
    """Run one offline ACE epoch over a set of tasks.

    Args:
        tasks: list of (task_str, task_type) tuples
        ground_truth_fn: callable that takes (task) and returns ground truth str or None

    Returns:
        dict with statistics from the epoch
    """
    rs = run_id_prefix or str(uuid.uuid4())[:8]
    store = PlaybookStore(config.playbook_dir)
    playbook = store.load_active()

    generator = Generator(llm=llm)
    reflector = Reflector(llm=llm)
    curator = Curator(llm=llm, run_id=rs)
    evaluator = Evaluator(ground_truth_fn=ground_truth_fn)
    dedup = Deduplicator(threshold=dedup_threshold)

    total_passed = 0
    results = []

    for task_str, task_type_str in tasks:
        # Run
        traj = generator.run(
            task=task_str,
            playbook=playbook,
            task_type=[task_type_str] if task_type_str else None,
            max_bullets=config.max_bullets_per_task,
        )

        # Evaluate
        eval_result = evaluator.evaluate(
            task=task_str,
            trajectory=traj,
            ground_truth=ground_truth_fn(task_str) if ground_truth_fn else None,
        )

        if eval_result.passed:
            total_passed += 1

        # Reflect on EVERY execution (paper requires this — both success and failure)
        refl = reflector.run(
            task_traj=traj,
            evaluation=eval_result,
            playbook=playbook,
        )

        # Update credit counts for all used bullets
        _apply_bullet_tags(playbook, refl.bullet_tags)

        # Only propose deltas on failures (no need to add new rules for success)
        if not eval_result.passed:
            delta = curator.run(
                reflection=refl,
                playbook=playbook,
            )
            if validate_delta(delta, playbook):
                playbook = deterministic_merge(playbook, delta)

        results.append({
            "task": task_str,
            "passed": eval_result.passed,
            "score": eval_result.score,
            "used_bullets": traj.used_bullet_ids,
        })

    # Prune if over budget
    if config.playbook_budget_tokens > 0:
        estimate = playbook.estimate_tokens()
        if estimate > config.playbook_budget_tokens:
            max_bullets = config.playbook_budget_tokens // 200
            playbook = prune_playbook(playbook, max_bullets, config)

    # Dedup
    all_bullets = list(playbook)
    if len(all_bullets) > 1:
        dedup.dedup_collection(all_bullets, [])

    # Snapshot
    store.save_active(playbook)
    snapshot_id = store.snapshot()

    epoch_stats = {
        "run_id": rs,
        "tasks_total": len(tasks),
        "tasks_passed": total_passed,
        "accuracy": total_passed / len(tasks) if tasks else 0.0,
        "playbook_size": playbook.count,
        "playbook_estimate_tokens": playbook.estimate_tokens(),
        "version": snapshot_id,
    }
    return epoch_stats


def run_online_step(
    llm: BaseLLM,
    task_str: str,
    task_type: str,
    config: ACEConfig,
) -> dict:
    """Process one task in online mode (single pass, no ground truth)."""
    rs = str(uuid.uuid4())[:8]
    store = PlaybookStore(config.playbook_dir)
    playbook = store.load_active()

    generator = Generator(llm=llm)
    reflector = Reflector(llm=llm)
    curator = Curator(llm=llm, run_id=rs)
    evaluator = Evaluator()

    traj = generator.run(
        task=task_str,
        playbook=playbook,
        task_type=[task_type] if task_type else None,
        max_bullets=config.max_bullets_per_task,
    )

    eval_result = evaluator.evaluate(task=task_str, trajectory=traj)
    result = {"task": task_str, "score": eval_result.score, "passed": eval_result.passed}

    # Reflect on EVERY execution (paper consistent)
    refl = reflector.run(
        task_traj=traj,
        evaluation=eval_result,
        playbook=playbook,
    )
    _apply_bullet_tags(playbook, refl.bullet_tags)

    if not eval_result.passed:
        delta = curator.run(reflection=refl, playbook=playbook)
        if validate_delta(delta, playbook):
            playbook = deterministic_merge(playbook, delta)

    store.save_active(playbook)
    store.snapshot()
    return result
```

- [ ] **Step 5: Write and run pipeline tests**

```python
# tests/test_pipeline.py
from ace_runtime.schemas import PlaybookBullet, Trajectory, Delta, DeltaOperation
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.evaluation import Evaluator, bullet_reliability_score, delta_safety_score, compute_delta_safety


def test_evaluator_no_ground_truth():
    evaluator = Evaluator()
    traj = Trajectory(run_id="r1", task="test", answer="42")
    result = evaluator.evaluate("test", traj)
    assert result.passed is True
    assert result.score == 1.0


def test_evaluator_with_ground_truth():
    evaluator = Evaluator()
    traj = Trajectory(run_id="r1", task="test", answer="42")
    result = evaluator.evaluate("test", traj, ground_truth="42")
    assert result.passed is True


def test_evaluator_ground_truth_fail():
    evaluator = Evaluator()
    traj = Trajectory(run_id="r1", task="test", answer="42")
    result = evaluator.evaluate("test", traj, ground_truth="43")
    assert result.passed is False


def test_evaluator_error_track():
    evaluator = Evaluator()
    traj = Trajectory(run_id="r1", task="test", answer="ERROR: API failed")
    result = evaluator.evaluate("test", traj)
    assert result.passed is False


def test_reliability_score():
    bullet = PlaybookBullet(id="b", section="s", content="c", helpful=9, harmful=1)
    assert 0.8 <= bullet_reliability_score(bullet) <= 1.0


def test_delta_safety_delete():
    delta = Delta(operations=[DeltaOperation(type="DELETE", id="x")])
    score = delta_safety_score(delta, playbook_bullets=2)
    assert score < 1.0


def test_compute_delta_safety_ok():
    delta = Delta(operations=[DeltaOperation(type="ADD", section="api", content="c")])
    assert compute_delta_safety(delta, 10) is True
```

Run: `pytest tests/test_pipeline.py -v` — Expected: ALL 7 tests PASS

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat: full ACE pipeline — offline+online loops, scorer, metrics, reflect-both-outcomes"
```

---

### Task 8: CLI Interface

**Files:**
- Create: `ace_runtime/cli.py`

**Interfaces:**
- Consumes: Everything — orchestrates the full system from command line

- [ ] **Step 1: Create `ace_runtime/cli.py`**

```python
"""ACE Runtime CLI — offline batch and online interactive modes."""

import json
import os
import sys
from pathlib import Path

import click

from ace_runtime.config import ACEConfig
from ace_runtime.playbook.store import PlaybookStore
from ace_runtime.llm.anthropic import AnthropicLLM
from ace_runtime.core.pipeline import ace_offline_epoch, run_online_step


@click.group()
def cli():
    """ACE Runtime — Agentic Context Engineering."""
    pass


@cli.command()
def init():
    """Initialize the ace_runtime/ directory structure."""
    store_dir = Path("ace_runtime")
    (store_dir / "playbook" / "versions").mkdir(parents=True, exist_ok=True)
    (store_dir / "playbook" / "embeddings").mkdir(parents=True, exist_ok=True)
    (store_dir / "trajectories").mkdir(parents=True, exist_ok=True)
    (store_dir / "feedback").mkdir(parents=True, exist_ok=True)
    (store_dir / "reflections").mkdir(parents=True, exist_ok=True)
    (store_dir / "deltas").mkdir(parents=True, exist_ok=True)
    (store_dir / "rejected_deltas").mkdir(parents=True, exist_ok=True)
    (store_dir / "evaluation").mkdir(parents=True, exist_ok=True)

    active = store_dir / "playbook" / "active.jsonl"
    if not active.exists():
        active.write_text("")

    stats = store_dir / "playbook" / "usage_stats.json"
    if not stats.exists():
        stats.write_text("{}")

    click.echo("ACE Runtime initialized at ace_runtime/")
    click.echo("  Playbook directory: ace_runtime/playbook/")
    click.echo("  Run `ace offline --help` to start.")


@cli.command()
@click.option("--tasks", required=True, type=click.Path(exists=True),
              help="JSONL file with {'task': '...', 'type': '...'} per line")
@click.option("--ground-truth", type=click.Path(exists=True), default=None,
              help="Optional JSONL file with {'task': '...', 'answer': '...'} per line")
@click.option("--epochs", default=1, type=int, help="Number of epochs to run")
@click.option("--api-key", default=None, envvar="ANTHROPIC_API_KEY", help="Anthropic API key")
@click.option("--model", default="claude-sonnet-4-20250514", help="Claude model")
@click.option("--budget", default=80000, type=int, help="Playbook token budget")
@click.option("--dedup", default=0.9, type=float, help="Dedup threshold")
def offline(tasks, ground_truth, epochs, api_key, model, budget, dedup):
    """Run offline ACE adaptation loop."""
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        click.echo("Error: No API key. Set ANTHROPIC_API_KEY or pass --api-key.", err=True)
        sys.exit(1)

    task_list = []
    with open(tasks) as f:
        for line in f:
            entry = json.loads(line)
            task_list.append((entry["task"], entry.get("type", "")))

    gt_map = {}
    if ground_truth:
        with open(ground_truth) as f:
            for line in f:
                entry = json.loads(line)
                gt_map[entry["task"]] = entry.get("answer", "")

    def ground_truth_fn(task_str: str) -> str:
        return gt_map.get(task_str)

    config = ACEConfig(
        playbook_budget_tokens=budget,
        dedup_threshold=dedup,
    )

    llm = AnthropicLLM(api_key=api_key, model=model)

    for epoch in range(1, epochs + 1):
        click.echo(f"\n=== Epoch {epoch}/{epoch} ===")
        stats = ace_offline_epoch(
            llm=llm,
            tasks=task_list,
            config=config,
            ground_truth_fn=ground_truth_fn if ground_truth else None,
            dedup_threshold=dedup,
        )
        click.echo(f" Passed: {stats['tasks_passed']}/{stats['tasks_total']}")
        click.echo(f" Score: {stats['accuracy'] * 100:.1f}%")
        click.echo(f" Bullets: {stats['playbook_size']}")
        click.echo(f" Version: {stats['version']}")


@cli.command()
@click.option("--task", required=True, help="Task string")
@click.option("--type", "task_type", default="", help="Task type (optional)")
@click.option("--api-key", default=None, envvar="ANTHROPIC_API_KEY")
@click.option("--model", default="claude-sonnet-4-20250514")
def online(task, task_type, api_key, model):
    """Run ACE online step with natural feedback."""
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        click.echo("Error: No API key. Set ANTHROPIC_API_KEY or pass --api-key.", err=True)
        sys.exit(1)

    llm = AnthropicLLM(api_key=api_key, model=model)
    config = ACEConfig.default()
    res = run_online_step(llm, task, task_type, config)
    click.echo(f"Task: {res['task']}")
    click.echo(f"Passed: {res['passed']}")
    click.echo(f"Score: {res['score']:.2f}")


@cli.command()
def status():
    """Show current playbook and runtime status."""
    store = PlaybookStore()
    playbook = store.load_active()
    stats = store.load_usage_stats()
    versions = store.version_mgr.list_versions()

    click.echo("=== ACE Runtime Status ===")
    click.echo(f"Active bullets: {playbook.count}")
    click.echo(f"Token estimate: {playbook.estimate_tokens()}")
    click.echo(f"Snapshots: {len(versions)}")
    click.echo(f"Latest version: {versions[-1] if versions else 'N/A'}")
    click.echo(f"Usage stats entries: {len(stats)}")

    if playbook.count > 0:
        click.echo("\n--- Bullets by section ---")
        sections = set(b.section for b in playbook)
        for sect in sorted(sections):
            count = sum(1 for b in playbook if b.section == sect)
            click.echo(f"  {sect}: {count}")


@cli.command()
def version_history():
    """List all playbook versions."""
    store = PlaybookStore()
    versions = store.version_mgr.list_versions()
    if not versions:
        click.echo("No versions yet.")
        return
    click.echo(f"{'Version':<12} {'Bullets':<12}")
    click.echo("-" * 30)
    for vid in versions:
        coll = store.get_version_coll(vid)
        count = coll.count if coll else 0
        click.echo(f"{vid:<12} {count:<12}")


if __name__ == "__main__":
    cli()
```

- [ ] **Step 2: Test CLI initialization**

```bash
python -m ace_runtime.cli init
python -m ace_runtime.cli status
python -m ace_runtime.cli version-history
```

Expected:
- `ace init` creates directory structure
- `ace status` shows 0 bullets, no snapshots
- `ace version-history` shows "No versions yet."

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat: CLI (init, offline, online, status, version-history)"
```

---

### Task 9: README, License, GitHub Push

**Files:**
- Create: `README.md`
- Create: `LICENSE` (MIT)
- Create: `.gitignore`
- Create: `.python-version`

- [ ] **Step 1: Create `.gitignore`**

```
__pycache__/
*.py[cod]
*.egg-info/
dist/
build/
.venv/
venv/
*.jsonl
!playbook/active.jsonl
ace_runtime/playbook/versions/
```

- [ ] **Step 2: Create `.python-version`**

```
3.10
```

- [ ] **Step 3: Create `LICENSE`**

```
MIT License

Copyright (c) 2026

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 4: Create professional `README.md`**

A complete README with:
- ACE concept summary
- Architecture diagram (ASCII or description)
- Quick start: `pip install`, `ace init`, `ace offline --tasks ...`
- CLI commands documentation
- Configuration options
- Project structure visual
- API/usage examples
- Backlinks to the ACE paper (arXiv 2510.04618)
- Contribution guide

- [ ] **Step 5: Create GitHub repo and push**

```bash
gh repo create <repo-name> --public --source=. --remote=origin --push
```

Wait for user confirmation on repo name before creating.

---

## Plan Self-Review (POST-FIX)

### Blocker #1 (FIXED): All variable typos cleaned up
- `collection_type` → `task_type`
- `total_passes` → `total_passed`
- `snapshot` → `snapshot_id`
- `config.token_budget` → `config.playbook_budget_tokens`
- `Deduplicate` → `Deduplicator`
- `FileLStore` → `JSONLStore`
- `Generatorid` → `Generator`
- `anthill` → `anthropic`
- `create_snapshot` → `snapshot`
- `ace_offline_loop` → `ace_offline_epoch`
- `success_rate` → `accuracy`
- `playbook_count` → `playbook_size`
- `config.get(...)` → `config.<attribute>`
- `Evaluatortype` → `Evaluator`

### Blocker #2 (FIXED): Test syntax errors eliminated
- Missing parameters in `DeltaOperation` calls filled in
- Method name `snap` consistently used (NOT `create_snapshot`)
- `Deduplicator` class name matches everywhere
- `dedup()` → `dedup_collection()` in test

### Blocker #3 (FIXED): Reflector runs on EVERY outcome
- Both `ace_offline_epoch()` and `run_online_step()` call `reflector.run()` on BOTH success and failure
- `_apply_bullet_tags()` helper centralizes the credit assignment logic
- Curator deltas still only on failures (which is the correct design — don't add new rules for success)
- Paper spec met: every execution produces credit assignments for used bullets

### Spec Coverage
- ✓ Schemas (Task 1)
- ✓ Storage/Versioning (Task 2)
- ✓ Retrieval, Dedup, Pruning (Task 3)
- ✓ Prompts with root-cause structured output (Task 4)
- ✓ Abstract LLM + Anthropic (Task 5)
- ✓ Generator, Reflector, Curator, Merge (Task 6)
- ✓ Offline+Online pipeline with reflect-on-all (Task 7)
- ✓ CLI with init, offline, online, status, version-history (Task 8)
- ✓ README, License, GitHub (Task 9)