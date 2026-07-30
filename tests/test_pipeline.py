"""Tests for pipeline, evaluator, and metrics modules."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ace_runtime.config import ACEConfig
from ace_runtime.core.merge import deterministic_merge
from ace_runtime.evaluation import (
    Evaluator,
    bullet_reliability_score,
    compute_delta_safety,
    delta_safety_score,
)
from ace_runtime.evaluation.evaluator import Evaluator
from ace_runtime.evaluation.metrics import (
    bullet_reliability_score,
    compute_delta_safety,
    delta_safety_score,
)
from ace_runtime.core.pipeline import ace_offline_epoch, run_online_step
from ace_runtime.schemas import (
    Delta,
    DeltaOperation,
    EvaluationResult,
    PlaybookBullet,
    Trajectory,
)


# ══════════════════════════════════════════════════════════════════════
# Evaluator tests
# ══════════════════════════════════════════════════════════════════════


class TestEvaluator:
    """Tests for the Evaluator class."""

    def test_eval_no_gt_passes(self) -> None:
        """Evaluator returns passed=True, score=1.0 when no GT and no error."""
        evaluator = Evaluator()
        traj = Trajectory(run_id="r1", task="add two numbers", task_type="", answer="42")
        result = evaluator.evaluate(task="add two numbers", trajectory=traj, ground_truth=None)
        assert result.passed is True
        assert result.score == 1.0
        assert result.feedback is None

    def test_eval_no_gt_fails_on_error(self) -> None:
        """Evaluator returns passed=False when answer starts with ERROR."""
        evaluator = Evaluator()
        traj = Trajectory(run_id="r2", task="crash test", task_type="py", answer="ERROR: something broke")
        result = evaluator.evaluate(task="crash test", trajectory=traj, ground_truth=None)
        assert result.passed is False
        assert result.score == 0.0
        assert "ERROR" in (result.feedback or "")

    def test_eval_with_gt_pass(self) -> None:
        """Evaluator returns passed=True when answer matches GT."""
        evaluator = Evaluator()
        traj = Trajectory(run_id="r3", task="add", task_type="math", answer="5")
        result = evaluator.evaluate(task="add", trajectory=traj, ground_truth="5")
        assert result.passed is True
        assert result.score == 1.0
        assert result.ground_truth == "5"

    def test_eval_with_gt_fail(self) -> None:
        """Evaluator returns passed=False when answer mismatches GT."""
        evaluator = Evaluator()
        traj = Trajectory(run_id="r4", task="add", task_type="math", answer="7")
        result = evaluator.evaluate(task="add", trajectory=traj, ground_truth="5")
        assert result.passed is False
        assert result.score == 0.0
        assert result.ground_truth == "5"

    def test_eval_error_track(self) -> None:
        """Evaluator treats ERROR answers as failed even without GT."""
        evaluator = Evaluator()
        traj = Trajectory(run_id="r5", task="err_test", task_type="", answer="ERROR: timeout")
        result = evaluator.evaluate(task="err_test", trajectory=traj, ground_truth=None)
        assert result.passed is False
        assert result.score == 0.0


# ══════════════════════════════════════════════════════════════════════
# Metrics tests
# ══════════════════════════════════════════════════════════════════════


class TestMetrics:
    """Tests for metrics: bullet_reliability_score, delta_safety_score,
    compute_delta_safety."""

    def test_bullet_reliability_score(self) -> None:
        """bullet_reliability_score returns Laplace-smoothed reliability."""
        bullet = PlaybookBullet(id="t-00001", section="test", content="some rule")
        # Default: helpful=0, harmful=0, neutral=0 → (0+1)/(0+2) = 0.5
        assert bullet_reliability_score(bullet) == 0.5

        bullet.helpful = 5
        bullet.harmful = 1
        bullet.neutral = 2
        # (5+1)/(8+2) = 6/10 = 0.6
        assert bullet_reliability_score(bullet) == 0.6

    def test_delta_safety_delete(self) -> None:
        """delta_safety_score scores operations that reference existing IDs."""
        bullets = [
            PlaybookBullet(id="python-00001", section="python", content="Use type hints"),
            PlaybookBullet(id="python-00002", section="python", content="Prefer f-strings"),
        ]

        # Safe: DELETE of existing bullet
        delta = Delta(
            run_id="r1",
            operations=[DeltaOperation(type="DELETE", id="python-00001", section="python")],
        )
        assert delta_safety_score(delta, bullets) == 1.0

        # Unsafe: DELETE of non-existent bullet
        delta2 = Delta(
            run_id="r2",
            operations=[DeltaOperation(type="DELETE", id="nonexistent", section="python")],
        )
        assert delta_safety_score(delta2, bullets) == 0.0

    def test_delta_safety_mixed(self) -> None:
        """delta_safety_score handles mixed safe/unsafe operations."""
        bullets = [
            PlaybookBullet(id="a-00001", section="a", content="bullet a"),
        ]
        delta = Delta(
            run_id="r3",
            operations=[
                DeltaOperation(type="ADD", section="b", id="", content="new bullet"),  # safe (ADD)
                DeltaOperation(type="UPDATE", id="a-00001", section="a", content="updated"),  # safe
                DeltaOperation(type="DELETE", id="missing", section="a"),  # unsafe
            ],
        )
        # 2 safe / 3 total ≈ 0.666...
        assert delta_safety_score(delta, bullets) == pytest.approx(2.0 / 3.0)

    def test_compute_delta_safety(self) -> None:
        """compute_delta_safety checks IDs against bullet count range."""
        delta = Delta(
            run_id="r1",
            operations=[
                DeltaOperation(type="DELETE", id="x-00001", section="x"),
                DeltaOperation(type="DELETE", id="x-99999", section="x"),
            ],
        )
        # bullet_count=10: x-00001 is ≤10+5, x-99999 is not → 1/2 = 0.5
        assert compute_delta_safety(delta, 10) == 0.5

    def test_compute_delta_safety_empty(self) -> None:
        """compute_delta_safety returns 1.0 for an empty delta."""
        delta = Delta(run_id="r1", operations=[])
        assert compute_delta_safety(delta, 0) == 1.0


# ══════════════════════════════════════════════════════════════════════
# Pipeline tests (integration-style with mocked LLM)
# ══════════════════════════════════════════════════════════════════════


class TestPipeline:
    """Tests for ace_offline_epoch and run_online_step."""

    def _make_prompt_file(self) -> str:
        """Create a temporary prompt template file and return its path."""
        f = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False)
        f.write("Task: {task}\nBullets:\n{bullets}")
        f.close()
        return f.name

    def test_offline_epoch_basic(self) -> None:
        """ace_offline_epoch runs end-to-end with mocked LLM."""
        mock_llm = MagicMock()
        # Generator's run() now calls llm.generate_json() → returns structured answer
        mock_llm.generate_json.return_value = {
            "answer": "42",
            "trajectory_steps": [{"action": "compute", "output": "42"}],
            "used_bullet_ids": [],
            # Also used by Reflector + Curator
            "bullet_tags": {},
            "root_cause": None,
            "lesson": None,
            "correct_approach": None,
            "confidence": 0.5,
            "operations": [],
        }

        prompt_path = self._make_prompt_file()
        config = ACEConfig(playbook_budget_tokens=8000, dedup_threshold=0.9)

        tasks = [("what is 6*7?", "math")]

        with tempfile.TemporaryDirectory() as tmpdir:
            result = ace_offline_epoch(
                llm=mock_llm,
                tasks=tasks,
                config=config,
                playbook_dir=tmpdir,
                prompt_path=prompt_path,
                ground_truth_fn=lambda s: "42",
            )

        assert "accuracy" in result
        assert "playbook_size" in result
        assert "version" in result
        assert Path(prompt_path).exists()
        Path(prompt_path).unlink(missing_ok=True)

    def test_offline_epoch_failure_path(self) -> None:
        """ace_offline_epoch handles failures with curator merge."""
        mock_llm = MagicMock()
        # Generator calls generate_json() — return a wrong answer
        mock_llm.generate_json.return_value = {
            "answer": "wrong",
            "trajectory_steps": [{"action": "compute", "output": "wrong"}],
            "used_bullet_ids": ["math-00001"],
            # Both Reflector and Curator — include bullet_tags + operations
            "bullet_tags": {"math-00001": "harmful"},
            "root_cause": "wrong approach",
            "lesson": "use correct formula",
            "correct_approach": "use 42",
            "confidence": 0.9,
            "operations": [
                {
                    "type": "ADD",
                    "section": "math",
                    "id": "",
                    "content": "remember to use 9 not 7",
                }
            ],
        }

        prompt_path = self._make_prompt_file()
        config = ACEConfig(playbook_budget_tokens=8000)

        from ace_runtime.playbook.models import PlaybookCollection
        from ace_runtime.playbook.store import PlaybookStore

        with tempfile.TemporaryDirectory() as tmpdir:
            # Seed a playbook with one bullet so curator can reference it
            store = PlaybookStore(tmpdir)
            pb = PlaybookCollection([
                PlaybookBullet(id="math-00001", section="math", content="use formula X")
            ])
            store.save_active(pb)

            result = ace_offline_epoch(
                llm=mock_llm,
                tasks=[("what is 2+7?", "math")],
                config=config,
                playbook_dir=tmpdir,
                prompt_path=prompt_path,
                ground_truth_fn=lambda s: "9",
            )

        assert result["accuracy"] == 0.0
        assert result["playbook_size"] >= 1
        assert result["version"] is not None
        Path(prompt_path).unlink(missing_ok=True)

    def test_online_step_passes(self) -> None:
        """run_online_step handles a successful step."""
        mock_llm = MagicMock()
        mock_llm.generate_json.return_value = {
            "answer": "some answer",
            "trajectory_steps": [],
            "used_bullet_ids": [],
            "bullet_tags": {},
            "root_cause": None,
            "lesson": None,
            "correct_approach": None,
            "confidence": 0.5,
            "operations": [],
        }

        prompt_path = self._make_prompt_file()
        config = ACEConfig(playbook_budget_tokens=8000)

        with tempfile.TemporaryDirectory() as tmpdir:
            result = run_online_step(
                llm=mock_llm,
                task_str="echo hello",
                task_type="sh",
                config=config,
                playbook_dir=tmpdir,
                prompt_path=prompt_path,
            )

        assert "accuracy" in result
        assert "playbook_size" in result
        assert "version" in result
        Path(prompt_path).unlink(missing_ok=True)

    def test_online_step_error(self) -> None:
        """run_online_step handles an error-generating trajectory."""
        mock_llm = MagicMock()
        # Generator call — returns error
        mock_llm.generate_json.return_value = {
            "answer": "ERROR: something failed",
            "trajectory_steps": [{"action": "run", "output": "ERROR"}],
            "used_bullet_ids": ["my-00001"],
            # Reflector + Curator response
            "bullet_tags": {"my-00001": "harmful"},
            "root_cause": "error state",
            "lesson": "handle errors",
            "correct_approach": "add try/except",
            "confidence": 0.8,
            "operations": [
                {
                    "type": "ADD",
                    "section": "misc",
                    "id": "",
                    "content": "always wrap risky commands in try/except",
                }
            ],
        }

        prompt_path = self._make_prompt_file()
        config = ACEConfig(playbook_budget_tokens=8000)

        with tempfile.TemporaryDirectory() as tmpdir:
            # Seed a bullet so the harmful tag has a target
            from ace_runtime.playbook.models import PlaybookCollection
            from ace_runtime.playbook.store import PlaybookStore
            store = PlaybookStore(tmpdir)
            store.save_active(PlaybookCollection([
                PlaybookBullet(id="my-00001", section="misc", content="existing bullet")
            ]))

            result = run_online_step(
                llm=mock_llm,
                task_str="run risky command",
                task_type="bash",
                config=config,
                playbook_dir=tmpdir,
                prompt_path=prompt_path,
            )

        assert result["accuracy"] == 0.0
        assert result["playbook_size"] >= 1
        Path(prompt_path).unlink(missing_ok=True)

    def test_apply_bullet_tags_helper(self) -> None:
        """_apply_bullet_tags correctly increments counters."""
        from ace_runtime.core.pipeline import _apply_bullet_tags
        from ace_runtime.playbook.models import PlaybookCollection

        bullet = PlaybookBullet(id="b-001", section="s", content="test")
        playbook = PlaybookCollection([bullet])

        _apply_bullet_tags(playbook, {"b-001": {"tag": "helpful"}})
        assert bullet.helpful == 1

        _apply_bullet_tags(playbook, {"b-001": {"tag": "harmful"}})
        assert bullet.harmful == 1

        _apply_bullet_tags(playbook, {"b-001": {"tag": "neutral"}})
        assert bullet.neutral == 1

        # Unknown tag defaults to neutral
        _apply_bullet_tags(playbook, {"b-001": {"tag": "unknown"}})
        assert bullet.neutral == 2

        # String value
        _apply_bullet_tags(playbook, {"b-001": "helpful"})
        assert bullet.helpful == 2

        # Missing bullet is ignored
        _apply_bullet_tags(playbook, {"nonexistent": {"tag": "helpful"}})