"""爬虫配置解析测试。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from web_crawler.config import ConfigError, load_config, parse_subscriptions  # noqa: E402


def test_parse_subscriptions_dict_of_lists():
    raw = json.dumps(
        {
            "alice@example.com": ["notice", "teaching"],
            "bob@example.com": ["competition", "innovation"],
        }
    )
    assert parse_subscriptions(raw) == {
        "alice@example.com": ("notice", "teaching"),
        "bob@example.com": ("competition", "innovation"),
    }


def test_parse_subscriptions_deduplicates_modules_and_allows_empty():
    raw = '{"a@example.com": ["notice", "notice"], "b@example.com": []}'
    assert parse_subscriptions(raw) == {
        "a@example.com": ("notice",),
        "b@example.com": (),
    }


def test_parse_subscriptions_rejects_unknown_module():
    with pytest.raises(ConfigError, match="Unknown module"):
        parse_subscriptions('{"a@example.com": ["xjgl"]}')


def test_parse_subscriptions_rejects_non_list_value():
    with pytest.raises(ConfigError, match="JSON list"):
        parse_subscriptions('{"a@example.com": "notice"}')


def test_parse_subscriptions_rejects_invalid_json_and_empty_object():
    with pytest.raises(ConfigError, match="JSON object"):
        parse_subscriptions("alice@example.com=notice,teaching")
    with pytest.raises(ConfigError, match="non-empty"):
        parse_subscriptions("{}")


def test_load_config_from_environment(tmp_path):
    env = {
        "CONTROL_EMAIL": "ctrl@gmail.com",
        "CONTROL_PASS": "app-pass",
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "587",
        "CRAWLER_SUBSCRIPTIONS": '{"a@example.com": ["notice"]}',
        "CRAWLER_STATE_FILE": str(tmp_path / "crawler_state.json"),
        "CRAWLER_MAX_PAGES": "3",
        "CRAWLER_DRY_RUN": "true",
    }
    cfg = load_config(env=env)
    assert cfg.control_email == "ctrl@gmail.com"
    assert cfg.smtp_port == 587
    assert cfg.subscriptions == {"a@example.com": ("notice",)}
    assert cfg.max_pages == 3
    assert cfg.dry_run is True
    assert cfg.fetch_detail is False
    assert cfg.state_file.name == "crawler_state.json"


def test_load_config_reads_fetch_detail_switch():
    env = {
        "CONTROL_EMAIL": "ctrl@gmail.com",
        "CONTROL_PASS": "app-pass",
        "CRAWLER_SUBSCRIPTIONS": '{"a@example.com": ["notice"]}',
        "CRAWLER_FETCH_DETAIL": "true",
    }
    assert load_config(env=env).fetch_detail is True


def test_load_config_requires_subscriptions():
    env = {
        "CONTROL_EMAIL": "ctrl@gmail.com",
        "CONTROL_PASS": "app-pass",
    }
    with pytest.raises(ConfigError, match="CRAWLER_SUBSCRIPTIONS"):
        load_config(env=env)
