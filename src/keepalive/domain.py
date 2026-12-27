"""保活模块的纯业务规则：状态描述、区块文案与回复匹配。"""

from __future__ import annotations

import uuid
from datetime import datetime

from common.email import is_whitelisted
from common.time import now_utc, parse_iso

CALLOUT_ALIVE = "> [!NOTE]\n> Active · {desc}"
CALLOUT_TIMEOUT = "> [!WARNING]\n> Inactive · {desc}\n>\n> Last confirmed: {last_date}"
CALLOUT_TIMEOUT_NO_DATE = "> [!WARNING]\n> Inactive · {desc}"
DATE_FORMAT = "%Y-%m-%d"


def build_block_text(status: str, desc: str, last_date: str | None = None) -> str:
    """只生成标记之间的 callout 内容，标记行本身不在这里。"""
    if status == "ALIVE":
        return CALLOUT_ALIVE.format(desc=desc)
    if last_date:
        return CALLOUT_TIMEOUT.format(desc=desc, last_date=last_date)
    return CALLOUT_TIMEOUT_NO_DATE.format(desc=desc)


def format_last_date(iso_value: str | None) -> str | None:
    """把 last_alive_at 转成 YYYY-MM-DD，解析失败返回 None。"""
    dt = parse_iso(iso_value)
    return dt.strftime(DATE_FORMAT) if dt else None


def new_cycle_id() -> str:
    """生成本轮询问邮件的短编号，如 ALIVE-7F3A2C。"""
    return f"ALIVE-{uuid.uuid4().hex[:6].upper()}"


def calc_silent_weeks(
    last_alive_at_iso: str | None, *, now: datetime | None = None
) -> int:
    """计算距上次存活过了多少整周。未设置时返回 0。"""
    last = parse_iso(last_alive_at_iso)
    if last is None:
        return 0
    current = now or now_utc()
    delta_days = (current - last).days
    return max(0, delta_days // 7)


def _plural(n: int, unit: str) -> str:
    """按数量返回单复数形式，如 '1 year' 或 '2 years'。"""
    suffix = "" if n == 1 else "s"
    return f"{n} {unit}{suffix}"


def describe_active(total_weeks: int) -> str:
    """按 52 周进年、4 周进月、余数为周的规则生成英文描述。"""
    if total_weeks <= 0:
        return "within 1 week"
    if total_weeks < 4:
        return f"{_plural(total_weeks, 'week')} ago"

    years = total_weeks // 52
    rem = total_weeks % 52
    months = rem // 4
    weeks = rem % 4

    parts = []
    if years:
        parts.append(_plural(years, "year"))
    if months:
        parts.append(_plural(months, "month"))
    if weeks:
        parts.append(_plural(weeks, "week"))
    if not parts:  # 兜底，理论上不会到
        parts.append(_plural(0, "week"))
    return " ".join(parts) + " ago"


def select_reply(
    mails: list[dict],
    whitelist: tuple[str, ...] | list[str],
    sent_message_ids: set[str],
    processed_uids: set[str],
) -> dict | None:
    """选第一封满足：白名单 + 非自己发出 + 未处理过的回信。"""
    for mail in mails:
        if not is_whitelisted(mail["from"], whitelist):
            continue
        if mail["message_id"] in sent_message_ids:
            continue
        if mail["uid"] in processed_uids:
            continue
        return mail
    return None
