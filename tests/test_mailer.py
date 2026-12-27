"""测 send_ping 的登录凭据和 TLS 模式，不联网。"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from common import smtp as common_smtp
from keepalive.config import load_config
from keepalive.mailer import send_ping


class _FakeSMTP:
    """登录、记录发送内容的内存 SMTP。"""

    instances: list = []

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.login_args = None
        self.sent = []
        self.starttls_called = False
        _FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        self.starttls_called = True

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, msg):
        self.sent.append(msg)


def _setup(port):
    _FakeSMTP.instances.clear()
    return load_config(
        env={
            "CONTROL_EMAIL": "ctrl@gmail.com",
            "CONTROL_PASS": "app-password",
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": str(port),
            "WHITELIST_EMAILS": "a@example.com",
            "REMOTE_REPO": "owner/repo",
            "REMOTE_TOKEN": "x",
            "MAIL_DRY": "false",
        }
    )


def test_port_465_uses_implicit_tls(monkeypatch):
    """465 走 SMTP_SSL，不调用 starttls（Gmail 默认配置）。"""
    config = _setup(port=465)
    monkeypatch.setattr(common_smtp.smtplib, "SMTP_SSL", _FakeSMTP)

    ids = send_ping(config, "ALIVE-TEST")

    smtp = _FakeSMTP.instances[0]
    assert smtp.starttls_called is False
    assert smtp.login_args == ("ctrl@gmail.com", "app-password")
    assert len(ids) == 1 and ids[0] == smtp.sent[0]["Message-ID"]
    assert "ALIVE-TEST" in smtp.sent[0]["Subject"]


def test_port_587_uses_starttls(monkeypatch):
    """587 走 STARTTLS。"""
    config = _setup(port=587)
    monkeypatch.setattr(common_smtp.smtplib, "SMTP", _FakeSMTP)

    send_ping(config, "ALIVE-TEST")

    smtp = _FakeSMTP.instances[0]
    assert smtp.starttls_called is True
    assert smtp.login_args == ("ctrl@gmail.com", "app-password")


def test_from_header_is_control_email(monkeypatch):
    """From 头是控制邮箱，回信才会回到控制收件箱。"""
    config = _setup(port=587)
    monkeypatch.setattr(common_smtp.smtplib, "SMTP", _FakeSMTP)

    send_ping(config, "ALIVE-TEST")

    msg = _FakeSMTP.instances[0].sent[0]
    assert "ctrl@gmail.com" in msg["From"]
    assert "alive-bot" in msg["From"]


def test_mail_dry_does_not_open_smtp(monkeypatch):
    """MAIL_DRY 时只生成 Message-ID，不连接 SMTP。"""
    config = load_config(
        env={
            "CONTROL_EMAIL": "ctrl@gmail.com",
            "CONTROL_PASS": "app-password",
            "WHITELIST_EMAILS": "a@example.com",
            "REMOTE_REPO": "owner/repo",
            "REMOTE_TOKEN": "x",
            "MAIL_DRY": "true",
        }
    )
    monkeypatch.setattr(
        common_smtp,
        "open_smtp",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("SMTP opened")),
    )

    ids = send_ping(config, "ALIVE-TEST")

    assert len(ids) == 1
