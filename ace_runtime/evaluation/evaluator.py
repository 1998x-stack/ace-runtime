"""Evaluator — assesses trajectory outputs against ground truth or error markers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Optional

from ace_runtime.schemas import EvaluationResult, Trajectory


class Evaluator:
    """Evaluates a trajectory's answer against optional ground truth.

    Parameters
    ----------
    ground_truth_fn : Callable[[str], Any] | None
        Optional function to extract ground truth from a task string.
        If provided, it is called with the task string to obtain the
        expected answer.
    """

    def __init__(
        self, ground_truth_fn: Callable[[str], Any] | None = None
    ) -> None:
        self._ground_truth_fn = ground_truth_fn

    def evaluate(
        self,
        task: str,
        trajectory: Trajectory,
        ground_truth: Any | None = None,
    ) -> EvaluationResult:
        """Evaluate *trajectory* against *ground_truth*.

        Behaviour
        ---------
        1. If *ground_truth* is provided (not None): exact-match comparison.
           Score is 1.0 if ``trajectory.answer == str(ground_truth)``,
           otherwise 0.0.
        2. If *ground_truth* is None:
            - If ``trajectory.answer`` starts with ``"ERROR"`` → score 0.0,
              passed=False.
            - Otherwise → score 1.0, passed=True (no GT available).

        Parameters
        ----------
        task : str
            The original task description.
        trajectory : Trajectory
            The completed trajectory to evaluate.
        ground_truth : str | None
            Optional expected answer string.

        Returns
        -------
        EvaluationResult
        """
        answer = trajectory.answer or ""

        if ground_truth is not None:
            passed = answer.strip() == str(ground_truth).strip()
            score = 1.0 if passed else 0.0
            feedback = None if passed else f"Expected '{ground_truth}', got '{answer}'"
            return EvaluationResult(
                run_id=trajectory.run_id,
                task=task,
                score=score,
                passed=passed,
                feedback=feedback,
                ground_truth=str(ground_truth),
            )
        else:
            # No ground truth: just check for errors
            if answer.startswith("ERROR"):
                return EvaluationResult(
                    run_id=trajectory.run_id,
                    task=task,
                    score=0.0,
                    passed=False,
                    feedback=f"Trajectory returned an error: {answer}",
                )
            return EvaluationResult(
                run_id=trajectory.run_id,
                task=task,
                score=1.0,
                passed=True,
                feedback=None,
            )