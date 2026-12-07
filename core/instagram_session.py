"""Instagram session — Playwright ile web arayüzü üzerinden tam cookie seti ile.

HAR analizinden öğrenilen kritik bilgiler (2026-12-08):
- x-ig-app-id: 1217981644879628  (mobil web — eski 936619743392459 değil)
- x-asbd-id: 359341
- User-Agent: Android Chrome 158 Mobile
- fb_dtsg ve lsd tokenları sayfadan dinamik çekilmeli
- Yorum endpoint: POST /api/graphql
- doc_id (yorum mutation): 29086430320952860
- x-fb-friendly-name: PolarisPostCommentInputRevampedMutation
"""
from __future__ import annotations
import json
from typing import Optional, Tuple
from playwright.async_api import async_playwright
from core.security import get_secret, SecretMask

# HAR analizinden alınan sabit değerler
_IG_APP_ID = "1217981644879628"
_ASBD_ID = "359341"
_USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
)
_COMMENT_DOC_ID = "29086430320952860"


class InstagramSessionError(Exception):
    pass


class InstagramSession:
    def __init__(self, cookie_json: Optional[str] = None) -> None:
        raw = cookie_json or get_secret("INSTAGRAM_SESSION_COOKIE")
        self._cookies_raw = self._parse_cookies(raw)
        self._sessionid = next(
            (c["value"] for c in self._cookies_raw if c["name"] == "sessionid"), None
        )
        self._csrftoken = next(
            (c["value"] for c in self._cookies_raw if c["name"] == "csrftoken"), None
        )
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._initialized = False
        self._fb_dtsg: Optional[str] = None
        self._lsd: Optional[str] = None

    @staticmethod
    def _parse_cookies(raw: Optional[str]) -> list:
        """Secret değerini cookie listesine çevirir. JSON veya sessionid string kabul eder."""
        if not raw:
            return []
        raw = raw.strip()
        # JSON array formatı (tam cookie seti)
        if raw.startswith("["):
            try:
                return json.loads(raw)
            except Exception:
                pass
        # Eski format: sadece sessionid değeri
        value = raw
        if "sessionid=" in value.lower():
            idx = value.lower().index("sessionid=")
            value = value[idx + len("sessionid="):]
            for sep in [";", ","]:
                if sep in value:
                    value = value.split(sep, 1)[0]
        return [{"name": "sessionid", "value": value.strip(),
                 "domain": ".instagram.com", "path": "/",
                 "secure": True, "httpOnly": True, "sameSite": "None"}]

    def _to_playwright_cookies(self) -> list:
        """Cookie listesini Playwright formatına çevirir."""
        result = []
        for c in self._cookies_raw:
            cookie = {
                "name": c["name"], "value": c["value"],
                "domain": c["domain"], "path": c.get("path", "/"),
                "secure": c.get("secure", False),
                "httpOnly": c.get("httpOnly", False),
                "sameSite": "None",
            }
            sam = c.get("sameSite")
            if sam == "lax": cookie["sameSite"] = "Lax"
            elif sam == "strict": cookie["sameSite"] = "Strict"
            result.append(cookie)
        return result

    async def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._context = await self._browser.new_context(
            user_agent=_USER_AGENT,
            locale="tr-TR",
            viewport={"width": 390, "height": 844},
        )
        await self._context.add_cookies(self._to_playwright_cookies())
        self._page = await self._context.new_page()
        # Ana sayfaya git — fb_dtsg ve lsd tokenlarını çekmek için zorunlu
        await self._page.goto(
            "https://www.instagram.com/",
            wait_until="networkidle",
            timeout=30000,
        )
        await self._refresh_dynamic_tokens()
        self._initialized = True

    async def _refresh_dynamic_tokens(self) -> None:
        """fb_dtsg ve lsd tokenlarını sayfadan çeker. Her session başında çağrılır."""
        if not self._page:
            return
        tokens = await self._page.evaluate("""
            () => {
                let fb_dtsg = null, lsd = null;
                for (const script of document.querySelectorAll('script')) {
                    const t = script.textContent || '';
                    if (!fb_dtsg) {
                        const m = t.match(/"dtsg":\\s*\\{"token":"([^"]+)"/)
                               || t.match(/"fb_dtsg":"([^"]+)"/);
                        if (m) fb_dtsg = m[1];
                    }
                    if (!lsd) {
                        const m = t.match(/"LSD"[^{]*\\{[^}]*"token":"([^"]+)"/)
                               || t.match(/"lsd":"([a-zA-Z0-9_-]{8,30})"/);
                        if (m) lsd = m[1];
                    }
                    if (fb_dtsg && lsd) break;
                }
                const csrf = document.cookie.split(';')
                    .map(c => c.trim())
                    .find(c => c.startsWith('csrftoken='));
                return {
                    fb_dtsg,
                    lsd,
                    csrftoken: csrf ? csrf.split('=')[1] : null
                };
            }
        """)
        self._fb_dtsg = tokens.get("fb_dtsg")
        self._lsd = tokens.get("lsd")
        if tokens.get("csrftoken"):
            self._csrftoken = tokens["csrftoken"]

    def _default_headers(self) -> dict:
        """HAR analizinden elde edilen gerçek tarayıcı header seti."""
        h = {
            "Accept": "*/*",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://www.instagram.com/",
            "Origin": "https://www.instagram.com",
            "X-IG-App-ID": _IG_APP_ID,
            "X-ASBD-ID": _ASBD_ID,
            "X-Requested-With": "XMLHttpRequest",
        }
        if self._csrftoken:
            h["X-CSRFToken"] = self._csrftoken
        if self._lsd:
            h["X-FB-LSD"] = self._lsd
        return h

    async def get(self, url: str, **kwargs) -> Tuple[object, Optional[str]]:
        await self._ensure_initialized()
        assert self._page is not None
        headers = {**self._default_headers(), **kwargs.get("headers", {})}
        resp = await self._page.request.get(url, headers=headers)
        new_cookie = None
        return resp, new_cookie

    async def post_graphql(
        self,
        doc_id: str,
        variables: dict,
        friendly_name: str = "",
    ) -> Tuple[object, Optional[str]]:
        """HAR'dan öğrenilen GraphQL endpoint üzerinden istek atar."""
        await self._ensure_initialized()
        assert self._page is not None
        headers = {
            **self._default_headers(),
            "Content-Type": "application/x-www-form-urlencoded",
            "X-FB-Friendly-Name": friendly_name,
        }
        from urllib.parse import urlencode
        body = urlencode({
            "av": self._sessionid.split("%3A")[0] if self._sessionid else "0",
            "__user": "0",
            "__a": "1",
            "fb_dtsg": self._fb_dtsg or "",
            "lsd": self._lsd or "",
            "variables": json.dumps(variables),
            "doc_id": doc_id,
        })
        resp = await self._page.request.post(
            "https://www.instagram.com/api/graphql",
            data=body,
            headers=headers,
        )
        return resp, None

    async def post_comment(self, media_id: str, comment_text: str) -> Tuple[object, Optional[str]]:
        """HAR'dan öğrenilen gerçek yorum mutation'ını kullanarak yorum atar."""
        return await self.post_graphql(
            doc_id=_COMMENT_DOC_ID,
            variables={
                "data": {
                    "comment_text": comment_text,
                    "media_id": media_id,
                },
                "root_connections": [
                    f"client:POLARIS_{media_id}:__PolarisPostComments__comments_connection_co"
                ],
            },
            friendly_name="PolarisPostCommentInputRevampedMutation",
        )

    async def validate_session(self) -> tuple[bool, str]:
        """Oturumun geçerli olup olmadığını kontrol eder."""
        if not self._sessionid:
            return False, "INSTAGRAM_SESSION_COOKIE tanımlı değil"
        try:
            resp, _ = await self.get(
                "https://www.instagram.com/api/v1/users/web_profile_info/?username=instagram"
            )
            if resp.status == 200:
                return True, "oturum geçerli"
            if resp.status in (401, 403):
                return False, "oturum geçersiz (401/403)"
            if resp.status == 429:
                return False, "rate limit (429)"
            return False, f"beklenmeyen yanıt: {resp.status}"
        except InstagramSessionError:
            raise
        except Exception as exc:
            return False, f"{type(exc).__name__}: {str(exc)[:200]}"

    async def close(self) -> None:
        for obj in [self._page, self._context, self._browser, self._playwright]:
            if obj:
                try:
                    await obj.close()
                except Exception:
                    pass
        self._initialized = False
