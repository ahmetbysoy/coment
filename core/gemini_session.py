"""Gemini session — Playwright ile web arayüzü üzerinden çerezle istek.

- `GEMINI_SESSION_COOKIE` ortam değişkeninden çerez alınır.
- Playwright APIRequestContext ile gerçek tarayıcı davranışını simüte eder.
- Yalnızca gönderi açıklaması ve medya bağlamı Gemini'ye gönderilir.
- Instagram çerezi veya diğer kimlik bilgileri Gemini'ye asla gönderilmez.
"""

from __future__ import annotations

from typing import Optional

import json

from playwright.async_api import async_playwright, APIRequestContext

from core.security import get_secret, SecretMask


class GeminiSessionError(Exception):
    pass


class GeminiSession:
    def __init__(self, cookie: Optional[str] = None, model: str = "") -> None:
        self.cookie = cookie or get_secret("GEMINI_SESSION_COOKIE")
        self.model = model or "gemini-2.5-flash"
        self._playwright = None
        self._browser = None
        self._context = None
        self._request: Optional[APIRequestContext] = None
        self._initialized = False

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
        if self.cookie:
            await self._context.add_cookies(
                [
                    {
                        "name": "__Secure-1PSID",
                        "value": self.cookie,
                        "domain": ".gemini.google.com",
                        "path": "/",
                        "secure": True,
                        "httpOnly": True,
                        "sameSite": "None",
                    }
                ]
            )
        self._request = await self._context.request
        self._initialized = True

    def _default_headers(self) -> dict:
        return {
            "Accept": "*/*",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://gemini.google.com/",
            "Origin": "https://gemini.google.com",
            "Content-Type": "application/json+protobuf",
        }

    async def generate_comment(
        self,
        prompt: str,
        timeout_seconds: int = 45,
    ) -> Optional[str]:
        """Gemini'ye yorum üretimi isteği gönderir, yanıt metnini döndürür."""
        if not self.cookie:
            raise GeminiSessionError("GEMINI_SESSION_COOKIE tanımlı değil")

        await self._ensure_initialized()
        assert self._request is not None

        payload = {
            "model": self.model,
            "prompt": prompt,
            "temperature": 0.7,
            "max_output_tokens": 256,
        }

        endpoints = [
            "https://gemini.google.com/_/GeminiChatUi/data/assistant.latest",
            "https://gemini.google.com/app/generate",
        ]

        last_error = ""
        for endpoint in endpoints:
            try:
                headers = dict(self._default_headers())

                resp = await self._request.post(
                    endpoint,
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers,
                    timeout=timeout_seconds * 1000,  # Playwright ms cinsinden
                )

                if resp.status == 200:
                    text = await resp.text()
                    result = self._parse_gemini_response(text)
                    if result:
                        return result
                elif resp.status in (401, 403):
                    raise GeminiSessionError("Gemini oturumu geçersiz (401/403)")
                else:
                    last_error = f"Gemini yanıtı: {resp.status}"
            except GeminiSessionError:
                raise
            except Exception as exc:  # pragma: no cover - ağ hatası
                last_error = f"{type(exc).__name__}: {SecretMask.mask(str(exc))[:120]}"

        raise GeminiSessionError(last_error or "Gemini'den yanıt alınamadı")

    @staticmethod
    def _parse_gemini_response(text: str) -> Optional[str]:
        """Gemini web yanıtından sadece yorum metnini çıkarır."""
        if not text:
            return None
        try:
            data = json.loads(text)
            if isinstance(data, str):
                return data.strip()
            if isinstance(data, dict):
                for key in ("candidates", "content", "text", "response"):
                    if key in data:
                        val = data[key]
                        if isinstance(val, str) and val.strip():
                            return val.strip()
        except Exception:
            pass
        for line in text.splitlines():
            line = line.strip()
            if line and len(line) > 5:
                return line[:500]
        return None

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
