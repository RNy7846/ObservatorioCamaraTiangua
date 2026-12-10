"""Cliente HTTP educado: rate-limit por host, retry exponencial e detecção de bloqueio."""
from __future__ import annotations

import logging
import random
import threading
import time
from urllib.parse import urlparse

import httpx

from . import config

log = logging.getLogger("etl.http")


class FetchError(RuntimeError):
    """Falha definitiva ao buscar uma URL (após retries)."""


class BlockedError(FetchError):
    """Resposta indica bloqueio (403/WAF/challenge HTML no lugar de dados)."""


EXPECTED_TYPES = {
    "json": ("application/json",),
    "csv": ("text/csv", "application/csv", "text/plain"),
    "html": ("text/html",),
    "pdf": ("application/pdf", "binary/octet-stream", "application/octet-stream"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",),
}

CHALLENGE_MARKERS = ("cf-chl", "captcha", "challenge-platform", "Just a moment", "Access Denied")


class PoliteClient:
    def __init__(
        self,
        min_interval: float = config.MIN_INTERVAL_S,
        timeout: float = config.TIMEOUT_S,
        max_retries: int = config.MAX_RETRIES,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ) -> None:
        self.min_interval = min_interval
        self.max_retries = max_retries
        self._last: dict[str, float] = {}
        self._sleep = sleep
        self.requests_made = 0
        self._lock = threading.Lock()
        self.client = httpx.Client(
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept-Language": "pt-BR,pt;q=0.9",
            },
            timeout=httpx.Timeout(timeout, connect=20.0),
            follow_redirects=True,
            transport=transport,
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _throttle(self, url: str) -> None:
        # Com várias threads, o lock garante o intervalo mínimo entre INÍCIOS de requisição ao mesmo host
        host = urlparse(url).netloc
        with self._lock:
            last = self._last.get(host)
            if last is not None:
                wait = self.min_interval - (time.monotonic() - last)
                if wait > 0:
                    self._sleep(wait)
            self._last[host] = time.monotonic()
            self.requests_made += 1

    def get(
        self,
        url: str,
        *,
        expect: str | None = None,
        referer: str | None = None,
        params: dict | None = None,
    ) -> httpx.Response:
        headers = {"Referer": referer} if referer else {}
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle(url)
            try:
                resp = self.client.get(url, headers=headers, params=params)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                log.warning("Falha de rede (%s) em %s [tentativa %d]", type(exc).__name__, url, attempt + 1)
            else:
                if resp.status_code == 200:
                    self._check_type(resp, expect, url)
                    return resp
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_exc = FetchError(f"HTTP {resp.status_code} em {url}")
                    log.warning("HTTP %d em %s [tentativa %d]", resp.status_code, url, attempt + 1)
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit():
                        self._sleep(min(int(retry_after), 120))
                elif resp.status_code == 403:
                    raise BlockedError(f"HTTP 403 (possível bloqueio geográfico/WAF) em {url}")
                else:
                    raise FetchError(f"HTTP {resp.status_code} em {url}")
            if attempt < self.max_retries:
                backoff = min(2 ** attempt * 5, 120) + random.uniform(0, 2)
                self._sleep(backoff)
        raise FetchError(f"Desistindo de {url}: {last_exc}")

    @staticmethod
    def _check_type(resp: httpx.Response, expect: str | None, url: str) -> None:
        if not expect:
            return
        ctype = resp.headers.get("content-type", "").lower()
        if any(ctype.startswith(t) for t in EXPECTED_TYPES[expect]):
            return
        head = resp.text[:2000] if "text" in ctype else ""
        if "text/html" in ctype and expect != "html":
            if any(m.lower() in head.lower() for m in CHALLENGE_MARKERS):
                raise BlockedError(f"Challenge/WAF HTML no lugar de {expect} em {url}")
            raise BlockedError(f"HTML recebido no lugar de {expect} em {url} ({ctype})")
        raise FetchError(f"Content-Type inesperado {ctype!r} (esperado {expect}) em {url}")

    def export(self, listing_url: str, export_url: str, expect: str) -> httpx.Response:
        """Abre a listagem (cookie + Referer) antes de baixar a exportação.

        O nginx da Câmara responde 429 a exportações "a frio"; um navegador
        sempre visita a listagem antes de clicar em "Exportar".
        """
        self.get(listing_url, expect="html")
        return self.get(export_url, expect=expect, referer=listing_url)
