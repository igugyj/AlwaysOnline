"""教务处汇总邮件生成与发送，复用通用邮件引擎。"""

from __future__ import annotations

from datetime import datetime

from common.email import mask_email
from crawler_common.mailer import (
    EmailContent,
    SmtpMailer as BaseSmtpMailer,
)
from crawler_common.mailer import (
    build_message as _build_message,
)
from crawler_common.mailer import (
    render_email as _render_email,
)

from .config import CrawlerConfig
from .models import MODULE_BY_KEY, SENDER_NAME, Article

SITE_LABEL = "教务处"
MODULE_LABELS = {key: module.label for key, module in MODULE_BY_KEY.items()}


def render_email(
    recipient: str, groups: dict[str, list[Article]], now: datetime
) -> EmailContent:
    return _render_email(
        recipient,
        groups,
        now,
        site_label=SITE_LABEL,
        module_labels=MODULE_LABELS,
        sender_name=SENDER_NAME,
    )


def build_message(sender_email: str, recipient: str, content: EmailContent):
    return _build_message(
        sender_email, recipient, content, sender_name=SENDER_NAME
    )


class SmtpMailer(BaseSmtpMailer):
    def __init__(self, config: CrawlerConfig) -> None:
        super().__init__(
            config,
            site_label=SITE_LABEL,
            module_labels=MODULE_LABELS,
            sender_name=SENDER_NAME,
        )


__all__ = [
    "EmailContent",
    "SmtpMailer",
    "build_message",
    "mask_email",
    "render_email",
]
