"""Pipeline orchestration — offline/online learning loops for ACE."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ace_runtime.config import ACEConfig
from ace_runtime.core.curator import Curator
from ace_runtime.core.generator import Generator
from ace_runtime.core.merge import deterministic_merge
from ace_runtime.core.reflector import Reflector
from ace_runtime.evaluation import Evaluator
from ace_runtime.llm.base import BaseLLM
from ace_runtime.playbook.dedup import Deduplicator
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.pruning import prune_playbook
from ace_runtime.playbook.store import PlaybookStore
from ace_runtime.schemas import PlaybookBullet


# ── Internal helpers ──────────────────────────────────────────────────


def _apply_bullet_tags(
    playbook: PlaybookCollection,
    bullet_tags: dict[str, Any],
) -> None:
    """Apply tag outcomes (helpful/harmful/neutral) to playbook bullets.

    Each key in *bullet_tags* is a bullet ID. The value is a dict
    (or an object with a ``tag`` field) whose ``tag`` field is one of
    ``"helpful"``, ``"harmful"``, or ``"neutral"``.

    Increments the corresponding counter on the bullet.
    """
    for bid, tag_info in bullet_tags.items():
        bullet = playbook.get(bid)
        if bullet is None:
            continue
        # tag_info can be a dict with 'tag' key, or a string directly
        if isinstance(tag_info, dict):
            tag = tag_info.get("tag", "neutral")
        else:
            tag = str(tag_info) if tag_info else "neutral"

        if tag == "helpful":
            bullet.helpful += 1
        elif tag == "harmful":
            bullet.harmful += 1
        else:
            bullet.neutral += 1


# ── Offline (training) epoch ──────────────────────────────────────────


def ace_offline_epoch(
    llm: BaseLLM,
    tasks: list[tuple[str, str]],
    config: ACEConfig,
    playbook_dir: str = "./ace_data",
    prompt_path: str = "prompts/default.txt",
    ground_truth_fn: Callable[[str], Any] | None = None,
    dedup_threshold: float = 0.9,
    run_id_prefix: str = "epoch",
) -> dict[str, Any]:
    """Run a full ACE epoch over *tasks* and return stats.

    Parameters
    ----------
    llm : BaseLLM
        The LLM backend to use.
    tasks : list of (task_str, task_type_str)
        Each element is a ``(task_string, task_type)`` pair.
    config : ACEConfig
        Global ACE configuration.
    playbook_dir : str
        Directory for the PlaybookStore.
    prompt_path : str
        Path to the prompt template file.
    ground_truth_fn : callable, optional
        Optional function that extracts ground truth from a task string.
    dedup_threshold : float
        Jaccard threshold for deduplication.
    run_id_prefix : str
        Prefix for run IDs within this epoch.

    Returns
    -------
    dict
        Stats with keys ``accuracy``, ``playbook_size``, ``version``.
    """
    store = PlaybookStore(playbook_dir)
    playbook = store.load_active()

    evaluator = Evaluator(ground_truth_fn=ground_truth_fn)
    generator = Generator(llm=llm, prompt_path=prompt_path, max_steps=config.max_steps_per_run)
    reflector = Reflector(llm=llm, prompt_path=prompt_path)
    curator = Curator(llm=llm, prompt_path=prompt_path, run_id=run_id_prefix)

    total = 0
    total_passed = 0

    for task_str, task_type_str in tasks:
        total += 1

        # 1. Generate
        traj = generator.run(
            task=task_str,
            playbook=playbook,
            task_type=task_type_str if task_type_str else None,
        )

        # 2. Evaluate
        gt = ground_truth_fn(task_str) if ground_truth_fn else None
        eval_result = evaluator.evaluate(task=task_str, trajectory=traj, ground_truth=gt)

        if eval_result.passed:
            total_passed += 1

        # 3. Reflect on EVERY outcome (paper requirement)
        reflection = reflector.run(
            task_traj=traj,
            evaluation=eval_result,
            playbook=playbook,
        )

        # 4. Apply bullet tags from reflection
        _apply_bullet_tags(playbook, reflection.bullet_tags)

        # 5. Curator + merge only on failures
        if not eval_result.passed:
            delta = curator.run(reflection=reflection, playbook=playbook)
            playbook = deterministic_merge(playbook, delta)

    # 6. Prune if over budget
    max_bullets = max(1, config.playbook_budget_tokens // 100)
    if len(playbook) > max_bullets:
        playbook = prune_playbook(playbook, max_bullets=max_bullets, config=config)

    # 7. Dedup entire playbook
    deduper = Deduplicator(threshold=dedup_threshold)
    bullets_list = list(playbook)
    deduped = deduper.dedup_collection(new_bullets=bullets_list)
    playbook = PlaybookCollection(deduped)

    # 8. Save and snapshot
    store.save_active(playbook)
    version_id = store.snapshot()

    accuracy = total_passed / total if total > 0 else 0.0
    return {
        "accuracy": accuracy,
        "playbook_size": len(playbook),
        "version": version_id,
    }


# ── Online step ────────────────────────────────────────────────────


def run_online_step(
    llm: BaseLLM,
    task_str: str,
    task_type: str,
    config: ACEConfig,
    playbook_dir: str = "./ace_data",
    prompt_path: str = "prompts/default.txt",
) -> dict[str, Any]:
    """Run a single online learning step.

    Always saves and snapshots the playbook regardless of outcome.
    No ground truth is available — the evaluator only checks for errors.

    Parameters
    ----------
    llm : BaseLLM
        The LLM backend.
    task_str : str
        The task to execute.
    task_type : str
        The task type string.
    config : ACEConfig
        The ACE configuration.
    playbook_dir : str
        Directory for the PlaybookStore.
    prompt_path : str
        Path to the prompt template file.

    Returns
    -------
    dict
        Stats dict with ``accuracy``, ``playbook_size``, ``version``.
    """
    store = PlaybookStore(playbook_dir)
    playbook = store.load_active()

    generator = Generator(llm=llm, prompt_path=prompt_path, max_steps=config.max_steps_per_run)
    evaluator = Evaluator()
    reflector = Reflector(llm=llm, prompt_path=prompt_path)
    curator = Curator(llm=llm, prompt_path=prompt_path, run_id="online-step")

    # 1. Generate
    traj = generator.run(
        task=task_str,
        playbook=playbook,
        task_type=task_type if task_type else None,
    )

    # 2. Evaluate (no ground truth — just checks for ERROR)
    eval_result = evaluator.evaluate(task=task_str, trajectory=traj, ground_truth=None)

    # 3. Reflect on EVERY outcome
    reflection = reflector.run(
        task_traj=traj,
        evaluation=eval_result,
        playbook=playbook,
    )

    # 4. Apply bullet tags
    _apply_bullet_tags(playbook, reflection.bullet_tags)

    # 5. Curator + merge on failures
    if not eval_result.passed:
        delta = curator.run(reflection=reflection, playbook=playbook)
        playbook = deterministic_merge(playbook, delta)

    # 6. Always save and snapshot
    store.save_active(playbook)
    version_id = store.snapshot()

    return {
        "accuracy": 1.0 if eval_result.passed else 0.0,
        "playbook_size": len(playbook),
        "version": version_id,
    }