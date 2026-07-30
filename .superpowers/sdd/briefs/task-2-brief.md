### Task 2: Playbook Storage & JSONL Persistence

**Files:**
- Create: `ace_runtime/playbook/__init__.py`
- Create: `ace_runtime/playbook/models.py`
- Create: `ace_runtime/playbook/store.py`
- Create: `ace_runtime/store/__init__.py`
- Create: `ace_runtime/store/file_store.py`
- Create: `ace_runtime/store/version.py`
- Test: `tests/test_storage.py`

**Consumes:** `PlaybookBullet`, `PlaybookVersion`, `Delta`, `DeltaOperation` from Task 1 (already merged on main)

**Produces:** `PlaybookStore`, `VersionManager`, `JSONLStore`, `JSONStore`, `PlaybookCollection`

**Key classes:**

1. `JSONLStore(path)` in `store/file_store.py` — read/write/append JSONL files of PlaybookBullet
2. `JSONStore(path)` — read/write JSON dict to a file
3. `VersionManager(versions_dir)` — `.snapshot(active_path) -> version_id`, `.next_version_id()`, `.list_versions()`, `.load_version_path()`
4. `PlaybookCollection` in `playbook/models.py` — in-memory dict-based collection with: get, add, update, delete, __iter__, __len__, list_by_section, estimate_tokens. Use `datetime.now(timezone.utc).isoformat()` in update method.
5. `PlaybookStore(playbook_dir)` in `playbook/store.py` — orchestrates active JSONL store, VersionManager, usage stats store, embeddings dir

**Critical naming rules:**
- Class `JSONLStore` NOT `FileLStore` (do NOT use FileLStore anywhere)
- Method `VersionManager.snapshot()` NOT `create_snapshot()`
- Method `PlaybookStore.snapshot()` NOT `create_snapshot()`
- `PlaybookStore.get_version_coll(version_id)` NOT `get_version()`

**Tests (test_storage.py):** 9 tests covering: collection CRUD, iter, delete, section filter, JSONL round-trip, version manager snapshot, store integration, version integration