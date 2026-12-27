"""气象人才汇总邮件格式和 SMTP 模式测试。"""

from __future__ import annotations

import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cma_crawler.config import CmaCrawlerConfig  # noqa: E402
from cma_crawler.mailer import (  # noqa: E402
    SmtpMailer,
    build_message,
    render_email,
)
from cma_crawler.models import Article  # noqa: E402


def _groups():
    return {
        "cma": [
            Article(
                module="cma",
                title="通知 <script>alert(1)</script>",
                url="http://zp.cmatec.cn/cms/preview/article.do?id=101",
                published=date(2026, 12, 25),
                summary="摘要 & 内容",
            ),
            Article(
                module="cma",
                title="第二条通知",
                url="http://zp.cmatec.cn/cms/preview/article.do?id=102",
                published=None,
            ),
        ]
    }


def _content():
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    return render_email("alice@example.com", _groups(), now)


def _cfg(port: int = 465) -> CmaCrawlerConfig:
    return CmaCrawlerConfig(
        control_email="ctrl@gmail.com",
        control_pass="app-pass",
        smtp_host="smtp.example.com",
        smtp_port=port,
        subscriptions={"alice@example.com": ("cma",)},
    )


def test_cma_subject_contains_date_and_count_in_cst():
    content = _content()
    assert content.subject == "[Web_Crawler] 气象人才招聘新通知（2026-12-27，2 条）"
    assert "2026-12-27 20:00（UTC+8）" in content.plain
    assert "气象人才招聘" in content.plain


def test_plain_and_html_escape_content():
    content = _content()
    assert "通知 <script>alert(1)</script>" in content.plain
    assert "原文：http://zp.cmatec.cn/cms/preview/article.do?id=101" in content.plain
    assert '<a href="http://zp.cmatec.cn/cms/preview/article.do?id=101">' in content.html
    assert "<script>alert(1)</script>" not in content.html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content.html
    assert "摘要 &amp; 内容" in content.html
    assert "未知" in content.plain


def test_from_header_uses_web_crawler_and_control_email():
    content = _content()
    msg = build_message("ctrl@gmail.com", "alice@example.com", content)
    assert msg["From"] == "Web_Crawler <ctrl@gmail.com>"
    assert msg["To"] == "alice@example.com"
    assert msg["Subject"] == "[Web_Crawler] 气象人才招聘新通知（2026-12-27，2 条）"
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


def test_smtp_465_uses_ssl(monkeypatch):
    _FakeSMTP.instances.clear()
    monkeypatch.setattr("common.smtp.smtplib.SMTP_SSL", _FakeSMTP)
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    SmtpMailer(_cfg(465)).send("alice@example.com", _groups(), now)

    smtp = _FakeSMTP.instances[0]
    assert smtp.starttls_called is False
    assert smtp.login_args == ("ctrl@gmail.com", "app-pass")
    assert smtp.sent[0]["From"] == "Web_Crawler <ctrl@gmail.com>"
    assert smtp.sent[0]["Subject"] == "[Web_Crawler] 气象人才招聘新通知（2026-12-27，2 条）"


def test_smtp_587_uses_starttls(monkeypatch):
    _FakeSMTP.instances.clear()
    monkeypatch.setattr("common.smtp.smtplib.SMTP", _FakeSMTP)
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    SmtpMailer(_cfg(587)).send("alice@example.com", _groups(), now)

    smtp = _FakeSMTP.instances[0]
    assert smtp.starttls_called is True
    assert smtp.login_args == ("ctrl@gmail.com", "app-pass")
