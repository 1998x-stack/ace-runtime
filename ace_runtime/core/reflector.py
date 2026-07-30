"""Reflector — analyses a completed trajectory against evaluation feedback."""

from __future__ import annotations

from ace_runtime.llm.base import BaseLLM
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.schemas import EvaluationResult, Reflection, Trajectory


class Reflector:
    """The Reflector reviews a trajectory with evaluation feedback and
    produces a structured Reflection — including tagging bullets for each
    used playbook bullet."""

    def __init__(self, llm: BaseLLM, prompt_path: str) -> None:
        self.llm = llm
        self.prompt_path = prompt_path

    def run(
        self,
        task_traj: Trajectory,
        evaluation: EvaluationResult,
        playbook: PlaybookCollection,
    ) -> Reflection:
        """Analyse *task_traj* given *evaluation* feedback.

        Reads the prompt template, substitutes ``{task}``,
        ``{trajectory}`` (full JSON), ``{feedback}``, and
        ``{used_bullets}``, then calls generate_json().
        """
        with open(self.prompt_path) as f:
            template = f.read()

        used_bullets_text = "\n".join(
            f"- {bid}: {b.content if (b := playbook.get(bid)) else 'N/A'}"
            for bid in task_traj.used_bullet_ids
        )

        # Pass the full trajectory JSON (not just answer)
        trajectory_json = task_traj.model_dump_json(indent=2)

        prompt = (
            template.replace("{task}", task_traj.task)
            .replace("{trajectory}", trajectory_json)
            .replace("{feedback}", evaluation.feedback or "")
            .replace("{used_bullets}", used_bullets_text)
        )

        # Get structured reflection from LLM
        result = self.llm.generate_json(prompt)

        return Reflection(
            run_id=task_traj.run_id,
            task=task_traj.task,
            trajectory_id=task_traj.run_id,
            bullet_tags=result.get("bullet_tags", {}),
            root_cause=result.get("root_cause"),
            lesson=result.get("lesson"),
            correct_approach=result.get("correct_approach"),
            confidence=result.get("confidence", 0.0),
        )