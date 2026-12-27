"""气象人才招聘页面解析测试。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cma_crawler.parser import (  # noqa: E402
    SourceError,
    canonicalize_article_url,
    parse_count,
    parse_detail_page,
    parse_list_page,
)


def test_parse_count_success_string_and_number():
    assert parse_count('{"success": true, "msg": "89"}') == 89
    assert parse_count('{"success": true, "msg": 0}') == 0


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[]",
        '{"success": false, "msg": "boom"}',
        '{"success": true, "msg": "abc"}',
        '{"success": true, "msg": "-1"}',
        '{"msg": "89"}',
    ],
)
def test_parse_count_rejects_invalid_response(raw):
    with pytest.raises(SourceError):
        parse_count(raw)


def test_canonicalize_article_url_only_accepts_site_article_links():
    expected = "http://zp.cmatec.cn/cms/preview/article.do?id=12345"
    assert canonicalize_article_url("/cms/preview/article.do?id=12345") == expected
    assert (
        canonicalize_article_url(
            "https://zp.cmatec.cn/cms/preview/article.do?id=12345"
        )
        == expected
    )
    assert (
        canonicalize_article_url(
            "http://zp.cmatec.cn/cms/preview/article.do?foo=1&id=12345"
        )
        == expected
    )
    assert canonicalize_article_url("javascript:void(0)") is None
    assert canonicalize_article_url("#") is None
    assert canonicalize_article_url("") is None
    assert (
        canonicalize_article_url(
            "http://evil.example.com/cms/preview/article.do?id=12345"
        )
        is None
    )
    assert canonicalize_article_url("/cms/preview/other.do?id=12345") is None
    assert canonicalize_article_url("/cms/preview/article.do?id=abc") is None
    assert canonicalize_article_url("/cms/preview/article.do") is None


LIST_HTML = """
<html><body>
<ul class="yzggul">
  <li class="qw">
    <a href="/cms/preview/article.do?id=101" title="关于2027年招聘的通知">短标题</a>
    <span class="data">2026-12-25</span>
  </li>
  <li class="qw">
    <a href="https://zp.cmatec.cn/cms/preview/article.do?id=102">无 title 属性的通知</a>
    <span class="data">2026/12/24</span>
  </li>
  <li class="qw">
    <a href="/cms/preview/article.do?id=101" title="重复条目"></a>
    <span class="data">2026-12-20</span>
  </li>
  <li class="qw">
    <a href="https://evil.example.com/cms/preview/article.do?id=103" title="外链"></a>
  </li>
  <li class="qw"></li>
</ul>
</body></html>
"""


def test_parse_list_page_skips_empty_li_and_uses_title_and_date():
    items = parse_list_page(LIST_HTML)

    assert [a.title for a in items] == ["关于2027年招聘的通知", "无 title 属性的通知"]
    assert [a.url for a in items] == [
        "http://zp.cmatec.cn/cms/preview/article.do?id=101",
        "http://zp.cmatec.cn/cms/preview/article.do?id=102",
    ]
    assert [a.module for a in items] == ["cma", "cma"]
    assert items[0].published.isoformat() == "2026-12-25"
    assert items[1].published.isoformat() == "2026-12-24"


def test_parse_list_page_rejects_missing_container():
    with pytest.raises(SourceError, match="container"):
        parse_list_page("<html><body></body></html>")


DETAIL_HTML = """
<html><body>
  <div class="zw_top_top">
    <h1>关于2027年度气象人才招聘的通知</h1>
    <h1>2026/12/25 09:30:00 点击阅读量：123</h1>
  </div>
  <div class="zw_top_top_neirong">
    <p>正文 A &amp; B</p>
    <script>should_not_appear()</script>
  </div>
</body></html>
"""


def test_parse_detail_page_uses_first_h1_date_and_body():
    detail = parse_detail_page(
        DETAIL_HTML, "http://zp.cmatec.cn/cms/preview/article.do?id=101"
    )

    assert detail.title == "关于2027年度气象人才招聘的通知"
    assert detail.published.isoformat() == "2026-12-25"
    assert detail.summary == "正文 A & B"


def test_parse_detail_page_truncates_summary():
    body = "甲" * 300
    html = (
        '<div class="zw_top_top"><h1>标题</h1>'
        "<h1>2026-12-25 10:00:00 点击阅读量：1</h1></div>"
        f'<div class="zw_top_top_neirong">{body}</div>'
    )
    detail = parse_detail_page(html, "http://zp.cmatec.cn/cms/preview/article.do?id=1")
    assert len(detail.summary) == 221
    assert detail.summary.endswith("…")


def test_parse_detail_page_missing_fields_returns_empty_values():
    detail = parse_detail_page("<html><body></body></html>", "http://x")
    assert detail.title is None
    assert detail.published is None
    assert detail.summary == ""
