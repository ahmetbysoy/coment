"""Yorumu Instagram'a post eder (instagrapi ile) ve kuyruk/hata yönetimini üstlenir."""

from __future__ import annotations

from typing import Optional

import asyncio

from core.instagram_session import InstagramSession


class CommentManager:
    def __init__(
        self,
        session: InstagramSession,
        publishing_enabled: bool = False,
        max_actions_per_run: int = 1,
        max_retries: int = 2,
    ) -> None:
        self.session = session
        self.publishing_enabled = publishing_enabled
        self.max_actions_per_run = max_actions_per_run
        self.max_retries = max_retries
        self.actions_this_run = 0

    async def post_comment(
        self,
        post_id: str,
        shortcode: str,
        comment: str,
    ) -> tuple[bool, str]:
        """Yorumu post eder. Dry-run modunda sadece simüle eder."""
        if self.actions_this_run >= self.max_actions_per_run:
            return False, "günlük işlem limitine ulaşıldı"

        if not self.publishing_enabled:
            self.actions_this_run += 1
            return True, f"dry_run: yorum gönderilemedi (post {post_id}): {comment}"

        try:
            cl = self.session.get_client()

            # media_pk = post_id (instagrapi'da media pk post_id'ye eşittir)
            media_pk = int(post_id)

            result = await asyncio.to_thread(
                cl.media_comment, media_pk, comment
            )

            self.actions_this_run += 1
            return True, f"yorum başarıyla gönderildi (post {post_id})"
        except ValueError:
            return False, f"geçersiz post_id: {post_id}"
        except Exception as exc:
            return False, f"yorum hatası: {exc}"
