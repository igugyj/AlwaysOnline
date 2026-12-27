"""爬虫通用异常。"""

from __future__ import annotations


class SourceError(RuntimeError):
    """页面抓取或结构解析失败。"""
