"""Tests for playbook storage, JSONL persistence, and version manager."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ace_runtime.playbook.models import PlaybookCollection
from ace_runtime.playbook.store import PlaybookStore
from ace_runtime.schemas import PlaybookBullet
from ace_runtime.store.file_store import JSONLStore, JSONStore
from ace_runtime.store.version import VersionManager


# ------------------------------------------------------------------
# Helper
# ------------------------------------------------------------------

def _make_bullet(bid: str, section: str = "general", content: str = "test") -> PlaybookBullet:
    return PlaybookBullet(id=bid, section=section, content=content)


# ------------------------------------------------------------------
# PlaybookCollection tests  (tests 1–5)
# ------------------------------------------------------------------

class TestPlaybookCollection:
    """Test 1: CRUD operations on PlaybookCollection."""

    def test_get_add(self):
        coll = PlaybookCollection()
        b = _make_bullet("b1")
        coll.add(b)
        assert coll.get("b1") is b

    def test_update_touches_updated_at(self):
        coll = PlaybookCollection()
        b = _make_bullet("b1", content="old")
        coll.add(b)
        coll.update("b1", content="new")
        assert coll.get("b1").content == "new"
        assert coll.get("b1").updated_at != b.created_at

    def test_delete_removes(self):
        coll = PlaybookCollection()
        coll.add(_make_bullet("b1"))
        assert coll.delete("b1") is True
        assert coll.get("b1") is None
        assert coll.delete("nonexistent") is False

    def test_iter_and_len(self):
        coll = PlaybookCollection()
        coll.add(_make_bullet("a"))
        coll.add(_make_bullet("b"))
        coll.add(_make_bullet("c"))
        assert len(coll) == 3
        ids = {b.id for b in coll}
        assert ids == {"a", "b", "c"}

    def test_list_by_section(self):
        coll = PlaybookCollection()
        coll.add(_make_bullet("b1", section="api"))
        coll.add(_make_bullet("b2", section="api"))
        coll.add(_make_bullet("b3", section="general"))
        api = coll.list_by_section("api")
        assert len(api) == 2
        assert all(b.section == "api" for b in api)

    def test_estimate_tokens(self):
        coll = PlaybookCollection()
        coll.add(PlaybookBullet(id="x", section="s", content="a" * 100))
        # 100 + 1(id) + 1(section) = 102 chars → 102 // 4 = 25
        assert coll.estimate_tokens() == (102 // 4)

    def test_delete_returns_false_for_missing(self):
        coll = PlaybookCollection()
        assert coll.delete("nope") is False


# ------------------------------------------------------------------
# JSONLStore round-trip  (test 6)
# ------------------------------------------------------------------

class TestJSONLStore:
    def test_round_trip(self, tmp_path: Path):
        store = JSONLStore(tmp_path / "test.jsonl")
        bullets = [
            _make_bullet("a", section="s1", content="hello"),
            _make_bullet("b", section="s2", content="world"),
        ]
        store.write_all(bullets)
        loaded = store.read_all()
        assert len(loaded) == 2
        assert loaded[0].id == "a"
        assert loaded[1].content == "world"

    def test_append_then_read(self, tmp_path: Path):
        store = JSONLStore(tmp_path / "test.jsonl")
        store.append(_make_bullet("x"))
        store.append(_make_bullet("y"))
        loaded = store.read_all()
        assert len(loaded) == 2


# ---------------------------------------------------------------------------
# Version manager  (test 7)
# ---------------------------------------------------------------------------

class TestVersionManager:
    def test_snapshot_and_list(self, tmp_path: Path):
        vm = VersionManager(tmp_path / "versions")
        active = tmp_path / "active.jsonl"
        active.write_text("")

        vid = vm.snapshot(active)
        assert isinstance(vid, str) and len(vid) > 0

        versions = vm.list_versions()
        assert vid in versions

    def test_load_version_path(self, tmp_path: Path):
        vm = VersionManager(tmp_path / "versions")
        active = tmp_path / "active.jsonl"
        active.write_text("")
        vid = vm.snapshot(active)
        path = vm.load_version_path(vid)
        assert path is not None and path.exists()
        assert vm.load_version_path("nonexistent") is None


# ---------------------------------------------------------------------------
# PlaybookStore integration  (tests 8–9)
# ---------------------------------------------------------------------------

class TestPlaybookStore:
    def test_snapshot_version_integration(self, tmp_path: Path):
        """Store snapshot creates a version retrievable via get_version_coll."""
        store = PlaybookStore(tmp_path / "playbook")

        # Add bullets and save
        coll = PlaybookCollection()
        coll.add(_make_bullet("b1", section="s1"))
        coll.add(_make_bullet("b2", section="s2"))
        store.save_active(coll)

        # Snapshot
        vid = store.snapshot()
        assert isinstance(vid, str) and len(vid) > 0

        # Retrieve via get_version_coll
        restored = store.get_version_coll(vid)
        assert restored is not None
        assert len(restored) == 2
        assert restored.get("b1") is not None

    def test_get_version_coll_nonexistent(self, tmp_path: Path):
        """get_version_coll returns None for a missing version."""
        store = PlaybookStore(tmp_path / "playbook")
        assert store.get_version_coll("does-not-exist") is None