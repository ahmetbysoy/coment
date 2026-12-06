"""Gönderi içeriğini analiz eder ve Gemini için bağlam hazırlar.

Görsel indirme ve açıklama çıkarma işlemini içerir.
"""

from __future__ import annotations

from typing import Optional

import httpx


class ContentAnalyzer:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            },
            timeout=30,
        )

    async def fetch_media_bytes(self, media_url: Optional[str]) -> Optional[bytes]:
        """Medya URL'sinden baytları indirir. Yoksa None."""
        if not media_url:
            return None
        try:
            resp = await self._client.get(media_url)
            if resp.status_code == 200:
                return resp.content
        except Exception:
            return None
        return None

    def build_context(
        self,
        caption: str,
        media_type: str,
        media_url: Optional[str],
        permalink: str,
    ) -> str:
        """Gemini'ye gönderilecek bağlam metnini hazırlar."""
        lines = [
            f"Gönderi bağlantısı: {permalink}",
            f"Medya türü: {media_type}",
            f"Açıklama: {caption or '(yok)'}",
        ]
        if media_url:
            lines.append(f"Medya URL: {media_url}")
        return "\n".join(lines)

    async def close(self) -> None:
        try:
            await self._client.aclose()
        except Exception:
            pass
