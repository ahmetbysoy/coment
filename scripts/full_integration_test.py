"""
coment tam entegrasyon testi (dry_run):
- Instagram @okadardedik son gönderi → Gemini yorum üret → logla
"""
import asyncio, json, os

TARGET = "okadardedik"
IG_APP_ID = "1217981644879628"
ASBD_ID = "359341"
IG_UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
GEMINI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"


async def xhr_post(page, url, body_str, extra_headers=None):
    """XMLHttpRequest ile POST atar — fetch'in body sorununu aşar."""
    return await page.evaluate("""
        ({url, body, extraHeaders}) => new Promise((resolve) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', url, true);
            xhr.setRequestHeader('Accept', '*/*');
            xhr.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
            xhr.setRequestHeader('Accept-Language', 'tr-TR,tr;q=0.9');
            if (extraHeaders) {
                for (const [k,v] of Object.entries(extraHeaders)) {
                    xhr.setRequestHeader(k, v);
                }
            }
            xhr.withCredentials = true;
            xhr.onload = () => resolve({status: xhr.status, text: xhr.responseText});
            xhr.onerror = () => resolve({status: 0, text: '', error: 'XHR error'});
            xhr.send(body);
        })
    """, {"url": url, "body": body_str, "extraHeaders": extra_headers or {}})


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


async def get_latest_post(page, username):
    """Profil sayfasından son gönderiyi çeker."""
    # Profil sayfasındaki ilk /p/ linkini bul
    post_data = await page.evaluate("""
        () => {
            // Profil grid'indeki linkleri tara
            const links = Array.from(document.querySelectorAll('a[href*="/p/"]'));
            for (const link of links) {
                const m = link.href.match(/\\/p\\/([A-Za-z0-9_-]+)\\//);
                if (m) {
                    // aria-label veya yakın img'den caption ipucu al
                    const label = link.getAttribute('aria-label') || '';
                    const img = link.querySelector('img');
                    const alt = img ? img.alt : '';
                    return {shortcode: m[1], hint: label || alt};
                }
            }
            // window.__additionalData veya shared_data'dan dene
            for (const script of document.querySelectorAll('script[type="application/json"]')) {
                try {
                    const d = JSON.parse(script.textContent);
                    const str = JSON.stringify(d);
                    const m = str.match(/"shortcode":"([A-Za-z0-9_-]{10,})"/);
                    if (m) return {shortcode: m[1], hint: ''};
                } catch(e) {}
            }
            return null;
        }
    """)
    return post_data


async def get_post_caption(page, shortcode):
    """Gönderi sayfasından caption'ı çeker."""
    await page.goto(f"https://www.instagram.com/p/{shortcode}/",
                   wait_until="networkidle", timeout=30000)
    await asyncio.sleep(2)

    return await page.evaluate("""
        () => {
            // og:description meta'dan
            const og = document.querySelector('meta[property="og:description"]');
            if (og && og.content) return og.content;

            // h1 veya article içindeki span
            const spans = document.querySelectorAll('h1, article span');
            for (const s of spans) {
                if (s.textContent && s.textContent.length > 20) return s.textContent.trim();
            }
            return '';
        }
    """)


async def gemini_yorum_uret(gemini_page, caption):
    """Gemini'ye caption vererek yorum ürettirir."""
    # Input bul
    box = None
    for sel in ["[contenteditable='true'].ql-editor", ".ql-editor", "[contenteditable='true']"]:
        el = await gemini_page.query_selector(sel)
        if el and await el.is_visible():
            box = el; break
    if not box:
        return None

    prompt = f'Instagram gönderisi için kısa, doğal Türkçe yorum yaz (20-150 karakter, max 1 emoji, sadece yorumu yaz): "{caption[:200]}"'

    await box.click()
    await gemini_page.keyboard.press("Control+a")
    await gemini_page.keyboard.press("Delete")
    await asyncio.sleep(0.3)
    await gemini_page.keyboard.type(prompt, delay=20)
    await asyncio.sleep(0.5)
    await gemini_page.keyboard.press("Enter")

    for _ in range(15):
        await asyncio.sleep(2)
        done = await gemini_page.evaluate("""
            () => {
                const els = document.querySelectorAll('model-response');
                if (!els.length) return false;
                return els[els.length-1].innerText.trim().length > 10;
            }
        """)
        if done: break

    return await gemini_page.evaluate("""
        () => {
            const els = document.querySelectorAll('model-response');
            if (!els.length) return null;
            const last = els[els.length-1];
            const p = last.querySelector('p');
            if (p && p.innerText.trim().length > 5) return p.innerText.trim();
            return last.innerText.trim().split('\\n')[0];
        }
    """)


async def main():
    from playwright.async_api import async_playwright

    ig_str = os.environ.get("INSTAGRAM_SESSION_COOKIE", "")
    gem_str = os.environ.get("GEMINI_SESSION_COOKIE", "")
    if not ig_str or not gem_str:
        print("HATA: Cookie eksik"); exit(1)

    def to_pw(raw):
        result = []
        for c in raw:
            ck = {"name": c["name"], "value": c["value"], "domain": c["domain"],
                  "path": c.get("path","/"), "secure": c.get("secure",False),
                  "httpOnly": c.get("httpOnly",False), "sameSite": "None"}
            sam = c.get("sameSite")
            if sam == "lax": ck["sameSite"] = "Lax"
            elif sam == "strict": ck["sameSite"] = "Strict"
            result.append(ck)
        return result

    ig_cookies = to_pw(json.loads(ig_str))
    gem_cookies = to_pw(json.loads(gem_str))

    async with async_playwright() as pw:
        # ── Instagram ──
        print("=" * 55)
        print(f"ADIM 1: @{TARGET} son gönderi")
        print("=" * 55)

        ig_br = await pw.chromium.launch(headless=True)
        ig_ctx = await ig_br.new_context(user_agent=IG_UA, locale="tr-TR",
                                          viewport={"width": 390, "height": 844})
        await ig_ctx.add_cookies(ig_cookies)
        ig_page = await ig_ctx.new_page()

        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        print(f"Profil yüklendi: {ig_page.url}")

        post_ref = await get_latest_post(ig_page, TARGET)
        if not post_ref:
            print("HATA: Profil sayfasında gönderi bulunamadı"); exit(1)

        shortcode = post_ref["shortcode"]
        print(f"Son gönderi shortcode: {shortcode}")
        print(f"Link: https://www.instagram.com/p/{shortcode}/")

        caption = await get_post_caption(ig_page, shortcode)
        print(f"Caption: {caption[:150]}")

        await ig_br.close()

        # ── Gemini ──
        print("\n" + "=" * 55)
        print("ADIM 2: Gemini yorum üretimi")
        print("=" * 55)

        gem_br = await pw.chromium.launch(headless=True)
        gem_ctx = await gem_br.new_context(user_agent=GEMINI_UA, locale="tr-TR")
        await gem_ctx.add_cookies(gem_cookies)
        gem_page = await gem_br.new_page()

        await gem_page.goto("https://gemini.google.com/",
                            wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        yorum = await gemini_yorum_uret(gem_page, caption or "Yeni gönderi")
        await gem_br.close()

        print("\n" + "=" * 55)
        print("SONUÇ:")
        print(f"  Hedef   : @{TARGET}")
        print(f"  Gönderi : https://www.instagram.com/p/{shortcode}/")
        print(f"  Caption : {(caption or '')[:100]}")
        print(f"  YORUM   : {yorum or 'üretilemedi'}")
        print(f"  DRY RUN : Yorum henüz atılmadı")
        print("=" * 55)

asyncio.run(main())
