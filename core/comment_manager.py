"""Yorumu Instagram'a post eder (web arayüzü üzerinden) ve kuyruk/hata yönetimini üstlenir."""

from __future__ import annotations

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
            resp, new_cookie = await self.session.post(
                f"https://www.instagram.com/api/v1/web/comments/{shortcode}/add/",
                data={"comment_text": comment},
            )
            if new_cookie:
                self.session.session_cookie_value = new_cookie

            if resp.status_code in (200, 201):
                self.actions_this_run += 1
                return True, f"yorum başarıyla gönderildi (post {post_id})"
            if resp.status_code in (401, 403):
                return False, f"oturum geçersiz ({resp.status_code})"
            if resp.status_code == 429:
                return False, "rate limit (429)"
            return False, f"beklenmeyen yanıt: {resp.status_code}"
        except Exception as exc:
            return False, f"ağ hatası: {exc}"
