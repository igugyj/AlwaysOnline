"""气象人才招聘网站页面解析。"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from crawler_common.errors import SourceError
from crawler_common.models import Article, ArticleDetail

from .models import (
    DETAIL_URL_TEMPLATE,
    LIST_URL,
    MODULE_KEY,
    SUMMARY_LIMIT,
)

_DATE_RE = re.compile(r"(20\d{2})\s*[/\-年.]\s*(\d{1,2})\s*[/\-月.]\s*(\d{1,2})")
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")
_SPACE_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    value = _ZERO_WIDTH_RE.sub("", value or "")
    value = value.replace("\xa0", " ")
    return _SPACE_RE.sub(" ", value).strip()


def parse_date(value: str) -> date | None:
    match = _DATE_RE.search(normalize_text(value))
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def canonicalize_article_url(
    href: str | None, base_url: str = LIST_URL
) -> str | None:
    """把列表链接规范化为固定详情 URL。只接受 zp.cmatec.cn 的文章链接。"""
    if not href:
        return None
    href = href.strip()
    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
        return None

    absolute = urljoin(base_url, href)
    parts = urlsplit(absolute)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if scheme not in ("http", "https"):
        return None
    if host != "zp.cmatec.cn":
        return None
    if parts.path.rstrip("/") != "/cms/preview/article.do":
        return None

    article_ids = parse_qs(parts.query).get("id")
    if not article_ids:
        return None
    article_id = article_ids[0].strip()
    if not article_id.isdigit():
        return None
    return DETAIL_URL_TEMPLATE.format(article_id=article_id)


def parse_count(text: str) -> int:
    """解析总数接口返回的 JSON。"""
    try:
        data = json.loads(text)
    except (TypeError, json.JSONDecodeError) as e:
        raise SourceError("Invalid notice count response: not JSON") from e
    if not isinstance(data, dict):
        raise SourceError("Invalid notice count response: expected object")
    if not data.get("success"):
        raise SourceError(
            f"Notice count request failed: {data.get('msg', 'unknown error')}"
        )
    raw = data.get("msg")
    try:
        count = int(str(raw).strip())
    except (TypeError, ValueError) as e:
        raise SourceError(f"Invalid notice count value: {raw!r}") from e
    if count < 0:
        raise SourceError(f"Invalid notice count value: {raw!r}")
    return count


def _parse_entry(item: Tag) -> Article | None:
    link = item.find("a", href=True)
    if link is None:
        return None
    url = canonicalize_article_url(link.get("href"))
    if not url:
        return None
    raw_title = link.get("title") or link.get_text(" ", strip=True)
    title = normalize_text(str(raw_title))
    if not title:
        return None
    date_tag = item.find("span", class_="data")
    published = parse_date(date_tag.get_text(" ", strip=True)) if date_tag else None
    return Article(
        module=MODULE_KEY,
        title=title,
        url=url,
        published=published,
    )


def parse_list_page(html: str) -> list[Article]:
    """解析“通知公告”列表页；跳过末页的空 li，按 URL 去重。"""
    soup = BeautifulSoup(html, "html.parser")
    containers = soup.select("ul.yzggul")
    if not containers:
        raise SourceError("Notice list container not found")

    articles: list[Article] = []
    seen: set[str] = set()
    for container in containers:
        for item in container.find_all("li", class_="qw"):
            article = _parse_entry(item)
            if article is None or article.url in seen:
                continue
            seen.add(article.url)
            articles.append(article)
    return articles


def parse_detail_page(html: str, url: str) -> ArticleDetail:
    """提取详情页标题、发布日期和摘要；字段缺失时返回空值。"""
    del url  # 预留参数，与教务处解析器签名保持一致
    soup = BeautifulSoup(html, "html.parser")

    top = soup.select_one("div.zw_top_top")
    title: str | None = None
    published: date | None = None

    if top is not None:
        headings = [
            normalize_text(h.get_text(" ", strip=True))
            for h in top.find_all("h1")
        ]
        headings = [text for text in headings if text]
        if headings:
            title = headings[0]
            for text in headings[1:]:
                if published is None:
                    published = parse_date(text)
        if published is None:
            published = parse_date(top.get_text(" ", strip=True))

    if title is None:
        first_h1 = soup.find("h1")
        if first_h1 is not None:
            title = normalize_text(first_h1.get_text(" ", strip=True)) or None
    if published is None:
        published = parse_date(soup.get_text(" ", strip=True)[:2000])

    summary = ""
    content = soup.select_one("div.zw_top_top_neirong")
    if content is not None:
        for tag in content.find_all(["script", "style"]):
            tag.decompose()
        summary = normalize_text(content.get_text(" ", strip=True))
    if len(summary) > SUMMARY_LIMIT:
        summary = summary[:SUMMARY_LIMIT].rstrip() + "…"

    return ArticleDetail(title=title, published=published, summary=summary)


__all__ = [
    "SourceError",
    "canonicalize_article_url",
    "normalize_text",
    "parse_count",
    "parse_date",
    "parse_detail_page",
    "parse_list_page",
]
