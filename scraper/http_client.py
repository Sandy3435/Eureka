"""Async HTTP for discovery adapters.

* per-domain concurrency limits + jittered delay (polite by default)
* manual redirect handling with the SSRF guard checked on every hop
* conditional requests (If-None-Match / If-Modified-Since) with 304 support
* optional curl_cffi TLS impersonation fallback for fingerprint-sensitive sites
"""

from __future__ import annotations

import asyncio
import random
import time
from urllib.parse import urljoin, urlparse

import httpx

try:  # optional: better TLS fingerprint on Cloudflare/bot-sensitive hosts
    from curl_cffi.requests import AsyncSession as _CurlAsyncSession
except Exception:  # noqa: BLE001
    _CurlAsyncSession = None

import webfetch

DEFAULT_UA = webfetch.DEFAULT_UA
REDIRECT_CODES = (301, 302, 303, 307, 308)


class DomainLimiter:
    """Per-host concurrency + minimum delay with jitter and 429 cooldowns."""

    def __init__(self, max_per_host: int = 3, min_delay: float = 0.35, jitter: float = 0.35):
        self.max_per_host = max(1, int(max_per_host))
        self.min_delay = max(0.0, float(min_delay))
        self.jitter = max(0.0, float(jitter))
        self._sems: dict[str, asyncio.Semaphore] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}
        self._cooldown: dict[str, float] = {}

    def _parts(self, host: str):
        if host not in self._sems:
            self._sems[host] = asyncio.Semaphore(self.max_per_host)
            self._locks[host] = asyncio.Lock()
        return self._sems[host], self._locks[host]

    async def acquire(self, url: str) -> asyncio.Semaphore:
        host = (urlparse(url).netloc or "").lower()
        sem, lock = self._parts(host)
        await sem.acquire()
        try:
            async with lock:
                now = time.monotonic()
                wait = max(
                    self._last.get(host, 0.0) + self.min_delay - now,
                    self._cooldown.get(host, 0.0) - now,
                    0.0,
                )
                if self.jitter:
                    wait += random.uniform(0.0, self.jitter)
                if wait > 0:
                    await asyncio.sleep(min(wait, 20.0))
                self._last[host] = time.monotonic()
        except Exception:
            sem.release()
            raise
        return sem

    def set_cooldown(self, url: str, seconds: float) -> None:
        host = (urlparse(url).netloc or "").lower()
        self._cooldown[host] = time.monotonic() + max(0.0, min(float(seconds), 120.0))


class AsyncFetcher:
    """Small async HTTP client with conditional GET and SSRF-safe redirects."""

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_UA,
        timeout: float = 20.0,
        max_bytes: int = 4_000_000,
        max_per_host: int = 3,
        min_delay: float = 0.35,
        jitter: float = 0.35,
        prefer_curl: bool = True,
        check_robots: bool = True,
        retries: int = 1,
    ):
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.prefer_curl = prefer_curl and _CurlAsyncSession is not None
        self.check_robots = check_robots
        self.retries = max(0, int(retries))
        self.limiter = DomainLimiter(max_per_host, min_delay, jitter)
        self._client: httpx.AsyncClient | None = None
        self._curl_ok = _CurlAsyncSession is not None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                follow_redirects=False,
                timeout=httpx.Timeout(self.timeout, connect=min(10.0, self.timeout)),
                limits=httpx.Limits(max_connections=60, max_keepalive_connections=20),
                headers={"User-Agent": self.user_agent},
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:  # noqa: BLE001
                pass
            self._client = None

    async def __aenter__(self) -> "AsyncFetcher":
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    async def _safe_and_allowed(self, url: str, check_robots: bool) -> tuple[bool, str | None]:
        safe = await asyncio.to_thread(webfetch.is_safe_public_url, url)
        if not safe:
            return False, "unsafe URL"
        if check_robots:
            allowed = await asyncio.to_thread(webfetch.robots_allowed, url, self.user_agent)
            if not allowed:
                return False, "robots_disallowed"
        return True, None

    async def _request_httpx(
        self, method: str, url: str, headers: dict, params: dict | None,
        json_body, timeout: float, max_bytes: int,
    ) -> dict:
        client = self._get_client()
        req_headers = {"User-Agent": self.user_agent, **headers}
        async with client.stream(
            method, url, headers=req_headers, params=params, json=json_body,
            timeout=timeout, follow_redirects=False,
        ) as resp:
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.aiter_bytes(65536):
                chunks.append(chunk)
                size += len(chunk)
                if size >= max_bytes:
                    break
            content = b"".join(chunks)[:max_bytes]
            return {
                "status": resp.status_code,
                "url": str(resp.url),
                "headers": {k.lower(): v for k, v in resp.headers.items()},
                "content": content,
                "error": None,
            }

    async def _request_curl(
        self, method: str, url: str, headers: dict, params: dict | None,
        json_body, timeout: float, max_bytes: int,
    ) -> dict:
        if _CurlAsyncSession is None:
            raise RuntimeError("curl_cffi not installed")
        req_headers = {"User-Agent": self.user_agent, **headers}
        async with _CurlAsyncSession(impersonate="chrome") as session:
            r = await session.request(
                method, url, headers=req_headers, params=params, json=json_body,
                timeout=timeout, allow_redirects=False,
            )
            content = (r.content or b"")[:max_bytes]
            return {
                "status": r.status_code,
                "url": str(getattr(r, "url", url)),
                "headers": {str(k).lower(): str(v) for k, v in (r.headers or {}).items()},
                "content": content,
                "error": None,
            }

    async def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict | None = None,
        params: dict | None = None,
        json_body=None,
        etag: str | None = None,
        last_modified: str | None = None,
        timeout: float | None = None,
        max_bytes: int | None = None,
        check_robots: bool | None = None,
        use_curl: bool | None = None,
        max_redirects: int = 5,
    ) -> dict:
        """Fetch a URL. Returns ``{url,status,headers,content,text,etag,last_modified,
        not_modified,error}``; never raises for ordinary network/HTTP errors."""
        out = {
            "url": url, "status": None, "headers": {}, "content": b"", "text": "",
            "etag": None, "last_modified": None, "not_modified": False, "error": None,
        }
        timeout = float(timeout or self.timeout)
        max_bytes = int(max_bytes or self.max_bytes)
        check_robots = self.check_robots if check_robots is None else check_robots
        req_headers = dict(headers or {})
        if etag:
            req_headers["If-None-Match"] = etag
        if last_modified:
            req_headers["If-Modified-Since"] = last_modified
        if "Accept" not in req_headers:
            req_headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        if "Accept-Language" not in req_headers:
            req_headers["Accept-Language"] = "en-US,en;q=0.9"

        current = url
        current_method = method.upper()
        for hop in range(max_redirects + 1):
            ok, why = await self._safe_and_allowed(current, check_robots and hop == 0)
            if not ok:
                out["error"] = why or "unsafe URL"
                return out
            result = None
            last_exc: Exception | None = None
            for attempt in range(self.retries + 1):
                sem = await self.limiter.acquire(current)
                try:
                    try_curl = use_curl if use_curl is not None else self.prefer_curl
                    if try_curl:
                        try:
                            result = await self._request_curl(
                                current_method, current, req_headers, params,
                                json_body, timeout, max_bytes,
                            )
                        except Exception as exc:  # noqa: BLE001
                            last_exc = exc
                            result = None
                    if result is None:
                        result = await self._request_httpx(
                            current_method, current, req_headers, params,
                            json_body, timeout, max_bytes,
                        )
                    # Cloudflare/bot-sensitive host: retry once with the other
                    # TLS fingerprint (curl_cffi <-> httpx) on a challenge status.
                    if result and result.get("status") in (403, 406):
                        try:
                            if try_curl:
                                alt = await self._request_httpx(
                                    current_method, current, req_headers, params,
                                    json_body, timeout, max_bytes,
                                )
                            elif self._curl_ok:
                                alt = await self._request_curl(
                                    current_method, current, req_headers, params,
                                    json_body, timeout, max_bytes,
                                )
                            else:
                                alt = None
                            if alt and alt.get("status") and alt["status"] < 400:
                                result = alt
                        except Exception:  # noqa: BLE001
                            pass
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    result = None
                finally:
                    sem.release()

                if result is not None:
                    status = result.get("status")
                    if status in (429, 503) and attempt < self.retries:
                        retry_after = result.get("headers", {}).get("retry-after")
                        wait = 2.0 + attempt * 2.0
                        try:
                            if retry_after:
                                wait = min(15.0, max(wait, float(retry_after)))
                        except (TypeError, ValueError):
                            pass
                        self.limiter.set_cooldown(current, wait)
                        await asyncio.sleep(min(wait, 5.0))
                        continue
                    break
                if attempt < self.retries:
                    await asyncio.sleep(0.8 * (attempt + 1))
                    continue
                break

            if result is None:
                out["error"] = str(last_exc or "network error")[:160]
                return out

            status = result.get("status")
            hdrs = result.get("headers", {})
            out["status"] = status
            out["headers"] = hdrs
            out["url"] = result.get("url") or current
            out["etag"] = hdrs.get("etag")
            out["last_modified"] = hdrs.get("last-modified")
            if status == 304:
                out["not_modified"] = True
                return out
            if status in REDIRECT_CODES and hdrs.get("location"):
                nxt = urljoin(current, hdrs["location"])
                if nxt == current:
                    out["error"] = "redirect loop"
                    return out
                current = nxt
                if status == 303:
                    current_method = "GET"
                    json_body = None
                continue
            content = result.get("content") or b""
            out["content"] = content
            charset = "utf-8"
            ctype = hdrs.get("content-type", "")
            if "charset=" in ctype:
                charset = ctype.split("charset=", 1)[1].split(";", 1)[0].strip() or "utf-8"
            try:
                out["text"] = content.decode(charset, errors="replace")
            except LookupError:
                out["text"] = content.decode("utf-8", errors="replace")
            if status and status >= 400:
                out["error"] = f"HTTP {status}"
            return out
        out["error"] = f"exceeded {max_redirects} redirects"
        return out
