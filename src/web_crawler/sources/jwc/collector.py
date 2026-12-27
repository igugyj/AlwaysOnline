"""按固定四个模块收集教务处文章，合并首页栏目和专属列表页。"""

from __future__ import annotations

import logging

from crawler_common.errors import SourceError
from crawler_common.models import Article, merge_articles

from ...models import HOME_URL, MODULES
from .parser import parse_homepage_panels, parse_list_page

log = logging.getLogger(__name__)


def _deduplicate(items: list[Article]) -> list[Article]:
    merged: list[Article] = []
    index: dict[str, int] = {}
    for item in items:
        if item.url in index:
            pos = index[item.url]
            merged[pos] = merge_articles(merged[pos], item)
        else:
            index[item.url] = len(merged)
            merged.append(item)
    return merged


def collect_articles(
    fetcher, max_pages: int
) -> dict[str, list[Article]]:
    """抓取首页和四个列表页；任一列表结构异常都直接失败，不发送半批通知。"""
    homepage_html = fetcher.get_text(HOME_URL)
    panels = parse_homepage_panels(homepage_html)

    result: dict[str, list[Article]] = {}
    for module in MODULES:
        items = list(panels.get(module.key, []))
        page_url: str | None = module.list_url
        visited: set[str] = set()
        pages_fetched = 0

        while page_url and pages_fetched < max_pages:
            if page_url in visited:
                log.warning("Pagination loop detected at %s", page_url)
                break
            visited.add(page_url)
            html = fetcher.get_text(page_url)
            page_items, next_url = parse_list_page(html, page_url, module.key)
            items.extend(page_items)
            pages_fetched += 1
            page_url = next_url

        merged = _deduplicate(items)
        if not merged:
            raise SourceError(f"No articles collected for module: {module.label}")
        log.info("Collected %d article(s) for %s", len(merged), module.label)
        result[module.key] = merged

    return result
