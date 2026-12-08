"""
coment tam entegrasyon testi — PUBLISHING ENABLED.
1. Instagram @okadardedik son içerik → çek
2. Gemini → Türkçe yorum üret
3. Instagram GraphQL mutation → yorumu at
4. Sonucu logla
"""
import asyncio, json, os, re
from urllib.parse import urlencode

TARGET = "okadardedik"
IG_UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
GEMINI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
IG_APP_ID = "1217981644879628"
ASBD_ID = "359341"
COMMENT_DOC_ID = "29086430320952860"


def parse_cookies(raw_str):
    cookies_raw = json.loads(raw_str)
    result = []
    for c in cookies_raw:
        ck = {"name": c["name"], "value": c["value"], "domain": c["domain"],
              "path": c.get("path", "/"), "secure": c.get("secure", False),
              "httpOnly": c.get("httpOnly", False), "sameSite": "None"}
        s = c.get("sameSite")
        if s == "lax": ck["sameSite"] = "Lax"
        elif s == "strict": ck["sameSite"] = "Strict"
        result.append(ck)
    return result


async def setup_instagram(pw, cookies):
    browser = await pw.chromium.launch(headless=True)
    ctx = await browser.new_context(
        user_agent=IG_UA, locale="tr-TR",
        viewport={"width": 390, "height": 844}
    )
    page = await ctx.new_page()
    await page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=20000)
    await asyncio.sleep(1)
    await ctx.add_cookies(cookies)
    await page.reload(wait_until="networkidle", timeout=30000)
    await asyncio.sleep(3)
    return browser, ctx, page


async def dismiss_popups(page):
    for sel in ["button:has-text('Şimdi değil')", "button:has-text('Not Now')",
                "[aria-label='Kapat']", "[aria-label='Close']",
                "div[role='dialog'] button:last-child"]:
        try:
            btn = await page.query_selector(sel)
            if btn and await btn.is_visible():
                await btn.click()
                await asyncio.sleep(0.8)
        except Exception:
            pass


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
            const ds_user = document.cookie.split(';')
                .map(c => c.trim()).find(c => c.startsWith('ds_user_id='));
            return {
                fb_dtsg, lsd,
                csrftoken: csrf ? csrf.split('=')[1] : null,
                ds_user_id: ds_user ? ds_user.split('=')[1] : null
            };
        }
    """)


async def find_post(page):
    await dismiss_popups(page)
    for _ in range(8):
        await page.evaluate("window.scrollBy(0, 400)")
        await asyncio.sleep(0.6)

    result = await page.evaluate("""
        () => {
            const seen = new Set(), posts = [];
            [['a[href*="/p/"]', /\\/p\\/([A-Za-z0-9_-]{10,})\\//, 'post'],
             ['a[href*="/reel/"]', /\\/reel\\/([A-Za-z0-9_-]{8,})\\//, 'reel']]
            .forEach(([sel, re, type]) => {
                document.querySelectorAll(sel).forEach(a => {
                    const m = a.href.match(re);
                    if (m && !seen.has(m[1])) { seen.add(m[1]); posts.push({type, code: m[1]}); }
                });
            });
            return posts;
        }
    """)
    if result: return result[0]

    html = await page.content()
    for pat, ptype in [(r'href="/p/([A-Za-z0-9_-]{10,})/', 'post'),
                       (r'href="/reel/([A-Za-z0-9_-]{8,})/', 'reel')]:
        m = re.findall(pat, html)
        if m: return {"type": ptype, "code": m[0]}
    return None


async def get_media_id(page, item):
    """Gönderi sayfasına git, media_id'yi al ve caption'ı çek."""
    url = f"https://www.instagram.com/{'p' if item['type']=='post' else 'reel'}/{item['code']}/"
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(3)
    await dismiss_popups(page)

    # media_id ve caption sayfadan
    data = await page.evaluate("""
        () => {
            let media_id = null, caption = '';
            // script taglarında media_id ara
            for (const s of document.querySelectorAll('script')) {
                const t = s.textContent || '';
                const m1 = t.match(/"media_id":"(\\d+)"/);
                const m2 = t.match(/"id":"(\\d{10,})"/);
                if (m1) { media_id = m1[1]; }
                else if (m2 && !media_id) { media_id = m2[1]; }
                if (media_id) break;
            }
            // caption
            const og = document.querySelector('meta[property="og:description"]');
            if (og && og.content) caption = og.content;
            if (!caption) {
                const h1 = document.querySelector('h1');
                if (h1) caption = h1.textContent.trim();
            }
            return {media_id, caption};
        }
    """)
    return data.get("media_id"), data.get("caption", "")


async def post_comment_graphql(page, media_id, comment_text, tokens):
    """HAR'dan öğrenilen GraphQL mutation ile yorum atar."""
    variables = {
        "data": {
            "comment_text": comment_text,
            "media_id": media_id,
        },
        "root_connections": [
            f"client:POLARIS_{media_id}:__PolarisPostComments__comments_connection_co"
        ],
    }

    body = urlencode({
        "av": tokens.get("ds_user_id") or "0",
        "__user": "0",
        "__a": "1",
        "fb_dtsg": tokens.get("fb_dtsg") or "",
        "lsd": tokens.get("lsd") or "",
        "variables": json.dumps(variables),
        "doc_id": COMMENT_DOC_ID,
    })

    result = await page.evaluate("""
        ({url, body, headers}) => new Promise((resolve) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', url, true);
            Object.entries(headers).forEach(([k,v]) => xhr.setRequestHeader(k, v));
            xhr.withCredentials = true;
            xhr.onload = () => resolve({status: xhr.status, text: xhr.responseText});
            xhr.onerror = () => resolve({status: 0, text: '', error: 'XHR error'});
            xhr.send(body);
        })
    """, {
        "url": "https://www.instagram.com/api/graphql",
        "body": body,
        "headers": {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "*/*",
            "X-IG-App-ID": IG_APP_ID,
            "X-ASBD-ID": ASBD_ID,
            "X-CSRFToken": tokens.get("csrftoken") or "",
            "X-FB-LSD": tokens.get("lsd") or "",
            "X-FB-Friendly-Name": "PolarisPostCommentInputRevampedMutation",
            "Referer": f"https://www.instagram.com/p/{media_id}/",
            "Origin": "https://www.instagram.com",
        }
    })
    return result


async def gemini_yorum(gem_page, caption):
    box = None
    for sel in ["[contenteditable='true'].ql-editor", ".ql-editor", "[contenteditable='true']"]:
        el = await gem_page.query_selector(sel)
        if el and await el.is_visible(): box = el; break
    if not box: return None

    prompt = f'Instagram gönderisi için kısa Türkçe yorum yaz (20-150 karakter, max 1 emoji, sadece yorumu): "{caption[:200]}"'
    await box.click()
    await gem_page.keyboard.press("Control+a")
    await gem_page.keyboard.press("Delete")
    await asyncio.sleep(0.3)
    await gem_page.keyboard.type(prompt, delay=20)
    await asyncio.sleep(0.5)
    await gem_page.keyboard.press("Enter")

    for _ in range(15):
        await asyncio.sleep(2)
        done = await gem_page.evaluate("""
            () => {
                const els = document.querySelectorAll('model-response');
                if (!els.length) return false;
                return els[els.length-1].innerText.trim().length > 10;
            }
        """)
        if done: break

    return await gem_page.evaluate("""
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

    async with async_playwright() as pw:
        # ── ADIM 1: Instagram - içerik bul ──
        print("=" * 55)
        print(f"ADIM 1: @{TARGET} son içerik")
        print("=" * 55)

        ig_cookies = parse_cookies(ig_str)
        ig_br, ig_ctx, ig_page = await setup_instagram(pw, ig_cookies)

        if "login" in ig_page.url.lower():
            print("HATA: Instagram cookie yüklenemedi"); exit(1)

        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        print(f"Profil: {await ig_page.title()}")

        item = await find_post(ig_page)
        if not item:
            print("HATA: İçerik bulunamadı"); exit(1)

        code = item["code"]
        ptype = item["type"]
        link = f"https://www.instagram.com/{'p' if ptype=='post' else 'reel'}/{code}/"
        print(f"İçerik: {ptype} | {link}")

        # Gönderi sayfasına git, media_id ve caption al
        media_id, caption = await get_media_id(ig_page, item)
        print(f"media_id: {media_id or 'bulunamadı'}")
        print(f"Caption : {(caption or '(boş)')[:100]}")

        # Tokenları güncelle (gönderi sayfasındayken)
        tokens = await get_tokens(ig_page)
        print(f"Tokenlar: fb_dtsg={'OK' if tokens.get('fb_dtsg') else 'YOK'}, "
              f"lsd={'OK' if tokens.get('lsd') else 'YOK'}, "
              f"csrf={'OK' if tokens.get('csrftoken') else 'YOK'}")

        await ig_br.close()

        # ── ADIM 2: Gemini - yorum üret ──
        print("\n" + "=" * 55)
        print("ADIM 2: Gemini yorum üretimi")
        print("=" * 55)

        gem_br = await pw.chromium.launch(headless=True)
        gem_ctx = await gem_br.new_context(user_agent=GEMINI_UA, locale="tr-TR")
        await gem_ctx.add_cookies(parse_cookies(gem_str))
        gem_page = await gem_br.new_page()
        await gem_page.goto("https://gemini.google.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        yorum = await gemini_yorum(gem_page, caption or "Yeni içerik paylaştı")
        await gem_br.close()

        if not yorum:
            print("HATA: Yorum üretilemedi"); exit(1)

        print(f"Üretilen yorum: {yorum}")

        # ── ADIM 3: Instagram - yorumu at ──
        print("\n" + "=" * 55)
        print("ADIM 3: Yorum gönderiliyor")
        print("=" * 55)

        if not media_id:
            print("UYARI: media_id bulunamadı, shortcode ile deneniyor...")
            media_id = code  # fallback

        # Yorum için yeni oturum aç (taze tokenlar için)
        ig_br2, ig_ctx2, ig_page2 = await setup_instagram(pw, parse_cookies(ig_str))

        # Gönderi sayfasına git (fb_dtsg ve lsd güncel olsun)
        await ig_page2.goto(link, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)
        await dismiss_popups(ig_page2)

        tokens2 = await get_tokens(ig_page2)

        # media_id sayısal değil ise sayfadan tekrar çek
        if not media_id or not media_id.isdigit():
            media_id_data = await ig_page2.evaluate("""
                () => {
                    for (const s of document.querySelectorAll('script')) {
                        const t = s.textContent || '';
                        const m = t.match(/"media_id":"(\\d+)"/) || t.match(/"pk":"(\\d{10,})"/);
                        if (m) return m[1];
                    }
                    return null;
                }
            """)
            if media_id_data:
                media_id = media_id_data
                print(f"media_id güncellendi: {media_id}")

        print(f"Yorum atılıyor: '{yorum}'")
        print(f"media_id: {media_id}")

        result = await post_comment_graphql(ig_page2, media_id, yorum, tokens2)
        print(f"GraphQL status: {result['status']}")

        if result['status'] == 200:
            # Cevabı parse et
            try:
                resp_data = json.loads(result['text'])
                # feedback_id veya comment id var mı?
                resp_str = json.dumps(resp_data)
                if '"feedback_id"' in resp_str or '"id"' in resp_str:
                    print("✅ YORUM BAŞARIYLA ATILDI!")
                else:
                    print(f"✅ HTTP 200 ama yanıt beklenmedik: {result['text'][:200]}")
            except:
                print(f"✅ HTTP 200: {result['text'][:200]}")
        elif result['status'] == 429:
            print("❌ Rate limit (429) — bekle ve tekrar dene")
        elif result['status'] in (401, 403):
            print(f"❌ Yetki hatası ({result['status']}) — cookie geçersiz")
        else:
            print(f"❌ Hata {result['status']}: {result['text'][:300]}")

        await ig_br2.close()

        print("\n" + "=" * 55)
        print("ÖZET:")
        print(f"  Hedef  : @{TARGET}")
        print(f"  Link   : {link}")
        print(f"  Yorum  : {yorum}")
        print(f"  Sonuç  : HTTP {result['status']}")
        print("=" * 55)

asyncio.run(main())
