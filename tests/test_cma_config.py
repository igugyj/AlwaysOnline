"""气象人才爬虫配置解析测试。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cma_crawler.config import ConfigError, parse_subscriptions, load_config  # noqa: E402
from web_crawler.config import load_config as load_jwc_config  # noqa: E402


def _env(**overrides):
    env = {
        "CONTROL_EMAIL": "ctrl@gmail.com",
        "CONTROL_PASS": "app-pass",
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "465",
        "CRAWLER_SUBSCRIPTIONS": '{"alice@example.com": ["cma"]}',
    }
    env.update(overrides)
    return env


def test_parse_subscriptions_accepts_cma_with_other_modules():
    raw = json.dumps(
        {
            "alice@example.com": ["notice", "cma"],
            "bob@example.com": ["cma", "cma"],
        }
    )
    assert parse_subscriptions(raw) == {
        "alice@example.com": ("notice", "cma"),
        "bob@example.com": ("cma",),
    }


def test_parse_subscriptions_rejects_unknown_module():
    with pytest.raises(ConfigError, match="Unknown module"):
        parse_subscriptions('{"a@example.com": ["unknown"]}')


def test_cma_load_config_defaults_and_filters_subscriptions(tmp_path):
    env = _env(
        CRAWLER_SUBSCRIPTIONS=json.dumps(
            {
                "alice@example.com": ["notice", "cma"],
                "bob@example.com": ["notice"],
                "carol@example.com": ["cma"],
            }
        )
    )
    cfg = load_config(env=env)

    assert cfg.control_email == "ctrl@gmail.com"
    assert cfg.smtp_port == 465
    assert cfg.subscriptions == {
        "alice@example.com": ("cma",),
        "carol@example.com": ("cma",),
    }
    assert cfg.max_pages == 10
    assert cfg.max_seen == 5000
    assert cfg.state_file == Path("cma_state.json")
    assert cfg.dry_run is False
    assert cfg.fetch_detail is False


def test_cma_load_config_reads_cma_specific_env(tmp_path):
    state_path = tmp_path / "nested" / "cma_state.json"
    cfg = load_config(
        env=_env(
            CMA_STATE_FILE=str(state_path),
            CMA_MAX_PAGES="4",
            CRAWLER_MAX_SEEN="50",
            CRAWLER_TIMEOUT="12.5",
            CRAWLER_DRY_RUN="true",
            CRAWLER_FETCH_DETAIL="true",
            LOG_LEVEL="DEBUG",
        )
    )
    assert cfg.state_file == state_path
    assert cfg.max_pages == 4
    assert cfg.max_seen == 50
    assert cfg.timeout_seconds == 12.5
    assert cfg.dry_run is True
    assert cfg.fetch_detail is True
    assert cfg.log_level == "DEBUG"


def test_cma_and_jwc_defaults_are_independent():
    env = _env()
    cma = load_config(env=env)
    jwc = load_jwc_config(env=env)

    assert cma.state_file == Path("cma_state.json")
    assert jwc.state_file == Path("crawler_state.json")
    assert cma.max_pages == 10
    assert jwc.max_pages == 2
    assert cma.fetch_detail is False
    assert jwc.fetch_detail is False
    assert cma.state_file != jwc.state_file


def test_no_cma_subscribers_is_allowed():
    cfg = load_config(
        env=_env(CRAWLER_SUBSCRIPTIONS='{"bob@example.com": ["notice"]}')
    )
    assert cfg.subscriptions == {}


def test_cma_load_config_requires_subscriptions():
    env = _env()
    env.pop("CRAWLER_SUBSCRIPTIONS")
    with pytest.raises(ConfigError, match="CRAWLER_SUBSCRIPTIONS"):
        load_config(env=env)
