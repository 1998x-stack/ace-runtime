"""Deterministic playbook merge — applies Delta operations safely."""

from __future__ import annotations

import copy
from typing import List, Optional

from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.schemas import Delta, DeltaOperation, PlaybookBullet


def _next_id(collection: PlaybookCollection, section: str) -> str:
    """Generate the next bullet ID for a section in the form ``{section}-{N+1:05d}``."""
    existing = collection.list_by_section(section)
    max_n = 0
    for b in existing:
        parts = b.id.rsplit("-", 1)
        if len(parts) == 2 and parts[1].isdigit():
            n = int(parts[1])
            if n > max_n:
                max_n = n
    return f"{section}-{max_n + 1:05d}"


def deterministic_merge(
    playbook: PlaybookCollection, delta: Delta
) -> PlaybookCollection:
    """Apply a Delta's operations to a deep copy of the playbook.

    Supported operation types: ADD, UPDATE, DELETE, MERGE.
    Returns a *new* ``PlaybookCollection`` — the original is unchanged.
    """
    merged = PlaybookCollection(copy.deepcopy(list(playbook)))

    for operation in delta.operations:
        op: DeltaOperation = operation  # always a DeltaOperation now
        if op.type == "ADD":
            merged.add(
                PlaybookBullet(
                    id=op.id or _next_id(merged, op.section),
                    section=op.section,
                    content=op.content or "",
                )
            )
        elif op.type == "UPDATE":
            merged.update(
                op.id,
                content=op.content,
                section=op.section,
            )
        elif op.type == "DELETE":
            merged.delete(op.id)
        elif op.type == "MERGE":
            ids = op.merge_ids
            if len(ids) >= 2:
                combined_content = "\n\n".join(
                    b.content
                    for bid in ids
                    if (b := merged.get(bid))
                )
                new_id = _next_id(merged, op.section)
                merged.add(
                    PlaybookBullet(
                        id=new_id,
                        section=op.section,
                        content=combined_content,
                    )
                )
                for bid in ids:
                    merged.delete(bid)

    return merged


def validate_delta(
    delta: Delta, playbook: PlaybookCollection
) -> bool:
    """Validate a delta against the playbook.

    Returns ``True`` if the delta is valid, ``False`` otherwise.

    Validation rules:
    - Every UPDATE/DELETE operation targets an existing bullet ID.
    - Every ADD operation has a non-empty section and content.
    - Every MERGE operation has 2 or more merge_ids.
    """
    for op in delta.operations:
        if op.type in ("UPDATE", "DELETE"):
            if playbook.get(op.id) is None:
                return False
        elif op.type == "ADD":
            if not op.section or not op.content:
                return False
        elif op.type == "MERGE":
            if len(op.merge_ids) < 2:
                return False
    return True