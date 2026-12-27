"""保活主流程：查 → 发 → 匹配 → 改仓库 → 存盘。"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable

from common.email import mask_email
from common.time import now_utc

from . import imap, mailer, remote
from .config import KeepAliveConfig
from .domain import (
    build_block_text,
    calc_silent_weeks,
    describe_active,
    format_last_date,
    new_cycle_id,
    select_reply,
)
from .state import load_state, save_state, trim_state

log = logging.getLogger(__name__)

FetchMails = Callable[[KeepAliveConfig, str | None], list[dict]]
PingSender = Callable[[KeepAliveConfig, str], list[str]]
RemoteWriter = Callable[[KeepAliveConfig, str], None]


def run_once(
    config: KeepAliveConfig,
    *,
    fetch_mails: FetchMails | None = None,
    ping_sender: PingSender | None = None,
    remote_writer: RemoteWriter | None = None,
    now: datetime | None = None,
) -> int:
    fetch_mails = fetch_mails or imap.fetch_new_mails
    ping_sender = ping_sender or mailer.send_ping
    remote_writer = remote_writer or remote.write_remote
    current = now or now_utc()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)

    state = load_state(config.state_file)
    if not state.get("enabled", True):
        log.info("State disabled, skipping this run")
        return 0

    # ---- 1. 先查：取上一轮及更早到达的邮件 ----
    try:
        mails = fetch_mails(config, state.get("last_ping_at"))
    except Exception as e:
        log.error("Failed to fetch inbox: %s", e)
        return 1

    # ---- 2. 再发：本轮询问 ----
    cycle_id = new_cycle_id()
    try:
        sent_ids = ping_sender(config, cycle_id)
    except Exception as e:
        log.error("Failed to send ping: %s", e)
        if "535" in str(e):
            log.error(
                "SMTP 535 = auth rejected. For Gmail this usually means the "
                "login password was used instead of an app password. Enable "
                "2FA, then generate one at https://myaccount.google.com/"
                "apppasswords and put it in CONTROL_PASS (IMAP must also be "
                "enabled in Gmail settings)."
            )
        return 1
    state["sent_message_ids"].extend(sent_ids)
    state["last_ping_at"] = current.astimezone(timezone.utc).isoformat()

    # ---- 3. 匹配：白名单 + 排除自己发的 + 未处理过 ----
    hit = select_reply(
        mails,
        config.whitelist,
        set(state["sent_message_ids"]),
        set(state["processed_uids"]),
    )

    # ---- 4. 生成文本 & 改仓库 ----
    if hit:
        log.info(
            "Reply hit: uid=%s from=%s date=%s",
            hit["uid"],
            mask_email(hit["from"]),
            hit["date"].isoformat(),
        )
        # 统一存 UTC，避免邮件头的本地时区和 now_utc() 混用
        state["last_alive_at"] = hit["date"].astimezone(timezone.utc).isoformat()
        state["silent_weeks"] = 0
        state["processed_uids"].append(hit["uid"])
        block_text = build_block_text(status="ALIVE", desc=describe_active(0))
    else:
        weeks = calc_silent_weeks(state.get("last_alive_at"), now=current)
        state["silent_weeks"] = weeks
        last_date = format_last_date(state.get("last_alive_at"))
        block_text = build_block_text(
            status="TIMEOUT", desc=describe_active(weeks), last_date=last_date
        )
        log.info("No reply hit, silent for %d week(s)", weeks)

    try:
        remote_writer(config, block_text)
    except Exception as e:
        log.error("Failed to write target repo: %s", e)
        # 写仓库失败也把状态存下来，避免重复发信
        trim_state(state, config.max_sent_ids, config.max_processed_uids)
        save_state(state, config.state_file)
        return 1

    # ---- 5. 裁剪 & 存盘 ----
    trim_state(state, config.max_sent_ids, config.max_processed_uids)
    save_state(state, config.state_file)
    log.info("Done. DRY_RUN=%s", config.dry_run)
    return 0
