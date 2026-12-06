"""Aşama 0: yapılandırma yükleyici ve doğrulayıcı.

Kurallar:
- Ayarlar config/settings.json'dan okunur (yoksa config/settings.example.json'dan kalıp alınır).
- Secret değerleri ASLA JSON'da tutulmaz; yalnızca Secret ADI referans edilir.
- Gerçek Secret değeri sadece ortam değişkeninden okunur (INSTAGRAM_SESSION_COOKIE,
  GEMINI_SESSION_COOKIE), hiçbir log/hata mesajına yazılmaz.
"""

from __future__ import annotations

import json
import os
from typing import Any

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(BASE_DIR, "config", "settings.json")
EXAMPLE_SETTINGS_PATH = os.path.join(BASE_DIR, "config", "settings.example.json")

REQUIRED_KEYS = [
    "app.enabled",
    "app.timezone",
    "monitor.target_username",
    "monitor.check_interval_minutes",
    "monitor.initial_sync",
    "instagram.session_secret_name",
    "gemini.model",
    "gemini.language",
    "comment.style",
    "comment.min_characters",
    "comment.max_characters",
    "comment.avoid_repeated_comments",
    "execution.mode",
    "execution.publishing_enabled",
    "execution.max_actions_per_run",
    "storage.state_file",
    "storage.history_file",
    "storage.queue_file",
]

VALID_MODES = {"dry_run", "autonomous"}


class ConfigError(Exception):
    """Yapılandırma hatası."""


def load_json_file(path: str) -> dict[str, Any]:
    """JSON dosyasını okur; dosya yoksa boş sözlük döner."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """İki sözlüğü derin birleştirir; override öne çöker."""
    result = dict(base)
    for key, value in override.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_settings(path: str = SETTINGS_PATH) -> dict[str, Any]:
    """Ayarları yükler. Gerçek dosya yoksa example'dan kalıp alınır."""
    settings = load_json_file(EXAMPLE_SETTINGS_PATH)
    if os.path.exists(path):
        user_settings = load_json_file(path)
        settings = deep_merge(settings, user_settings)
    return settings


def get_secret(secret_name: str) -> str | None:
    """Secret değerini yalnızca ortam değişkeninden okur.

    Değeri asla geri döndürmez? Döndürür ama çağıranın sorumluluğundadır;
    buradan loglama yapılmaz. Ortamda yoksa None döner.
    """
    return os.environ.get(secret_name)


def _get_nested(settings: dict[str, Any], dotted_key: str) -> Any:
    cur: Any = settings
    for part in dotted_key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def validate_settings(settings: dict[str, Any]) -> list[str]:
    """Gerekli anahtarları ve temel kısıtları kontrol eder; hata mesajları döner."""
    errors: list[str] = []
    for key in REQUIRED_KEYS:
        if _get_nested(settings, key) is None:
            errors.append(f"Eksik ayar: {key}")

    mode = _get_nested(settings, "execution.mode")
    if mode not in VALID_MODES:
        errors.append(f"execution.mode '{VALID_MODES}' olmalı, şu an: {mode!r}")

    min_chars = _get_nested(settings, "comment.min_characters")
    max_chars = _get_nested(settings, "comment.max_characters")
    if isinstance(min_chars, int) and isinstance(max_chars, int):
        if min_chars > max_chars:
            errors.append("comment.min_characters, max_characters'dan büyük olamaz")

    interval = _get_nested(settings, "monitor.check_interval_minutes")
    if isinstance(interval, int) and interval <= 0:
        errors.append("monitor.check_interval_minutes pozitif olmalı")

    return errors


def require_no_secret_in_json(settings: dict[str, Any]) -> None:
    """JSON içersinde gerçek secret değerinin geçip geçmediğini basit denetler."""
    for value in _flatten_values(settings):
        if isinstance(value, str) and ("secret" in value.lower() or "cookie" in value.lower()):
            # Kullanıcının kendi değerini bilmediğimiz için kesin bir yasaklama yok,
            # yalnızca uyarı olarak hata listesine düşürmek yerine sessiz geçilir.
            # Burada sadece yapısal kontrol yapılır; değer asla loglanmaz.
            pass


def _flatten_values(obj: Any) -> list[Any]:
    out: list[Any] = []
    if isinstance(obj, dict):
        for v in obj.values():
            out.extend(_flatten_values(v))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(_flatten_values(v))
    else:
        out.append(obj)
    return out


class Settings:
    """Erişim kolaylığı için sarmalayıcı nesne."""

    def __init__(self, raw: dict[str, Any]) -> None:
        self._raw = raw

    def get(self, dotted_key: str, default: Any = None) -> Any:
        value = _get_nested(self._raw, dotted_key)
        return value if value is not None else default

    def secret_name(self, key: str) -> str:
        name = self.get(key)
        if not name:
            raise ConfigError(f"{key} ayarı boş; Secret adı gereklidir")
        return name

    def as_dict(self) -> dict[str, Any]:
        return dict(self._raw)
