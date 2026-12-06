"""Hedef Instagram profilinin yeni gönderilerini izler (instagrapi ile)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Post:
    post_id: str
    shortcode: str
    caption: str
    media_url: Optional[str]
    media_type: str  # image, video, carousel
    taken_at: Optional[str]
    permalink: str


class InstagramMonitor:
    def __init__(self, session) -> None:
        self.session = session

    async def get_recent_posts(
        self, username: str, max_posts: int = 5
    ) -> List[Post]:
        """Kullanıcının son gönderilerini döndürür."""
        import asyncio

        return await asyncio.to_thread(self._fetch_posts, username, max_posts)

    def _fetch_posts(self, username: str, max_posts: int) -> List[Post]:
        posts: List[Post] = []
        try:
            cl = self.session.get_client()
            user_id = cl.user_id_from_username(username)
            medias = cl.user_medias(user_id, amount=max_posts)

            for media in medias[:max_posts]:
                post_id = str(media.pk)
                shortcode = media.code or ""
                caption = media.caption_text or ""
                media_url = media.thumbnail_url or None

                if media.media_type == 2:
                    media_type = "video"
                elif media.media_type == 8:
                    media_type = "carousel"
                else:
                    media_type = "image"

                taken_at = str(media.taken_at) if media.taken_at else None
                permalink = f"https://www.instagram.com/p/{shortcode}/" if shortcode else ""

                posts.append(
                    Post(
                        post_id=post_id,
                        shortcode=shortcode,
                        caption=caption,
                        media_url=media_url,
                        media_type=media_type,
                        taken_at=taken_at,
                        permalink=permalink,
                    )
                )
        except Exception:
            # Boş liste döner, çağrıcı hata yönetir
            pass
        return posts
