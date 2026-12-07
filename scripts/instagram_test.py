
import asyncio, json, os

TARGET = "okadardedik"

async def main():
    from playwright.async_api import async_playwright

    cookie_str = os.environ.get("INSTAGRAM_SESSION_COOKIE", "")
    if not cookie_str:
        print("HATA: INSTAGRAM_SESSION_COOKIE bulunamadi"); exit(1)

    cookies_raw = json.loads(cookie_str)
    print(f"Cookie sayisi: {len(cookies_raw)}")

    # sessionid bul
    sessionid = next((c["value"] for c in cookies_raw if c["name"] == "sessionid"), None)
    if sessionid:
        print(f"sessionid bulundu (ilk 20 karakter): {sessionid[:20]}...")
    else:
        print("HATA: sessionid cookie bulunamadi"); exit(1)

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
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            locale="tr-TR"
        )
        await ctx.add_cookies(cookies)
        page = await ctx.new_page()

        # 1. Session gecerli mi kontrol et
        print("\n[1] Session dogrulaniyor...")
        resp = await page.request.get(
            "https://www.instagram.com/api/v1/users/web_profile_info/?username=instagram",
            headers={
                "X-IG-App-ID": "936619743392459",
                "Accept": "*/*",
                "Referer": "https://www.instagram.com/",
            }
        )
        print(f"Session kontrol status: {resp.status}")
        if resp.status == 200:
            print("✅ Instagram session GECERLI")
        else:
            print(f"❌ Session gecersiz (HTTP {resp.status})")
            await browser.close()
            exit(1)

        # 2. Hedef profili cek
        print(f"\n[2] Hedef profil cekiliyor: @{TARGET}")
        resp2 = await page.request.get(
            f"https://www.instagram.com/api/v1/users/web_profile_info/?username={TARGET}",
            headers={
                "X-IG-App-ID": "936619743392459",
                "Accept": "*/*",
                "Referer": f"https://www.instagram.com/{TARGET}/",
            }
        )
        print(f"Profil status: {resp2.status}")

        if resp2.status == 200:
            data = await resp2.json()
            user = data.get("data", {}).get("user", {})
            print(f"✅ Profil bulundu:")
            print(f"   Kullanici adi : @{user.get('username')}")
            print(f"   Tam ad        : {user.get('full_name')}")
            print(f"   Takipci       : {user.get('edge_followed_by', {}).get('count', '?')}")
            print(f"   Gonderi       : {user.get('edge_owner_to_timeline_media', {}).get('count', '?')}")

            # Son gonderi
            edges = user.get("edge_owner_to_timeline_media", {}).get("edges", [])
            if edges:
                node = edges[0]["node"]
                shortcode = node.get("shortcode", "")
                caption_edges = node.get("edge_media_to_caption", {}).get("edges", [])
                caption = caption_edges[0]["node"]["text"][:100] if caption_edges else "(aciklama yok)"
                print(f"\n   Son gonderi   : https://www.instagram.com/p/{shortcode}/")
                print(f"   Aciklama      : {caption}")
        else:
            print(f"❌ Profil cekilemedi (HTTP {resp2.status})")

        await browser.close()

asyncio.run(main())
