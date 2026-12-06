"""Ücretsiz proxy havuzu: listeleri çeker, paralel test eder, en hızlıları seçer."""

from __future__ import annotations

import asyncio
import logging
import os
import random
import time
from dataclasses import dataclass
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx

log = logging.getLogger("coment.proxy")

SOURCES = [
    ("https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/http/data.txt", "http"),
    ("https://cdn.jsdelivr.net/gh/proxyscrape/free-proxy-list@main/proxies/protocols/http/data.txt", "http"),
    ("https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/socks5/data.txt", "socks5"),
    ("https://cdn.jsdelivr.net/gh/proxyscrape/free-proxy-list@main/proxies/protocols/socks5/data.txt", "socks5"),
]
TEST_URL = "https://www.instagram.com/accounts/login/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


@dataclass
class ProxyResult:
    url: str
    latency: float


def parse_proxy_lines(text: str, default_scheme: str = "http") -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "://" not in line:
            line = f"{default_scheme}://{line}"
        p = urlparse(line)
        if p.scheme not in ("http", "https", "socks5") or not p.hostname or not p.port:
            continue
        norm = f"{'http' if p.scheme == 'https' else p.scheme}://{p.hostname}:{p.port}"
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def to_playwright_proxy(url: str) -> Dict[str, str]:
    p = urlparse(url)
    conf: Dict[str, str] = {"server": f"{p.scheme}://{p.hostname}:{p.port}"}
    if p.username:
        conf["username"] = p.username
    if p.password:
        conf["password"] = p.password
    return conf


async def fetch_candidates(max_candidates: int = 300) -> List[str]:
    cands: List[str] = []
    async with httpx.AsyncClient(timeout=15, headers={"User-Agent": UA}) as c:
        for src, scheme in SOURCES:
            try:
                r = await c.get(src)
                if r.status_code == 200:
                    cands.extend(parse_proxy_lines(r.text, scheme))
            except Exception as exc:  # pragma: no cover - ağ hatası
                log.warning("liste alınamadı: %s (%s)", src, type(exc).__name__)
    cands = list(dict.fromkeys(cands))
    random.shuffle(cands)
    return cands[:max_candidates]


async def _probe(sem: asyncio.Semaphore, proxy: str, timeout: float) -> Optional[ProxyResult]:
    async with sem:
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(proxy=proxy, timeout=timeout,
                                         follow_redirects=False,
                                         headers={"User-Agent": UA}) as c:
                r = await c.get(TEST_URL)
            if r.status_code == 200:
                return ProxyResult(proxy, time.monotonic() - t0)
        except Exception:  # pragma: no cover - ağ hatası
            pass
        return None


async def find_best_proxies(want=5, max_candidates=300, timeout=7.0, deadline=75.0):
    """İlk yanıt verenler en hızlıdır; `want` kadar bulunca durur."""
    cands = await fetch_candidates(max_candidates)
    if not cands:
        return []
    sem = asyncio.Semaphore(50)
    tasks = [asyncio.create_task(_probe(sem, p, timeout)) for p in cands]
    good: List[ProxyResult] = []
    try:
        for fut in asyncio.as_completed(tasks, timeout=deadline):
            res = await fut
            if res:
                good.append(res)
                if len(good) >= want:
                    break
    except asyncio.TimeoutError:  # pragma: no cover - zaman aşımı
        pass
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    good.sort(key=lambda r: r.latency)
    log.info("%d/%d aday proxy Instagram'a ulaştı", len(good), len(cands))
    return good


_cache: Optional[List[str]] = None


async def get_proxy_candidates() -> List[str]:
    """PROXY_URL varsa onu, yoksa USE_FREE_PROXY=1 ise ücretsiz havuzu kullanır."""
    global _cache
    if _cache is not None:
        return _cache
    fixed = (os.environ.get("PROXY_URL") or "").strip()
    if fixed:
        _cache = [fixed]
    elif os.environ.get("USE_FREE_PROXY", "").strip().lower() in ("1", "true", "yes"):
        _cache = [r.url for r in await find_best_proxies()]
    else:
        _cache = []
    return _cache
