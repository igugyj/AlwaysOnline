"""教务处与气象人才同时订阅时分别发信、各自保存状态的集成测试。"""

from __future__ import annotations

import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cma_crawler.config import load_config as load_cma_config  # noqa: E402
from cma_crawler.mailer import render_email as render_cma_email  # noqa: E402
from cma_crawler.runner import run_once as run_cma_once  # noqa: E402
from cma_crawler.models import COUNT_URL, LIST_URL  # noqa: E402
from web_crawler.config import load_config as load_jwc_config  # noqa: E402
from web_crawler.mailer import render_email as render_jwc_email  # noqa: E402
from web_crawler.models import HOME_URL, MODULES  # noqa: E402
from web_crawler.runner import run_once as run_jwc_once  # noqa: E402

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
CATEGORY = {
    "notice": "1161",
    "teaching": "1174",
    "competition": "1182",
    "innovation": "1181",
}


class FakeJwcSite:
    def __init__(self) -> None:
        self.items: dict[str, list[dict]] = {m.key: [] for m in MODULES}
        self._next_id = 1000

    def add(self, module: str, title: str, published: str = "2026-12-25") -> str:
        article_id = self._next_id
        self._next_id += 1
        url = f"https://jwc.cuit.edu.cn/info/{CATEGORY[module]}/{article_id}.htm"
        self.items[module].append(
            {"url": url, "title": title, "date": published}
        )
        return url

    def add_base(self) -> None:
        for module in MODULES:
            self.add(module.key, f"{module.label}旧通知")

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
                entries.append(
                    '<div class="title"><h5><a href="{}">{}</a></h5>'
                    "<h6>12/25</h6></div>".format(
                        html.escape(item["url"], quote=True),
                        html.escape(item["title"]),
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
            entries.append(
                '<div class="title"><h5><a href="{}">{}</a></h5>'
                "<h6>{}</h6></div>".format(
                    html.escape(item["url"], quote=True),
                    html.escape(item["title"]),
                    item["date"],
                )
            )
        return (
            f'<html><body><div class="news_list">{"".join(entries)}</div>'
            "</body></html>"
        )

    def _detail_page(self, item: dict) -> str:
        return (
            "<html><body>"
            f"<h3>{html.escape(item['title'])}</h3>"
            f"<div>{item['date']} 点击数[1]</div>"
            '<div id="vsb_content"><div class="v_news_content">正文</div></div>'
            "</body></html>"
        )


class FakeJwcFetcher:
    def __init__(self, site: FakeJwcSite) -> None:
        self.pages = site.pages()

    def get_text(self, url: str) -> str:
        return self.pages[url]


class FakeCmaSite:
    def __init__(self) -> None:
        self.items: list[dict] = []
        self._next_id = 200

    def add(self, title: str, published: str = "2026-12-25") -> dict:
        article_id = self._next_id
        self._next_id += 1
        item = {
            "id": article_id,
            "url": f"http://zp.cmatec.cn/cms/preview/article.do?id={article_id}",
            "title": title,
            "published": published,
        }
        self.items.append(item)
        return item

    def list_html(self, start: int, limit: int) -> str:
        entries = []
        for item in self.items[start : start + limit]:
            entries.append(
                '<li class="qw">'
                f'<a href="/cms/preview/article.do?id={item["id"]}" '
                f'title="{html.escape(item["title"], quote=True)}">'
                f'{html.escape(item["title"])}</a>'
                f'<span class="data">{item["published"]}</span>'
                "</li>"
            )
        entries.append('<li class="qw"></li>')
        return (
            '<html><body><ul class="yzggul">'
            + "".join(entries)
            + "</ul></body></html>"
        )

    def detail_html(self, item: dict) -> str:
        published = item["published"].replace("-", "/")
        return (
            "<html><body>"
            '<div class="zw_top_top">'
            f"<h1>{html.escape(item['title'])}</h1>"
            f"<h1>{published} 09:30:00 点击阅读量：1</h1>"
            "</div>"
            '<div class="zw_top_top_neirong">正文</div>'
            "</body></html>"
        )


class FakeCmaFetcher:
    def __init__(self, site: FakeCmaSite) -> None:
        self.site = site

    def get_text(self, url: str) -> str:
        if url == COUNT_URL:
            return json.dumps({"success": True, "msg": str(len(self.site.items))})
        for item in self.site.items:
            if item["url"] == url:
                return self.site.detail_html(item)
        raise AssertionError(f"unexpected GET {url}")

    def post_form(self, url: str, data) -> str:
        if url != LIST_URL:
            raise AssertionError(f"unexpected POST {url}")
        return self.site.list_html(int(data["start"]), int(data["limit"]))


class CaptureMailer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def send(self, recipient, groups, now) -> None:
        self.calls.append((recipient, groups))


def test_shared_subscription_sends_separate_jwc_and_cma_emails(tmp_path):
    subscriptions = '{"alice@example.com": ["notice", "cma"]}'
    env = {
        "CONTROL_EMAIL": "ctrl@gmail.com",
        "CONTROL_PASS": "app-pass",
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "465",
        "CRAWLER_SUBSCRIPTIONS": subscriptions,
        "CRAWLER_STATE_FILE": str(tmp_path / "crawler_state.json"),
        "CRAWLER_MAX_PAGES": "1",
        "CRAWLER_DRY_RUN": "false",
        "CMA_STATE_FILE": str(tmp_path / "cma_state.json"),
        "CMA_MAX_PAGES": "10",
        "LOG_LEVEL": "INFO",
    }
    jwc_cfg = load_jwc_config(env=env)
    cma_cfg = load_cma_config(env=env)
    assert jwc_cfg.subscriptions == {"alice@example.com": ("notice",)}
    assert cma_cfg.subscriptions == {"alice@example.com": ("cma",)}

    jwc_site = FakeJwcSite()
    jwc_site.add_base()
    cma_site = FakeCmaSite()
    cma_site.add("历史气象通知")

    # 首次运行会发送现有通知并完成初始化
    run_jwc_once(
        jwc_cfg,
        fetcher=FakeJwcFetcher(jwc_site),
        mailer=CaptureMailer(),
        now=NOW,
    )
    run_cma_once(
        cma_cfg,
        fetcher=FakeCmaFetcher(cma_site),
        mailer=CaptureMailer(),
        now=NOW,
    )

    jwc_new_url = jwc_site.add("notice", "教务处新通知", published="2026-12-27")
    cma_new = cma_site.add("气象人才新通知", published="2026-12-27")

    jwc_mailer = CaptureMailer()
    cma_mailer = CaptureMailer()
    run_jwc_once(
        jwc_cfg,
        fetcher=FakeJwcFetcher(jwc_site),
        mailer=jwc_mailer,
        now=NOW,
    )
    run_cma_once(
        cma_cfg,
        fetcher=FakeCmaFetcher(cma_site),
        mailer=cma_mailer,
        now=NOW,
    )

    assert len(jwc_mailer.calls) == 1
    assert len(cma_mailer.calls) == 1
    jwc_recipient, jwc_groups = jwc_mailer.calls[0]
    cma_recipient, cma_groups = cma_mailer.calls[0]
    assert jwc_recipient == cma_recipient == "alice@example.com"
    assert set(jwc_groups) == {"notice"}
    assert set(cma_groups) == {"cma"}

    assert render_jwc_email(jwc_recipient, jwc_groups, NOW).subject == (
        "[Web_Crawler] 教务处新通知（2026-12-27，1 条）"
    )
    assert render_cma_email(cma_recipient, cma_groups, NOW).subject == (
        "[Web_Crawler] 气象人才招聘新通知（2026-12-27，1 条）"
    )

    jwc_state = json.loads(
        (tmp_path / "crawler_state.json").read_text(encoding="utf-8")
    )
    cma_state = json.loads(
        (tmp_path / "cma_state.json").read_text(encoding="utf-8")
    )
    assert set(jwc_state["seen"]) == {"notice", "teaching", "competition", "innovation"}
    assert set(cma_state["seen"]) == {"cma"}
    assert jwc_new_url in jwc_state["seen"]["notice"]
    assert cma_new["url"] in cma_state["seen"]["cma"]
    assert jwc_new_url not in cma_state["seen"]["cma"]
    assert cma_new["url"] not in jwc_state["seen"]["notice"]
