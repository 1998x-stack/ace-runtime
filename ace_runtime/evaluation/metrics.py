"""Metrics — reliability and safety scoring for playbook bullets and deltas."""

from __future__ import annotations

from ace_runtime.schemas import Delta, DeltaOperation, PlaybookBullet


def bullet_reliability_score(bullet: PlaybookBullet) -> float:
    """Return the reliability score of *bullet* using Laplace smoothing.

    Delegates to ``PlaybookBullet.reliability``.
    """
    return bullet.reliability


def delta_safety_score(delta: Delta, playbook_bullets: list[PlaybookBullet]) -> float:
    """Compute a safety score for *delta* given the current *playbook_bullets*.

    The score is the fraction of operations that reference existing bullets.
    An empty delta scores 1.0; operations that don't reference any bullet
    (e.g. ADD with a new ID) are always considered safe.

    Returns
    -------
    float
        A score between 0.0 and 1.0.
    """
    if not delta.operations:
        return 1.0

    valid_ids = {b.id for b in playbook_bullets}
    safe_count = 0

    for op in delta.operations:
        if op.type in ("UPDATE", "DELETE"):
            if op.id in valid_ids:
                safe_count += 1
        elif op.type == "MERGE":
            if all(mid in valid_ids for mid in op.merge_ids):
                safe_count += 1
        else:
            # ADD and other types are trivially safe
            safe_count += 1

    return safe_count / len(delta.operations)


def compute_delta_safety(delta: Delta, bullet_count: int) -> float:
    """Score a delta's safety by the fraction of operations targeting IDs
    that could exist in a playbook of *bullet_count* bullets.

    A simplified safety that assumes bullet IDs are sequential integers
    (``{section}-{N:05d}``) and checks that referenced IDs fall within a
    plausible range.

    Returns
    -------
    float
        A score between 0.0 and 1.0.
    """
    if not delta.operations:
        return 1.0

    safe_count = 0
    for op in delta.operations:
        if op.type in ("UPDATE", "DELETE"):
            # Parse the numeric suffix; if it's <= bullet_count, assume safe
            parts = op.id.rsplit("-", 1)
            if len(parts) == 2 and parts[1].isdigit():
                num = int(parts[1])
                if 1 <= num <= bullet_count + 5:  # allow small buffer
                    safe_count += 1
            else:
                safe_count += 1  # Can't validate; assume safe
        elif op.type == "MERGE":
            safe_count += 1
        else:
            safe_count += 1

    return safe_count / len(delta.operations)