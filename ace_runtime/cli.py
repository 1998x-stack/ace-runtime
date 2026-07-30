"""ACE CLI — init, offline, online, status, version-history."""

from __future__ import annotations

import json
import os
from pathlib import Path

import click

from ace_runtime.config import ACEConfig
from ace_runtime.core.pipeline import ace_offline_epoch, run_online_step
from ace_runtime.llm.anthropic import AnthropicLLM
from ace_runtime.playbook.store import PlaybookStore


# ── Shared ────────────────────────────────────────────────────────────


_DATA_DIR_DEFAULT = "./ace_data"


def _ensure_data_dir(data_dir: str) -> Path:
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_tasks(path: str) -> list[tuple[str, str]]:
    """Load tasks from a JSONL file with fields: task, type."""
    tasks: list[tuple[str, str]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            tasks.append((obj["task"], obj.get("type", "")))
    return tasks


def _load_ground_truth(path: str | None) -> dict[str, str] | None:
    """Load ground truth JSONL into a {task: truth} dict."""
    if path is None:
        return None
    gt: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            gt[obj["task"]] = obj.get("ground_truth", obj.get("truth", ""))
    return gt


# ── CLI group ──────────────────────────────────────────────────────────


@click.group()
def cli() -> None:
    """ACE Runtime — Autonomous Code Evolution."""


# ── init ────────────────────────────────────────────────────────────────


@cli.command()
@click.option("--data-dir", default=_DATA_DIR_DEFAULT, help="Data directory.")
def init(data_dir: str) -> None:
    """Create directory structure and empty initial files."""
    base = Path(data_dir)

    dirs = [
        "playbook/versions",
        "playbook/embeddings",
        "trajectories",
        "feedback",
        "reflections",
        "deltas",
        "rejected_deltas",
        "evaluation",
    ]
    for rel in dirs:
        (base / rel).mkdir(parents=True, exist_ok=True)

    # Empty active.jsonl
    active = base / "playbook" / "active.jsonl"
    if not active.exists():
        active.touch()

    # Empty usage_stats.json
    usage = base / "playbook" / "usage_stats.json"
    if not usage.exists():
        usage.write_text("{}")

    click.echo(f"ACE data directory initialized at {base.resolve()}")
    click.echo(f"  Created {len(dirs)} directories")
    click.echo("  Created empty active.jsonl")
    click.echo("  Created empty usage_stats.json")


# ── offline ────────────────────────────────────────────────────────────


@cli.command()
@click.option("--tasks", required=True, type=str, help="Path to tasks JSONL.")
@click.option("--ground-truth", type=str, default=None, help="Path to ground truth JSONL.")
@click.option("--epochs", type=int, default=1, help="Number of epochs.")
@click.option("--api-key", type=str, default="", help="Anthropic API key.")
@click.option("--model", type=str, default="claude-sonnet-4-20250514", help="Model name.")
@click.option("--budget", type=int, default=8000, help="Playbook budget tokens.")
@click.option("--dedup", type=float, default=0.9, help="Dedup threshold.")
@click.option("--data-dir", type=str, default=_DATA_DIR_DEFAULT, help="Data directory.")
@click.option("--prompt-path", type=str, default="prompts/default.txt", help="Prompt template path.")
def offline(
    tasks: str,
    ground_truth: str | None,
    epochs: int,
    api_key: str,
    model: str,
    budget: int,
    dedup: float,
    data_dir: str,
    prompt_path: str,
) -> None:
    """Run offline (training) epochs over tasks."""
    task_list = _load_tasks(tasks)

    gt_fn = None
    if ground_truth:
        gt_dict = _load_ground_truth(ground_truth)

        def _gt_lookup(task_str: str) -> str | None:
            return gt_dict.get(task_str) if gt_dict else None

        gt_fn = _gt_lookup

    config = ACEConfig(playbook_budget_tokens=budget, dedup_threshold=dedup)

    effective_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not effective_key:
        raise click.UsageError(
            "API key is required. Provide --api-key or set ANTHROPIC_API_KEY environment variable."
        )

    llm = AnthropicLLM(api_key=effective_key, model=model)

    for epoch in range(1, epochs + 1):
        click.echo(f"\nEpoch {epoch}/{epochs}")
        stats = ace_offline_epoch(
            llm=llm,
            tasks=task_list,
            config=config,
            playbook_dir=data_dir,
            prompt_path=prompt_path,
            ground_truth_fn=gt_fn,
            dedup_threshold=dedup,
            run_id_prefix=f"epoch-{epoch}",
        )
        passed = int(stats["accuracy"] * len(task_list))
        click.echo(f"  Passed: {passed}/{len(task_list)}")
        click.echo(f"  Accuracy: {stats['accuracy']:.2%}")
        click.echo(f"  Bullets: {stats['playbook_size']}")
        click.echo(f"  Version: {stats['version']}")


# ── online ─────────────────────────────────────────────────────────────


@cli.command()
@click.option("--task", required=True, type=str, help="Task string.")
@click.option("--type", "task_type", type=str, default="", help="Task type.")
@click.option("--api-key", type=str, default="", help="Anthropic API key.")
@click.option("--model", type=str, default="claude-sonnet-4-20250514", help="Model name.")
@click.option("--data-dir", type=str, default=_DATA_DIR_DEFAULT, help="Data directory.")
@click.option("--prompt-path", type=str, default="prompts/default.txt", help="Prompt template path.")
def online(
    task: str,
    task_type: str,
    api_key: str,
    model: str,
    data_dir: str,
    prompt_path: str,
) -> None:
    """Run a single online learning step."""
    config = ACEConfig()

    effective_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not effective_key:
        raise click.UsageError(
            "API key is required. Provide --api-key or set ANTHROPIC_API_KEY environment variable."
        )

    llm = AnthropicLLM(api_key=effective_key, model=model)

    stats = run_online_step(
        llm=llm,
        task_str=task,
        task_type=task_type,
        config=config,
        playbook_dir=data_dir,
        prompt_path=prompt_path,
    )

    click.echo(f"Task: {task}")
    click.echo(f"Passed: {'yes' if stats['accuracy'] > 0 else 'no'}")
    click.echo(f"Score: {stats['accuracy']}")


# ── status ──────────────────────────────────────────────────────────────


@cli.command()
@click.option("--data-dir", type=str, default=_DATA_DIR_DEFAULT, help="Data directory.")
def status(data_dir: str) -> None:
    """Show playbook statistics: bullets, token estimate, snapshots, sections."""
    store = PlaybookStore(data_dir)
    playbook = store.load_active()

    total_bullets = len(playbook)
    token_estimate = playbook.estimate_tokens()

    versions = store.list_versions()
    snapshot_count = len(versions)

    sections: dict[str, int] = {}
    for b in playbook:
        sections[b.section] = sections.get(b.section, 0) + 1

    click.echo(f"Data directory: {data_dir}")
    click.echo(f"Bullets:        {total_bullets}")
    click.echo(f"Token estimate: {token_estimate}")
    click.echo(f"Snapshots:      {snapshot_count}")
    click.echo(f"Sections:       {len(sections)}")
    if sections:
        click.echo("")
        for sec, count in sorted(sections.items()):
            click.echo(f"  {sec}: {count} bullets")

    usage = store.read_usage_stats()
    if usage:
        click.echo("")
        for k, v in usage.items():
            click.echo(f"  {k}: {v}")


# ── version-history ────────────────────────────────────────────────────


@cli.command()
@click.option("--data-dir", type=str, default=_DATA_DIR_DEFAULT, help="Data directory.")
def version_history(data_dir: str) -> None:
    """List all playbook versions with bullet counts."""
    store = PlaybookStore(data_dir)
    versions = store.list_versions()

    if not versions:
        click.echo("No versions found.")
        return

    click.echo(f"{'Version':<20} {'Bullets':<10}")
    click.echo("-" * 30)
    for vid in versions:
        coll = store.get_version_coll(vid)
        count = len(coll) if coll else 0
        click.echo(f"{vid:<20} {count:<10}")


if __name__ == "__main__":
    cli()