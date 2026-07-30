"""Configuration models for ACE Runtime."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ACEConfig(BaseModel):
    """Runtime configuration for the ACE engine.

    Uses dot-access. Field names match YAML config keys.
    """

    # General
    playbook_budget_tokens: int = Field(default=8000, ge=1)
    max_steps_per_run: int = Field(default=25, ge=1)
    model: str = "claude-sonnet-4-20250514"
    api_key: Optional[str] = None
    verbose: bool = False
    data_dir: str = "./ace_data"

    # Pruning
    prune_recency_weight: float = Field(default=0.3, ge=0.0, le=1.0)
    prune_utility_threshold: float = Field(default=0.1, ge=0.0, le=1.0)

    # Dedup
    dedup_threshold: float = Field(default=0.9, ge=0.0, le=1.0)