"""气象人才爬虫主流程：采集 -> 对比状态 -> 补全详情 -> 发信 -> 写状态。"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from common.email import mask_email
from common.time import now_utc
from crawler_common.fetch import HttpFetcher
from crawler_common.models import Article

from .config import CmaCrawlerConfig
from .mailer import SmtpMailer, render_email
from .models import MODULE_KEY
from .source import FetcherLike, collect_articles, enrich_articles
from .state import load_state, prune_state, save_state

log = logging.getLogger(__name__)


class MailerLike(Protocol):
    def send(
        self, recipient: str, groups: dict[str, list[Article]], now: datetime
    ) -> None: ...


@dataclass(frozen=True)
class Delivery:
    recipient: str
    groups: dict[str, list[Article]]


@dataclass(frozen=True)
class RunOutcome:
    baseline: bool
    new_articles: tuple[Article, ...]
    deliveries: tuple[Delivery, ...]
    state_saved: bool


def _record_new(state: dict, articles: list[Article], timestamp: str) -> None:
    target = state["seen"].setdefault(MODULE_KEY, {})
    for article in articles:
        target.setdefault(article.url, timestamp)


def run_once(
    config: CmaCrawlerConfig,
    *,
    fetcher: FetcherLike | None = None,
    mailer: MailerLike | None = None,
    now: datetime | None = None,
) -> RunOutcome:
    current = now or now_utc()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    fetcher = fetcher or HttpFetcher(timeout=config.timeout_seconds)
    mailer = mailer or SmtpMailer(config)

    collected = collect_articles(fetcher, config.max_pages)
    state = load_state(config.state_file)
    timestamp = current.astimezone(timezone.utc).isoformat()

    baseline = MODULE_KEY not in state["seen"]
    if baseline:
        state["seen"][MODULE_KEY] = {
            article.url: timestamp for article in collected
        }
        new_articles: list[Article] = []
    else:
        seen_urls = state["seen"][MODULE_KEY]
        new_articles = [
            article for article in collected if article.url not in seen_urls
        ]
        if new_articles:
            new_articles = enrich_articles(fetcher, new_articles)

    deliveries: list[Delivery] = []
    if new_articles:
        for recipient, modules in config.subscriptions.items():
            if MODULE_KEY not in modules:
                continue
            deliveries.append(
                Delivery(
                    recipient=recipient,
                    groups={MODULE_KEY: list(new_articles)},
                )
            )

    log.info(
        "CMA crawler checked %d notice(s): baseline=%s, new=%d, deliveries=%d",
        len(collected),
        baseline,
        len(new_articles),
        len(deliveries),
    )

    if config.dry_run:
        if baseline:
            log.info(
                "[DRY-RUN] Would initialize baseline with %d notice(s)",
                len(collected),
            )
        for delivery in deliveries:
            content = render_email(delivery.recipient, delivery.groups, current)
            log.info(
                "[DRY-RUN] Would send to %s: %s\n%s",
                mask_email(delivery.recipient),
                content.subject,
                content.plain,
            )
        if not deliveries and not baseline:
            log.info(
                "[DRY-RUN] No matching new notices; no email would be sent"
            )
        return RunOutcome(
            baseline=baseline,
            new_articles=tuple(new_articles),
            deliveries=tuple(deliveries),
            state_saved=False,
        )

    # 所有收件人发送成功后才推进状态；发送失败抛异常且不保存状态。
    if deliveries:
        for delivery in deliveries:
            mailer.send(delivery.recipient, delivery.groups, current)
        _record_new(state, new_articles, timestamp)
    elif new_articles:
        # 当前无人订阅 cma：不发信，但记录已见，避免后续补发历史通知。
        _record_new(state, new_articles, timestamp)

    changed = baseline or bool(new_articles)
    if prune_state(state, config.max_seen):
        changed = True
    if changed:
        save_state(config.state_file, state)
        log.info("Saved CMA crawler state to %s", config.state_file)

    return RunOutcome(
        baseline=baseline,
        new_articles=tuple(new_articles),
        deliveries=tuple(deliveries),
        state_saved=changed,
    )
