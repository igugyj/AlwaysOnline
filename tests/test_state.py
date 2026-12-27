"""测 trim_state 的裁剪逻辑，不碰网络。"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from keepalive.config import load_config
from keepalive.state import trim_state

_CONFIG = load_config(
    env={
        "CONTROL_EMAIL": "test@example.com",
        "CONTROL_PASS": "x",
        "REMOTE_REPO": "owner/repo",
        "REMOTE_TOKEN": "x",
    }
)
MAX_SENT_IDS = _CONFIG.max_sent_ids
MAX_PROCESSED_UIDS = _CONFIG.max_processed_uids


def test_trim_keeps_only_tail():
    state = {
        "sent_message_ids": [f"<{i}@x>" for i in range(100)],
        "processed_uids": [str(i) for i in range(500)],
    }
    trim_state(state, MAX_SENT_IDS, MAX_PROCESSED_UIDS)
    assert len(state["sent_message_ids"]) == MAX_SENT_IDS
    assert state["sent_message_ids"][-1] == "<99@x>"
    assert state["sent_message_ids"][0] == f"<{100 - MAX_SENT_IDS}@x>"
    assert len(state["processed_uids"]) == MAX_PROCESSED_UIDS
    assert state["processed_uids"][-1] == "499"
    assert state["processed_uids"][0] == str(500 - MAX_PROCESSED_UIDS)


def test_trim_noop_when_under_limit():
    state = {
        "sent_message_ids": ["<a@x>", "<b@x>"],
        "processed_uids": ["1", "2"],
    }
    trim_state(state, MAX_SENT_IDS, MAX_PROCESSED_UIDS)
    assert state["sent_message_ids"] == ["<a@x>", "<b@x>"]
    assert state["processed_uids"] == ["1", "2"]
