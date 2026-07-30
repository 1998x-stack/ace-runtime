"""Configuration models for ACE Runtime."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ACEConfig(BaseModel):
    """Runtime configuration for the ACE engine.

    Uses dot-access. Field names match YAML config keys.
    """

    playbook_budget_tokens: int = Field(default=8000, ge=1)
    max_steps_per_run: int = Field(default=25, ge=1)
    model: str = "claude-sonnet-4-20250514"
    api_key: Optional[str] = None
    verbose: bool = False
    data_dir: str = "./ace_data"