"""
Instagram session testi - HAR analizinden elde edilen gerçek headerlarla.

Öğrenilen kritik bilgiler:
- x-ig-app-id: 1217981644879628 (mobil web, eski 936619743392459 değil)
- x-asbd-id: 359341
- User-Agent: Android Chrome 158 Mobile
- fb_dtsg ve lsd: sayfadan dinamik çekilmeli
- Yorum endpoint: POST /api/graphql (doc_id: 29086430320952860)
"""
import asyncio, json, os

TARGET = "okadardedik"

# HAR'dan öğrenilen gerçek değerler
IG_APP_ID = "1217981644879628"
ASBD_ID = "359341"
USER_AGENT = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"


async def get_dynamic_tokens(page) -> dict:
    """Sayfadan fb_dtsg ve lsd tokenlarını dinamik olarak çeker."""
    tokens = await page.evaluate("""
        () => {
            // fb_dtsg - window.__initialData veya meta tag içinde
            let fb_dtsg = null;
            let lsd = null;

            // 1. window.__initialData'dan dene
            try {
                const data = window.__initialData || window._initialData;
                if (data) {
                    const str = JSON.stringify(data);
                    const dtsg = str.match(/"token":"([^"]+)"/);
                    if (dtsg) fb_dtsg = dtsg[1];
                }
            } catch(e) {}

            // 2. Script taglarından dene
            if (!fb_dtsg) {
                for (const script of document.querySelectorAll('script')) {
                    const t = script.textContent || '';
                    const m1 = t.match(/"dtsg":\s*\{"token":"([^"]+)"/);
                    const m2 = t.match(/DTSGInitialData[^{]*\{[^}]*"token":"([^"]+)"/);
                    const m3 = t.match(/"fb_dtsg":"([^"]+)"/);
                    if (m1) { fb_dtsg = m1[1]; break; }
                    if (m2) { fb_dtsg = m2[1]; break; }
                    if (m3) { fb_dtsg = m3[1]; break; }
                }
            }

            // 3. lsd - script taglarından
            for (const script of document.querySelectorAll('script')) {
                const t = script.textContent || '';
                const m = t.match(/"LSD"[^{]*\{[^}]*"token":"([^"]+)"/);
                const m2 = t.match(/"lsd":"([^"]{8,30})"/);
                if (m) { lsd = m[1]; break; }
                if (m2) { lsd = m2[1]; break; }
            }

            // 4. csrftoken cookie'den
            const csrf = document.cookie.split(';')
                .map(c => c.trim())
                .find(c => c.startsWith('csrftoken='));
            const csrftoken = csrf ? csrf.split('=')[1] : null;

            return { fb_dtsg, lsd, csrftoken };
        }
    """)
    return tokens


async def main():
    from playwright.async_api import async_playwright

    cookie_str = os.environ.get("INSTAGRAM_SESSION_COOKIE", "")
    if not cookie_str:
        print("HATA: INSTAGRAM_SESSION_COOKIE bulunamadi"); exit(1)

    cookies_raw = json.loads(cookie_str)
    print(f"Cookie sayisi: {len(cookies_raw)}")

    # sessionid dogrula
    sessionid = next((c["value"] for c in cookies_raw if c["name"] == "sessionid"), None)
    csrftoken = next((c["value"] for c in cookies_raw if c["name"] == "csrftoken"), None)
    ds_user_id = next((c["value"] for c in cookies_raw if c["name"] == "ds_user_id"), None)
    if not sessionid:
        print("HATA: sessionid bulunamadi"); exit(1)
    print(f"sessionid: {sessionid[:20]}... (ds_user_id: {ds_user_id})")

    # Playwright cookie formatina cevir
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
            viewport={"width": 390, "height": 844},  # mobile viewport
        )
        await ctx.add_cookies(cookies)
        page = await ctx.new_page()

        # --- ADIM 1: Ana sayfaya git, fb_dtsg/lsd çek ---
        print("\n[1] Instagram ana sayfasi yukleniyor (fb_dtsg/lsd icin)...")
        await page.goto("https://www.instagram.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        tokens = await get_dynamic_tokens(page)
        fb_dtsg = tokens.get("fb_dtsg")
        lsd = tokens.get("lsd")
        csrf = tokens.get("csrftoken") or csrftoken
        print(f"fb_dtsg: {'bulundu (' + fb_dtsg[:20] + '...)' if fb_dtsg else 'BULUNAMADI'}")
        print(f"lsd    : {'bulundu (' + lsd + ')' if lsd else 'BULUNAMADI'}")
        print(f"csrf   : {'bulundu' if csrf else 'BULUNAMADI'}")

        # --- ADIM 2: Session dogrula (HAR'dan ogrenilen gercek app-id ile) ---
        print(f"\n[2] Session dogrulaniyor (app-id: {IG_APP_ID})...")
        resp = await page.request.get(
            f"https://www.instagram.com/api/v1/users/web_profile_info/?username=instagram",
            headers={
                "X-IG-App-ID": IG_APP_ID,
                "X-ASBD-ID": ASBD_ID,
                "X-CSRFToken": csrf or "",
                "Accept": "*/*",
                "Referer": "https://www.instagram.com/",
            }
        )
        print(f"Status: {resp.status}")
        if resp.status == 200:
            print("Session GECERLI")
        else:
            print(f"Session HATALI (HTTP {resp.status})")
            await browser.close()
            exit(1)

        # --- ADIM 3: Hedef profili cek ---
        print(f"\n[3] Hedef profil: @{TARGET}")
        resp2 = await page.request.get(
            f"https://www.instagram.com/api/v1/users/web_profile_info/?username={TARGET}",
            headers={
                "X-IG-App-ID": IG_APP_ID,
                "X-ASBD-ID": ASBD_ID,
                "X-CSRFToken": csrf or "",
                "Accept": "*/*",
                "Referer": f"https://www.instagram.com/{TARGET}/",
            }
        )
        print(f"Profil status: {resp2.status}")

        if resp2.status == 200:
            data = await resp2.json()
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
            print(f"Profil cekilemedi (HTTP {resp2.status})")

        await browser.close()
        print("\n[TAMAMLANDI]")


asyncio.run(main())
