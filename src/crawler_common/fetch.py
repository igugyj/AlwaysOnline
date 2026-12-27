"""HTTP 抓取封装，支持 GET 与表单 POST。测试可替换为假对象。"""

from __future__ import annotations

import logging
import time
from typing import Mapping

import requests

from .errors import SourceError

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36"
)


class HttpFetcher:
    def __init__(
        self,
        timeout: float = 20.0,
        retries: int = 2,
        backoff_seconds: float = 1.0,
        session: requests.Session | None = None,
    ) -> None:
        self.timeout = timeout
        self.retries = retries
        self.backoff_seconds = backoff_seconds
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def get_text(self, url: str) -> str:
        return self._request_text("GET", url)

    def post_form(self, url: str, data: Mapping[str, str]) -> str:
        return self._request_text("POST", url, data=dict(data))

    def _request_text(self, method: str, url: str, **kwargs) -> str:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self.session.request(
                    method, url, timeout=self.timeout, **kwargs
                )
                response.raise_for_status()
                return decode_response(response)
            except requests.RequestException as e:
                last_error = e
                if attempt < self.retries:
                    delay = self.backoff_seconds * (2**attempt)
                    log.warning(
                        "Fetch failed (attempt %d/%d): %s",
                        attempt + 1,
                        self.retries + 1,
                        e,
                    )
                    time.sleep(delay)
        raise SourceError(f"Failed to fetch {url}: {last_error}") from last_error


def decode_response(response: requests.Response) -> str:
    raw = response.content
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode(response.apparent_encoding or "utf-8", errors="replace")
