"""Instagram session — doğrudan web arayüzü üzerinden sessionid çereziyle.

- `INSTAGRAM_SESSION_COOKIE` ortam değişkeninden sessionid alınır.
- `curl_cffi` browser fingerprint'imasıyla (chrome120) Instagram'a salt-okunur istek atılır.
- Çerez değeri asla loglanmaz.
- Yanıtdan gelen yeni `Set-Cookie` başlıkları yakalanıp döndürülür (self-healing için).
"""

from __future__ import annotations

from typing import Optional, Tuple

import httpx

try:
    from curl_cffi import requests as curl_requests

    _CURL_CFFI_AVAILABLE = True
except Exception:  # pragma: no cover
    curl_requests = None  # type: ignore[assignment]
    _CURL_CFFI_AVAILABLE = False

from core.security import get_secret, SecretMask


class InstagramSessionError(Exception):
    pass


class InstagramSession:
    def __init__(self, sessionid: Optional[str] = None) -> None:
        self.sessionid = sessionid or get_secret("INSTAGRAM_SESSION_COOKIE")
        self.session_cookie_value = self.sessionid
        self._client = self._build_client()

    def _build_client(self):
        if _CURL_CFFI_AVAILABLE:
            return curl_requests.AsyncSession(
                impersonate="chrome120",
                headers=self._default_headers(),
            )
        return httpx.AsyncClient(headers=self._default_headers())

    def _default_headers(self) -> dict:
        return {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "*/*",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://www.instagram.com/",
            "X-IG-App-ID": "936619743392459",
            "X-Requested-With": "XMLHttpRequest",
        }

    def _cookie_header(self) -> str:
        return f"sessionid={self.session_cookie_value}" if self.session_cookie_value else ""

    async def _request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> Tuple[httpx.Response, Optional[str]]:
        headers = dict(self._default_headers())
        if self.session_cookie_value:
            headers["Cookie"] = self._cookie_header()
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        if _CURL_CFFI_AVAILABLE:
            resp = await self._client.request(
                method, url, headers=headers, impersonate="chrome120", **kwargs
            )
        else:
            resp = await self._client.request(method, url, headers=headers, **kwargs)

        new_cookie = self._extract_new_cookie(resp)
        return resp, new_cookie

    def _extract_new_cookie(self, resp: httpx.Response) -> Optional[str]:
        set_cookie = resp.headers.get("set-cookie") or resp.headers.get("Set-Cookie")
        if not set_cookie:
            return None
        for part in set_cookie.split(";"):
            part = part.strip()
            if part.startswith("sessionid="):
                return part.split("=", 1)[1]
        return None

    async def get(self, url: str, **kwargs) -> Tuple[httpx.Response, Optional[str]]:
        return await self._request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs) -> Tuple[httpx.Response, Optional[str]]:
        return await self._request("POST", url, **kwargs)

    async def validate_session(self) -> tuple[bool, str]:
        """Oturumun geçerli olup olmadığını salt-okunur bir istekle kontrol eder."""
        if not self.session_cookie_value:
            return False, "INSTAGRAM_SESSION_COOKIE tanımlı değil"

        try:
            resp, new_cookie = await self.get(
                "https://www.instagram.com/api/v1/users/web_profile_info/?username=instagram"
            )
            if new_cookie:
                self.session_cookie_value = new_cookie
            if resp.status_code == 200:
                return True, "oturum geçerli"
            if resp.status_code in (401, 403):
                return False, "oturum geçersiz (401/403)"
            if resp.status_code == 429:
                return False, "rate limit (429)"
            return False, f"beklenmeyen yanıt: {resp.status_code}"
        except InstagramSessionError:
            raise
        except Exception as exc:  # pragma: no cover - ağ hatası
            return False, f"{type(exc).__name__}: {SecretMask.mask(str(exc))[:120]}"

    async def close(self) -> None:
        try:
            await self._client.aclose()
        except Exception:
            pass
