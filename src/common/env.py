"""环境变量读取与校验。纯函数，不在 import 时读取配置。"""

from __future__ import annotations

import os
from typing import Mapping

from dotenv import load_dotenv


class ConfigError(ValueError):
    """配置缺失或格式错误。"""


def load_env(env: Mapping[str, str] | None = None) -> Mapping[str, str]:
    """返回传入的环境变量；未传入时加载本地 .env 后读取 os.environ。"""
    if env is not None:
        return env
    load_dotenv()
    return os.environ


def env_str(
    env: Mapping[str, str],
    key: str,
    default: str | None = None,
    *,
    required: bool = False,
) -> str:
    raw = env.get(key)
    value = raw.strip() if raw is not None else ""
    if not value:
        if required:
            raise ConfigError(f"Missing required environment variable: {key}")
        return default if default is not None else ""
    return value


def env_int(
    env: Mapping[str, str],
    key: str,
    default: int,
    *,
    minimum: int | None = None,
) -> int:
    raw = env.get(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as e:
        raise ConfigError(f"{key} must be an integer") from e
    if minimum is not None and value < minimum:
        raise ConfigError(f"{key} must be >= {minimum}")
    return value


def env_float(
    env: Mapping[str, str],
    key: str,
    default: float,
    *,
    minimum: float | None = None,
) -> float:
    raw = env.get(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as e:
        raise ConfigError(f"{key} must be a number") from e
    if minimum is not None and value < minimum:
        raise ConfigError(f"{key} must be >= {minimum}")
    return value


def env_bool(env: Mapping[str, str], key: str, default: bool = False) -> bool:
    raw = env.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")
