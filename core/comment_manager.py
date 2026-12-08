"""Yorumu Instagram'a GraphQL mutation ile post eder.

HAR analizinden öğrenilen (2026-12-08):
- Endpoint: POST https://www.instagram.com/api/graphql
- doc_id: 29086430320952860
- x-fb-friendly-name: PolarisPostCommentInputRevampedMutation
- fb_dtsg ve lsd tokenları session'dan alınır
"""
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
        media_id: str,
        shortcode: str,
        comment: str,
    ) -> tuple[bool, str]:
        """Yorumu Instagram'a atar.

        publishing_enabled=False ise dry_run yapar (atış yok, sadece log).
        publishing_enabled=True ise HAR'dan öğrenilen GraphQL mutation'ı kullanır.
        """
        if self.actions_this_run >= self.max_actions_per_run:
            return False, "işlem limitine ulaşıldı"

        if not self.publishing_enabled:
            self.actions_this_run += 1
            return True, f"dry_run: '{comment[:50]}' (media_id={media_id})"

        for attempt in range(self.max_retries + 1):
            try:
                resp, _ = await self.session.post_comment(
                    media_id=media_id,
                    comment_text=comment,
                )
                status = resp.status if hasattr(resp, "status") else getattr(resp, "status_code", 0)

                if status in (200, 201):
                    self.actions_this_run += 1
                    return True, f"yorum atıldı (media_id={media_id})"

                if status in (401, 403):
                    return False, f"oturum geçersiz ({status})"

                if status == 429:
                    return False, "rate limit (429) — sonraki run'a bırak"

                if attempt < self.max_retries:
                    import asyncio
                    await asyncio.sleep(10 * (attempt + 1))
                    continue

                return False, f"beklenmeyen yanıt: {status}"

            except Exception as exc:
                if attempt < self.max_retries:
                    import asyncio
                    await asyncio.sleep(10 * (attempt + 1))
                    continue
                return False, f"hata: {exc}"

        return False, "tüm denemeler başarısız"
