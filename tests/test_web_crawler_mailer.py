"""汇总邮件格式、发件名和 SMTP 模式测试。"""

from __future__ import annotations

import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_crawler.config import CrawlerConfig  # noqa: E402
from web_crawler.mailer import (  # noqa: E402
    SmtpMailer,
    build_message,
    render_email,
)
from web_crawler.models import Article  # noqa: E402


def _groups():
    return {
        "notice": [
            Article(
                module="notice",
                title="通知 <script>alert(1)</script>",
                url="https://jwc.cuit.edu.cn/info/1161/1.htm",
                published=date(2026, 12, 25),
                summary="摘要 & 内容",
            )
        ],
        "teaching": [
            Article(
                module="teaching",
                title="教学通知",
                url="https://jwc.cuit.edu.cn/info/1174/2.htm",
                published=None,
            )
        ],
    }


def _content():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    return render_email("alice@example.com", _groups(), now)


def test_subject_contains_date_and_count_in_cst():
    content = _content()
    assert content.subject == "[Web_Crawler] 教务处新通知（2026-12-27，2 条）"
    assert "2026-12-27 20:00（UTC+8）" in content.plain


def test_plain_and_html_escape_content_and_include_only_groups():
    content = _content()
    assert "通知 <script>alert(1)</script>" in content.plain
    assert "原文：https://jwc.cuit.edu.cn/info/1161/1.htm" in content.plain
    assert '<a href="https://jwc.cuit.edu.cn/info/1161/1.htm">' in content.html
    assert "<script>alert(1)</script>" not in content.html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content.html
    assert "摘要 &amp; 内容" in content.html
    assert "教学通知" in content.plain
    assert "未知" in content.plain


def test_from_header_uses_web_crawler_and_control_email():
    content = _content()
    msg = build_message("ctrl@gmail.com", "alice@example.com", content)
    assert msg["From"] == "Web_Crawler <ctrl@gmail.com>"
    assert msg["To"] == "alice@example.com"
    assert msg["Subject"] == content.subject
    assert msg.get_body(preferencelist=("plain",)) is not None
    assert msg.get_body(preferencelist=("html",)) is not None


class _FakeSMTP:
    instances: list["_FakeSMTP"] = []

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


def _cfg(port: int) -> CrawlerConfig:
    return CrawlerConfig(
        control_email="ctrl@gmail.com",
        control_pass="app-pass",
        smtp_host="smtp.example.com",
        smtp_port=port,
        subscriptions={"alice@example.com": ("notice",)},
    )


def test_smtp_465_uses_ssl(monkeypatch):
    _FakeSMTP.instances.clear()
    monkeypatch.setattr("common.smtp.smtplib.SMTP_SSL", _FakeSMTP)
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    SmtpMailer(_cfg(465)).send("alice@example.com", _groups(), now)

    smtp = _FakeSMTP.instances[0]
    assert smtp.starttls_called is False
    assert smtp.login_args == ("ctrl@gmail.com", "app-pass")
    assert smtp.sent[0]["From"] == "Web_Crawler <ctrl@gmail.com>"


def test_smtp_587_uses_starttls(monkeypatch):
    _FakeSMTP.instances.clear()
    monkeypatch.setattr("common.smtp.smtplib.SMTP", _FakeSMTP)
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    SmtpMailer(_cfg(587)).send("alice@example.com", _groups(), now)

    smtp = _FakeSMTP.instances[0]
    assert smtp.starttls_called is True
    assert smtp.login_args == ("ctrl@gmail.com", "app-pass")
