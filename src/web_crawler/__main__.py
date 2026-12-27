"""命令行入口：python -m web_crawler（设置 PYTHONPATH=src）。"""

from __future__ import annotations

import logging
import sys

from .config import load_config
from .runner import run_once


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )


def main() -> int:
    try:
        config = load_config()
    except Exception as e:
        _configure_logging("INFO")
        logging.getLogger("web_crawler").error("Configuration error: %s", e)
        return 1

    _configure_logging(config.log_level)
    log = logging.getLogger("web_crawler")
    try:
        run_once(config)
    except Exception as e:
        log.exception("Crawler run failed: %s", e)
        return 1
    log.info("Crawler run finished successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
