
import asyncio, json, os

async def main():
    from playwright.async_api import async_playwright

    cookie_str = os.environ.get("GEMINI_SESSION_COOKIE", "")
    if not cookie_str:
        print("HATA: GEMINI_SESSION_COOKIE bulunamadi"); exit(1)

    cookies_raw = json.loads(cookie_str)
    print(f"Cookie sayisi: {len(cookies_raw)}")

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

        print("Gemini aciliyor...")
        await page.goto("https://gemini.google.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(4)

        # Input bul
        box = None
        for sel in ["[contenteditable='true'].ql-editor", "[aria-label*='istem']", ".ql-editor", "[contenteditable='true']"]:
            el = await page.query_selector(sel)
            if el and await el.is_visible():
                box = el
                break

        if not box:
            print("HATA: Input bulunamadi"); exit(1)

        await box.click()
        await page.keyboard.type("merhaba", delay=50)
        await asyncio.sleep(1)
        await page.keyboard.press("Enter")
        print("Mesaj gonderildi, cevap bekleniyor...")

        # Cevap gelene kadar bekle (max 30 sn)
        for attempt in range(15):
            await asyncio.sleep(2)
            done = await page.evaluate("""
                () => {
                    // loading/spinner var mi kontrol et
                    const loading = document.querySelector('.loading-indicator, [aria-label*="loading"], .thinking');
                    if (loading) return false;
                    // en az bir model-response var mi
                    const els = document.querySelectorAll('model-response');
                    if (!els.length) return false;
                    const last = els[els.length - 1];
                    const text = last.innerText.trim();
                    return text.length > 10;
                }
            """)
            if done:
                print(f"Cevap {(attempt+1)*2} saniyede geldi")
                break

        # Cevabi cek - birden fazla selector dene
        response = await page.evaluate("""
            () => {
                // 1. model-response icindeki markdown/paragraf
                const responses = document.querySelectorAll('model-response');
                if (responses.length) {
                    const last = responses[responses.length - 1];
                    // .response-content, p, .markdown varsa onlari al
                    const content = last.querySelector('.response-content, .markdown, p');
                    if (content && content.innerText.trim().length > 5) {
                        return content.innerText.trim();
                    }
                    // yoksa direkt innerText
                    const text = last.innerText.trim();
                    if (text.length > 5) return text;
                }

                // 2. message-content
                const msgs = document.querySelectorAll('message-content');
                if (msgs.length) {
                    const last = msgs[msgs.length - 1];
                    return last.innerText.trim();
                }

                // 3. .response-container
                const containers = document.querySelectorAll('.response-container');
                if (containers.length) {
                    return containers[containers.length - 1].innerText.trim();
                }

                return null;
            }
        """)

        print("=" * 50)
        print("GEMINİ CEVABI:")
        print(response or "Cevap alinamadi")
        print("=" * 50)
        print(f"Sohbet URL: {page.url}")
        await browser.close()

asyncio.run(main())
