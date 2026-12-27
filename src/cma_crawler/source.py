"""气象人才通知的采集：总数接口 + 表单分页 POST，仅对新增文章补全详情。"""

from __future__ import annotations

import logging
from typing import Mapping, Protocol

from crawler_common.models import Article, enrich_article, merge_articles

from .models import COUNT_URL, LIST_URL, PAGE_SIZE
from .parser import parse_count, parse_detail_page, parse_list_page

log = logging.getLogger(__name__)


class FetcherLike(Protocol):
    def get_text(self, url: str) -> str: ...

    def post_form(self, url: str, data: Mapping[str, str]) -> str: ...


def collect_articles(fetcher: FetcherLike, max_pages: int) -> list[Article]:
    """按总数分页抓取通知公告列表。"""
    count = parse_count(fetcher.get_text(COUNT_URL))
    required_pages = (count + PAGE_SIZE - 1) // PAGE_SIZE
    if required_pages == 0:
        log.info("Notice count is 0; nothing to collect")
        return []

    pages = min(required_pages, max_pages)
    if pages < required_pages:
        log.info(
            "Notice count %d needs %d page(s); fetching first %d page(s)",
            count,
            required_pages,
            pages,
        )

    merged: list[Article] = []
    index: dict[str, int] = {}
    fetched_pages = 0
    for page in range(pages):
        html = fetcher.post_form(
            LIST_URL,
            {
                "start": str(page * PAGE_SIZE),
                "limit": str(PAGE_SIZE),
                "ggmc": "",
            },
        )
        fetched_pages += 1
        page_items = parse_list_page(html)
        if not page_items:
            break
        for item in page_items:
            if item.url in index:
                pos = index[item.url]
                merged[pos] = merge_articles(merged[pos], item)
            else:
                index[item.url] = len(merged)
                merged.append(item)

    log.info(
        "Collected %d notice(s) from %d page(s)", len(merged), fetched_pages
    )
    return merged


def enrich_articles(fetcher: FetcherLike, articles: list[Article]) -> list[Article]:
    """为新增文章抓详情页补全标题、日期和摘要；单篇失败时保留列表信息。"""
    enriched: list[Article] = []
    for article in articles:
        try:
            detail = parse_detail_page(fetcher.get_text(article.url), article.url)
        except Exception as e:
            log.warning("Failed to fetch detail page %s: %s", article.url, e)
            enriched.append(article)
        else:
            enriched.append(enrich_article(article, detail))
    return enriched


__all__ = ["FetcherLike", "collect_articles", "enrich_articles"]
