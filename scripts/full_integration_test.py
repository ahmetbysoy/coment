"""
coment tam entegrasyon testi (dry_run):
1. Instagram @okadardedik profilini izle
2. Son gönderiyi çek (GraphQL ile)  
3. Gemini'ye gönder → Türkçe yorum üret
4. Yorumu logla (henüz atma)
"""
import asyncio, json, os

TARGET = "okadardedik"
IG_APP_ID = "1217981644879628"
ASBD_ID = "359341"
IG_UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
GEMINI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"


async def page_fetch(page, url, method="GET", body=None, extra_headers=None):
    return await page.evaluate("""
        async ({url, method, body, extraHeaders}) => {
            try {
                const resp = await fetch(url, {
                    method,
                    headers: {'Accept': '*/*', 'Accept-Language': 'tr-TR,tr;q=0.9', ...extraHeaders},
                    credentials: 'include',
                    ...(body ? {body} : {})
                });
                return {status: resp.status, text: await resp.text(), ok: true};
            } catch(e) {
                return {status: 0, text: '', ok: false, error: String(e)};
            }
        }
    """, {"url": url, "method": method, "body": body, "extraHeaders": extra_headers or {}})


async def get_tokens(page):
    return await page.evaluate("""
        () => {
            let fb_dtsg = null, lsd = null;
            for (const s of document.querySelectorAll('script')) {
                const t = s.textContent || '';
                if (!fb_dtsg) {
                    const m = t.match(/"dtsg":\\s*\\{"token":"([^"]+)"/)
                           || t.match(/"fb_dtsg":"([^"]+)"/)
                           || t.match(/DTSGInitialData[^"]*"token":"([^"]+)"/);
                    if (m) fb_dtsg = m[1];
                }
                if (!lsd) {
                    const m = t.match(/"LSD"[^{]*\\{[^}]*"token":"([^"]+)"/)
                           || t.match(/"lsd":"([a-zA-Z0-9_\\-]{6,30})"/);
                    if (m) lsd = m[1];
                }
                if (fb_dtsg && lsd) break;
            }
            const csrf = document.cookie.split(';')
                .map(c => c.trim()).find(c => c.startsWith('csrftoken='));
            return {fb_dtsg, lsd, csrftoken: csrf ? csrf.split('=')[1] : null};
        }
    """)


async def get_profile_graphql(page, username, csrf, lsd):
    """GraphQL ile profil + son gönderileri çeker."""
    # HAR'da görülen gerçek GraphQL sorgusu (PolarisProfilePageContentQuery benzeri)
    # Basit yol: /graphql/query ile user_id ve son postları al
    body = "&".join([
        f"av=0",
        f"__d=www",
        f"__user=0",
        f"__a=1",
        f"lsd={lsd}",
        f"variables=" + json.dumps({"data": {"include_reel": True, "fetch_mutual": False,
                                              "first": 12, "render_surface": "PROFILE"},
                                    "username": username, "count": 12}),
        f"doc_id=28753680195954467",  # PolarisProfilePageContentQuery
    ])
    r = await page_fetch(page,
        "https://www.instagram.com/api/graphql",
        method="POST",
        body=body,
        extra_headers={
            "X-IG-App-ID": IG_APP_ID,
            "X-ASBD-ID": ASBD_ID,
            "X-CSRFToken": csrf or "",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-FB-LSD": lsd or "",
            "Referer": f"https://www.instagram.com/{username}/",
        }
    )
    return r


async def get_gemini_response(page, prompt):
    """Gemini'ye prompt gönderir, cevabı döner."""
    # Input bul
    box = None
    for sel in ["[contenteditable='true'].ql-editor", ".ql-editor", "[contenteditable='true']"]:
        el = await page.query_selector(sel)
        if el and await el.is_visible():
            box = el; break

    if not box:
        return None

    await box.click()
    # Önce temizle
    await page.keyboard.press("Control+a")
    await page.keyboard.press("Delete")
    await page.keyboard.type(prompt, delay=30)
    await asyncio.sleep(1)
    await page.keyboard.press("Enter")

    # Cevap bekle (max 20sn)
    for _ in range(10):
        await asyncio.sleep(2)
        done = await page.evaluate("""
            () => {
                const els = document.querySelectorAll('model-response');
                if (!els.length) return false;
                const last = els[els.length - 1];
                return last.innerText.trim().length > 10;
            }
        """)
        if done:
            break

    return await page.evaluate("""
        () => {
            const els = document.querySelectorAll('model-response');
            if (!els.length) return null;
            const last = els[els.length - 1];
            const content = last.querySelector('.response-content, .markdown, p');
            if (content && content.innerText.trim().length > 5) return content.innerText.trim();
            return last.innerText.trim();
        }
    """)


async def main():
    from playwright.async_api import async_playwright

    ig_cookie_str = os.environ.get("INSTAGRAM_SESSION_COOKIE", "")
    gemini_cookie_str = os.environ.get("GEMINI_SESSION_COOKIE", "")

    if not ig_cookie_str:
        print("HATA: INSTAGRAM_SESSION_COOKIE yok"); exit(1)
    if not gemini_cookie_str:
        print("HATA: GEMINI_SESSION_COOKIE yok"); exit(1)

    ig_cookies_raw = json.loads(ig_cookie_str)
    gemini_cookies_raw = json.loads(gemini_cookie_str)

    def to_pw_cookies(raw):
        result = []
        for c in raw:
            cookie = {
                "name": c["name"], "value": c["value"],
                "domain": c["domain"], "path": c.get("path", "/"),
                "secure": c.get("secure", False),
                "httpOnly": c.get("httpOnly", False), "sameSite": "None",
            }
            sam = c.get("sameSite")
            if sam == "lax": cookie["sameSite"] = "Lax"
            elif sam == "strict": cookie["sameSite"] = "Strict"
            result.append(cookie)
        return result

    async with async_playwright() as p:
        # =============================================
        # ADIM 1: Instagram - profil ve son gönderi
        # =============================================
        print("=" * 55)
        print("ADIM 1: Instagram")
        print("=" * 55)

        ig_browser = await p.chromium.launch(headless=True)
        ig_ctx = await ig_browser.new_context(user_agent=IG_UA, locale="tr-TR",
                                               viewport={"width": 390, "height": 844})
        await ig_ctx.add_cookies(to_pw_cookies(ig_cookies_raw))
        ig_page = await ig_ctx.new_page()

        print(f"@{TARGET} profiline gidiliyor...")
        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        tokens = await get_tokens(ig_page)
        csrf = tokens.get("csrftoken")
        lsd = tokens.get("lsd")
        fb_dtsg = tokens.get("fb_dtsg")
        print(f"Tokenlar: csrf={'OK' if csrf else 'YOK'}, lsd={'OK' if lsd else 'YOK'}, fb_dtsg={'OK' if fb_dtsg else 'YOK'}")

        # GraphQL ile profil verisi
        print("GraphQL ile profil verisi çekiliyor...")
        gql_resp = await get_profile_graphql(ig_page, TARGET, csrf, lsd)
        print(f"GraphQL status: {gql_resp['status']}")

        post = None
        if gql_resp['status'] == 200:
            try:
                gql_data = json.loads(gql_resp['text'])
                user = (gql_data.get("data", {}) or {}).get("user", {}) or {}
                edges = user.get("edge_owner_to_timeline_media", {}).get("edges", [])
                if edges:
                    node = edges[0]["node"]
                    shortcode = node.get("shortcode", "")
                    media_id = node.get("id", "")
                    caption_edges = node.get("edge_media_to_caption", {}).get("edges", [])
                    caption = caption_edges[0]["node"]["text"] if caption_edges else ""
                    post = {"shortcode": shortcode, "media_id": media_id, "caption": caption}
                    print(f"Son gonderi: https://www.instagram.com/p/{shortcode}/")
                    print(f"media_id  : {media_id}")
                    print(f"Aciklama  : {caption[:100]}")
            except Exception as e:
                print(f"GraphQL parse hatasi: {e}")

        # GraphQL olmadıysa sayfadan çek
        if not post:
            print("Sayfa HTML'inden veri okunuyor...")
            page_meta = await ig_page.evaluate("""
                () => {
                    // window._sharedData veya script taglarından shortcode çek
                    let shortcode = null, media_id = null, caption = '';
                    // og:url'den shortcode
                    const og = document.querySelector('meta[property="og:description"]');
                    if (og) caption = og.content;

                    // Son gönderi linklerinden shortcode
                    const links = document.querySelectorAll('a[href*="/p/"]');
                    for (const link of links) {
                        const m = link.href.match(/\\/p\\/([A-Za-z0-9_-]+)\\//);
                        if (m) { shortcode = m[1]; break; }
                    }
                    return {shortcode, caption};
                }
            """)
            if page_meta.get("shortcode"):
                post = {
                    "shortcode": page_meta["shortcode"],
                    "media_id": "",
                    "caption": page_meta.get("caption", "")
                }
                print(f"Sayfadan shortcode: {post['shortcode']}")
                print(f"Aciklama: {post['caption'][:100]}")

        await ig_browser.close()

        if not post:
            print("Son gönderi bulunamadı!"); exit(1)

        # =============================================
        # ADIM 2: Gemini - yorum üret
        # =============================================
        print("\n" + "=" * 55)
        print("ADIM 2: Gemini - Yorum Üretimi")
        print("=" * 55)

        gemini_browser = await p.chromium.launch(headless=True)
        gemini_ctx = await gemini_browser.new_context(user_agent=GEMINI_UA, locale="tr-TR")
        await gemini_ctx.add_cookies(to_pw_cookies(gemini_cookies_raw))
        gemini_page = await gemini_ctx.new_page()

        print("Gemini açılıyor...")
        await gemini_page.goto("https://gemini.google.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        caption_text = post["caption"] or "(açıklama yok)"
        prompt = f"""Instagram'da bir gönderi için kısa, doğal ve samimi bir Türkçe yorum yaz.

Gönderi açıklaması: "{caption_text[:300]}"

Kurallar:
- 20-150 karakter arası
- Doğal ve samimi ol, reklam gibi görünmesin
- Maksimum 1-2 emoji kullan
- Sadece yorumu yaz, başka açıklama ekleme"""

        print(f"Gemini'ye prompt gönderiliyor...")
        yorum = await get_gemini_response(gemini_page, prompt)

        print("\n" + "=" * 55)
        print("ÜRETİLEN YORUM:")
        print(yorum or "Yorum üretilemedi")
        print("=" * 55)
        print(f"Gonderi  : https://www.instagram.com/p/{post['shortcode']}/")
        print(f"media_id : {post['media_id']}")
        print(f"DRY RUN  : Yorum atılmadı (publishing_enabled=false)")
        print("=" * 55)

        await gemini_browser.close()

asyncio.run(main())
