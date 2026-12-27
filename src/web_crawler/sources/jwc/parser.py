"""教务处网页解析：固定只识别四个模块。"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from crawler_common.errors import SourceError
from crawler_common.models import Article, ArticleDetail, enrich_article

from ...models import HOME_URL, MODULES, Module

SUMMARY_LIMIT = 220

_DATE_RE = re.compile(r"(20\d{2})\s*[/\-年.]\s*(\d{1,2})\s*[/\-月.]\s*(\d{1,2})")
_ARTICLE_PATH_RE = re.compile(r"/info/\d+/\d+\.htm$", re.IGNORECASE)
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff]")
_SPACE_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    value = _ZERO_WIDTH_RE.sub("", value or "")
    value = value.replace("\xa0", " ")
    return _SPACE_RE.sub(" ", value).strip()


def canonicalize_article_url(base_url: str, href: str | None) -> str | None:
    """把列表中的链接规范化。只接受 *.cuit.edu.cn 的文章链接。"""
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
    if host != "cuit.edu.cn" and not host.endswith(".cuit.edu.cn"):
        return None
    if not _ARTICLE_PATH_RE.search(parts.path):
        return None

    path = re.sub(r"/{2,}", "/", parts.path)
    netloc = host
    if parts.port:
        netloc = f"{host}:{parts.port}"
    return urlunsplit((scheme, netloc, path, "", ""))


def parse_date(value: str) -> date | None:
    match = _DATE_RE.search(normalize_text(value))
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _clean_title(value: str) -> str:
    return normalize_text(value)


def _heading_text(tag: Tag) -> str:
    # 面板标题可能形如 “教学运行 更多 >>”，优先取标题节点自身的文本。
    direct = "".join(
        str(s) for s in tag.find_all(string=True, recursive=False) if str(s).strip()
    )
    label = normalize_text(direct)
    if label:
        return label
    full = normalize_text(tag.get_text(" ", strip=True))
    for a in tag.find_all("a"):
        full = full.replace(normalize_text(a.get_text(" ", strip=True)), "")
    return normalize_text(full)


def _parse_entry(div: Tag, module_key: str, base_url: str) -> Article | None:
    link = div.find("a", href=True)
    if link is None:
        return None
    url = canonicalize_article_url(base_url, link.get("href"))
    if not url:
        return None
    title = _clean_title(link.get_text(" ", strip=True) or link.get("title", ""))
    if not title:
        return None
    date_tag = div.find("h6")
    published = parse_date(date_tag.get_text(" ", strip=True)) if date_tag else None
    return Article(module=module_key, title=title, url=url, published=published)


def _add_article(
    target: list[Article], seen: set[str], article: Article
) -> None:
    if article.url in seen:
        return
    seen.add(article.url)
    target.append(article)


def parse_homepage_panels(html: str) -> dict[str, list[Article]]:
    """解析首页四个指定栏目，其他栏目一律忽略。"""
    soup = BeautifulSoup(html, "html.parser")
    headings = soup.find_all("div", class_="panel-heading")
    result: dict[str, list[Article]] = {}

    for module in MODULES:
        heading = next(
            (h for h in headings if _heading_text(h) == module.homepage_heading),
            None,
        )
        if heading is None:
            raise SourceError(
                f"Homepage module heading not found: {module.homepage_heading}"
            )
        content = _panel_content(heading)
        if not content:
            raise SourceError(
                f"Homepage module body not found: {module.homepage_heading}"
            )
        result[module.key] = _parse_panel_body(content, module, HOME_URL)

    return result


def _panel_content(heading: Tag) -> list[Tag]:
    """定位栏目内容。

    通知公告 / 教学运行使用 div.panel-body；学科竞赛和创新创业训练计划
    则是 heading 后直接跟 p + table，没有 panel-body 包裹，因此统一收集
    heading 后续兄弟节点，遇到下一个 panel-heading 就停止。
    """
    roots: list[Tag] = []
    for sibling in heading.next_siblings:
        if not isinstance(sibling, Tag):
            continue
        classes = sibling.get("class") or []
        if sibling.name == "div" and "panel-body" in classes:
            return [sibling]
        if sibling.name == "div" and "panel-heading" in classes:
            break
        roots.append(sibling)
    return roots


def _parse_panel_body(roots: list[Tag], module: Module, base_url: str) -> list[Article]:
    articles: list[Article] = []
    seen: set[str] = set()

    # 通知公告 / 教学运行：div.title + h5 + h6（带日期）
    for root in roots:
        for div in root.find_all("div", class_="title"):
            article = _parse_entry(div, module.key, base_url)
            if article:
                _add_article(articles, seen, article)

        # 学科竞赛 / 创新创业训练计划：卡片式链接，日期需从详情页补
        for link in root.find_all("a", href=True):
            if link.find_parent("div", class_="title") is not None:
                continue
            url = canonicalize_article_url(base_url, link.get("href"))
            if not url or url in seen:
                continue
            title = _clean_title(
                link.get("title") or link.get_text(" ", strip=True)
            )
            if not title:
                continue
            _add_article(
                articles, seen, Article(module=module.key, title=title, url=url)
            )

    if not articles:
        raise SourceError(f"No articles parsed from homepage module: {module.label}")
    return articles


def parse_list_page(
    html: str, page_url: str, module_key: str
) -> tuple[list[Article], str | None]:
    """解析列表页，返回文章和“下页”链接。"""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("div.news_list")
    if container is None:
        raise SourceError(f"News list not found: {page_url}")

    articles: list[Article] = []
    seen: set[str] = set()
    for div in container.find_all("div", class_="title"):
        article = _parse_entry(div, module_key, page_url)
        if article:
            _add_article(articles, seen, article)

    if not articles:
        raise SourceError(f"No articles parsed from list page: {page_url}")

    next_url = _find_next_page(soup, page_url)
    return articles, next_url


def _find_next_page(soup: BeautifulSoup, page_url: str) -> str | None:
    for link in soup.find_all("a", class_="Next", href=True):
        text = normalize_text(link.get_text(" ", strip=True))
        if "下页" not in text:
            continue
        next_url = urljoin(page_url, link["href"].strip())
        if next_url.rstrip("/") == page_url.rstrip("/"):
            return None
        return next_url
    return None


def parse_detail_page(html: str, url: str) -> ArticleDetail:
    """提取详情页标题、发布日期和摘要；字段缺失时返回空值。"""
    soup = BeautifulSoup(html, "html.parser")

    title: str | None = None
    h3 = soup.find("h3")
    if h3 is not None:
        title = normalize_text(h3.get_text(" ", strip=True)) or None
    if not title:
        og = soup.find("meta", attrs={"property": "og:title"})
        if og and og.get("content"):
            title = normalize_text(str(og["content"]))
    if not title and soup.title is not None:
        raw_title = normalize_text(soup.title.get_text(" ", strip=True))
        title = re.sub(r"[-_—|]\s*教务处.*$", "", raw_title).strip() or raw_title

    published: date | None = None
    # 发布日期通常紧跟在 h3 下方；先看 h3 附近的文本，再退回整页前部。
    near_text = ""
    if h3 is not None:
        parts: list[str] = []
        node = h3
        for _ in range(4):
            node = node.find_next_sibling()
            if node is None:
                break
            parts.append(node.get_text(" ", strip=True))
        near_text = " ".join(parts)
    published = parse_date(near_text)
    if published is None:
        published = parse_date(soup.get_text(" ", strip=True)[:2000])

    summary = ""
    description = soup.find("meta", attrs={"name": "description"})
    if description and description.get("content"):
        summary = normalize_text(str(description["content"]))
    if not summary:
        content = soup.select_one("#vsb_content") or soup.select_one(
            ".v_news_content"
        )
        if content is not None:
            summary = normalize_text(content.get_text(" ", strip=True))
    if len(summary) > SUMMARY_LIMIT:
        summary = summary[:SUMMARY_LIMIT].rstrip() + "…"

    return ArticleDetail(title=title, published=published, summary=summary)


__all__ = [
    "SUMMARY_LIMIT",
    "SourceError",
    "canonicalize_article_url",
    "enrich_article",
    "normalize_text",
    "parse_date",
    "parse_detail_page",
    "parse_homepage_panels",
    "parse_list_page",
]
