"""气象人才爬虫状态文件读写测试。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cma_crawler.state import (  # noqa: E402
    StateError,
    load_state,
    new_state,
    prune_state,
    save_state,
)


def test_missing_state_initializes_empty(tmp_path):
    state = load_state(tmp_path / "cma_state.json")
    assert state["seen"] == {}
    assert state["version"] == 1


def test_state_roundtrip_and_only_keeps_cma_module(tmp_path):
    path = tmp_path / "cma_state.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "seen": {
                    "cma": {"http://zp.cmatec.cn/cms/preview/article.do?id=1": "t"},
                    "notice": {"https://jwc.cuit.edu.cn/info/1161/1.htm": "t"},
                },
            }
        ),
        encoding="utf-8",
    )

    loaded = load_state(path)
    assert loaded["seen"] == {
        "cma": {"http://zp.cmatec.cn/cms/preview/article.do?id=1": "t"}
    }

    save_state(path, loaded)
    assert path.read_text(encoding="utf-8").endswith("\n")
    assert loaded["updated_at"] is not None


def test_corrupt_state_raises(tmp_path):
    path = tmp_path / "cma_state.json"
    path.write_text("{bad", encoding="utf-8")
    with pytest.raises(StateError):
        load_state(path)

    path.write_text(json.dumps({"seen": []}), encoding="utf-8")
    with pytest.raises(StateError):
        load_state(path)


def test_prune_keeps_newest_entries():
    state = new_state()
    state["seen"]["cma"] = {
        "old": "2026-01-01T00:00:00+00:00",
        "mid": "2026-02-01T00:00:00+00:00",
        "new": "2026-03-01T00:00:00+00:00",
    }
    assert prune_state(state, 2) is True
    assert set(state["seen"]["cma"]) == {"mid", "new"}
    assert prune_state(state, 2) is False
