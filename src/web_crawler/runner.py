"""教务处爬虫主流程：收集 -> 对比状态 -> 按收件人筛选 -> 发信 -> 写状态。"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from common.email import mask_email
from crawler_common.fetch import HttpFetcher
from crawler_common.models import Article, ArticleDetail

from .config import CrawlerConfig
from .mailer import SmtpMailer, render_email
from .models import MODULES
from .sources import collect_articles, enrich_article, parse_detail_page
from .state import load_state, prune_state, save_state

log = logging.getLogger(__name__)


class FetcherLike(Protocol):
    def get_text(self, url: str) -> str: ...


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
    baseline_modules: tuple[str, ...]
    new_by_module: dict[str, list[Article]]
    deliveries: tuple[Delivery, ...]
    state_saved: bool


def _enrich_new_articles(
    new_by_module: dict[str, list[Article]], fetcher: FetcherLike
) -> dict[str, list[Article]]:
    urls: list[str] = []
    seen: set[str] = set()
    for items in new_by_module.values():
        for item in items:
            if item.url not in seen:
                seen.add(item.url)
                urls.append(item.url)

    details: dict[str, ArticleDetail] = {}
    for url in urls:
        try:
            details[url] = parse_detail_page(fetcher.get_text(url), url)
        except Exception as e:  # 详情页失败不影响列表中的通知
            log.warning("Failed to fetch detail page %s: %s", url, e)

    return {
        module_key: [
            enrich_article(item, details.get(item.url)) for item in items
        ]
        for module_key, items in new_by_module.items()
    }


def _build_deliveries(
    subscriptions: dict[str, tuple[str, ...]],
    new_by_module: dict[str, list[Article]],
) -> list[Delivery]:
    deliveries: list[Delivery] = []
    for recipient, modules in subscriptions.items():
        groups: dict[str, list[Article]] = {}
        included_urls: set[str] = set()
        for module_key in modules:
            items = [
                item
                for item in new_by_module.get(module_key, [])
                if item.url not in included_urls
            ]
            if not items:
                continue
            groups[module_key] = items
            included_urls.update(item.url for item in items)
        if groups:
            deliveries.append(Delivery(recipient=recipient, groups=groups))
    return deliveries


def _record_new(
    state: dict, new_by_module: dict[str, list[Article]], timestamp: str
) -> None:
    for module_key, items in new_by_module.items():
        target = state["seen"].setdefault(module_key, {})
        for item in items:
            target.setdefault(item.url, timestamp)


def run_once(
    config: CrawlerConfig,
    *,
    fetcher: FetcherLike | None = None,
    mailer: MailerLike | None = None,
    now: datetime | None = None,
) -> RunOutcome:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    fetcher = fetcher or HttpFetcher(timeout=config.timeout_seconds)
    mailer = mailer or SmtpMailer(config)

    collected = collect_articles(fetcher, config.max_pages)
    state = load_state(config.state_file)
    timestamp = now.astimezone(timezone.utc).isoformat()

    baseline_modules: list[str] = []
    for module in MODULES:
        if module.key not in state["seen"]:
            state["seen"][module.key] = {
                article.url: timestamp for article in collected[module.key]
            }
            baseline_modules.append(module.key)

    new_by_module: dict[str, list[Article]] = {}
    for module in MODULES:
        if module.key in baseline_modules:
            continue
        seen_urls = state["seen"][module.key]
        items = [
            article
            for article in collected[module.key]
            if article.url not in seen_urls
        ]
        if items:
            new_by_module[module.key] = items

    new_by_module = _enrich_new_articles(new_by_module, fetcher)
    deliveries = _build_deliveries(config.subscriptions, new_by_module)

    log.info(
        "Crawler checked %d module(s): baseline=%d, new=%d, deliveries=%d",
        len(MODULES),
        len(baseline_modules),
        sum(len(items) for items in new_by_module.values()),
        len(deliveries),
    )

    if config.dry_run:
        for module_key in baseline_modules:
            log.info("[DRY-RUN] Would initialize baseline for module %s", module_key)
        for delivery in deliveries:
            content = render_email(delivery.recipient, delivery.groups, now)
            log.info(
                "[DRY-RUN] Would send to %s: %s\n%s",
                mask_email(delivery.recipient),
                content.subject,
                content.plain,
            )
        if not deliveries and not baseline_modules:
            log.info("[DRY-RUN] No matching new notices; no email would be sent")
        return RunOutcome(
            baseline_modules=tuple(baseline_modules),
            new_by_module=new_by_module,
            deliveries=tuple(deliveries),
            state_saved=False,
        )

    # 全部收件人发送成功后才推进状态，发送失败会抛异常且不保存。
    if deliveries:
        for delivery in deliveries:
            mailer.send(delivery.recipient, delivery.groups, now)
        _record_new(state, new_by_module, timestamp)
    elif new_by_module:
        # 新通知所属模块当前无人订阅：不发信，但下一次运行不再算“新”。
        _record_new(state, new_by_module, timestamp)

    changed = bool(baseline_modules or new_by_module)
    if prune_state(state, config.max_seen):
        changed = True
    if changed:
        save_state(config.state_file, state)
        log.info("Saved crawler state to %s", config.state_file)

    return RunOutcome(
        baseline_modules=tuple(baseline_modules),
        new_by_module=new_by_module,
        deliveries=tuple(deliveries),
        state_saved=changed,
    )
