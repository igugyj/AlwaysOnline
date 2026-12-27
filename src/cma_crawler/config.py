"""气象人才爬虫配置。运行时读取环境变量，复用公共订阅解析。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from common.env import ConfigError, env_bool, env_float, env_int, env_str, load_env
from crawler_common.subscriptions import (
    filter_subscriptions,
    parse_subscriptions,
)

from .models import MODULE_KEY

ALLOWED_MODULE_KEYS: tuple[str, ...] = (MODULE_KEY,)


@dataclass(frozen=True)
class CmaCrawlerConfig:
    control_email: str
    control_pass: str
    smtp_host: str
    smtp_port: int
    subscriptions: dict[str, tuple[str, ...]]
    max_pages: int = 10
    max_seen: int = 5000
    state_file: Path = Path("cma_state.json")
    dry_run: bool = False
    fetch_detail: bool = False
    timeout_seconds: float = 20.0
    log_level: str = "INFO"


def load_config(env: Mapping[str, str] | None = None) -> CmaCrawlerConfig:
    values = load_env(env)
    all_subscriptions = parse_subscriptions(
        env_str(values, "CRAWLER_SUBSCRIPTIONS", required=True)
    )
    return CmaCrawlerConfig(
        control_email=env_str(values, "CONTROL_EMAIL", required=True),
        control_pass=env_str(values, "CONTROL_PASS", required=True),
        smtp_host=env_str(values, "SMTP_HOST", "smtp.gmail.com"),
        smtp_port=env_int(values, "SMTP_PORT", 465, minimum=1),
        subscriptions=filter_subscriptions(all_subscriptions, ALLOWED_MODULE_KEYS),
        max_pages=env_int(values, "CMA_MAX_PAGES", 10, minimum=1),
        max_seen=env_int(values, "CRAWLER_MAX_SEEN", 5000, minimum=1),
        state_file=Path(env_str(values, "CMA_STATE_FILE", "cma_state.json")),
        dry_run=env_bool(values, "CRAWLER_DRY_RUN", False),
        fetch_detail=env_bool(values, "CRAWLER_FETCH_DETAIL", False),
        timeout_seconds=env_float(values, "CRAWLER_TIMEOUT", 20.0, minimum=1.0),
        log_level=env_str(values, "LOG_LEVEL", "INFO"),
    )


__all__ = [
    "ALLOWED_MODULE_KEYS",
    "CmaCrawlerConfig",
    "ConfigError",
    "load_config",
    "parse_subscriptions",
]
