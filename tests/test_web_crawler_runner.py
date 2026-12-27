"""爬虫主流程测试：首次运行、模块路由、失败重试和 dry-run。"""

from __future__ import annotations

import html
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_crawler.config import CrawlerConfig  # noqa: E402
from web_crawler.models import HOME_URL, MODULES, Article  # noqa: E402
from web_crawler.runner import RunOutcome, run_once  # noqa: E402

CATEGORY = {
    "notice": "1161",
    "teaching": "1174",
    "competition": "1182",
    "innovation": "1181",
}


class FakeSite:
    def __init__(self) -> None:
        self.items: dict[str, list[dict]] = {m.key: [] for m in MODULES}
        self._next_id = 1000

    def add(
        self,
        module: str,
        title: str,
        *,
        published: str = "2026-12-25",
        homepage: bool = True,
        in_list: bool = True,
        home_title: str | None = None,
        full_title: str | None = None,
        summary: str = "",
        home_has_date: bool = True,
    ) -> str:
        article_id = self._next_id
        self._next_id += 1
        url = f"https://jwc.cuit.edu.cn/info/{CATEGORY[module]}/{article_id}.htm"
        self.items[module].append(
            {
                "url": url,
                "title": title,
                "home_title": home_title or title,
                "full_title": full_title or title,
                "date": published,
                "homepage": homepage,
                "in_list": in_list,
                "summary": summary,
                "home_has_date": home_has_date,
            }
        )
        return url

    def add_base(self) -> None:
        self.add("notice", "通知公告基线")
        self.add("teaching", "教学运行基线")
        self.add("competition", "学科竞赛基线")
        self.add("innovation", "创新创业基线")

    def pages(self) -> dict[str, str]:
        pages: dict[str, str] = {HOME_URL: self._homepage()}
        for module in MODULES:
            pages[module.list_url] = self._list_page(module.key)
        for items in self.items.values():
            for item in items:
                pages[item["url"]] = self._detail_page(item)
        return pages

    def _homepage(self) -> str:
        panels = []
        for module in MODULES:
            entries = []
            for item in self.items[module.key]:
                if not item["homepage"]:
                    continue
                d = date.fromisoformat(item["date"])
                h6 = f"<h6>{d.month}/{d.day}</h6>" if item["home_has_date"] else ""
                entries.append(
                    '<div class="title"><h5><a href="{}">{}</a></h5>{}</div>'.format(
                        html.escape(item["url"], quote=True),
                        html.escape(item["home_title"]),
                        h6,
                    )
                )
            panels.append(
                f'<div class="panel-heading">{module.homepage_heading} '
                f'<a href="{module.list_url}">更多 &gt;&gt;</a></div>'
                f'<div class="panel-body">{"".join(entries)}</div>'
            )
        return "<html><body>" + "".join(panels) + "</body></html>"

    def _list_page(self, module_key: str) -> str:
        entries = []
        for item in self.items[module_key]:
            if not item["in_list"]:
                continue
            d = date.fromisoformat(item["date"])
            entries.append(
                '<div class="title"><h5><a href="{}">{}</a></h5>'
                "<h6>{}/{}/{}</h6></div>".format(
                    html.escape(item["url"], quote=True),
                    html.escape(item["title"]),
                    d.year,
                    d.month,
                    d.day,
                )
            )
        return f'<html><body><div class="news_list">{"".join(entries)}</div></body></html>'

    def _detail_page(self, item: dict) -> str:
        return (
            "<html><head>"
            f'<meta name="description" content="{html.escape(item["summary"], quote=True)}">'
            f"</head><body><h3>{html.escape(item['full_title'])}</h3>"
            f"<div>{item['date']} 点击：[1]</div>"
            '<div id="vsb_content"><div class="v_news_content">正文</div></div>'
            "</body></html>"
        )


class FakeFetcher:
    def __init__(self, site: FakeSite) -> None:
        self.pages = site.pages()
        self.requested: list[str] = []

    def get_text(self, url: str) -> str:
        self.requested.append(url)
        return self.pages[url]


class FakeMailer:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[str, dict[str, list[Article]]]] = []
        self.fail = fail

    def send(self, recipient, groups, now) -> None:
        if self.fail:
            raise RuntimeError("SMTP down")
        self.calls.append((recipient, groups))


def make_config(
    tmp_path: Path,
    subscriptions: dict[str, tuple[str, ...]] | None = None,
    *,
    dry_run: bool = False,
    fetch_detail: bool = False,
) -> CrawlerConfig:
    return CrawlerConfig(
        control_email="ctrl@gmail.com",
        control_pass="app-pass",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        subscriptions=subscriptions
        or {
            "alice@example.com": ("notice", "teaching"),
            "bob@example.com": ("competition", "innovation"),
        },
        state_file=tmp_path / "crawler_state.json",
        dry_run=dry_run,
        fetch_detail=fetch_detail,
    )


NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def _seen_urls(tmp_path: Path, module_key: str) -> set[str]:
    data = json.loads((tmp_path / "crawler_state.json").read_text(encoding="utf-8"))
    return set(data["seen"][module_key])


def test_first_run_sends_all_modules_to_matching_subscribers(tmp_path):
    site = FakeSite()
    site.add_base()
    fetcher = FakeFetcher(site)
    mailer = FakeMailer()
    outcome = run_once(
        make_config(tmp_path),
        fetcher=fetcher,
        mailer=mailer,
        now=NOW,
    )

    assert outcome.baseline_modules == (
        "notice",
        "teaching",
        "competition",
        "innovation",
    )
    assert set(outcome.new_by_module) == {
        "notice",
        "teaching",
        "competition",
        "innovation",
    }
    assert len(mailer.calls) == 2
    by_recipient = dict(mailer.calls)
    assert set(by_recipient["alice@example.com"]) == {"notice", "teaching"}
    assert set(by_recipient["bob@example.com"]) == {"competition", "innovation"}
    assert outcome.state_saved is True
    detail_urls = {
        item["url"] for items in site.items.values() for item in items
    }
    assert not detail_urls.intersection(fetcher.requested)
    for module_key, items in site.items.items():
        for item in items:
            assert item["url"] in _seen_urls(tmp_path, module_key)

    second_fetcher = FakeFetcher(site)
    second = FakeMailer()
    outcome2 = run_once(
        make_config(tmp_path),
        fetcher=second_fetcher,
        mailer=second,
        now=NOW,
    )
    assert second.calls == []
    assert outcome2.baseline_modules == ()
    assert outcome2.new_by_module == {}
    assert outcome2.state_saved is False


def test_routes_new_articles_only_to_matching_recipients(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(tmp_path)
    run_once(cfg, fetcher=FakeFetcher(site), mailer=FakeMailer(), now=NOW)

    site.add("notice", "新通知公告")
    site.add("teaching", "新教学运行")
    site.add("competition", "新学科竞赛")
    site.add("innovation", "新创新创业")

    mailer = FakeMailer()
    run_once(cfg, fetcher=FakeFetcher(site), mailer=mailer, now=NOW)

    assert len(mailer.calls) == 2
    by_recipient = dict(mailer.calls)
    assert list(by_recipient) == ["alice@example.com", "bob@example.com"]

    alice = by_recipient["alice@example.com"]
    assert set(alice) == {"notice", "teaching"}
    assert [a.title for a in alice["notice"]] == ["新通知公告"]
    assert [a.title for a in alice["teaching"]] == ["新教学运行"]

    bob = by_recipient["bob@example.com"]
    assert set(bob) == {"competition", "innovation"}
    assert [a.title for a in bob["competition"]] == ["新学科竞赛"]
    assert [a.title for a in bob["innovation"]] == ["新创新创业"]

    for module_key in CATEGORY:
        assert len(_seen_urls(tmp_path, module_key)) == 2

    third_mailer = FakeMailer()
    run_once(cfg, fetcher=FakeFetcher(site), mailer=third_mailer, now=NOW)
    assert third_mailer.calls == []


def test_homepage_only_new_article_is_enriched_from_detail(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(
        tmp_path,
        {"alice@example.com": ("notice",)},
        fetch_detail=True,
    )
    run_once(cfg, fetcher=FakeFetcher(site), mailer=FakeMailer(), now=NOW)

    site.add(
        "notice",
        "列表截断标题",
        homepage=True,
        in_list=False,
        home_title="新通知标题...",
        full_title="新通知标题完整版",
        summary="这是摘要",
        home_has_date=False,
    )

    fetcher = FakeFetcher(site)
    mailer = FakeMailer()
    run_once(cfg, fetcher=fetcher, mailer=mailer, now=NOW)

    assert len(mailer.calls) == 1
    recipient, groups = mailer.calls[0]
    assert recipient == "alice@example.com"
    article = groups["notice"][0]
    assert article.title == "新通知标题完整版"
    assert article.published.isoformat() == "2026-12-25"
    assert article.summary == "这是摘要"
    assert any("/info/1161/" in url and url.endswith(".htm") for url in fetcher.requested)


def test_new_article_without_detail_fetch_uses_list_fields(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(tmp_path, {"alice@example.com": ("notice",)})
    run_once(cfg, fetcher=FakeFetcher(site), mailer=FakeMailer(), now=NOW)

    url = site.add(
        "notice",
        "列表标题",
        full_title="详情页完整标题",
        summary="详情页摘要",
    )
    fetcher = FakeFetcher(site)
    mailer = FakeMailer()
    run_once(cfg, fetcher=fetcher, mailer=mailer, now=NOW)

    assert len(mailer.calls) == 1
    _, groups = mailer.calls[0]
    article = groups["notice"][0]
    assert article.title == "列表标题"
    assert article.summary == ""
    assert url not in fetcher.requested
    assert url in _seen_urls(tmp_path, "notice")


def test_first_run_marks_unsubscribed_modules_seen_without_email(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(tmp_path, {"alice@example.com": ("notice",)})
    mailer = FakeMailer()
    outcome = run_once(
        cfg,
        fetcher=FakeFetcher(site),
        mailer=mailer,
        now=NOW,
    )

    assert len(mailer.calls) == 1
    recipient, groups = mailer.calls[0]
    assert recipient == "alice@example.com"
    assert set(groups) == {"notice"}
    assert len(outcome.deliveries) == 1
    assert outcome.state_saved is True
    for module_key, items in site.items.items():
        for item in items:
            assert item["url"] in _seen_urls(tmp_path, module_key)


def test_unsubscribed_module_new_article_is_marked_seen_without_email(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(tmp_path, {"alice@example.com": ("notice",)})
    run_once(cfg, fetcher=FakeFetcher(site), mailer=FakeMailer(), now=NOW)

    url = site.add("teaching", "没人订阅的教学通知")
    mailer = FakeMailer()
    outcome = run_once(cfg, fetcher=FakeFetcher(site), mailer=mailer, now=NOW)

    assert mailer.calls == []
    assert outcome.state_saved is True
    assert url in _seen_urls(tmp_path, "teaching")


def test_send_failure_does_not_advance_state(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(tmp_path, {"alice@example.com": ("notice",)})
    run_once(cfg, fetcher=FakeFetcher(site), mailer=FakeMailer(), now=NOW)
    before = (tmp_path / "crawler_state.json").read_text(encoding="utf-8")

    site.add("notice", "等待重试的通知")
    with pytest.raises(RuntimeError, match="SMTP down"):
        run_once(
            cfg,
            fetcher=FakeFetcher(site),
            mailer=FakeMailer(fail=True),
            now=NOW,
        )

    assert (tmp_path / "crawler_state.json").read_text(encoding="utf-8") == before

    retry_mailer = FakeMailer()
    run_once(cfg, fetcher=FakeFetcher(site), mailer=retry_mailer, now=NOW)
    assert len(retry_mailer.calls) == 1


def test_dry_run_neither_sends_nor_writes_state(tmp_path):
    site = FakeSite()
    site.add_base()
    cfg = make_config(tmp_path, dry_run=True)
    mailer = FakeMailer()
    fetcher = FakeFetcher(site)

    outcome = run_once(cfg, fetcher=fetcher, mailer=mailer, now=NOW)

    assert mailer.calls == []
    assert len(outcome.deliveries) == 2
    assert set(outcome.new_by_module) == {
        "notice",
        "teaching",
        "competition",
        "innovation",
    }
    assert outcome.state_saved is False
    assert not (tmp_path / "crawler_state.json").exists()
    assert isinstance(outcome, RunOutcome)


def test_duplicate_url_in_two_subscribed_modules_is_emailed_once(tmp_path):
    site = FakeSite()
    site.add_base()
    site.add("competition", "重复文章")
    # 把同一 URL 也挂到创新创业模块
    site.items["innovation"].append(dict(site.items["competition"][-1]))

    cfg = make_config(
        tmp_path,
        {"bob@example.com": ("competition", "innovation")},
    )
    run_once(cfg, fetcher=FakeFetcher(site), mailer=FakeMailer(), now=NOW)
    site.add("competition", "双模块新文章")
    site.items["innovation"].append(dict(site.items["competition"][-1]))

    mailer = FakeMailer()
    run_once(cfg, fetcher=FakeFetcher(site), mailer=mailer, now=NOW)

    assert len(mailer.calls) == 1
    _, groups = mailer.calls[0]
    total = sum(len(items) for items in groups.values())
    assert total == 1
