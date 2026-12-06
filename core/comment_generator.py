"""Yorum üretimi modülü.

Gemini'den gelen yanıtı temizler ve doğal Türkçe yorum metnine dönüştürür.
"""

from __future__ import annotations

import re


class CommentGenerator:
    def __init__(self, style: str = "natural_conversational") -> None:
        self.style = style

    def build_prompt(
        self,
        context: str,
        min_characters: int,
        max_characters: int,
        language: str = "tr",
    ) -> str:
        """Gemini'ye gönderilecek yorum üretim promptu."""
        return (
            "Bu Instagram paylaşımını görsel ve açıklama bağlamıyla incele. "
            "Paylaşımın gerçek içeriğiyle doğrudan ilgili, kısa, doğal ve samimi bir "
            f"{language} yorum oluştur. Günlük konuşma dilini kullan. "
            "Görselde veya açıklamada olmayan bilgi, olay ya da kişisel deneyim uydurma. "
            "Aşağılayıcı, yanıltıcı, reklam veya spam niteliğinde ifade kullanma. "
            f"Yorum uzunluğu {min_characters} ile {max_characters} karakter arasında olmalı. "
            "Yalnızca yorum metnini döndür, başka hiçbir şey ekleme.\n\n"
            f"Gönderi bağlamı:\n{context}"
        )

    def clean(self, raw_text: str) -> str:
        """Ham yanıtı temizler: sadece yorum metnini bırakır."""
        if not raw_text:
            return ""

        text = raw_text.strip()

        # Köşeli parantez içi gibi işaretleri temizle
        text = re.sub(r"\\[.*?\\]", "", text)
        text = re.sub(r"\\(.*?\\)", "", text)

        # Tırnakları başta/sonda varsa kaldır
        text = text.strip('"').strip("'").strip()

        # İlk anlamlı satırı al
        for line in text.splitlines():
            line = line.strip()
            if line and len(line) >= 3:
                text = line
                break

        return text

    def generate(
        self,
        gemini_response: str,
        min_characters: int,
        max_characters: int,
    ) -> str:
        """Gemini yanıtından final yorumu üretir."""
        comment = self.clean(gemini_response)
        if len(comment) > max_characters:
            comment = comment[: max_characters - 3].rstrip() + "..."
        return comment
