"""Curator — turns reflection insights into playbook delta operations."""

from __future__ import annotations

from ace_runtime.llm.base import BaseLLM
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.schemas import Delta, DeltaOperation, Reflection


class Curator:
    """The Curator reads a Reflection and the current playbook, then
    proposes a Delta — a set of operations to improve the playbook."""

    def __init__(self, llm: BaseLLM, prompt_path: str, run_id: str) -> None:
        self.llm = llm
        self.prompt_path = prompt_path
        self.run_id = run_id

    def run(
        self, reflection: Reflection, playbook: PlaybookCollection
    ) -> Delta:
        """Generate a by analysing the *reflection*.

        Substitutes ``{playbook}`` and ``{reflection}`` into the
        prompt template, calls the LLM, and deserialises the result
        into a Delta.
        """
        with open(self.prompt_path) as f:
            template = f.read()

        playbook_text = "\n".join(
            f"- [{b.id}] ({b.section}) {b.content}"
            for b in playbook
        )

        reflection_text = (
            f"Lesson: {reflection.lesson or ''}\n"
            f"Root cause: {reflection.root_cause or ''}\n"
            f"Correct approach: {reflection.correct_approach or ''}\n"
            f"Confidence: {reflection.confidence}"
        )

        prompt = (
            template.replace("{playbook}", playbook_text)
            .replace("{reflection}", reflection_text)
        )

        result = self.llm.generate_json(prompt)

        # Expect the LLM to return a dict with an "operations" key
        ops_raw = result.get("operations", [])
        operations = [
            DeltaOperation(**op) if isinstance(op, dict) else op
            for op in ops_raw
        ]
        return Delta(operations=operations, run_id=self.run_id)