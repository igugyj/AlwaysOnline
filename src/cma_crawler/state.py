"""气象人才爬虫状态读写，复用通用状态实现。"""

from __future__ import annotations

from pathlib import Path

from crawler_common import state as core

from .models import MODULE_KEY

STATE_VERSION = core.STATE_VERSION
StateError = core.StateError
ALLOWED_MODULE_KEYS: tuple[str, ...] = (MODULE_KEY,)


def new_state() -> dict:
    return core.new_state()


def load_state(path: str | Path) -> dict:
    return core.load_state(Path(path), allowed_modules=ALLOWED_MODULE_KEYS)


def prune_state(state: dict, max_seen: int) -> bool:
    return core.prune_state(state, max_seen)


def save_state(path: str | Path, state: dict) -> None:
    core.save_state(Path(path), state)


__all__ = [
    "ALLOWED_MODULE_KEYS",
    "STATE_VERSION",
    "StateError",
    "load_state",
    "new_state",
    "prune_state",
    "save_state",
]
