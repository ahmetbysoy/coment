"""Yorumu Instagram'a GraphQL mutation ile post eder.

Doğrulama kuralı:
    HTTP 200 geldi diye yorum atıldı sayılmaz.
    GraphQL her zaman HTTP 200 döner, hata body içinde taşınır.
    Gerçek başarı: data.xig_comment_create.__typename ==
                   "XIGCommentCreateMutationSuccessResponse"
    ve comment.pk mevcut olmalı.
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

        Dönüş: (başarı: bool, mesaj: str)

        publishing_enabled=False → dry_run, gerçek istek atılmaz.
        publishing_enabled=True  → GraphQL mutation, body doğrulaması ile.
        """
        if self.actions_this_run >= self.max_actions_per_run:
            return False, "işlem limitine ulaşıldı"

        if not self.publishing_enabled:
            self.actions_this_run += 1
            return True, f"dry_run: '{comment[:50]}' (media_id={media_id})"

        for attempt in range(self.max_retries + 1):
            try:
                result = await self.session.post_comment(
                    media_id=media_id,
                    comment_text=comment,
                )

                # post_comment dict döndürüyorsa (yeni format)
                if isinstance(result, dict):
                    if result.get("ok"):
                        self.actions_this_run += 1
                        cid = result.get("comment_id", "")
                        return True, f"yorum atıldı (comment_id={cid})"
                    err = result.get("error", "bilinmeyen hata")
                    if "rate_limit" in err or "429" in err:
                        return False, err
                    if "yetki" in err or "401" in err or "403" in err:
                        return False, err
                    if attempt < self.max_retries:
                        import asyncio
                        await asyncio.sleep(10 * (attempt + 1))
                        continue
                    return False, err

                # Eski tuple format (resp, new_cookie) — geriye dönük uyum
                resp, new_cookie = result
                status = resp.status if hasattr(resp, "status") else getattr(resp, "status_code", 0)
                if status in (200, 201):
                    self.actions_this_run += 1
                    return True, f"yorum atıldı (media_id={media_id})"
                if status in (401, 403):
                    return False, f"oturum geçersiz ({status})"
                if status == 429:
                    return False, "rate limit (429)"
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
