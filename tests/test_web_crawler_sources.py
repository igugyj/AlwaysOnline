"""首页栏目、列表页和详情页解析测试。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_crawler.models import MODULE_KEYS  # noqa: E402
from web_crawler.sources import (  # noqa: E402
    SourceError,
    canonicalize_article_url,
    parse_detail_page,
    parse_homepage_panels,
    parse_list_page,
)


HOME_HTML = """
<html><body>
<div class="panel-heading">通知公告
  <a class="more" href="https://jwc.cuit.edu.cn/tzgg.htm">更多 &gt;&gt;</a>
</div>
<div class="panel-body">
  <div class="title">
    <h5><a href="/info/1161/1001.htm">通知公告一</a></h5>
    <h6>12/25</h6>
  </div>
</div>
<div class="panel-heading">教学运行 <a href="/tzgg/jxyx.htm">更多</a></div>
<div class="panel-body">
  <div class="title">
    <h5><a href="https://jwc.cuit.edu.cn/info/1174/2001.htm">​教学运行一</a></h5>
    <h6>12/23</h6>
  </div>
</div>
<div class="panel-heading">学科竞赛 <a href="/tzgg/cxcy.htm">更多</a></div>
<p style="height: 2px"></p>
<table><tr><td>
  <a href="/info/1182/3001.htm" title="学科竞赛一"><img src="x.png"></a>
  <a href="https://www.cuit.edu.cn/info/1006/3002.htm" title="外站竞赛通知"></a>
  <a href="https://evil.example.com/info/1/1.htm" title="不应出现"></a>
  <a href="https://jwc.cuit.edu.cn/tzgg/cxcy.htm">栏目链接</a>
</td></tr></table>
<div class="panel-heading">创新创业训练计划</div>
<table><tr><td>
  <a href="https://jwc.cuit.edu.cn/info/1181/4001.htm" title="双创通知"></a>
</td></tr></table>
<div class="panel-heading">学籍管理</div>
<div class="panel-body">
  <a href="/info/1175/9999.htm" title="不应出现"></a>
</div>
</body></html>
"""


def test_homepage_parses_only_four_modules():
    panels = parse_homepage_panels(HOME_HTML)
    assert tuple(panels) == MODULE_KEYS

    assert [a.title for a in panels["notice"]] == ["通知公告一"]
    assert [a.title for a in panels["teaching"]] == ["教学运行一"]
    assert [a.title for a in panels["competition"]] == [
        "学科竞赛一",
        "外站竞赛通知",
    ]
    assert [a.title for a in panels["innovation"]] == ["双创通知"]
    assert all(a.title != "不应出现" for items in panels.values() for a in items)


def test_homepage_rejects_missing_module_heading():
    html = (
        '<div class="panel-heading">通知公告</div>'
        '<div class="panel-body"><div class="title">'
        '<h5><a href="/info/1161/1.htm">标题</a></h5></div></div>'
    )
    try:
        parse_homepage_panels(html)
    except SourceError as e:
        assert "教学运行" in str(e)
    else:
        raise AssertionError("expected SourceError")


def test_list_page_parses_full_dates_and_next_link():
    html = """
    <div class="news_list">
      <div class="title">
        <h5><a href="../info/1161/1001.htm">完整 <span>标题</span></a></h5>
        <h6>2026/12/25</h6>
      </div>
      <div class="title">
        <h5><a href="https://jwc.cuit.edu.cn/info/1161/1002.htm">第二条</a></h5>
        <h6>2026-12-20</h6>
      </div>
    </div>
    <a class="Next" href="tzgg/2.htm">下页</a>
    <a class="Next" href="tzgg/1.htm">尾页</a>
    """
    items, next_url = parse_list_page(
        html, "https://jwc.cuit.edu.cn/tzgg.htm", "notice"
    )
    assert [a.title for a in items] == ["完整 标题", "第二条"]
    assert [a.published.isoformat() for a in items if a.published] == [
        "2026-12-25",
        "2026-12-20",
    ]
    assert next_url == "https://jwc.cuit.edu.cn/tzgg/2.htm"


def test_list_page_rejects_empty_structure():
    try:
        parse_list_page("<div class='news_list'></div>", "https://x.cn/a", "notice")
    except SourceError as e:
        assert "No articles" in str(e)
    else:
        raise AssertionError("expected SourceError")


def test_canonicalize_only_accepts_cuit_article_urls():
    assert (
        canonicalize_article_url(
            "https://jwc.cuit.edu.cn/tzgg.htm",
            "../info/1161/3773.htm ",
        )
        == "https://jwc.cuit.edu.cn/info/1161/3773.htm"
    )
    assert (
        canonicalize_article_url(
            "https://jwc.cuit.edu.cn/",
            "https://www.cuit.edu.cn/old/info/1090/53217.htm",
        )
        == "https://www.cuit.edu.cn/old/info/1090/53217.htm"
    )
    assert canonicalize_article_url("https://jwc.cuit.edu.cn/", "/tzgg.htm") is None
    assert (
        canonicalize_article_url(
            "https://jwc.cuit.edu.cn/", "https://example.com/info/1/2.htm"
        )
        is None
    )


def test_detail_page_parses_title_date_and_summary():
    html = """
    <html><head>
      <meta name="description" content="摘要 A &amp; B 很长">
      <title>详情标题-教务处</title>
    </head><body>
      <h3>完整通知标题</h3>
      <div>2026-12-25 点击：[1]</div>
      <div id="vsb_content"><div class="v_news_content">正文内容</div></div>
    </body></html>
    """
    detail = parse_detail_page(html, "https://jwc.cuit.edu.cn/info/1161/1.htm")
    assert detail.title == "完整通知标题"
    assert detail.published.isoformat() == "2026-12-25"
    assert detail.summary == "摘要 A & B 很长"
