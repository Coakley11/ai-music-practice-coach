"""Deleting a saved recording must never remove audio that another saved item still uses.

One rule for uploaded recordings, Tone takes, mix exports, Multitrack projects and song documents:
1. the library entry is removed first, and that has to be confirmed;
2. the whole library is then read fresh, and only files that no current entry of ANY kind refers to are deleted;
3. if it cannot be read, no file is deleted. An unused file does no harm; a missing one cannot be brought back.

When an entry cannot be removed, its removal is kept on this server (the local catalog) and goes up with the next save;
a reload on the same server keeps it too. A server restart before that save forgets it: the entry is then shown again
and its audio is untouched.

Limits (2026-12-10):
- Working state (an open Multitrack project, a Mission take waiting for analysis) is not read here. It never points at
  another entry's file: a project's backing is stored under that project's id, a Mission take under its own new take
  id, and an analysis saved from either stores its own copy. Deleting the project that is open deletes its own audio,
  as on Dev.
- The fresh read and the file deletion are not one transaction. An entry another device saves in the milliseconds
  between them, referring to the same file, can still lose that file. The read narrows this to that window; it does
  not close it.
"""
from __future__ import annotations

from typing import Any, Callable

NOT_CONFIRMED = ("Your account has not confirmed this deletion yet, and the audio has not been removed. "
                 "The app tries again with your next save.")


def referenced_files(value: Any) -> set[str]:
    """Every stored file named anywhere in ``value`` (``*storage_ref``, ``*local_path``), leaving out deleted entries."""
    found: set[str] = set()
    if isinstance(value, dict):
        if value.get("deleted"):
            return found
        for key, item in value.items():
            if isinstance(item, str) and str(key).endswith(("storage_ref", "local_path")):
                if item.strip():
                    found.add(item.strip())
            else:
                found |= referenced_files(item)
    elif isinstance(value, list):
        for item in value:
            found |= referenced_files(item)
    return found


def files_in_use(st: Any | None = None) -> set[str] | None:
    """Files the saved library refers to now: the account's copy read fresh, plus this server's (it can hold entries
    that are not uploaded yet). ``None`` when the account's copy cannot be read."""
    import media_persistence as mp

    used = referenced_files(mp._load_local_catalog(st=st))
    if not mp._cloud_authoritative():
        return used
    try:
        from saved_list_store import read_record

        record = read_record(mp.MEDIA_ITEM_TYPE, mp.MEDIA_ITEM_KEY)
    except Exception:
        return None
    if record is None or not record.get("valid", True):
        return None  # an entry was just removed from this record, so it has to be there
    return used | referenced_files(record["payload"])


def delete_entry_then_files(
    row: dict[str, Any] | None,
    *,
    remove_entry: Callable[[], bool],
    delete_files: Callable[[dict[str, Any]], Any],
    st: Any | None = None,
) -> bool:
    """Remove one entry and then its own, unshared files. Returns whether the entry is confirmed as removed."""
    if not remove_entry():
        return False
    used = files_in_use(st) if row else None
    if row and used is not None:
        delete_files({k: ("" if k in ("storage_ref", "local_path") and str(v or "").strip() in used else v)
                      for k, v in row.items()})
    return True
