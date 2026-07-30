# Task 2 Report: Playbook Storage & JSONL Persistence

**Status:** ✅ Complete

**Commit:** `4ef8371` — "feat: playbook storage, JSONL persistence, version manager"

## Files created

| File | Description |
|------|-------------|
| `ace_runtime/playbook/__init__.py` | Package exports (PlaybookCollection, PlaybookStore) |
| `ace_runtime/playbook/models.py` | PlaybookCollection — in-memory dict-backed collection |
| `ace_runtime/playbook/store.py` | PlaybookStore — orchestrator for active store, versions, stats |
| `ace_runtime/store/__init__.py` | Package exports (JSONLStore, JSONStore, VersionManager) |
| `ace_runtime/store/file_store.py` | JSONLStore (append/read/write), JSONStore (dict read/write) |
| `ace_runtime/store/version.py` | VersionManager — snapshot, version listing, path loading |
| `tests/test_storage.py` | 13 tests across all classes |

## Naming compliance (Momus-critical)

- ✅ `JSONLStore` (not `FileLStore`)
- ✅ `VersionManager.snapshot()` (not `create_snapshot()`)
- ✅ `PlaybookStore.snapshot()` (not `create_snapshot()`)
- ✅ `PlaybookStore.get_version_coll()` (not `get_version()`)

## Test results

All **13/13 tests pass** (0.08s):

- 7 PlaybookCollection tests (CRUD, iter, len, section filter, token estimate, delete returning false)
- 2 JSONLStore tests (round-trip write_all/read_all, append + read)
- 2 VersionManager tests (snapshot + list, load_version_path)
- 2 PlaybookStore integration tests (snapshot → get_version_coll round-trip, nonexistent returns None)

## Concerns

- `EmbeddingsDir` class referenced in brief is not yet created — PlaybookStore holds the dir reference as a property placeholder.
- `Deduplicator` noted as Task 3 scope — not included here.
- The `VersionManager` uses a simple uuid4 hex prefix (12 chars) for version IDs — stable but not time-ordered beyond directory name sorting.