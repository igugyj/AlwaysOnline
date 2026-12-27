"""教务处爬虫状态读写，复用通用状态实现。"""

from __future__ import annotations

from pathlib import Path

from crawler_common import state as core

from .models import MODULE_KEYS

STATE_VERSION = core.STATE_VERSION
StateError = core.StateError


def new_state() -> dict:
    return core.new_state()


def load_state(path: str | Path) -> dict:
    return core.load_state(Path(path), allowed_modules=MODULE_KEYS)


def prune_state(state: dict, max_seen: int) -> bool:
    return core.prune_state(state, max_seen)


def save_state(path: str | Path, state: dict) -> None:
    core.save_state(Path(path), state)
