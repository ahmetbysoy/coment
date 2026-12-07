"""
Instagram session testi - HAR analizinden elde edilen gerçek headerlarla.
Kritik: page.request yerine page.evaluate/fetch kullanılıyor.
Böylece istek gerçek tarayıcı bağlamında gidiyor, 429 bypass edilebiliyor.
"""
import asyncio, json, os

TARGET = "okadardedik"
IG_APP_ID = "1217981644879628"
ASBD_ID = "359341"
USER_AGENT = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"


async def page_fetch(page, url: str, method: str = "GET", body: str = None, extra_headers: dict = None) -> dict:
    """Sayfanın kendi fetch'i ile istek atar — gerçek tarayıcı bağlamı."""
    result = await page.evaluate("""
        async ({url, method, body, extraHeaders}) => {
            try {
                const opts = {
                    method: method,
                    headers: {
                        'Accept': '*/*',
                        'Accept-Language': 'tr-TR,tr;q=0.9',
                        ...extraHeaders
                    },
                    credentials: 'include',
                };
                if (body) opts.body = body;
                const resp = await fetch(url, opts);
                let text = '';
                try { text = await resp.text(); } catch(e) {}
                return { status: resp.status, text: text, ok: true };
            } catch(e) {
                return { status: 0, text: '', ok: false, error: String(e) };
            }
        }
    """, {"url": url, "method": method, "body": body, "extraHeaders": extra_headers or {}})
    return result


async def get_tokens(page) -> dict:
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
            return {
                fb_dtsg,
                lsd,
                csrftoken: csrf ? csrf.split('=')[1] : null
            };
        }
    """)


async def main():
    from playwright.async_api import async_playwright

    cookie_str = os.environ.get("INSTAGRAM_SESSION_COOKIE", "")
    if not cookie_str:
        print("HATA: INSTAGRAM_SESSION_COOKIE bulunamadi"); exit(1)

    cookies_raw = json.loads(cookie_str)
    print(f"Cookie sayisi: {len(cookies_raw)}")

    sessionid = next((c["value"] for c in cookies_raw if c["name"] == "sessionid"), None)
    ds_user_id = next((c["value"] for c in cookies_raw if c["name"] == "ds_user_id"), None)
    if not sessionid:
        print("HATA: sessionid bulunamadi"); exit(1)
    print(f"sessionid: {sessionid[:20]}... | ds_user_id: {ds_user_id}")

    cookies = []
    for c in cookies_raw:
        cookie = {
            "name": c["name"], "value": c["value"],
            "domain": c["domain"], "path": c.get("path", "/"),
            "secure": c.get("secure", False),
            "httpOnly": c.get("httpOnly", False), "sameSite": "None",
        }
        sam = c.get("sameSite")
        if sam == "lax": cookie["sameSite"] = "Lax"
        elif sam == "strict": cookie["sameSite"] = "Strict"
        cookies.append(cookie)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            user_agent=USER_AGENT,
            locale="tr-TR",
            viewport={"width": 390, "height": 844},
        )
        await ctx.add_cookies(cookies)
        page = await ctx.new_page()

        # --- ADIM 1: Ana sayfa yükle, tokenları çek ---
        print("\n[1] instagram.com yukleniyor...")
        await page.goto("https://www.instagram.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(4)
        print(f"URL: {page.url} | Title: {await page.title()}")

        tokens = await get_tokens(page)
        fb_dtsg = tokens.get("fb_dtsg")
        lsd = tokens.get("lsd")
        csrf = tokens.get("csrftoken")
        print(f"fb_dtsg : {'OK (' + fb_dtsg[:15] + '...)' if fb_dtsg else 'YOK'}")
        print(f"lsd     : {'OK (' + lsd + ')' if lsd else 'YOK'}")
        print(f"csrf    : {'OK' if csrf else 'YOK'}")

        # --- ADIM 2: Session dogrula (page.evaluate fetch ile) ---
        print(f"\n[2] Session dogrulaniyor (page.evaluate/fetch)...")
        r = await page_fetch(
            page,
            "https://www.instagram.com/api/v1/users/web_profile_info/?username=instagram",
            extra_headers={
                "X-IG-App-ID": IG_APP_ID,
                "X-ASBD-ID": ASBD_ID,
                "X-CSRFToken": csrf or "",
                "Referer": "https://www.instagram.com/",
            }
        )
        print(f"Status: {r['status']}")
        if r['status'] == 200:
            print("Session GECERLI")
        else:
            print(f"Session sorunlu (HTTP {r['status']})")
            # 429 olsa bile devam et, profili dene
            if r['status'] == 429:
                print("Rate limit — 5sn bekleyip profil denemesi yapilacak...")
                await asyncio.sleep(5)

        # --- ADIM 3: Hedef profil (profil sayfasına gidip fetch ile) ---
        print(f"\n[3] @{TARGET} profil sayfasina gidiliyor...")
        await page.goto(f"https://www.instagram.com/{TARGET}/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        print(f"URL: {page.url}")

        # Tokenları güncelle (yeni sayfada değişebilir)
        tokens2 = await get_tokens(page)
        csrf2 = tokens2.get("csrftoken") or csrf
        lsd2 = tokens2.get("lsd") or lsd

        r2 = await page_fetch(
            page,
            f"https://www.instagram.com/api/v1/users/web_profile_info/?username={TARGET}",
            extra_headers={
                "X-IG-App-ID": IG_APP_ID,
                "X-ASBD-ID": ASBD_ID,
                "X-CSRFToken": csrf2 or "",
                "Referer": f"https://www.instagram.com/{TARGET}/",
            }
        )
        print(f"Profil status: {r2['status']}")

        if r2['status'] == 200:
            data = json.loads(r2['text'])
            user = data.get("data", {}).get("user", {})
            print(f"Kullanici : @{user.get('username')} ({user.get('full_name')})")
            print(f"Takipci   : {user.get('edge_followed_by', {}).get('count', '?')}")
            print(f"Gonderi   : {user.get('edge_owner_to_timeline_media', {}).get('count', '?')}")
            edges = user.get("edge_owner_to_timeline_media", {}).get("edges", [])
            if edges:
                node = edges[0]["node"]
                shortcode = node.get("shortcode", "")
                media_id = node.get("id", "")
                caption_edges = node.get("edge_media_to_caption", {}).get("edges", [])
                caption = caption_edges[0]["node"]["text"][:100] if caption_edges else "(aciklama yok)"
                print(f"Son gonderi: https://www.instagram.com/p/{shortcode}/")
                print(f"media_id  : {media_id}")
                print(f"Aciklama  : {caption}")
        else:
            # Sayfadan görsel veri çekmeye çalış
            print("API cevap vermedi, sayfadan veri okunuyor...")
            page_data = await page.evaluate("""
                () => {
                    const title = document.title;
                    const metas = {};
                    document.querySelectorAll('meta').forEach(m => {
                        if (m.name && m.content) metas[m.name] = m.content;
                    });
                    return { title, metas };
                }
            """)
            print(f"Sayfa basligi: {page_data.get('title')}")
            desc = page_data.get('metas', {}).get('description', '')
            if desc:
                print(f"Aciklama: {desc[:200]}")

        await browser.close()
        print("\n[TAMAMLANDI]")


asyncio.run(main())
