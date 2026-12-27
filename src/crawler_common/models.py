"""爬虫通用数据模型与文章合并规则。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date


@dataclass(frozen=True)
class Article:
    module: str
    title: str
    url: str
    published: date | None = None
    summary: str = ""


@dataclass(frozen=True)
class ArticleDetail:
    title: str | None = None
    published: date | None = None
    summary: str = ""


def _prefer_title(current: str, candidate: str | None) -> str:
    if candidate and (
        not current
        or current.endswith(("...", "…"))
        or len(candidate) > len(current)
    ):
        return candidate
    return current


def merge_articles(first: Article, second: Article) -> Article:
    """合并同一 URL 的两次抓取结果，优先保留更完整的字段。"""
    return replace(
        first,
        title=_prefer_title(first.title, second.title),
        published=first.published or second.published,
        summary=first.summary or second.summary,
    )


def enrich_article(article: Article, detail: ArticleDetail | None) -> Article:
    """用详情页补全或替换列表中的截断信息。"""
    if detail is None:
        return article
    return Article(
        module=article.module,
        title=_prefer_title(article.title, detail.title),
        url=article.url,
        published=article.published or detail.published,
        summary=detail.summary or article.summary,
    )
