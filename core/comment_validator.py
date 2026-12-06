"""Yorum doğrulama modülü.

Uzunluk, tekrar, spam ve uygunsuz içerik kontrolleri.
"""

from __future__ import annotations


class CommentValidator:
    def __init__(
        self,
        min_characters: int = 20,
        max_characters: int = 180,
        avoid_repeated_comments: bool = True,
        similarity_threshold: float = 0.88,
    ) -> None:
        self.min_characters = min_characters
        self.max_characters = max_characters
        self.avoid_repeated_comments = avoid_repeated_comments
        self.similarity_threshold = similarity_threshold

    def validate_length(self, comment: str) -> tuple[bool, str]:
        if not comment or not comment.strip():
            return False, "boş yorum"
        if len(comment) < self.min_characters:
            return False, f"çok kısa: {len(comment)} < {self.min_characters}"
        if len(comment) > self.max_characters:
            return False, f"çok uzun: {len(comment)} > {self.max_characters}"
        return True, "ok"

    def contains_spam(self, comment: str) -> bool:
        spam_patterns = ["http", "www.", ".com", "@", "dm", "whatsapp", "telegram"]
        low = comment.lower()
        return any(p in low for p in spam_patterns)

    def is_similar_to_previous(self, comment: str, previous: list[str]) -> bool:
        if not self.avoid_repeated_comments or not previous:
            return False
        for prev in previous:
            if self._similarity(comment, prev) >= self.similarity_threshold:
                return True
        return False

    @staticmethod
    def _similarity(a: str, b: str) -> float:
        set_a = set(a.lower().split())
        set_b = set(b.lower().split())
        if not set_a or not set_b:
            return 0.0
        inter = len(set_a & set_b)
        union = len(set_a | set_b)
        return inter / union if union else 0.0

    def validate(
        self, comment: str, previous_comments: list[str]
    ) -> tuple[bool, str]:
        ok, reason = self.validate_length(comment)
        if not ok:
            return False, reason
        if self.contains_spam(comment):
            return False, "spam içeriği tespit edildi"
        if self.is_similar_to_previous(comment, previous_comments):
            return False, "önceki yorumla çok benzer"
        return True, "ok"
