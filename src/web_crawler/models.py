"""教务处爬虫的模块定义与数据模型。"""

from __future__ import annotations

from dataclasses import dataclass

from crawler_common.models import Article, ArticleDetail

HOME_URL = "https://jwc.cuit.edu.cn/"
SENDER_NAME = "Web_Crawler"


@dataclass(frozen=True)
class Module:
    key: str
    label: str
    homepage_heading: str
    list_url: str


MODULES: tuple[Module, ...] = (
    Module(
        key="notice",
        label="通知公告",
        homepage_heading="通知公告",
        list_url="https://jwc.cuit.edu.cn/tzgg.htm",
    ),
    Module(
        key="teaching",
        label="教学运行",
        homepage_heading="教学运行",
        list_url="https://jwc.cuit.edu.cn/tzgg/jxyx.htm",
    ),
    Module(
        key="competition",
        label="学科竞赛",
        homepage_heading="学科竞赛",
        list_url="https://jwc.cuit.edu.cn/cxcy/xkjs.htm",
    ),
    Module(
        key="innovation",
        label="创新创业训练计划",
        homepage_heading="创新创业训练计划",
        list_url="https://jwc.cuit.edu.cn/cxcy/cxcyxljh.htm",
    ),
)

MODULE_BY_KEY: dict[str, Module] = {m.key: m for m in MODULES}
MODULE_KEYS: tuple[str, ...] = tuple(m.key for m in MODULES)

__all__ = [
    "Article",
    "ArticleDetail",
    "HOME_URL",
    "MODULE_BY_KEY",
    "MODULE_KEYS",
    "MODULES",
    "Module",
    "SENDER_NAME",
]
