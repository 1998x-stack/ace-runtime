"""Core Pydantic v2 schemas for ACE Runtime."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


def _utc_now() -> str:
    """Return current UTC ISO-8601 timestamp string."""
    return datetime.now(timezone.utc).isoformat()


class PlaybookBullet(BaseModel):
    """A single entry in the playbook knowledge base."""

    id: str
    section: str
    content: str
    helpful: int = 0
    harmful: int = 0
    neutral: int = 0
    task_types: List[str] = Field(default_factory=list)
    source_run_ids: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=_utc_now)
    updated_at: str = Field(default_factory=_utc_now)

    @property
    def reliability(self) -> float:
        """Calculate reliability score using Laplace smoothing."""
        total = self.helpful + self.harmful + self.neutral
        return (self.helpful + 1) / (total + 2)


class BulletTag(BaseModel):
    """Tag for categorizing bullet entries."""


class PlaybookVersion(BaseModel):
    """A versioned snapshot of the playbook."""

    version_id: str
    bullet_count: int
    total_tokens_estimate: int
    created_at: str = Field(default_factory=_utc_now)
    parent_version: Optional[str] = None
    run_id: Optional[str] = None


DeltaOperationType = Literal["ADD", "UPDATE", "DELETE", "MERGE"]


class DeltaOperation(BaseModel):
    """A single atomic change to the playbook."""

    type: DeltaOperationType
    section: str
    id: str
    content: Optional[str] = None
    merge_ids: List[str] = Field(default_factory=list)
    reason: Optional[str] = None


class Delta(BaseModel):
    """A collection of operations representing a playbook change-set."""

    operations: List[DeltaOperation]
    run_id: str
    created_at: str = Field(default_factory=_utc_now)


class Step(BaseModel):
    """A single step in a trajectory."""

    action: str
    input: Optional[str] = None
    output: Optional[str] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    observation: Optional[str] = None
    started_at: str = Field(default_factory=_utc_now)
    finished_at: Optional[str] = None


class Trajectory(BaseModel):
    """A complete problem-solving run."""

    run_id: str
    task: str
    task_type: str
    steps: List[Step] = Field(default_factory=list)
    answer: Optional[str] = None
    used_bullet_ids: List[str] = Field(default_factory=list)
    started_at: str = Field(default_factory=_utc_now)
    finished_at: Optional[str] = None


class Reflection(BaseModel):
    """A reflective analysis of a trajectory."""

    run_id: str
    task: str
    trajectory_id: str
    bullet_tags: Dict[str, BulletTag] = Field(default_factory=dict)
    root_cause: Optional[str] = None
    lesson: Optional[str] = None
    correct_approach: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    created_at: str = Field(default_factory=_utc_now)


class EvaluationResult(BaseModel):
    """The result of evaluating a trajectory."""

    run_id: str
    task: str
    score: float = Field(ge=0.0, le=1.0, default=0.0)
    passed: bool = False
    feedback: Optional[str] = None
    ground_truth: Optional[str] = None
    created_at: str = Field(default_factory=_utc_now)