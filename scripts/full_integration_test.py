"""coment tam entegrasyon testi (dry_run)"""
import asyncio, json, os, re

TARGET = "okadardedik"
IG_UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
GEMINI_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"


def to_pw(raw):
    result = []
    for c in raw:
        ck = {"name": c["name"], "value": c["value"], "domain": c["domain"],
              "path": c.get("path","/"), "secure": c.get("secure",False),
              "httpOnly": c.get("httpOnly",False), "sameSite": "None"}
        s = c.get("sameSite")
        if s == "lax": ck["sameSite"] = "Lax"
        elif s == "strict": ck["sameSite"] = "Strict"
        result.append(ck)
    return result


async def load_instagram(pw, cookies):
    """Instagram context'i doğru sırayla kurar: önce blank, cookie ekle, sonra git."""
    browser = await pw.chromium.launch(headless=True)
    ctx = await browser.new_context(
        user_agent=IG_UA, locale="tr-TR",
        viewport={"width": 390, "height": 844},
        # Önceden bilinen origin ile cookie domain sorununu aş
        base_url="https://www.instagram.com"
    )

    # Önce boş bir about:blank sayfası aç
    page = await ctx.new_page()
    await page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(1)

    # Şimdi cookie'leri ekle (domain artık doğru context'te)
    await ctx.add_cookies(cookies)

    # localStorage/sessionStorage temizle (eski session kalıntısı olabilir)
    await page.evaluate("() => { try { localStorage.clear(); } catch(e) {} }")

    # Tekrar yükle - bu sefer cookie'lerle
    await page.reload(wait_until="networkidle", timeout=30000)
    await asyncio.sleep(3)

    return browser, ctx, page


async def find_shortcode_from_page(page):
    """Sayfadan shortcode'ları çeker — scroll ile lazy load tetikler."""
    # Scroll ile post'ları yükle
    for _ in range(6):
        await page.evaluate("window.scrollBy(0, 600)")
        await asyncio.sleep(1)

    # DOM'dan /p/ linkleri
    links = await page.evaluate("""
        () => {
            const seen = new Set(), posts = [];
            document.querySelectorAll('a[href*="/p/"]').forEach(a => {
                const m = a.href.match(/\\/p\\/([A-Za-z0-9_-]{10,})\\//);
                if (m && !seen.has(m[1])) { seen.add(m[1]); posts.push(m[1]); }
            });
            return posts;
        }
    """)

    if links:
        return links[0]

    # Sayfa HTML kaynağından regex
    html = await page.content()
    matches = re.findall(r'href="/p/([A-Za-z0-9_-]{10,})/', html)
    if matches:
        return matches[0]

    # script taglarından JSON içinde shortcode
    sc_match = re.findall(r'"shortcode":"([A-Za-z0-9_-]{10,})"', html)
    if sc_match:
        return sc_match[0]

    return None


async def get_caption(page, shortcode):
    await page.goto(f"https://www.instagram.com/p/{shortcode}/",
                   wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(3)
    return await page.evaluate("""
        () => {
            const og = document.querySelector('meta[property="og:description"]');
            if (og && og.content && og.content.length > 5) return og.content;
            for (const el of document.querySelectorAll('h1, article span, div[dir="auto"]')) {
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
    ig_str = os.environ.get("INSTAGRAM_SESSION_COOKIE","")
    gem_str = os.environ.get("GEMINI_SESSION_COOKIE","")
    if not ig_str or not gem_str:
        print("HATA: Cookie eksik"); exit(1)

    async with async_playwright() as pw:
        # ── ADIM 1: Instagram ──
        print("=" * 55)
        print(f"ADIM 1: @{TARGET} son gönderi")
        print("=" * 55)

        ig_cookies = to_pw(json.loads(ig_str))
        ig_br, ig_ctx, ig_page = await load_instagram(pw, ig_cookies)

        url = ig_page.url
        title = await ig_page.title()
        print(f"Ana sayfa URL  : {url}")
        print(f"Ana sayfa title: {title}")

        # Login sayfasına düştük mü?
        if "login" in url.lower() or "Login" in title:
            print("UYARI: Cookie yüklenmedi, login sayfasında. Alternatif deneniyor...")
            # document.cookie ile manuel set et
            sessionid = next((c["value"] for c in json.loads(ig_str) if c["name"] == "sessionid"), "")
            csrftoken = next((c["value"] for c in json.loads(ig_str) if c["name"] == "csrftoken"), "")
            await ig_page.evaluate(f"""
                () => {{
                    document.cookie = 'sessionid={sessionid}; domain=.instagram.com; path=/; secure; samesite=None';
                    document.cookie = 'csrftoken={csrftoken}; domain=.instagram.com; path=/; secure';
                }}
            """)
            await ig_page.reload(wait_until="networkidle", timeout=30000)
            await asyncio.sleep(3)
            url = ig_page.url
            print(f"Reload sonrası URL: {url}")

        # Profil sayfasına git
        print(f"\n@{TARGET} profiline gidiliyor...")
        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        print(f"Profil URL: {ig_page.url}")
        print(f"Title: {await ig_page.title()}")

        shortcode = await find_shortcode_from_page(ig_page)
        if not shortcode:
            print("HATA: Shortcode bulunamadı"); exit(1)

        print(f"Shortcode: {shortcode}")
        print(f"Link: https://www.instagram.com/p/{shortcode}/")

        caption = await get_caption(ig_page, shortcode)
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

        yorum = await gemini_yorum(gem_page, caption or "Yeni gönderi paylaştı")
        await gem_br.close()

        print("\n" + "=" * 55)
        print("SONUÇ:")
        print(f"  Hedef   : @{TARGET}")
        print(f"  Link    : https://www.instagram.com/p/{shortcode}/")
        print(f"  Caption : {(caption or '')[:100]}")
        print(f"  YORUM   : {yorum or 'üretilemedi'}")
        print(f"  DRY RUN : Yorum atılmadı")
        print("=" * 55)

asyncio.run(main())
