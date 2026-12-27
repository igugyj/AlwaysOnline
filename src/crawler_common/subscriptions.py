"""CRAWLER_SUBSCRIPTIONS 解析与按爬虫模块过滤。"""

from __future__ import annotations

import json

from common.env import ConfigError

# 全局已知模块 key；各爬虫只处理自己的模块。
KNOWN_MODULE_KEYS: tuple[str, ...] = (
    "notice",
    "teaching",
    "competition",
    "innovation",
    "cma",
)


def parse_subscriptions(
    raw: str,
    allowed_keys: tuple[str, ...] = KNOWN_MODULE_KEYS,
) -> dict[str, tuple[str, ...]]:
    """解析 JSON 字典：邮箱 -> 模块列表。"""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ConfigError(
            "CRAWLER_SUBSCRIPTIONS must be a JSON object mapping email to a list "
            'of modules, e.g. {"a@example.com": ["notice", "teaching"]}'
        ) from e

    if not isinstance(data, dict) or not data:
        raise ConfigError("CRAWLER_SUBSCRIPTIONS must be a non-empty JSON object")

    result: dict[str, tuple[str, ...]] = {}
    for raw_email, raw_modules in data.items():
        if not isinstance(raw_email, str) or "@" not in raw_email.strip():
            raise ConfigError(f"Invalid recipient email: {raw_email!r}")
        email = raw_email.strip()
        if not isinstance(raw_modules, list) or any(
            not isinstance(item, str) for item in raw_modules
        ):
            raise ConfigError(
                f"Modules for {email!r} must be a JSON list of strings"
            )

        modules: list[str] = []
        for item in raw_modules:
            key = item.strip()
            if key not in allowed_keys:
                allowed = ", ".join(allowed_keys)
                raise ConfigError(
                    f"Unknown module {key!r} for {email!r}; allowed: {allowed}"
                )
            if key not in modules:
                modules.append(key)

        if email in result:
            # JSON 允许重复键时取并集，避免后写覆盖前一条配置。
            merged = list(result[email])
            merged.extend(k for k in modules if k not in merged)
            result[email] = tuple(merged)
        else:
            result[email] = tuple(modules)

    return result


def filter_subscriptions(
    subscriptions: dict[str, tuple[str, ...]],
    allowed_keys: tuple[str, ...],
) -> dict[str, tuple[str, ...]]:
    """只保留指定模块；邮箱没有任何目标模块时不返回。"""
    allowed = set(allowed_keys)
    result: dict[str, tuple[str, ...]] = {}
    for email, modules in subscriptions.items():
        kept = tuple(key for key in modules if key in allowed)
        if kept:
            result[email] = kept
    return result
