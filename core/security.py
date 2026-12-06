"""Gizli değerlerin güvenli yönetimi.

Kural: Secret değerleri hiçbir log, hata mesajı veya konsol çıktısına yazılmaz.
Yalnızca HTTP istemcisi içinde kullanılır.
"""

from __future__ import annotations

import os
from typing import Optional


def get_secret(name: str) -> Optional[str]:
    """Ortam değişkeninden secret değerini döndürür. Yoksa None."""
    return os.environ.get(name)


def is_configured(name: str) -> bool:
    """Secret değerinin ortamda mevcut olup olmadığını döner (değeri görünmez)."""
    return bool(os.environ.get(name))


class SecretMask:
    """Hata mesajlarında secret'in görünmesini engellemek için yardımcı."""

    @staticmethod
    def mask(value: Optional[str]) -> str:
        if not value:
            return "<yok>"
        return f"<{len(value)} karakterli gizli değer>"
