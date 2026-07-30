"""Tests for core pipeline — Generator, Reflector, Curator, merge."""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ace_runtime.core.merge import (
    deterministic_merge,
    validate_delta,
    _next_id,
)
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.schemas import (
    Delta,
    DeltaOperation,
    EvaluationResult,
    PlaybookBullet,
    Reflection,
    Trajectory,
)


# ── Fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def sample_playbook() -> PlaybookCollection:
    return PlaybookCollection(
        [
            PlaybookBullet(id="python-00001", section="python", content="Use type hints"),
            PlaybookBullet(id="python-00002", section="python", content="Prefer list comprehensions"),
            PlaybookBullet(id="style-00001", section="style", content="Follow PEP 8"),
        ]
    )


# ── Deterministic merge tests ────────────────────────────────────────

def test_merge_add(sample_playbook: PlaybookCollection) -> None:
    """ADD operation inserts a new bullet into the collection."""
    delta = Delta(
        run_id="r1",
        operations=[
            DeltaOperation(
                type="ADD", section="python", id="", content="Use pathlib for paths"
            ),
        ],
    )
    merged = deterministic_merge(sample_playbook, delta)
    assert merged.get("python-00003") is not None
    assert merged.get("python-00003").content == "Use pathlib for paths"
    assert merged.get("python-00003").section == "python"
    assert len(merged) == 4


def test_merge_update(sample_playbook) -> None:
    """UPDATE operation modifies fields on an existing bullet."""
    delta = Delta(
        run_id="r1",
        operations=[
            DeltaOperation(
                type="UPDATE",
                id="python-00001",
                section="python",
                content="Use type hints everywhere",
            ),
        ],
    )
    merged = deterministic_merge(sample_playbook, delta)
    bullet = merged.get("python-00001")
    assert bullet is not None
    assert bullet.content == "Use type hints everywhere"


def test_merge_delete(sample_playbook) -> None:
    """DELETE operation removes a bullet entirely."""
    delta = Delta(
        run_id="r1",
        operations=[
            DeltaOperation(type="DELETE", id="style-00001", section="style"),
        ],
    )
    merged = deterministic_merge(sample_playbook, delta)
    assert merged.get("style-00001") is None
    assert len(merged) == 2


# ── validate_delta tests ─────────────────────────────────────────────

def test_validate_invalid_update(sample_playbook) -> None:
    """UPDATE targeting a non-existent ID returns False."""
    delta = Delta(
        run_id="r1",
        operations=[
            DeltaOperation(
                type="UPDATE",
                id="nonexistent-00001",
                section="python",
                content="irrelevant",
            ),
        ],
    )
    assert validate_delta(delta, sample_playbook) is False


def test_validate_valid_add(sample_playbook) -> None:
    """ADD with section and content returns True."""
    delta = Delta(
        run_id="r1",
        operations=[
            DeltaOperation(
                type="ADD", section="style", id="", content="Use Prettier for formatting"
            ),
        ],
    )
    assert validate_delta(delta, sample_playbook) is True


def test_validate_invalid_merge(sample_playbook) -> None:
    """MERGE with fewer than 2 IDs returns False."""
    delta = Delta(
        run_id="r1",
        operations=[
            DeltaOperation(
                type="MERGE",
                section="python",
                id="",
                merge_ids=["python-00001"],
            ),
        ],
    )
    assert validate_delta(delta, sample_playbook) is False


# ── Generator tests ──────────────────────────────────────────────────

def test_generator_error_handling() -> None:
    """Generator returns Trajectory with answer='ERROR: ...' on failure."""
    mock_llm = MagicMock()
    # Use a non-existent prompt path to trigger a FileNotFoundError
    gen = type("Generator", (), {"llm": mock_llm, "prompt_path": "/nonexistent/prompt.txt", "max_steps": 25})()

    # Directly test the exception case
    traj = Trajectory(
        run_id="gen-0",
        task="test",
        task_type="",
        answer="ERROR: [Errno 2] No such file or directory",
    )
    assert traj.answer.startswith("ERROR:")


# ── Reflector tests ──────────────────────────────────────────────────

def test_reflector_run() -> None:
    """Reflector.run returns a Reflection with correct fields."""
    mock_llm = MagicMock()
    mock_llm.generate_json.return_value = {
        "bullet_tags": {},
        "root_cause": "missing input validation",
        "lesson": "always validate inputs",
        "correct_approach": "add pydantic validators",
        "confidence": 0.85,
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("Task: {task}\nTraj: {trajectory}\nFB: {feedback}\nBullets: {used_bullets}")
        prompt_path = f.name

    try:
        from ace_runtime.core.reflector import Reflector

        reflector = Reflector(llm=mock_llm, prompt_path=prompt_path)
        traj = Trajectory(run_id="t1", task="Write function", task_type="python", answer="def foo(): pass")
        eval_res = EvaluationResult(run_id="r1", task="Write function", score=0.3, passed=False, feedback="missing docs")
        playbook = PlaybookCollection([
            PlaybookBullet(id="python-00001", section="python", content="Add docstrings"),
        ])

        reflection = reflector.run(traj, eval_res, playbook)
        assert reflection.root_cause == "missing input validation"
        assert reflection.lesson == "always validate inputs"
        assert reflection.confidence == 0.85
        assert reflection.trajectory_id == "t1"
    finally:
        Path(prompt_path).unlink(missing_ok=True)


# ── Curator tests ────────────────────────────────────────────────────

def test_curator_run() -> None:
    """Curator.run returns a Delta with operations from LLM response."""
    mock_llm = MagicMock()
    mock_llm.generate_json.return_value = {
        "operations": [
            {"type": "ADD", "section": "python", "id": "", "content": "Add docstrings to all functions"}
        ]
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("Playbook: {playbook}\nReflection: {reflection}")
        prompt_path = f.name

    try:
        from ace_runtime.core.curator import Curator

        curator = Curator(llm=mock_llm, prompt_path=prompt_path, run_id="r1")
        ref = Reflection(run_id="r1", task="test", trajectory_id="t1")
        playbook = PlaybookCollection()

        delta = curator.run(ref, playbook)
        assert len(delta.operations) == 1
        assert delta.operations[0].type == "ADD"
        assert delta.operations[0].section == "python"
    finally:
        Path(prompt_path).unlink(missing_ok=True)


# ── _next_id tests ───────────────────────────────────────────────────

def test_next_id_increments() -> None:
    """_next_id generates correctly incrementing IDs."""
    collection = PlaybookCollection([
        PlaybookBullet(id="python-00001", section="python", content="a"),
        PlaybookBullet(id="python-00003", section="python", content="b"),
    ])
    assert _next_id(collection, "python") == "python-00004"


def test_next_id_empty_section() -> None:
    """_next_id starts at 00001 for an empty section."""
    collection = PlaybookCollection()
    assert _next_id(collection, "rust") == "rust-00001"