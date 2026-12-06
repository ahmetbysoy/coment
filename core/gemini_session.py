"""Gemini web oturum çereziyle istek yapan istemci.

- `GEMINI_SESSION_COOKIE` ortam değişkeninden çerezi alır.
- Yalnızca gönderi açıklaması ve medya bağlamı Gemini'ye gönderilir.
- Instagram çerezi veya diğer kimlik bilgileri Gemini'ye asla gönderilmez.
"""

from __future__ import annotations

from typing import Optional

import httpx

try:
    from curl_cffi import requests as curl_requests

    _CURL_CFFI_AVAILABLE = True
except Exception:  # pragma: no cover
    curl_requests = None  # type: ignore[assignment]
    _CURL_CFFI_AVAILABLE = False

from core.security import get_secret, SecretMask


class GeminiSessionError(Exception):
    pass


class GeminiSession:
    def __init__(self, cookie: Optional[str] = None, model: str = "") -> None:
        self.cookie = cookie or get_secret("GEMINI_SESSION_COOKIE")
        self.model = model or "gemini-2.5-flash"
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
            "Referer": "https://gemini.google.com/",
            "Origin": "https://gemini.google.com",
        }

    def _cookie_header(self) -> str:
        return f"__Secure-1PSID={self.cookie}" if self.cookie else ""

    async def generate_comment(
        self,
        prompt: str,
        timeout_seconds: int = 45,
    ) -> Optional[str]:
        """Gemini'ye yorum üretimi isteği gönderir, yanıt metnini döndürür.

        Gerçek Gemini web endpoint'i değişebilir; bu yüzden
        birden fazla olası endpoint denenir.
        """
        if not self.cookie:
            raise GeminiSessionError("GEMINI_SESSION_COOKIE tanımlı değil")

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
                headers["Cookie"] = self._cookie_header()
                headers["Content-Type"] = "application/json+protobuf"

                if _CURL_CFFI_AVAILABLE:
                    resp = await self._client.post(
                        endpoint,
                        content=__import__("json").dumps(payload).encode("utf-8"),
                        headers=headers,
                        impersonate="chrome120",
                        timeout=timeout_seconds,
                    )
                else:
                    resp = await self._client.post(
                        endpoint,
                        json=payload,
                        headers=headers,
                        timeout=timeout_seconds,
                    )

                if resp.status_code == 200:
                    text = self._parse_gemini_response(resp.text)
                    if text:
                        return text
                elif resp.status_code in (401, 403):
                    raise GeminiSessionError("Gemini oturumu geçersiz (401/403)")
                else:
                    last_error = f"Gemini yanıtı: {resp.status_code}"
            except GeminiSessionError:
                raise
            except Exception as exc:  # pragma: no cover - ağ hatası
                last_error = f"ağ hatası: {SecretMask.mask(str(exc))}"

        raise GeminiSessionError(last_error or "Gemini'den yanıt alınamadı")

    def _parse_gemini_response(self, text: str) -> Optional[str]:
        """Gemini web yanıtından sadece yorum metnini çıkarır."""
        if not text:
            return None
        # Basit bir metin çıkarma: Gemini genellikle JSON-ish yanıt verir.
        # İlk anlamlı metin bloğunu döndür.
        try:
            data = __import__("json").loads(text)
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
        # JSON değilse ham metinden ilk satırı döndür
        for line in text.splitlines():
            line = line.strip()
            if line and len(line) > 5:
                return line[:500]
        return None

    async def close(self) -> None:
        try:
            await self._client.aclose()
        except Exception:
            pass
