"""用 mock 测保活流程的查/发/匹配/写仓库分支，不联网。"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from common.time import now_utc
from keepalive.config import load_config
from keepalive.flow import run_once
from keepalive.state import load_state, save_state


def _make_config(tmp_path):
    return load_config(
        env={
            "CONTROL_EMAIL": "test@example.com",
            "CONTROL_PASS": "x",
            "WHITELIST_EMAILS": "a@example.com,b@example.com",
            "REMOTE_REPO": "owner/repo",
            "REMOTE_TOKEN": "x",
            "STATE_FILE": str(tmp_path / "state.json"),
            "DRY_RUN": "false",
            "MAIL_DRY": "true",
        }
    )


def _seed_state(tmp_path, *, enabled=True):
    state_path = Path(tmp_path / "state.json")
    save_state(
        {
            "last_alive_at": "2026-10-01T00:00:00+00:00",
            "last_ping_at": "2026-10-10T00:00:00+00:00",
            "silent_weeks": 0,
            "sent_message_ids": [],
            "processed_uids": [],
            "enabled": enabled,
        },
        state_path,
    )
    return state_path


def _mail(uid, sender, msg_id, dt):
    return {"uid": uid, "from": sender, "message_id": msg_id, "date": dt}


def test_hit_updates_silent_to_zero(tmp_path):
    state_path = _seed_state(tmp_path)
    config = _make_config(tmp_path)
    now = datetime(2026, 10, 18, tzinfo=timezone.utc)
    reply = _mail("uid1", "a@example.com", "<reply@x>", now)
    captured = {}

    rc = run_once(
        config,
        fetch_mails=lambda cfg, since: [reply],
        ping_sender=lambda cfg, cid: ["<ping@x>"],
        remote_writer=lambda cfg, text: captured.setdefault("text", text),
        now=now,
    )

    assert rc == 0
    assert "within 1 week" in captured["text"]
    state = load_state(state_path)
    assert state["silent_weeks"] == 0
    assert state["last_alive_at"].startswith("2026-10-18")
    assert "uid1" in state["processed_uids"]
    assert state["sent_message_ids"] == ["<ping@x>"]


def test_no_hit_increases_silent(tmp_path):
    state_path = _seed_state(tmp_path)
    config = _make_config(tmp_path)
    now = datetime(2026, 10, 18, tzinfo=timezone.utc)
    # 发件人不在白名单，应忽略
    other = _mail("uid9", "stranger@evil.com", "<x@y>", now)
    captured = {}

    rc = run_once(
        config,
        fetch_mails=lambda cfg, since: [other],
        ping_sender=lambda cfg, cid: ["<ping@x>"],
        remote_writer=lambda cfg, text: captured.setdefault("text", text),
        now=now,
    )

    assert rc == 0
    assert "week" in captured["text"] or "month" in captured["text"]
    state = load_state(state_path)
    assert state["silent_weeks"] >= 2


def test_disabled_exits_early(tmp_path):
    _seed_state(tmp_path, enabled=False)
    config = _make_config(tmp_path)
    called = {"fetch": False, "send": False}

    def fake_fetch(cfg, since):
        called["fetch"] = True
        return []

    def fake_send(cfg, cid):
        called["send"] = True
        return []

    rc = run_once(
        config,
        fetch_mails=fake_fetch,
        ping_sender=fake_send,
        remote_writer=lambda cfg, text: None,
        now=now_utc(),
    )

    assert rc == 0
    assert called == {"fetch": False, "send": False}


def test_inbox_failure_returns_one_and_does_not_send(tmp_path):
    _seed_state(tmp_path)
    config = _make_config(tmp_path)
    called = {"send": False}

    def fake_fetch(cfg, since):
        raise RuntimeError("IMAP down")

    def fake_send(cfg, cid):
        called["send"] = True
        return []

    rc = run_once(
        config,
        fetch_mails=fake_fetch,
        ping_sender=fake_send,
        remote_writer=lambda cfg, text: None,
        now=datetime(2026, 10, 18, tzinfo=timezone.utc),
    )

    assert rc == 1
    assert called["send"] is False
