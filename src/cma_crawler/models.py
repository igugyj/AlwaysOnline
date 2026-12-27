"""气象人才爬虫的常量与模块定义。"""

from __future__ import annotations

from crawler_common.models import Article, ArticleDetail

MODULE_KEY = "cma"
MODULE_LABEL = "气象人才招聘"
SENDER_NAME = "Web_Crawler"

HOME_URL = "http://zp.cmatec.cn/GZBM/home.do"
COUNT_URL = "http://zp.cmatec.cn/GZBM/paste.do?template=homeload.htm&ggmc="
LIST_URL = "http://zp.cmatec.cn/GZBM/paste.do?template=loadIndexArticle.htm"
DETAIL_URL_TEMPLATE = "http://zp.cmatec.cn/cms/preview/article.do?id={article_id}"

PAGE_SIZE = 16
SUMMARY_LIMIT = 220

__all__ = [
    "Article",
    "ArticleDetail",
    "COUNT_URL",
    "DETAIL_URL_TEMPLATE",
    "HOME_URL",
    "LIST_URL",
    "MODULE_KEY",
    "MODULE_LABEL",
    "PAGE_SIZE",
    "SENDER_NAME",
    "SUMMARY_LIMIT",
]
