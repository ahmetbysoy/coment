"""Instagram session — Playwright ile web arayüzü üzerinden sessionid çereziyle.

- `INSTAGRAM_SESSION_COOKIE` ortam değişkeninden sessionid alınır.
- Playwright APIRequestContext ile gerçek tarayıcı davranışını simüte eder.
- Çerez değeri asla loglanmaz.
- Yanıtdan gelen yeni `Set-Cookie` başlıkları yakalanıp döndürülür (self-healing).
"""

from __future__ import annotations

from typing import Optional, Tuple

from playwright.async_api import async_playwright, APIRequestContext

from core.security import get_secret, SecretMask


class InstagramSessionError(Exception):
    pass


class InstagramSession:
    def __init__(self, sessionid: Optional[str] = None) -> None:
        raw = sessionid or get_secret("INSTAGRAM_SESSION_COOKIE")
        self.session_cookie_value = self._extract_sessionid(raw)
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._api_request: Optional[APIRequestContext] = None
        self._initialized = False

    @staticmethod
    def _extract_sessionid(raw: Optional[str]) -> Optional[str]:
        """Secret değerinden sadece sessionid çerez değerini çıkarır.

        Şu formatları destekler:
        - Sadece değer: "abc123def456"
        - Tam çerez: "sessionid=abc123def456; Domain=instagram.com; ..."
        - Noktalı virgülle ayrılmış: "abc123def456; ..."
        """
        if not raw:
            return None
        value = raw.strip()
        # "sessionid=" ön eki varsa, değerini çıkar
        if "sessionid=" in value.lower():
            idx = value.lower().index("sessionid=")
            value = value[idx + len("sessionid="):]
        # Noktalı virgül veya virgül varsa, ilk parçayı al
        for sep in [";", ","]:
            if sep in value:
                value = value.split(sep, 1)[0]
        value = value.strip()
        # Çift tırnak içindeyse, çıkar
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        return value or None

    async def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._context = await self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="tr-TR",
        )
        # Instagram çerezini context'e ekle (CDP)
        if self.session_cookie_value:
            await self._add_session_cookie()
        self._api_request = self._context.request
        self._initialized = True

    async def _add_session_cookie(self) -> None:
        """Instagram sessionid çerezini context'e ekler. Farklı formatları dener."""
        cookie_value = self.session_cookie_value
        cookie_variants = [
            {
                "name": "sessionid",
                "value": cookie_value,
                "domain": ".instagram.com",
                "path": "/",
            },
            {
                "name": "sessionid",
                "value": cookie_value,
                "domain": "instagram.com",
                "path": "/",
            },
            {
                "name": "sessionid",
                "value": cookie_value,
                "url": "https://www.instagram.com",
            },
        ]
        last_error = None
        for cookie in cookie_variants:
            try:
                await self._context.add_cookies([cookie])
                return  # Başarılı
            except Exception as exc:
                last_error = exc
                continue
        if last_error:
            raise last_error

    def _default_headers(self) -> dict:
        return {
            "Accept": "*/*",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://www.instagram.com/",
            "X-IG-App-ID": "936619743392459",
            "X-Requested-With": "XMLHttpRequest",
        }

    async def _request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> Tuple[object, Optional[str]]:
        await self._ensure_initialized()
        assert self._api_request is not None

        headers = dict(self._default_headers())
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        if method.upper() == "GET":
            resp = await self._api_request.get(url, headers=headers, **kwargs)
        else:
            resp = await self._api_request.post(url, headers=headers, **kwargs)

        new_cookie = self._extract_new_cookie(resp)
        return resp, new_cookie

    @staticmethod
    def _extract_new_cookie(resp) -> Optional[str]:
        set_cookie = resp.headers.get("set-cookie") or resp.headers.get("Set-Cookie")
        if not set_cookie:
            return None
        for part in set_cookie.split(";"):
            part = part.strip()
            if part.startswith("sessionid="):
                return part.split("=", 1)[1]
        return None

    async def get(self, url: str, **kwargs) -> Tuple[object, Optional[str]]:
        return await self._request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs) -> Tuple[object, Optional[str]]:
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
            if resp.status == 200:
                return True, "oturum geçerli"
            if resp.status in (401, 403):
                return False, "oturum geçersiz (401/403)"
            if resp.status == 429:
                return False, "rate limit (429)"
            return False, f"beklenmeyen yanıt: {resp.status}"
        except InstagramSessionError:
            raise
        except Exception as exc:  # pragma: no cover - ağ hatası
            return False, f"{type(exc).__name__}: {str(exc)[:200]}"

    async def close(self) -> None:
        if self._context:
            try:
                await self._context.close()
            except Exception:
                pass
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
        self._initialized = False
