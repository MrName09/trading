"""Client HTTP cu limitare de rată, reîncercări cu pauze crescătoare și citire parțială."""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable

import httpx

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class HttpError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.status = status
        self.url = url


class RateLimiter:
    """Cel mult `rate` cereri pe secundă (interval minim între cereri)."""

    def __init__(self, rate: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.min_interval = 1.0 / rate if rate > 0 else 0.0
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> None:
        now = self._clock()
        if self._last is not None:
            delay = self.min_interval - (now - self._last)
            if delay > 0:
                self._sleep(delay)
                now = self._clock()
        self._last = now


class HttpClient:
    def __init__(
        self,
        user_agent: str,
        rate_per_second: float = 5.0,
        max_attempts: int = 4,
        backoff_base: float = 1.0,
        timeout: float = 20.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        extra_headers: dict[str, str] | None = None,
    ):
        headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
        headers.update(extra_headers or {})
        self._client = httpx.Client(headers=headers, timeout=timeout, transport=transport,
                                    follow_redirects=True)
        self.limiter = RateLimiter(rate_per_second, sleep=sleep)
        self.max_attempts = max_attempts
        self.backoff_base = backoff_base
        self._sleep = sleep
        self.request_count = 0

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after and retry_after.isdigit():
            return min(float(retry_after), 60.0)
        return self.backoff_base * (2 ** (attempt - 1)) + random.uniform(0, 0.25)  # noqa: S311

    def get(self, url: str, *, params: dict | None = None, headers: dict | None = None,
            max_bytes: int | None = None) -> tuple[int, bytes, httpx.Headers]:
        """GET cu reîncercări. Întoarce (status, conținut, antete).

        404 nu se reîncearcă (se întoarce apelantului). Dacă max_bytes e setat, se citesc
        doar primii max_bytes octeți (util pentru documente EDGAR mari).
        """
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            self.limiter.wait()
            self.request_count += 1
            try:
                with self._client.stream("GET", url, params=params, headers=headers) as resp:
                    if resp.status_code in RETRY_STATUS and attempt < self.max_attempts:
                        wait = self._backoff(attempt, resp.headers.get("Retry-After"))
                        log.warning("HTTP %s la %s; reîncerc în %.1fs (încercarea %d)",
                                    resp.status_code, url, wait, attempt)
                        self._sleep(wait)
                        continue
                    chunks: list[bytes] = []
                    size = 0
                    for chunk in resp.iter_bytes():
                        chunks.append(chunk)
                        size += len(chunk)
                        if max_bytes is not None and size >= max_bytes:
                            break
                    body = b"".join(chunks)
                    if max_bytes is not None:
                        body = body[:max_bytes]
                    return resp.status_code, body, resp.headers
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_error = exc
                if attempt < self.max_attempts:
                    wait = self._backoff(attempt, None)
                    log.warning("Eroare de rețea la %s (%s); reîncerc în %.1fs", url, exc, wait)
                    self._sleep(wait)
                    continue
        raise HttpError(f"Cererea a eșuat după {self.max_attempts} încercări: {url} ({last_error})", url=url)

    def get_ok(self, url: str, **kwargs) -> bytes:
        status, body, _ = self.get(url, **kwargs)
        if status != 200:
            raise HttpError(f"HTTP {status} la {url}", status=status, url=url)
        return body
