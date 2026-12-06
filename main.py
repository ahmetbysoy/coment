"""coment — tam otonom Instagram + Gemini yorum otomasyonu.

Akış:
  ayar yükle → Instagram oturum doğrula → yeni gönderi tara → Gemini analiz →
  yorum üret → doğrula → post et → state kaydet → secret'ı self-heal et.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from core.config import ConfigError, Settings, load_settings, validate_settings
from core.comment_generator import CommentGenerator
from core.comment_manager import CommentManager
from core.comment_validator import CommentValidator
from core.content_analyzer import ContentAnalyzer
from core.gemini_session import GeminiSession, GeminiSessionError
from core.instagram_monitor import InstagramMonitor
from core.instagram_session import InstagramSession, InstagramSessionError
from core.secret_manager import SecretManager
from core.state_manager import StateManager


def _previous_comments(history: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for run in history.get("runs", []):
        if run.get("comment"):
            out.append(run["comment"])
    return out


async def run_once() -> int:
    # 1. Ayarları yükle ve doğrula
    raw = load_settings()
    errors = validate_settings(raw)
    if errors:
        print("coment: yapılandırma hataları:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    settings = Settings(raw)

    target_username = settings.get("monitor.target_username", "").strip()
    if not target_username:
        print(
            "coment: monitor.target_username boş; config/settings.json'da hedef hesap girin.",
            file=sys.stderr,
        )
        return 1

    mode = settings.get("execution.mode", "dry_run")
    publishing = settings.get("execution.publishing_enabled", False)
    max_actions = settings.get("execution.max_actions_per_run", 1)
    max_retries = settings.get("execution.max_retries", 2)
    max_posts = settings.get("monitor.max_posts_per_run", 5)
    min_chars = settings.get("comment.min_characters", 20)
    max_chars = settings.get("comment.max_characters", 180)
    avoid_repeat = settings.get("comment.avoid_repeated_comments", True)
    similarity = settings.get("comment.similarity_threshold", 0.88)
    gemini_model = settings.get("gemini.model", "gemini-2.5-flash")
    gemini_timeout = settings.get("gemini.timeout_seconds", 45)

    print(
        f"coment başlatılıyor | mod={mode} | hedef={target_username} | yayın={publishing}"
    )

    state_mgr = StateManager()
    history = state_mgr.load_history()
    queue = state_mgr.load_queue()

    # 2. Instagram oturumu (instagrapi ile)
    ig_session = InstagramSession()
    ok, reason = await ig_session.validate_session()
    if not ok:
        print(f"coment: Instagram oturumu geçerli değil: {reason}")
        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "step": "instagram_session",
            "status": "failed",
            "reason": reason,
        }
        state_mgr.append_history(entry)
        await ig_session.close()
        return 1
    print("coment: Instagram oturumu geçerli")

    # Self-healing için yeni çerez takibi
    healed_cookies: Dict[str, str] = {}

    # 3. Yeni gönderileri tara
    monitor = InstagramMonitor(ig_session)
    posts = await monitor.get_recent_posts(target_username, max_posts=max_posts)
    print(f"coment: {len(posts)} gönderi bulundu")

    if not posts:
        print("coment: yeni gönderi yok")
        await ig_session.close()
        return 0

    # 4. Gemini oturumu
    gemini = GeminiSession(model=gemini_model)
    generator = CommentGenerator()
    validator = CommentValidator(
        min_characters=min_chars,
        max_characters=max_chars,
        avoid_repeated_comments=avoid_repeat,
        similarity_threshold=similarity,
    )
    manager = CommentManager(
        session=ig_session,
        publishing_enabled=publishing,
        max_actions_per_run=max_actions,
        max_retries=max_retries,
    )
    analyzer = ContentAnalyzer()

    prev_comments = _previous_comments(history)
    processed_count = 0

    for post in posts:
        if processed_count >= max_actions and publishing:
            break

        if state_mgr.is_processed(post.post_id):
            print(f"coment: atlanıyor (işlendi): {post.post_id}")
            continue

        # 4a. Bağlam hazırla
        context = analyzer.build_context(
            caption=post.caption,
            media_type=post.media_type,
            media_url=post.media_url,
            permalink=post.permalink,
        )

        # 4b. Gemini prompt + yanıt
        prompt = generator.build_prompt(context, min_chars, max_chars)
        try:
            raw_reply = await gemini.generate_comment(
                prompt, timeout_seconds=gemini_timeout
            )
        except GeminiSessionError as exc:
            print(f"coment: Gemini hatası: {exc}")
            entry = {
                "at": datetime.now(timezone.utc).isoformat(),
                "post_id": post.post_id,
                "step": "gemini",
                "status": "failed",
                "reason": str(exc),
            }
            state_mgr.append_history(entry)
            state_mgr.add_to_queue(
                {
                    "post_id": post.post_id,
                    "shortcode": post.shortcode,
                    "caption": post.caption,
                    "step": "gemini",
                }
            )
            continue

        if not raw_reply:
            print(f"coment: Gemini boş yanıt verdi (post {post.post_id})")
            continue

        # 4c. Yorum üret ve doğrula
        comment = generator.generate(raw_reply, min_chars, max_chars)
        ok, reason = validator.validate(comment, prev_comments)
        if not ok:
            print(f"coment: yorum reddedildi ({reason}): {comment}")
            entry = {
                "at": datetime.now(timezone.utc).isoformat(),
                "post_id": post.post_id,
                "step": "validation",
                "status": "rejected",
                "reason": reason,
                "comment": comment,
            }
            state_mgr.append_history(entry)
            continue

        # 4d. Post et
        ok, reason = await manager.post_comment(
            post.post_id, post.shortcode, comment
        )
        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "post_id": post.post_id,
            "shortcode": post.shortcode,
            "step": "comment_post",
            "status": "done" if ok else "failed",
            "reason": reason,
            "comment": comment,
        }
        state_mgr.append_history(entry)

        if ok:
            prev_comments.append(comment)
            state_mgr.mark_processed(post.post_id)
            state_mgr.move_to_done(post.post_id)
            processed_count += 1
            print(f"coment: yorum yapıldı (post {post.post_id}): {comment}")
        else:
            state_mgr.move_to_failed(
                {
                    "post_id": post.post_id,
                    "shortcode": post.shortcode,
                    "caption": post.caption,
                    "step": "comment_post",
                },
                reason,
            )
            print(f"coment: yorum başarısız (post {post.post_id}): {reason}")

    # 5. Self-healing: yeni çerezleri GitHub Secret'ına yaz
    secret_mgr = SecretManager()
    if secret_mgr.is_configured():
        new_ig_cookie = ig_session.session_cookie_value
        if new_ig_cookie:
            secret_name = settings.get(
                "instagram.session_secret_name", "INSTAGRAM_SESSION_COOKIE"
            )
            success, msg = await secret_mgr.update_secret(secret_name, new_ig_cookie)
            print(f"coment: self-heal Instagram secret: {msg}")
            healed_cookies["instagram"] = new_ig_cookie

    # Kapanış
    await ig_session.close()
    await gemini.close()
    await analyzer.close()

    print(f"coment: tamamlandı | işlenen={processed_count}")
    return 0


def main() -> int:
    return asyncio.run(run_once())


if __name__ == "__main__":
    sys.exit(main())
