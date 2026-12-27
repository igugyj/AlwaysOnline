"""state.json 读写。只存记忆，不存配置。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from common.time import now_utc


def initial_state(now: datetime | None = None) -> dict:
    ts = (now or now_utc()).isoformat()
    return {
        "last_alive_at": ts,
        "last_ping_at": ts,
        "silent_weeks": 0,
        "sent_message_ids": [],
        "processed_uids": [],
        "enabled": True,
    }


def trim_state(state: dict, max_sent_ids: int, max_processed_uids: int) -> None:
    """保留最近若干条记录，防止 state.json 无限增长。"""
    if len(state.get("sent_message_ids", [])) > max_sent_ids:
        state["sent_message_ids"] = state["sent_message_ids"][-max_sent_ids:]
    if len(state.get("processed_uids", [])) > max_processed_uids:
        state["processed_uids"] = state["processed_uids"][-max_processed_uids:]


def load_state(path: str | Path) -> dict:
    state_path = Path(path)
    if not state_path.exists():
        state = initial_state()
        save_state(state, state_path)
        return state
    try:
        with state_path.open("r", encoding="utf-8") as f:
            state = json.load(f)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Failed to parse state file: {e}") from e
    # 补全缺失字段，兼容老版本
    for key, value in initial_state().items():
        state.setdefault(key, value)
    return state


def save_state(state: dict, path: str | Path = "state.json") -> None:
    with Path(path).open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")
