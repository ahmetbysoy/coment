"""coment tam entegrasyon testi (dry_run)"""
import asyncio, json, os, re

TARGET = "okadardedik"
IG_UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
GEMINI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"


def to_pw(raw):
    result = []
    for c in raw:
        ck = {"name": c["name"], "value": c["value"], "domain": c["domain"],
              "path": c.get("path", "/"), "secure": c.get("secure", False),
              "httpOnly": c.get("httpOnly", False), "sameSite": "None"}
        s = c.get("sameSite")
        if s == "lax": ck["sameSite"] = "Lax"
        elif s == "strict": ck["sameSite"] = "Strict"
        result.append(ck)
    return result


async def dismiss_popups(page):
    """Çıkan popup ve diyalogları kapat."""
    # "Şimdi değil" veya "Not Now" / "Şimdi değil" butonları
    for selector in [
        "button:has-text('Şimdi değil')",
        "button:has-text('Not Now')",
        "button:has-text('Şimdi Değil')",
        "[aria-label='Kapat']",
        "[aria-label='Close']",
        "div[role='dialog'] button:last-child",
    ]:
        try:
            btn = await page.query_selector(selector)
            if btn and await btn.is_visible():
                await btn.click()
                print(f"Popup kapatıldı: {selector}")
                await asyncio.sleep(1)
        except Exception:
            pass


async def find_post_shortcode(page):
    """Profil sayfasından /p/ veya /reel/ shortcode'unu bulur."""
    # Önce popup kapat
    await dismiss_popups(page)
    await asyncio.sleep(1)

    # Scroll ile lazy-load tetikle
    for _ in range(8):
        await page.evaluate("window.scrollBy(0, 400)")
        await asyncio.sleep(0.8)

    # DOM'dan link tara - /p/ ve /reel/ her ikisini de kontrol et
    result = await page.evaluate("""
        () => {
            const seen = new Set(), posts = [];
            // /p/ linkleri
            document.querySelectorAll('a[href*="/p/"]').forEach(a => {
                const m = a.href.match(/\\/p\\/([A-Za-z0-9_-]{10,})\\//);
                if (m && !seen.has(m[1])) { seen.add(m[1]); posts.push({type:'post', code: m[1]}); }
            });
            // /reel/ linkleri
            document.querySelectorAll('a[href*="/reel/"]').forEach(a => {
                const m = a.href.match(/\\/reel\\/([A-Za-z0-9_-]{8,})\\//);
                if (m && !seen.has(m[1])) { seen.add(m[1]); posts.push({type:'reel', code: m[1]}); }
            });
            return posts;
        }
    """)

    if result:
        print(f"Bulunan içerikler: {[(r['type'], r['code']) for r in result[:5]]}")
        return result[0]  # {type, code}

    # Sayfa HTML'inden regex
    html = await page.content()
    for pattern, ptype in [(r'href="/p/([A-Za-z0-9_-]{10,})/', 'post'),
                           (r'href="/reel/([A-Za-z0-9_-]{8,})/', 'reel')]:
        matches = re.findall(pattern, html)
        if matches:
            print(f"HTML'den bulundu ({ptype}): {matches[0]}")
            return {"type": ptype, "code": matches[0]}

    return None


async def get_caption(page, item):
    """Gönderi/reel sayfasından caption çeker."""
    ptype = item["type"]
    code = item["code"]
    url = f"https://www.instagram.com/p/{code}/" if ptype == "post" else f"https://www.instagram.com/reel/{code}/"

    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(3)
    await dismiss_popups(page)

    return await page.evaluate("""
        () => {
            // og:description — en güvenilir
            const og = document.querySelector('meta[property="og:description"]');
            if (og && og.content && og.content.length > 5) return og.content;
            // h1
            const h1 = document.querySelector('h1');
            if (h1 && h1.textContent.trim().length > 5) return h1.textContent.trim();
            // div[dir=auto] içindeki metin blokları
            for (const el of document.querySelectorAll('div[dir="auto"], span[dir="auto"]')) {
                const t = el.textContent.trim();
                if (t.length > 20 && t.length < 500) return t;
            }
            return '';
        }
    """)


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
        # ── ADIM 1: Instagram ──
        print("=" * 55)
        print(f"ADIM 1: @{TARGET} son içerik")
        print("=" * 55)

        ig_br = await pw.chromium.launch(headless=True)
        ig_ctx = await ig_br.new_context(
            user_agent=IG_UA, locale="tr-TR",
            viewport={"width": 390, "height": 844}
        )
        await ig_ctx.add_cookies(to_pw(json.loads(ig_str)))
        ig_page = await ig_br.new_page()

        # Ana sayfaya git
        await ig_page.goto("https://www.instagram.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(2)
        await dismiss_popups(ig_page)

        # Profil sayfasına git
        print(f"@{TARGET} profiline gidiliyor...")
        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        await dismiss_popups(ig_page)

        print(f"URL   : {ig_page.url}")
        print(f"Title : {await ig_page.title()}")

        item = await find_post_shortcode(ig_page)
        if not item:
            print("HATA: İçerik bulunamadı"); exit(1)

        code = item["code"]
        ptype = item["type"]
        link = f"https://www.instagram.com/p/{code}/" if ptype == "post" else f"https://www.instagram.com/reel/{code}/"
        print(f"İçerik tipi: {ptype}")
        print(f"Link: {link}")

        caption = await get_caption(ig_page, item)
        print(f"Caption: {(caption or '(boş)')[:150]}")
        await ig_br.close()

        # ── ADIM 2: Gemini ──
        print("\n" + "=" * 55)
        print("ADIM 2: Gemini yorum üretimi")
        print("=" * 55)

        gem_br = await pw.chromium.launch(headless=True)
        gem_ctx = await gem_br.new_context(user_agent=GEMINI_UA, locale="tr-TR")
        await gem_ctx.add_cookies(to_pw(json.loads(gem_str)))
        gem_page = await gem_br.new_page()
        await gem_page.goto("https://gemini.google.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        yorum = await gemini_yorum(gem_page, caption or "Yeni içerik paylaştı")
        await gem_br.close()

        print("\n" + "=" * 55)
        print("SONUÇ:")
        print(f"  Hedef   : @{TARGET}")
        print(f"  Tip     : {ptype}")
        print(f"  Link    : {link}")
        print(f"  Caption : {(caption or '')[:100]}")
        print(f"  YORUM   : {yorum or 'üretilemedi'}")
        print(f"  DRY RUN : Yorum henüz atılmadı")
        print("=" * 55)

asyncio.run(main())
