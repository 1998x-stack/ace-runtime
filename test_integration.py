"""Integration test for ACE Runtime — exercises all core subsystems end-to-end."""
import os
import tempfile
from datetime import datetime, timezone

from ace_runtime.schemas import (
    PlaybookBullet,
    Delta,
    DeltaOperation,
    Trajectory,
)
from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.dedup import Deduplicator
from ace_runtime.playbook.pruning import prune_playbook, bullet_utility
from ace_runtime.playbook.retrieval import retrieve_bullets
from ace_runtime.core.merge import deterministic_merge, validate_delta
from ace_runtime.evaluation.evaluator import Evaluator
from ace_runtime.store.file_store import JSONLStore
from ace_runtime.config import ACEConfig

PASS = 0
FAIL = 0

def check(name: str, condition: bool, detail: str = ""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} -- {detail}")

# =========================================================
# 1. PlaybookCollection: CRUD, iteration, sections
# =========================================================
print("\n=== 1. PlaybookCollection: CRUD ===")
col = PlaybookCollection()
bullets = [
    PlaybookBullet(id="coding-00001", section="coding", content="Use type hints in Python"),
    PlaybookBullet(id="coding-00002", section="coding", content="Prefer list comprehensions over map/filter"),
    PlaybookBullet(id="debug-00001", section="debug", content="Check for off-by-one errors in loops"),
    PlaybookBullet(id="strategy-00001", section="strategy", content="Start with the simplest solution"),
]
for b in bullets:
    col.add(b)

check("len == 4", len(col) == 4)
check("get existing bullet", col.get("coding-00001") is not None)
check("get missing bullet", col.get("nonexistent") is None)

est = col.estimate_tokens()
check("estimate_tokens > 0", est > 0)

coding_bs = col.list_by_section("coding")
check("list_by_section coding == 2", len(coding_bs) == 2)

upd = col.update("coding-00001", content="Updated content")
check("update returns bullet", upd is not None)
check("update changes content", upd.content == "Updated content")
check("update missing returns None", col.update("nope") is None)

check("delete existing returns True", col.delete("strategy-00001") is True)
check("bullet removed after delete", col.get("strategy-00001") is None)
check("delete missing returns False", col.delete("strategy-00001") is False)
check("len == 3 after delete", len(col) == 3)

col2 = PlaybookCollection(bullets)
check("init with bullets has len 4", len(col2) == 4)
col2.clear()
check("clear removes all", len(col2) == 0)

# =========================================================
# 2. Retrieval
# =========================================================
print("\n=== 2. Retrieval ===")
col = PlaybookCollection(bullets)

retrieved = retrieve_bullets(col, task="Write a Python sort function", task_type="coding", max_bullets=3)
check("retrieved up to 3", len(retrieved) == 3)
check("coding bullets among results", any(b.id == "coding-00001" for b in retrieved))

all_retrieved = retrieve_bullets(col, task="anything", max_bullets=10)
check("max_bullets capped by total (4)", len(all_retrieved) == 4)

low = PlaybookBullet(id="low1", section="x", content="low rel", helpful=0, harmful=10)
col.add(low)
filtered = retrieve_bullets(col, task="anything", max_bullets=10, min_reliability=0.5)
check("reliability filter excludes low", low.id not in {b.id for b in filtered})

# =========================================================
# 3. Merge cycle
# =========================================================
print("\n=== 3. Merge cycle ===")
col = PlaybookCollection(bullets)

add_delta = Delta(
    run_id="merge1",
    operations=[
        DeltaOperation(type="ADD", section="coding", id="", content="Use enumerate()"),
        DeltaOperation(type="ADD", section="coding", id="", content="Use f-strings"),
    ],
)
existing_count = len(col)
merged = deterministic_merge(col, add_delta)
check("merge adds 2 bullets", len(merged) == existing_count + 2)
check("original unchanged", len(col) == existing_count)

check("validate_delta passes on add", validate_delta(add_delta, col))

bad_update = Delta(
    operations=[DeltaOperation(type="UPDATE", section="x", id="doesnotexist", content="x")],
    run_id="bad",
)
check("validate rejects update on missing ID", not validate_delta(bad_update, col))

bad_add = Delta(
    operations=[DeltaOperation(type="ADD", section="", content="x", id="x1")],
    run_id="bad2",
)
check("validate rejects ADD with empty section", not validate_delta(bad_add, col))

# MERGE operation: combine 2 into 1
merge_delta = Delta(
    run_id="merge2",
    operations=[
        DeltaOperation(type="MERGE", section="coding", id="", merge_ids=["coding-00001", "coding-00002"]),
    ],
)
merged2 = deterministic_merge(merged, merge_delta)
check("merge collapses 2->1", len(merged2) == len(merged) - 1)
check("coding section still has bullets", len(merged2.list_by_section("coding")) > 0)

# DELETE
del_delta = Delta(
    run_id="del",
    operations=[DeltaOperation(type="DELETE", section="debug", id="debug-00001")],
)
merged3 = deterministic_merge(merged2, del_delta)
check("delete removes 1 bullet", len(merged3) == len(merged2) - 1)
check("deleted bullet gone", merged3.get("debug-00001") is None)

# Invalid MERGE with only 1 ID
bad_merge = Delta(
    run_id="badm",
    operations=[DeltaOperation(type="MERGE", section="x", id="", merge_ids=["only1"])],
)
check("validate rejects MERGE with <2 IDs", not validate_delta(bad_merge, col))

# =========================================================
# 4. JSONL round-trip
# =========================================================
print("\n=== 4. JSONL persistence ===")
col = PlaybookCollection(bullets)
with tempfile.NamedTemporaryFile(suffix=".jsonl", mode="w", delete=False) as f:
    tmp = f.name

try:
    store = JSONLStore(tmp)
    for b in col:
        store.append(b)
    reloaded = store.read_all()
    check("persisted all 4 bullets", len(reloaded) == 4)
    check("content preserved", reloaded[0].content == "Updated content")
    check("section preserved", reloaded[1].section == "coding")

    store.write_all([PlaybookBullet(id="x1", section="x", content="Overwrite")])
    r2 = store.read_all()
    check("write_all overwrites file (1 bullet)", len(r2) == 1)
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)

store2 = JSONLStore("/tmp/nonexistent-ace-xxx.jsonl")
check("read_all on missing file returns []", len(store2.read_all()) == 0)

# =========================================================
# 5. Deduplication
# =========================================================
print("\n=== 5. Deduplication ===")
dedup = Deduplicator(threshold=0.9)

a = PlaybookBullet(id="a", section="t", content="Use type hints")
b = PlaybookBullet(id="b", section="t", content="Use type hints")
check("identical is duplicate", dedup.is_duplicate(a, b))

c = PlaybookBullet(id="c", section="t", content="Optimize SQL queries")
check("different not duplicate", not dedup.is_duplicate(a, c))

e1 = PlaybookBullet(id="e1", section="t", content="")
e2 = PlaybookBullet(id="e2", section="t", content="")
check("both empty -> duplicate", dedup.is_duplicate(e1, e2))

# dedup_collection
new_bs = [
    PlaybookBullet(id="n1", section="s", content="Use type hints"),
    PlaybookBullet(id="n2", section="s", content="Unique insight"),
    PlaybookBullet(id="n3", section="s", content="Use type hints"),
]
ex_bs = [PlaybookBullet(id="e0", section="s", content="Use type hints")]
filtered = dedup.dedup_collection(new_bs, ex_bs)
check("dedup: only unique among multis", len(filtered) == 1)
check("dedup: correct bullet", filtered[0].id == "n2")

all_unique = [
    PlaybookBullet(id="u1", section="a", content="Alpha"),
    PlaybookBullet(id="u2", section="a", content="Beta"),
]
check("dedup all-unique no-op", len(dedup.dedup_collection(all_unique)) == 2)

# =========================================================
# 6. Pruning
# =========================================================
print("\n=== 6. Pruning ===")
cfg = ACEConfig(prune_recency_weight=0.3)
c10 = PlaybookCollection()
for i in range(10):
    c10.add(PlaybookBullet(id=f"b-{i:03d}", section="s", content=f"item {i}"))
pruned = prune_playbook(c10, 5, cfg)
check("prune 10->5", len(pruned) == 5)
check("original unchanged", len(c10) == 10)

noop = prune_playbook(c10, 20, cfg)
check("prune no-op under limit", len(noop) == 10)

# bullet_utility
b = PlaybookBullet(id="ut", section="s", content="test", helpful=5, harmful=0, neutral=0)
util = bullet_utility(b, cfg, 3600)
check("utility in [0,1]", 0.0 <= util <= 1.0)
check("high reliability -> high utility", util > 0.5)

# Malformed timestamp
badb = PlaybookBullet(id="bad1", section="s", content="bad", created_at="not-a-date")
bc = PlaybookCollection([badb])
check("prune handles bad timestamps", len(prune_playbook(bc, 1, cfg)) == 1)

# =========================================================
# 7. Evaluator
# =========================================================
print("\n=== 7. Evaluator ===")
eval_ = Evaluator()

# No GT -- OK
tr1 = Trajectory(run_id="tr1", task="echo", task_type="t", answer="hello")
res = eval_.evaluate("echo", tr1)
check("eval no-GT ok: passed", res.passed)
check("eval no-GT ok: score 1.0", res.score == 1.0)

# No GT -- ERROR
tr2 = Trajectory(run_id="tr2", task="echo", task_type="t", answer="ERROR: crash")
res = eval_.evaluate("echo", tr2)
check("eval no-GT err: fail", not res.passed)
check("eval no-GT err: score 0", res.score == 0.0)

# GT -- correct
tr3 = Trajectory(run_id="tr3", task="add", task_type="t", answer="42")
res = eval_.evaluate("add", tr3, ground_truth="42")
check("eval GT match: pass", res.passed)
check("eval GT match: score 1.0", res.score == 1.0)

# GT -- wrong
tr4 = Trajectory(run_id="tr4", task="add", task_type="t", answer="43")
res = eval_.evaluate("add", tr4, ground_truth="42")
check("eval GT mismatch: fail", not res.passed)
check("eval GT mismatch: score 0", res.score == 0.0)
check("eval GT mismatch: feedback exists", res.feedback is not None)

# =========================================================
# 8. Bullet reliability
# =========================================================
print("\n=== 8. Bullet reliability ===")
high = PlaybookBullet(id="h1", section="s", content="h", helpful=9, harmful=0, neutral=1)
low = PlaybookBullet(id="l1", section="s", content="l", helpful=0, harmful=5, neutral=0)
fresh = PlaybookBullet(id="f1", section="s", content="f")

check("high reliability ~1.0", high.reliability > 0.8)
check("low reliability ~0.14", low.reliability < 0.3)
check("fresh (Laplace) = 0.5", fresh.reliability == 0.5)

# =========================================================
# Summary
# =========================================================
print(f"\n{'='*50}")
print(f"RESULTS: {PASS} passed, {FAIL} failed")
print(f"{'='*50}")
if FAIL:
    print("[FAIL] INTEGRATION TEST FAILED")
    exit(1)
else:
    print("[PASS] INTEGRATION TEST PASSED")
    exit(0)