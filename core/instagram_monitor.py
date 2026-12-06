"""Hedef Instagram profilinin yeni gönderilerini izler (web arayüzü üzerinden)."""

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
        posts: List[Post] = []
        try:
            resp, _ = await self.session.get(
                f"https://www.instagram.com/api/v1/users/web_profile_info/?username={username}"
            )
            if resp.status_code != 200:
                return posts

            data = resp.json()
            user = data.get("data", {}).get("user")
            if not user:
                return posts

            edge_media = user.get("edge_owner_to_timeline_media", {})
            edges = edge_media.get("edges", [])[:max_posts]

            for edge in edges:
                node = edge.get("node", {})
                post_id = str(node.get("id", ""))
                shortcode = node.get("shortcode", "")
                caption_nodes = node.get("edge_media_to_caption", {}).get("edges", [])
                caption = (
                    caption_nodes[0].get("node", {}).get("text", "")
                    if caption_nodes
                    else ""
                )
                media_url = node.get("display_url")
                media_type = "video" if node.get("is_video") else "image"
                taken_at = node.get("taken_at_timestamp")
                permalink = f"https://www.instagram.com/p/{shortcode}/" if shortcode else ""

                posts.append(
                    Post(
                        post_id=post_id,
                        shortcode=shortcode,
                        caption=caption,
                        media_url=media_url,
                        media_type=media_type,
                        taken_at=str(taken_at) if taken_at else None,
                        permalink=permalink,
                    )
                )
        except Exception:
            pass
        return posts
