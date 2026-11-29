"""Shared HTTP client: honest User-Agent, per-host rate limits and polite retries.

Rate limiting uses ``aiolimiter`` (token bucket) per host. Retries use ``tenacity`` with
exponential backoff and honor ``Retry-After`` on 429/503. No fixed sleeps anywhere.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

import httpx
from aiolimiter import AsyncLimiter
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

REPO_URL = "https://github.com/OwlHugo/radar-vagas-dev"
USER_AGENT = f"radar-vagas-dev/0.1 (+{REPO_URL}; weekly job radar bot)"

# requests per second allowed per host (default applies to unlisted hosts)
HOST_RATES: dict[str, float] = {
    "programathor.com.br": 1 / 3,
    "www.123vagas.com.br": 2.0,
    "jobs.recrutei.com.br": 12.0,
    "himalayas.app": 1.0,
    "remotive.com": 0.5,
    "remoteok.com": 0.5,
    "api.inhire.app": 3.0,
    "api.github.com": 2.0,
    "www.geekhunter.com": 2.0,
}
DEFAULT_RATE = 4.0
# Slow hosts: longer read timeout (seconds) and more attempts than the defaults.
HOST_TIMEOUTS: dict[str, float] = {"www.123vagas.com.br": 90.0}
HOST_ATTEMPTS: dict[str, int] = {"www.123vagas.com.br": 5}


class RetryableStatus(Exception):
    def __init__(self, response: httpx.Response) -> None:
        super().__init__(f"HTTP {response.status_code} {response.request.url}")
        self.response = response


def _retry_after_seconds(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


class _WaitRetryAfter:
    """tenacity wait strategy: Retry-After when the server sends it, else exponential."""

    def __init__(self) -> None:
        self._exp = wait_exponential(multiplier=1, min=1, max=30)

    def __call__(self, state: RetryCallState) -> float:
        outcome = state.outcome
        if outcome is not None and outcome.failed:
            exc = outcome.exception()
            if isinstance(exc, RetryableStatus):
                ra = _retry_after_seconds(exc.response)
                if ra is not None:
                    return min(ra, 60.0)
        return float(self._exp(state))


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, RetryableStatus | httpx.TransportError)


class Http:
    """Thin wrapper over ``httpx.AsyncClient`` with per-host limiters."""

    def __init__(
        self, client: httpx.AsyncClient, attempts: int = 3, rate_limit: bool = True
    ) -> None:
        self.client = client
        self.attempts = attempts
        self.rate_limit = rate_limit
        self._limiters: dict[str, AsyncLimiter] = {}

    def _limiter(self, url: str) -> AsyncLimiter:
        host = urlsplit(url).hostname or ""
        if host not in self._limiters:
            rate = HOST_RATES.get(host, DEFAULT_RATE)
            # token bucket: `rate` tokens per second, burst of max(1, rate)
            burst = max(1.0, rate)
            self._limiters[host] = AsyncLimiter(burst, burst / rate)
        return self._limiters[host]

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        host = urlsplit(url).hostname or ""
        if host in HOST_TIMEOUTS and "timeout" not in kwargs:
            kwargs["timeout"] = httpx.Timeout(HOST_TIMEOUTS[host], connect=30.0)
        retrying = AsyncRetrying(
            stop=stop_after_attempt(max(self.attempts, HOST_ATTEMPTS.get(host, 0))),
            wait=_WaitRetryAfter(),
            retry=retry_if_exception(_is_retryable),
            reraise=True,
        )
        async for attempt in retrying:
            with attempt:
                if self.rate_limit:
                    async with self._limiter(url):
                        response = await self.client.request(method, url, **kwargs)
                else:
                    response = await self.client.request(method, url, **kwargs)
                if response.status_code == 429 or response.status_code >= 500:
                    raise RetryableStatus(response)
                return response
        raise AssertionError("unreachable")  # pragma: no cover

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return await self.request("GET", url, **kwargs)

    async def get_json(self, url: str, **kwargs: Any) -> Any:
        response = await self.get(url, **kwargs)
        response.raise_for_status()
        return response.json()

    async def get_text(self, url: str, **kwargs: Any) -> str:
        response = await self.get(url, **kwargs)
        response.raise_for_status()
        return response.text


@asynccontextmanager
async def open_http(attempts: int = 3) -> AsyncIterator[Http]:
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}
    timeout = httpx.Timeout(float(os.environ.get("RADAR_HTTP_TIMEOUT", "30")))
    limits = httpx.Limits(max_connections=32, max_keepalive_connections=16)
    async with httpx.AsyncClient(
        headers=headers, timeout=timeout, limits=limits, follow_redirects=True
    ) as client:
        yield Http(client, attempts=attempts)
