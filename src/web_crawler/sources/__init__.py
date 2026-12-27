"""教务处数据源解析与采集入口。"""

from .jwc.collector import collect_articles
from .jwc.parser import (
    SourceError,
    canonicalize_article_url,
    enrich_article,
    normalize_text,
    parse_date,
    parse_detail_page,
    parse_homepage_panels,
    parse_list_page,
)

__all__ = [
    "SourceError",
    "canonicalize_article_url",
    "collect_articles",
    "enrich_article",
    "normalize_text",
    "parse_date",
    "parse_detail_page",
    "parse_homepage_panels",
    "parse_list_page",
]
