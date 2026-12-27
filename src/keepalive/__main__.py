"""保活模块命令行入口：PYTHONPATH=src uv run python -m keepalive。"""

from __future__ import annotations

import logging
import sys

from .config import load_config
from .flow import run_once


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )


def main() -> int:
    try:
        config = load_config()
    except Exception as e:
        configure_logging("INFO")
        logging.getLogger("keepalive").error("Configuration error: %s", e)
        return 1

    configure_logging(config.log_level)
    log = logging.getLogger("keepalive")
    try:
        return run_once(config)
    except Exception as e:
        log.exception("Keep-alive run failed: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
