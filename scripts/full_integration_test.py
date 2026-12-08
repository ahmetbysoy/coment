"""coment tam entegrasyon testi (dry_run)"""
import asyncio, json, os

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


async def find_shortcode(page, username):
    """Scroll yaparak gönderi shortcode'unu bulur."""
    # Birkaç kez scroll yap - lazy load tetikle
    for _ in range(5):
        await page.evaluate("window.scrollBy(0, 500)")
        await asyncio.sleep(1)

    # DOM'daki tüm /p/ linklerini tara
    result = await page.evaluate("""
        () => {
            const seen = new Set();
            const posts = [];
            document.querySelectorAll('a[href*="/p/"]').forEach(a => {
                const m = a.href.match(/\\/p\\/([A-Za-z0-9_-]+)\\//);
                if (m && !seen.has(m[1])) {
                    seen.add(m[1]);
                    const img = a.querySelector('img');
                    posts.push({
                        shortcode: m[1],
                        alt: img ? img.alt : ''
                    });
                }
            });

            // window.__initialData veya script taglarından shortcode çek
            if (!posts.length) {
                for (const script of document.querySelectorAll('script')) {
                    const t = script.textContent || '';
                    const matches = t.matchAll(/"shortcode":"([A-Za-z0-9_-]{10,})"/g);
                    for (const m of matches) {
                        if (!seen.has(m[1])) {
                            seen.add(m[1]);
                            posts.push({shortcode: m[1], alt: ''});
                        }
                    }
                    if (posts.length >= 3) break;
                }
            }
            return posts;
        }
    """)

    # Sayfa kaynağını da tara
    if not result:
        html = await page.content()
        import re
        matches = re.findall(r'href="/p/([A-Za-z0-9_-]{10,})/', html)
        seen = set()
        for m in matches:
            if m not in seen:
                seen.add(m)
                result.append({"shortcode": m, "alt": ""})

    print(f"Bulunan gönderiler: {[r['shortcode'] for r in result[:5]]}")
    return result[0] if result else None


async def get_caption(page, shortcode):
    """Gönderi sayfasından caption çeker."""
    await page.goto(f"https://www.instagram.com/p/{shortcode}/",
                   wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(3)

    return await page.evaluate("""
        () => {
            // 1. og:description
            const og = document.querySelector('meta[property="og:description"]');
            if (og && og.content && og.content.length > 5) return og.content;
            // 2. h1
            const h1 = document.querySelector('h1');
            if (h1 && h1.textContent.trim()) return h1.textContent.trim();
            // 3. article span'lar
            for (const el of document.querySelectorAll('article span, div[dir="auto"]')) {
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
        if el and await el.is_visible():
            box = el; break
    if not box:
        return None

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
        # ── Instagram ──
        print("=" * 55)
        print(f"ADIM 1: @{TARGET} son gönderi")
        print("=" * 55)

        ig_br = await pw.chromium.launch(headless=True)
        ig_ctx = await ig_br.new_context(user_agent=IG_UA, locale="tr-TR",
                                          viewport={"width": 390, "height": 844})
        await ig_ctx.add_cookies(to_pw(json.loads(ig_str)))
        ig_page = await ig_br.new_page()

        print(f"Profil sayfasına gidiliyor...")
        await ig_page.goto(f"https://www.instagram.com/{TARGET}/",
                           wait_until="networkidle", timeout=30000)
        await asyncio.sleep(4)
        print(f"URL: {ig_page.url} | Title: {await ig_page.title()}")

        # Gönderi bul
        post = await find_shortcode(ig_page, TARGET)
        if not post:
            print("HATA: Gönderi bulunamadı"); exit(1)

        shortcode = post["shortcode"]
        print(f"Shortcode: {shortcode}")
        print(f"Link: https://www.instagram.com/p/{shortcode}/")

        # Caption çek
        caption = await get_caption(ig_page, shortcode)
        print(f"Caption: {caption[:150] or '(boş)'}")
        await ig_br.close()

        # ── Gemini ──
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
