"""爬虫 JSON 状态读写。按模块记录已见文章 URL -> 首次发现时间。"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from common.time import now_utc

STATE_VERSION = 1


class StateError(RuntimeError):
    """状态文件无法读取或格式错误。"""


def new_state() -> dict:
    return {"version": STATE_VERSION, "updated_at": None, "seen": {}}


def load_state(
    path: Path,
    allowed_modules: tuple[str, ...] | None = None,
) -> dict:
    path = Path(path)
    if not path.exists():
        return new_state()
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise StateError(f"Failed to load crawler state {path}: {e}") from e

    if not isinstance(data, dict):
        raise StateError(f"Invalid crawler state {path}: top level must be an object")

    seen = data.get("seen")
    if not isinstance(seen, dict):
        raise StateError(f"Invalid crawler state {path}: 'seen' must be an object")

    clean_seen: dict[str, dict[str, str]] = {}
    for module_key, entries in seen.items():
        if allowed_modules is not None and module_key not in allowed_modules:
            continue
        if not isinstance(entries, dict):
            raise StateError(
                f"Invalid crawler state {path}: seen[{module_key!r}] must be an object"
            )
        clean_entries: dict[str, str] = {}
        for url, first_seen in entries.items():
            if not isinstance(url, str) or not isinstance(first_seen, str):
                raise StateError(
                    f"Invalid crawler state {path}: seen[{module_key!r}] entries "
                    "must map URL to timestamp"
                )
            clean_entries[url] = first_seen
        clean_seen[module_key] = clean_entries

    return {
        "version": STATE_VERSION,
        "updated_at": data.get("updated_at"),
        "seen": clean_seen,
    }


def prune_state(state: dict, max_seen: int) -> bool:
    """每个模块只保留最近 max_seen 条；返回是否有改动。"""
    changed = False
    seen = state["seen"]
    for module_key, entries in list(seen.items()):
        if len(entries) <= max_seen:
            continue
        ordered = sorted(entries.items(), key=lambda pair: pair[1])
        seen[module_key] = dict(ordered[-max_seen:])
        changed = True
    return changed


def save_state(path: Path, state: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["version"] = STATE_VERSION
    state["updated_at"] = now_utc().isoformat()
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
