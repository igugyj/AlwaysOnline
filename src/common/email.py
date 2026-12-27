"""邮箱地址处理与日志脱敏。"""

from __future__ import annotations


def normalize_addr(raw: str) -> str:
    """从 'Name <a@b.com>' 提取 a@b.com 并转小写。"""
    if not raw:
        return ""
    if "<" in raw and ">" in raw:
        raw = raw[raw.index("<") + 1 : raw.index(">")]
    return raw.strip().lower()


def is_whitelisted(sender_raw: str, whitelist: list[str] | tuple[str, ...]) -> bool:
    """发件人是否在白名单内。"""
    addr = normalize_addr(sender_raw)
    return addr in {w.lower() for w in whitelist}


def mask_email(addr: str) -> str:
    """遮蔽邮箱本地部分，只保留首字符和域名，用于日志。"""
    if not addr or "@" not in addr:
        return "***"
    local, domain = addr.split("@", 1)
    if not local:
        return f"***@{domain}"
    return f"{local[0]}***@{domain}"
