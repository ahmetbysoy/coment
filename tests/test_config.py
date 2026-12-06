"""Aşama 0: yapılandırma testi.

Gerçek Secret değerleri kullanılmaz; sadece yapısal doğrulama test edilir.
"""

from __future__ import annotations

import json
import os

from core.config import Settings, deep_merge, load_json_file, load_settings, validate_settings


def test_load_settings_uses_example_when_missing(tmp_path):
    """settings.json yoksa example'dan kalıp alınır."""
    from core.config import SETTINGS_PATH, EXAMPLE_SETTINGS_PATH

    example = load_json_file(EXAMPLE_SETTINGS_PATH)
    assert example, "örnek ayar dosyası boş olmamalı"
    settings = Settings(load_settings())
    assert settings.get("app.name") == "coment"
    assert settings.get("execution.mode") in ("dry_run", "autonomous")


def test_validate_required_keys():
    """Tüm gerekli anahtarlar varsa hata listesi boşdır."""
    settings = {
        "app": {"enabled": True, "timezone": "Europe/Istanbul"},
        "monitor": {
            "target_username": "ornek_hesap",
            "check_interval_minutes": 30,
            "initial_sync": "latest_only",
            "max_posts_per_run": 5,
        },
        "instagram": {"session_secret_name": "INSTAGRAM_SESSION_COOKIE", "session_mode": "cookie"},
        "gemini": {
            "session_secret_name": "GEMINI_SESSION_COOKIE",
            "model": "gemini-2.5-flash",
            "language": "tr",
        },
        "comment": {
            "style": "natural_conversational",
            "min_characters": 20,
            "max_characters": 180,
            "avoid_repeated_comments": True,
            "similarity_threshold": 0.88,
        },
        "execution": {
            "mode": "dry_run",
            "publishing_enabled": False,
            "max_actions_per_run": 1,
            "max_retries": 2,
        },
        "limits": {"max_posts_per_run": 5, "max_daily_actions": 5, "retry_base_seconds": 10},
        "storage": {
            "state_file": "database/state.json",
            "history_file": "database/history.json",
            "queue_file": "database/queue.json",
        },
        "features": {
            "analyze_images": True,
            "analyze_video": False,
            "generate_comment": True,
            "autonomous_execution": True,
        },
    }
    assert validate_settings(settings) == []


def test_validate_missing_keys():
    """Eksik anahtarlar hata olarak döner."""
    settings = {"app": {"enabled": True}}
    errors = validate_settings(settings)
    assert len(errors) > 0
    assert any("monitor.target_username" in e for e in errors)


def test_validate_mode_must_be_valid():
    settings = {
        "app": {"enabled": True, "timezone": "Europe/Istanbul"},
        "monitor": {
            "target_username": "x",
            "check_interval_minutes": 30,
            "initial_sync": "latest_only",
        },
        "instagram": {"session_secret_name": "INSTAGRAM_SESSION_COOKIE"},
        "gemini": {"session_secret_name": "GEMINI_SESSION_COOKIE", "model": "m", "language": "tr"},
        "comment": {
            "style": "s", "min_characters": 10, "max_characters": 100,
            "avoid_repeated_comments": True,
        },
        "execution": {"mode": "gecersiz_mod", "publishing_enabled": False, "max_actions_per_run": 1},
        "storage": {
            "state_file": "database/state.json",
            "history_file": "database/history.json",
            "queue_file": "database/queue.json",
        },
    }
    errors = validate_settings(settings)
    assert any("execution.mode" in e for e in errors)


def test_deep_merge_override():
    base = {"a": {"x": 1, "y": 2}, "b": 1}
    override = {"a": {"y": 3}, "c": 4}
    merged = deep_merge(base, override)
    assert merged == {"a": {"x": 1, "y": 3}, "b": 1, "c": 4}
