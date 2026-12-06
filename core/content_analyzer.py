"""Gönderi içeriğini analiz eder ve Gemini için bağlam hazırlar."""

from __future__ import annotations

from typing import Optional


class ContentAnalyzer:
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
        """Uyumluluk için boş metod (Playwright tabanlı yapıda kaynak yok)."""
