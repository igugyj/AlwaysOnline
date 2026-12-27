"""通用汇总邮件生成与 SMTP 发送。站点名称和模块标签由业务包传入。"""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, formatdate
from typing import Mapping

from common.email import mask_email
from common.smtp import open_smtp
from common.time import CST

from .models import Article

log = logging.getLogger(__name__)

SENDER_NAME = "Web_Crawler"


@dataclass(frozen=True)
class EmailContent:
    subject: str
    plain: str
    html: str


def _local_time(now: datetime) -> datetime:
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(CST)


def render_email(
    recipient: str,
    groups: dict[str, list[Article]],
    now: datetime,
    *,
    site_label: str,
    module_labels: Mapping[str, str],
    sender_name: str = SENDER_NAME,
) -> EmailContent:
    total = sum(len(items) for items in groups.values())
    local = _local_time(now)
    time_label = local.strftime("%Y-%m-%d %H:%M")
    subject = f"[{sender_name}] {site_label}新通知（{local:%Y-%m-%d}，{total} 条）"

    plain_lines = [
        f"{sender_name} 发现 {total} 条新通知",
        f"生成时间：{time_label}（UTC+8）",
        "",
    ]
    html_parts = [
        "<!doctype html><html><body>",
        f"<p>{html.escape(sender_name)} 发现 <strong>{total}</strong> 条新通知</p>",
        f"<p>生成时间：{html.escape(time_label)}（UTC+8）</p>",
    ]

    for module_key, items in groups.items():
        label = module_labels[module_key]
        plain_lines.append(f"【{label}】")
        html_parts.append(f"<h2>{html.escape(label)}</h2><ol>")
        for item in items:
            published = (
                item.published.strftime("%Y-%m-%d") if item.published else "未知"
            )
            plain_lines.append(f"- {item.title}")
            plain_lines.append(f"  发布日期：{published}")
            if item.summary:
                plain_lines.append(f"  摘要：{item.summary}")
            plain_lines.append(f"  原文：{item.url}")
            plain_lines.append("")

            html_parts.append("<li>")
            html_parts.append(
                f'<p><a href="{html.escape(item.url, quote=True)}">'
                f"{html.escape(item.title)}</a></p>"
            )
            html_parts.append(f"<p>发布日期：{html.escape(published)}</p>")
            if item.summary:
                html_parts.append(f"<p>摘要：{html.escape(item.summary)}</p>")
            html_parts.append("</li>")
        html_parts.append("</ol>")

    html_parts.append("</body></html>")
    return EmailContent(
        subject=subject,
        plain="\n".join(plain_lines).rstrip() + "\n",
        html="".join(html_parts),
    )


def build_message(
    sender_email: str,
    recipient: str,
    content: EmailContent,
    *,
    sender_name: str = SENDER_NAME,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, sender_email))
    msg["To"] = recipient
    msg["Subject"] = content.subject
    msg["Date"] = formatdate(localtime=False)
    msg.set_content(content.plain)
    msg.add_alternative(content.html, subtype="html")
    return msg


class SmtpMailer:
    def __init__(
        self,
        config,
        *,
        site_label: str,
        module_labels: Mapping[str, str],
        sender_name: str = SENDER_NAME,
    ) -> None:
        self.config = config
        self.site_label = site_label
        self.module_labels = module_labels
        self.sender_name = sender_name

    def send(
        self, recipient: str, groups: dict[str, list[Article]], now: datetime
    ) -> None:
        content = render_email(
            recipient,
            groups,
            now,
            site_label=self.site_label,
            module_labels=self.module_labels,
            sender_name=self.sender_name,
        )
        msg = build_message(
            self.config.control_email,
            recipient,
            content,
            sender_name=self.sender_name,
        )
        with open_smtp(self.config.smtp_host, self.config.smtp_port) as smtp:
            smtp.login(self.config.control_email, self.config.control_pass)
            smtp.send_message(msg)
        total = sum(len(items) for items in groups.values())
        log.info("Sent %d notice(s) to %s", total, mask_email(recipient))
