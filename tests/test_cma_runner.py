"""气象人才爬虫主流程测试：首次运行、分页、详情、失败和 dry-run。"""

from __future__ import annotations

import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cma_crawler.config import CmaCrawlerConfig  # noqa: E402
from cma_crawler.models import COUNT_URL, LIST_URL  # noqa: E402
from cma_crawler.runner import RunOutcome, run_once  # noqa: E402


class FakeCmaSite:
    def __init__(self) -> None:
        self.items: list[dict] = []
        self._next_id = 100

    def add(
        self,
        title: str,
        *,
        published: str = "2026-12-25",
        summary: str = "",
        list_title: str | None = None,
        fail_detail: bool = False,
    ) -> dict:
        article_id = self._next_id
        self._next_id += 1
        item = {
            "id": article_id,
            "url": f"http://zp.cmatec.cn/cms/preview/article.do?id={article_id}",
            "title": title,
            "list_title": list_title or title,
            "published": published,
            "summary": summary,
            "fail_detail": fail_detail,
        }
        # 网站按发布时间倒序，新通知在最前
        self.items.insert(0, item)
        return item

    def add_base(self, count: int = 2) -> None:
        for index in range(count):
            self.add(f"历史通知{index + 1}", published="2026-12-20")

    def list_html(self, start: int, limit: int) -> str:
        page_items = self.items[start : start + limit]
        entries = []
        for item in page_items:
            title = html.escape(item["list_title"], quote=True)
            entries.append(
                '<li class="qw">'
                f'<a href="/cms/preview/article.do?id={item["id"]}" title="{title}">'
                f"{html.escape(item['list_title'])}</a>"
                f'<span class="data">{item["published"]}</span>'
                "</li>"
            )
        if not page_items or start + limit >= len(self.items):
            # 真实网站末页会多一个空 li
            entries.append('<li class="qw"></li>')
        return (
            "<html><body><ul class=\"yzggul\">"
            + "".join(entries)
            + "</ul></body></html>"
        )

    def detail_html(self, item: dict) -> str:
        if item["fail_detail"]:
            raise RuntimeError("detail server down")
        published = item["published"].replace("-", "/")
        return (
            "<html><body>"
            '<div class="zw_top_top">'
            f"<h1>{html.escape(item['title'])}</h1>"
            f"<h1>{published} 09:30:00 点击阅读量：1</h1>"
            "</div>"
            '<div class="zw_top_top_neirong">'
            f"<p>{html.escape(item['summary'])}</p>"
            "</div></body></html>"
        )


class FakeCmaFetcher:
    def __init__(self, site: FakeCmaSite) -> None:
        self.site = site
        self.text_requests: list[str] = []
        self.post_requests: list[tuple[str, dict[str, str]]] = []

    def get_text(self, url: str) -> str:
        self.text_requests.append(url)
        if url == COUNT_URL:
            return json.dumps({"success": True, "msg": str(len(self.site.items))})
        for item in self.site.items:
            if item["url"] == url:
                return self.site.detail_html(item)
        raise AssertionError(f"unexpected GET {url}")

    def post_form(self, url: str, data) -> str:
        payload = dict(data)
        self.post_requests.append((url, payload))
        if url != LIST_URL:
            raise AssertionError(f"unexpected POST {url}")
        return self.site.list_html(int(payload["start"]), int(payload["limit"]))


class FakeMailer:
    def __init__(self, fail_on: set[str] | None = None) -> None:
        self.calls: list[tuple[str, dict, datetime]] = []
        self.fail_on = fail_on or set()

    def send(self, recipient, groups, now) -> None:
        if recipient in self.fail_on:
            raise RuntimeError("SMTP down")
        self.calls.append((recipient, groups, now))


def make_config(
    tmp_path: Path,
    subscriptions: dict[str, tuple[str, ...]] | None = None,
    *,
    dry_run: bool = False,
    max_pages: int = 10,
    fetch_detail: bool = False,
) -> CmaCrawlerConfig:
    if subscriptions is None:
        subscriptions = {"alice@example.com": ("cma",)}
    return CmaCrawlerConfig(
        control_email="ctrl@gmail.com",
        control_pass="app-pass",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        subscriptions=subscriptions,
        max_pages=max_pages,
        state_file=tmp_path / "cma_state.json",
        dry_run=dry_run,
        fetch_detail=fetch_detail,
    )


NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def _seen_urls(tmp_path: Path) -> set[str]:
    data = json.loads((tmp_path / "cma_state.json").read_text(encoding="utf-8"))
    return set(data["seen"]["cma"])


def test_first_run_sends_existing_notices_without_detail_fetch_by_default(
    tmp_path,
):
    site = FakeCmaSite()
    site.add_base(3)
    fetcher = FakeCmaFetcher(site)
    mailer = FakeMailer()

    outcome = run_once(
        make_config(tmp_path),
        fetcher=fetcher,
        mailer=mailer,
        now=NOW,
    )

    assert isinstance(outcome, RunOutcome)
    assert outcome.baseline is True
    assert len(outcome.new_articles) == 3
    assert len(outcome.deliveries) == 1
    assert outcome.state_saved is True
    assert len(mailer.calls) == 1
    recipient, groups, sent_at = mailer.calls[0]
    assert recipient == "alice@example.com"
    assert sent_at == NOW
    assert [item.title for item in groups["cma"]] == [
        "历史通知3",
        "历史通知2",
        "历史通知1",
    ]
    assert fetcher.text_requests == [COUNT_URL]
    assert len(_seen_urls(tmp_path)) == 3

    second_fetcher = FakeCmaFetcher(site)
    second_mailer = FakeMailer()
    outcome2 = run_once(
        make_config(tmp_path),
        fetcher=second_fetcher,
        mailer=second_mailer,
        now=NOW,
    )
    assert outcome2.baseline is False
    assert outcome2.new_articles == ()
    assert outcome2.state_saved is False
    assert second_mailer.calls == []
    assert second_fetcher.text_requests == [COUNT_URL]


def test_new_notice_without_detail_fetch_uses_list_fields(tmp_path):
    site = FakeCmaSite()
    site.add_base(2)
    cfg = make_config(tmp_path)
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)

    new_item = site.add(
        "详情页完整标题",
        published="2026-12-26",
        summary="详情页摘要",
        list_title="列表页标题...",
    )
    fetcher = FakeCmaFetcher(site)
    mailer = FakeMailer()
    outcome = run_once(cfg, fetcher=fetcher, mailer=mailer, now=NOW)

    assert len(outcome.new_articles) == 1
    article = outcome.new_articles[0]
    assert article.title == "列表页标题..."
    assert article.published.isoformat() == "2026-12-26"
    assert article.summary == ""
    assert fetcher.text_requests == [COUNT_URL]
    assert new_item["url"] in _seen_urls(tmp_path)


def test_new_notice_fetches_detail_and_routes_only_cma_subscribers(tmp_path):
    site = FakeCmaSite()
    site.add_base(2)
    cfg = make_config(
        tmp_path,
        {
            "alice@example.com": ("cma",),
            "bob@example.com": ("notice",),
        },
        fetch_detail=True,
    )
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)

    new_item = site.add(
        "完整的新通知标题",
        published="2026-12-26",
        summary="通知摘要内容",
        list_title="截断的新通知...",
    )
    fetcher = FakeCmaFetcher(site)
    mailer = FakeMailer()
    outcome = run_once(cfg, fetcher=fetcher, mailer=mailer, now=NOW)

    assert outcome.baseline is False
    assert len(outcome.new_articles) == 1
    article = outcome.new_articles[0]
    assert article.title == "完整的新通知标题"
    assert article.published.isoformat() == "2026-12-26"
    assert article.summary == "通知摘要内容"

    # 只抓新增通知的详情，不重新抓历史通知详情
    assert fetcher.text_requests == [COUNT_URL, new_item["url"]]
    assert len(mailer.calls) == 1
    recipient, groups, sent_at = mailer.calls[0]
    assert recipient == "alice@example.com"
    assert sent_at == NOW
    assert set(groups) == {"cma"}
    assert groups["cma"][0].title == "完整的新通知标题"
    assert new_item["url"] in _seen_urls(tmp_path)

    third_mailer = FakeMailer()
    outcome3 = run_once(
        cfg, fetcher=FakeCmaFetcher(site), mailer=third_mailer, now=NOW
    )
    assert outcome3.state_saved is False
    assert third_mailer.calls == []


def test_pagination_uses_start_limit_and_skips_empty_li(tmp_path):
    site = FakeCmaSite()
    for index in range(17):
        site.add(f"通知{index}", published="2026-12-25")
    fetcher = FakeCmaFetcher(site)

    outcome = run_once(
        make_config(tmp_path),
        fetcher=fetcher,
        mailer=FakeMailer(),
        now=NOW,
    )

    assert outcome.baseline is True
    assert len(outcome.new_articles) == 17
    assert len(_seen_urls(tmp_path)) == 17
    assert fetcher.post_requests == [
        (LIST_URL, {"start": "0", "limit": "16", "ggmc": ""}),
        (LIST_URL, {"start": "16", "limit": "16", "ggmc": ""}),
    ]
    assert fetcher.text_requests == [COUNT_URL]


def test_max_pages_caps_list_requests(tmp_path):
    site = FakeCmaSite()
    for index in range(40):
        site.add(f"通知{index}", published="2026-12-25")
    fetcher = FakeCmaFetcher(site)

    run_once(
        make_config(tmp_path, max_pages=1),
        fetcher=fetcher,
        mailer=FakeMailer(),
        now=NOW,
    )

    assert fetcher.post_requests == [
        (LIST_URL, {"start": "0", "limit": "16", "ggmc": ""})
    ]
    assert len(_seen_urls(tmp_path)) == 16


def test_dry_run_first_run_previews_email_without_sending_or_writing_state(
    tmp_path,
):
    site = FakeCmaSite()
    site.add_base(2)
    mailer = FakeMailer()
    outcome = run_once(
        make_config(tmp_path, dry_run=True),
        fetcher=FakeCmaFetcher(site),
        mailer=mailer,
        now=NOW,
    )

    assert outcome.baseline is True
    assert len(outcome.new_articles) == 2
    assert len(outcome.deliveries) == 1
    assert outcome.state_saved is False
    assert mailer.calls == []
    assert not (tmp_path / "cma_state.json").exists()


def test_dry_run_with_existing_state_leaves_state_unchanged(tmp_path):
    site = FakeCmaSite()
    site.add_base(2)
    cfg = make_config(tmp_path)
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)
    state_path = tmp_path / "cma_state.json"
    before = state_path.read_text(encoding="utf-8")

    site.add("新通知", published="2026-12-26", summary="摘要")
    mailer = FakeMailer()
    outcome = run_once(
        make_config(tmp_path, dry_run=True),
        fetcher=FakeCmaFetcher(site),
        mailer=mailer,
        now=NOW,
    )

    assert outcome.baseline is False
    assert len(outcome.new_articles) == 1
    assert len(outcome.deliveries) == 1
    assert outcome.state_saved is False
    assert mailer.calls == []
    assert state_path.read_text(encoding="utf-8") == before


def test_send_failure_does_not_advance_state_and_retry_sends(tmp_path):
    site = FakeCmaSite()
    site.add_base(1)
    cfg = make_config(tmp_path)
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)
    state_path = tmp_path / "cma_state.json"
    before = state_path.read_text(encoding="utf-8")

    new_item = site.add("等待发送的新通知")
    with pytest.raises(RuntimeError, match="SMTP down"):
        run_once(
            cfg,
            fetcher=FakeCmaFetcher(site),
            mailer=FakeMailer(fail_on={"alice@example.com"}),
            now=NOW,
        )
    assert state_path.read_text(encoding="utf-8") == before

    retry_mailer = FakeMailer()
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=retry_mailer, now=NOW)
    assert len(retry_mailer.calls) == 1
    assert new_item["url"] in _seen_urls(tmp_path)


def test_partial_recipient_failure_keeps_state_unchanged(tmp_path):
    site = FakeCmaSite()
    site.add_base(1)
    cfg = make_config(
        tmp_path,
        {
            "alice@example.com": ("cma",),
            "bob@example.com": ("cma",),
        },
    )
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)
    state_path = tmp_path / "cma_state.json"
    before = state_path.read_text(encoding="utf-8")

    new_item = site.add("两个收件人的新通知")
    failing = FakeMailer(fail_on={"bob@example.com"})
    with pytest.raises(RuntimeError, match="SMTP down"):
        run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=failing, now=NOW)
    assert [call[0] for call in failing.calls] == ["alice@example.com"]
    assert state_path.read_text(encoding="utf-8") == before
    assert new_item["url"] not in _seen_urls(tmp_path)

    retry = FakeMailer()
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=retry, now=NOW)
    assert [call[0] for call in retry.calls] == [
        "alice@example.com",
        "bob@example.com",
    ]
    assert new_item["url"] in _seen_urls(tmp_path)


def test_detail_failure_does_not_block_email(tmp_path):
    site = FakeCmaSite()
    site.add_base(1)
    cfg = make_config(tmp_path, fetch_detail=True)
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)

    new_item = site.add(
        "详情失败但列表可见", published="2026-12-25", fail_detail=True
    )
    mailer = FakeMailer()
    run_once(
        cfg, fetcher=FakeCmaFetcher(site), mailer=mailer, now=NOW
    )

    assert len(mailer.calls) == 1
    _, groups, _ = mailer.calls[0]
    article = groups["cma"][0]
    assert article.title == "详情失败但列表可见"
    assert article.published.isoformat() == "2026-12-25"
    assert article.summary == ""
    assert new_item["url"] in _seen_urls(tmp_path)


def test_first_run_without_subscribers_marks_seen_without_email(tmp_path):
    site = FakeCmaSite()
    site.add_base(2)
    mailer = FakeMailer()
    outcome = run_once(
        make_config(tmp_path, {}),
        fetcher=FakeCmaFetcher(site),
        mailer=mailer,
        now=NOW,
    )

    assert outcome.baseline is True
    assert len(outcome.new_articles) == 2
    assert outcome.deliveries == ()
    assert mailer.calls == []
    assert outcome.state_saved is True
    assert len(_seen_urls(tmp_path)) == 2


def test_unsubscribed_new_notice_is_marked_seen_without_email(tmp_path):
    site = FakeCmaSite()
    site.add_base(1)
    cfg = make_config(tmp_path, {})
    run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=FakeMailer(), now=NOW)

    new_item = site.add("无人订阅的新通知")
    mailer = FakeMailer()
    outcome = run_once(cfg, fetcher=FakeCmaFetcher(site), mailer=mailer, now=NOW)

    assert mailer.calls == []
    assert outcome.state_saved is True
    assert outcome.new_articles[0].url == new_item["url"]
    assert new_item["url"] in _seen_urls(tmp_path)
