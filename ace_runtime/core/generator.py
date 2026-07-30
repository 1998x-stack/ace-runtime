"""Generator — produces trajectories from tasks using playbook context."""

from __future__ import annotations

from typing import List, Optional

from ace_runtime.llm.base import BaseLLM
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.retrieval import retrieve_bullets
from ace_runtime.schemas import Trajectory


class Generator:
    """The Generator reads prompt templates, retrieves relevant playbook
    bullets, and produces a trajectory by calling the LLM."""

    def __init__(
        self, llm: BaseLLM, prompt_path: str, max_steps: int = 25
    ) -> None:
        self.llm = llm
        self.prompt_path = prompt_path
        self.max_steps = max_steps

    def run(
        self,
        task: str,
        playbook: PlaybookCollection,
        task_type: Optional[str] = None,
        max_bullets: int = 5,
    ) -> Trajectory:
        """Execute a task using the playbook as context.

        Reads the prompt template file, substitutes ``{task}`` and
        ``{bullets}``, calls the LLM, and wraps the result in a
        ``Trajectory``.
        """
        try:
            with open(self.prompt_path) as f:
                template = f.read()

            bullets = retrieve_bullets(
                collection=playbook,
                task=task,
                task_type=task_type or "",
                max_bullets=max_bullets,
            )

            bullets_text = "\n".join(
                f"- [{b.section}] {b.content}" for b in bullets
            )

            prompt = (
                template.replace("{task}", task)
                .replace("{bullets}", bullets_text)
            )

            answer = self.llm.generate(prompt)

            return Trajectory(
                run_id=f"gen-{id(self)}",
                task=task,
                task_type=task_type or "",
                answer=answer,
                used_bullet_ids=[b.id for b in bullets],
            )
        except Exception as e:
            return Trajectory(
                run_id=f"gen-{id(self)}",
                task=task,
                task_type=task_type or "",
                answer=f"ERROR: {e}",
            )