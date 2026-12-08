"""Gemini session — Playwright ile web arayüzü üzerinden çerezle yorum üretimi.

Kullanım:
    session = GeminiSession()
    yorum = await session.generate_comment("Bu gönderi için yorum yaz")
    await session.close()

Güvenlik:
    - GEMINI_SESSION_COOKIE ortam değişkeninden alınır
    - Instagram çerezi veya diğer kimlik bilgileri Gemini'ye asla gönderilmez
    - Cookie değerleri loglara yazdırılmaz

Not:
    main.py doğrudan Playwright page kullanır (daha hızlı).
    Bu modül core/ entegrasyonu için kullanılabilir.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


class GeminiSessionError(Exception):
    pass


class GeminiSession:
    def __init__(self, cookie: Optional[str] = None, model: str = "") -> None:
        self.cookie_str = cookie or os.environ.get("GEMINI_SESSION_COOKIE", "")
        self.model = model or "gemini-2.5-flash"
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._initialized = False

    def _parse_cookies(self) -> list:
        raw = self.cookie_str.strip()
        if not raw:
            return []
        if raw.startswith("["):
            try:
                cookies_raw = json.loads(raw)
                result = []
                for c in cookies_raw:
                    ck = {
                        "name": c["name"], "value": c["value"],
                        "domain": c["domain"], "path": c.get("path", "/"),
                        "secure": c.get("secure", False),
                        "httpOnly": c.get("httpOnly", False),
                        "sameSite": "None",
                    }
                    s = c.get("sameSite")
                    if s == "lax":    ck["sameSite"] = "Lax"
                    elif s == "strict": ck["sameSite"] = "Strict"
                    result.append(ck)
                return result
            except Exception:
                pass
        # Eski format: tek __Secure-1PSID değeri
        return [{
            "name": "__Secure-1PSID", "value": raw,
            "domain": ".gemini.google.com", "path": "/",
            "secure": True, "httpOnly": True, "sameSite": "None",
        }]

    async def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        from playwright.async_api import async_playwright
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._context = await self._browser.new_context(
            user_agent=_UA, locale="tr-TR"
        )
        await self._context.add_cookies(self._parse_cookies())
        self._page = await self._context.new_page()
        await self._page.goto(
            "https://gemini.google.com/",
            wait_until="networkidle",
            timeout=30000,
        )
        await asyncio.sleep(3)
        self._initialized = True

    async def generate_comment(
        self,
        prompt: str,
        timeout_seconds: int = 45,
    ) -> Optional[str]:
        """Gemini'ye prompt gönderir, üretilen metni döndürür."""
        if not self.cookie_str:
            raise GeminiSessionError("GEMINI_SESSION_COOKIE tanımlı değil")

        await self._ensure_initialized()
        assert self._page is not None

        # Input bul
        box = None
        for sel in ["[contenteditable='true'].ql-editor", ".ql-editor", "[contenteditable='true']"]:
            el = await self._page.query_selector(sel)
            if el and await el.is_visible():
                box = el; break

        if not box:
            raise GeminiSessionError("Gemini input kutusu bulunamadı")

        await box.click()
        await self._page.keyboard.press("Control+a")
        await self._page.keyboard.press("Delete")
        await asyncio.sleep(0.3)
        await self._page.keyboard.type(prompt, delay=20)
        await asyncio.sleep(0.5)
        await self._page.keyboard.press("Enter")

        # Cevap bekle
        deadline = timeout_seconds // 2
        for _ in range(deadline):
            await asyncio.sleep(2)
            done = await self._page.evaluate("""
                () => {
                    const els = document.querySelectorAll('model-response');
                    if (!els.length) return false;
                    return els[els.length-1].innerText.trim().length > 10;
                }
            """)
            if done:
                break

        result = await self._page.evaluate("""
            () => {
                const els = document.querySelectorAll('model-response');
                if (!els.length) return null;
                const last = els[els.length-1];
                const p = last.querySelector('p');
                if (p && p.innerText.trim().length > 5) return p.innerText.trim();
                return last.innerText.trim().split('\\n')[0];
            }
        """)

        if not result:
            raise GeminiSessionError("Gemini'den yanıt alınamadı")
        return result

    async def close(self) -> None:
        for obj in [self._page, self._context, self._browser, self._playwright]:
            if obj:
                try:
                    await obj.close()
                except Exception:
                    pass
        self._initialized = False
