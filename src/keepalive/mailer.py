"""SMTP 发询问邮件。每封 Message-ID 自己生成，便于精确排除。"""

from __future__ import annotations

import logging
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from common.email import mask_email
from common.smtp import open_smtp

from .config import KeepAliveConfig

log = logging.getLogger(__name__)

SENDER_NAME = "alive-bot"
SUBJECT_TEMPLATE = "[{cycle_id}] Please reply with any content to confirm keep-alive"
BODY_TEXT = "Just reply to this email with any content."
LOG_DRY = "[MAIL-DRY] Would send to %s"
LOG_SENT = "Sent ping to %s"


def send_ping(config: KeepAliveConfig, cycle_id: str) -> list[str]:
    """向白名单每个地址各发一封询问邮件，返回发出的 Message-ID 列表。"""
    subject = SUBJECT_TEMPLATE.format(cycle_id=cycle_id)
    body = BODY_TEXT

    domain = (
        config.control_email.split("@")[-1]
        if "@" in config.control_email
        else "alive.local"
    )
    sent_ids: list[str] = []

    for recipient in config.whitelist:
        msg = EmailMessage()
        msg["From"] = formataddr((SENDER_NAME, config.control_email))
        msg["To"] = recipient
        msg["Subject"] = subject
        # 自己生成并写入 Message-ID，才能拿回来做排除
        msg_id = make_msgid(domain=domain)
        msg["Message-ID"] = msg_id
        msg.set_content(body)

        if config.mail_dry:
            log.info(LOG_DRY, mask_email(recipient))
            sent_ids.append(msg_id)
            continue

        with open_smtp(config.smtp_host, config.smtp_port) as smtp:
            smtp.login(config.control_email, config.control_pass)
            smtp.send_message(msg)
        log.info(LOG_SENT, mask_email(recipient))
        sent_ids.append(msg_id)

    return sent_ids
