"""coment tam entegrasyon testi (dry_run)"""
import asyncio, json, os, re

TARGET = "okadardedik"
IG_UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
GEMINI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"


def parse_cookies(raw_str):
    """JSON cookie array'ini Playwright formatına çevirir."""
    cookies_raw = json.loads(raw_str)
    result = []
    for c in cookies_raw:
        ck = {
            "name": c["name"],
            "value": c["value"],
            "domain": c["domain"],
            "path": c.get("path", "/"),
            "secure": c.get("secure", False),
            "httpOnly": c.get("httpOnly", False),
            "sameSite": "None",
        }
        s = c.get("sameSite")
        if s == "lax": ck["sameSite"] = "Lax"
        elif s == "strict": ck["sameSite"] = "Strict"
        result.append(ck)
    return result


async def setup_instagram_session(pw, cookies):
    """
    Doğru sırayla Instagram oturumu kurar:
    1. Tarayıcı ve context oluştur
    2. Boş sayfayla instagram.com'a git (cookies yok)
    3. addCookies ile cookie'leri yükle
    4. Sayfayı yenile — artık giriş yapılmış olmalı
    """
    browser = await pw.chromium.launch(headless=True)
    ctx = await browser.new_context(
        user_agent=IG_UA,
        locale="tr-TR",
        viewport={"width": 390, "height": 844},
    )
    page = await ctx.new_page()

    # 1. Önce instagram.com'a git (cookie olmadan - domain kaydı için)
    print("instagram.com'a ilk ziyaret...")
    await page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=20000)
    await asyncio.sleep(1)

    # 2. Cookie'leri ekle (domain artık tanımlı)
    await ctx.add_cookies(cookies)
    print(f"Cookie yüklendi: {len(cookies)} adet")

    # 3. Reload — cookie'lerle giriş yapılmış sayfa gelmeli
    await page.reload(wait_until="networkidle", timeout=30000)
    await asyncio.sleep(3)

    url = page.url
    title = await page.title()
    print(f"Reload sonrası: {url}")
    print(f"Title: {title}")

    if "login" in url.lower():
        print("UYARI: Hala login sayfası. document.cookie ile manual set deneniyor...")
        # Raw cookie değerlerini JS ile set et
        raw_cookies = json.loads(os.environ.get("INSTAGRAM_SESSION_COOKIE", "[]"))
        sessionid = next((c["value"] for c in raw_cookies if c["name"] == "sessionid"), "")
        csrftoken = next((c["value"] for c in raw_cookies if c["name"] == "csrftoken"), "")
        ds_user_id = next((c["value"] for c in raw_cookies if c["name"] == "ds_user_id"), "")
        ig_did = next((c["value"] for c in raw_cookies if c["name"] == "ig_did"), "")

        await page.evaluate(f"""() => {{
            const opts = '; domain=.instagram.com; path=/; secure; samesite=None';
            document.cookie = 'sessionid={sessionid}' + opts;
            document.cookie = 'csrftoken={csrftoken}' + opts;
            document.cookie = 'ds_user_id={ds_user_id}' + opts;
            document.cookie = 'ig_did={ig_did}' + opts;
        }}""")
        await page.reload(wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        url = page.url
        print(f"Manuel cookie sonrası: {url}")

    return browser, ctx, page


async def dismiss_popups(page):
    for sel in [
        "button:has-text('Şimdi değil')",
        "button:has-text('Not Now')",
        "button:has-text('Şimdi Değil')",
        "[aria-label='Kapat']",
        "[aria-label='Close']",
        "div[role='dialog'] button:last-child",
        "._a9--._ap36._a9_1",  # Instagram "Not Now" button class
    ]:
        try:
            btn = await page.query_selector(sel)
            if btn and await btn.is_visible():
                await btn.click()
                await asyncio.sleep(0.8)
        except Exception:
            pass


async def find_post(page):
    """Profil sayfasından ilk içerik shortcode'unu bulur."""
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
    if result:
        return result[0]

    html = await page.content()
    for pat, ptype in [(r'href="/p/([A-Za-z0-9_-]{10,})/', 'post'),
                       (r'href="/reel/([A-Za-z0-9_-]{8,})/', 'reel')]:
        m = re.findall(pat, html)
        if m: return {"type": ptype, "code": m[0]}
    return None


async def get_caption(page, item):
    url = f"https://www.instagram.com/{'p' if item['type']=='post' else 'reel'}/{item['code']}/"
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(3)
    await dismiss_popups(page)
    return await page.evaluate("""
        () => {
            const og = document.querySelector('meta[property="og:description"]');
            if (og && og.content && og.content.length > 5) return og.content;
            const h1 = document.querySelector('h1');
            if (h1 && h1.textContent.trim().length > 5) return h1.textContent.trim();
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

        ig_cookies = parse_cookies(ig_str)
        ig_br, ig_ctx, ig_page = await setup_instagram_session(pw, ig_cookies)

        if "login" in ig_page.url.lower():
            print("HATA: Instagram cookie yüklenemedi")
            exit(1)

        # Profil sayfasına git
        print(f"\n@{TARGET} profiline gidiliyor...")
        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        print(f"URL   : {ig_page.url}")
        print(f"Title : {await ig_page.title()}")

        item = await find_post(ig_page)
        if not item:
            print("HATA: İçerik bulunamadı"); exit(1)

        code = item["code"]
        ptype = item["type"]
        link = f"https://www.instagram.com/{'p' if ptype=='post' else 'reel'}/{code}/"
        print(f"Tip  : {ptype} | Code: {code}")
        print(f"Link : {link}")

        caption = await get_caption(ig_page, item)
        print(f"Caption: {(caption or '(boş)')[:150]}")
        await ig_br.close()

        # ── ADIM 2: Gemini ──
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
