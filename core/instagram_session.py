"""Instagram session — Playwright ile web arayüzü üzerinden sessionid çereziyle.

- `INSTAGRAM_SESSION_COOKIE` ortam değişkeninden sessionid alınır.
- Playwright sayfa üzerinden fetch ile gerçek tarayıcı davranışını simüte eder.
- Çerez değeri asla loglanmaz.
- Yanıtdan gelen yeni `Set-Cookie` başlıkları yakalanıp döndürülür (self-healing).
"""

from __future__ import annotations

import json
from typing import Optional, Tuple

from playwright.async_api import async_playwright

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
        self._initialized = False

    @staticmethod
    def _extract_sessionid(raw: Optional[str]) -> Optional[str]:
        """Secret değerinden sadece sessionid çerez değerini çıkarır."""
        if not raw:
            return None
        value = raw.strip()
        if "sessionid=" in value.lower():
            idx = value.lower().index("sessionid=")
            value = value[idx + len("sessionid="):]
        for sep in [";", ","]:
            if sep in value:
                value = value.split(sep, 1)[0]
        value = value.strip()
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
        self._page = await self._context.new_page()
        # Instagram sayfasına git (çerez domain'i için gerekli)
        await self._page.goto(
            "https://www.instagram.com",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        # sessionid çerezini document.cookie ile ayarla (CDP validation'ı bypass eder)
        if self.session_cookie_value:
            await self._set_cookie_via_js()
        self._initialized = True

    async def _set_cookie_via_js(self) -> None:
        """document.cookie ile çerez ayarlar."""
        cookie_value = self.session_cookie_value
        # Geçersiz karakterleri temizle
        safe_value = "".join(
            ch for ch in cookie_value
            if ord(ch) >= 0x20 and ord(ch) != 0x7F and ch not in ";,"
        )
        await self._page.evaluate(
            "(sid) => { document.cookie = 'sessionid=' + sid + '; domain=.instagram.com; path=/; secure; samesite=Lax'; }",
            safe_value,
        )

    def _default_headers(self) -> dict:
        return {
            "Accept": "*/*",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://www.instagram.com/",
            "X-IG-App-ID": "936619743392459",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://www.instagram.com",
        }

    async def _request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> Tuple[object, Optional[str]]:
        await self._ensure_initialized()
        assert self._page is not None

        headers = self._default_headers()
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        # Sayfa üzerinden fetch yap (tüm çerezler otomatik eklenir)
        result = await self._page.evaluate(
            """async ({method, url, headers}) => {
                try {
                    const resp = await fetch(url, {
                        method: method,
                        headers: headers,
                        credentials: 'include',
                        redirect: 'manual'
                    });
                    const text = await resp.text();
                    const cookies = [];
                    const setCookie = resp.headers.get('set-cookie') || '';
                    for (const part of setCookie.split(',')) {
                        if (part.trim().startsWith('sessionid=')) {
                            cookies.push(part.trim().split('=', 1)[1]);
                        }
                    }
                    return { ok: true, status: resp.status, text: text, cookies: cookies };
                } catch (e) {
                    return { ok: false, error: String(e) };
                }
            }""",
            {"method": method, "url": url, "headers": headers},
        )

        if not result.get("ok"):
            raise InstagramSessionError(result.get("error", "fetch failed"))

        # Basit bir response nesnesi oluştur (eski arayüzle uyumlu)
        class _Resp:
            def __init__(self, status, text):
                self.status = status
                self._text = text
                self.headers = {}  # set-cookie zaten result üzerinden geliyor

        resp = _Resp(result["status"], result["text"])
        new_cookie = result["cookies"][0] if result["cookies"] else None
        return resp, new_cookie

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
        if self._page:
            try:
                await self._page.close()
            except Exception:
                pass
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
