"""保活模块配置。运行时从环境变量读取，本地自动加载 .env。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from common.env import env_bool, env_int, env_str, load_env


@dataclass(frozen=True)
class KeepAliveConfig:
    control_email: str
    control_pass: str
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int
    whitelist: tuple[str, ...]
    remote_repo: str
    remote_file: str
    remote_branch: str
    remote_token: str
    remote_block_start: str
    remote_block_end: str
    max_sent_ids: int
    max_processed_uids: int
    state_file: Path
    dry_run: bool
    mail_dry: bool
    log_level: str


def load_config(env: Mapping[str, str] | None = None) -> KeepAliveConfig:
    values = load_env(env)
    whitelist = tuple(
        item.strip()
        for item in env_str(values, "WHITELIST_EMAILS").split(",")
        if item.strip()
    )
    return KeepAliveConfig(
        control_email=env_str(values, "CONTROL_EMAIL", required=True),
        control_pass=env_str(values, "CONTROL_PASS", required=True),
        imap_host=env_str(values, "IMAP_HOST", "imap.gmail.com"),
        imap_port=env_int(values, "IMAP_PORT", 993, minimum=1),
        smtp_host=env_str(values, "SMTP_HOST", "smtp.gmail.com"),
        smtp_port=env_int(values, "SMTP_PORT", 465, minimum=1),
        whitelist=whitelist,
        remote_repo=env_str(values, "REMOTE_REPO", required=True),
        remote_file=env_str(values, "REMOTE_FILE", "alive.txt"),
        remote_branch=env_str(values, "REMOTE_BRANCH", "main"),
        remote_token=env_str(values, "REMOTE_TOKEN", required=True),
        remote_block_start=env_str(
            values, "REMOTE_BLOCK_START", "<!-- alive_start -->"
        ),
        remote_block_end=env_str(values, "REMOTE_BLOCK_END", "<!-- alive_end -->"),
        max_sent_ids=env_int(values, "MAX_SENT_IDS", 30, minimum=1),
        max_processed_uids=env_int(values, "MAX_PROCESSED_UIDS", 100, minimum=1),
        state_file=Path(env_str(values, "STATE_FILE", "state.json")),
        dry_run=env_bool(values, "DRY_RUN", False),
        mail_dry=env_bool(values, "MAIL_DRY", False),
        log_level=env_str(values, "LOG_LEVEL", "INFO"),
    )
