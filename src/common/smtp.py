"""SMTP 连接工厂。465 用隐式 TLS，其他端口用 STARTTLS。"""

from __future__ import annotations

import smtplib


def open_smtp(host: str, port: int):
    if port == 465:
        return smtplib.SMTP_SSL(host, port)
    smtp = smtplib.SMTP(host, port)
    smtp.starttls()
    return smtp
