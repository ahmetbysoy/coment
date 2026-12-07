
import asyncio, json, os, base64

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
        print(f"URL: {page.url}")
        print(f"Title: {await page.title()}")

        # Sayfadaki tüm contenteditable/textarea elementleri bul
        inputs = await page.evaluate("""
            () => {
                const els = [];
                document.querySelectorAll('[contenteditable], textarea, input').forEach(el => {
                    els.push({
                        tag: el.tagName,
                        ce: el.contentEditable,
                        label: el.getAttribute('aria-label') || '',
                        cls: el.className.substring(0, 60),
                        placeholder: el.getAttribute('placeholder') || ''
                    });
                });
                return els;
            }
        """)
        print(f"Bulunan inputlar ({len(inputs)}):")
        for inp in inputs:
            print(f"  {inp}")

        # Input bul - önce aria-label ile dene (her dil için)
        box = None
        selectors = [
            "[contenteditable='true'].ql-editor",
            "[aria-label*='istem']",
            "[aria-label*='prompt']",
            "[aria-label*='Enter']",
            "[aria-label*='Gemini']",
            ".ql-editor",
            "[contenteditable='true']",
        ]
        for sel in selectors:
            try:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    print(f"Input bulundu: {sel}")
                    box = el
                    break
            except:
                pass

        if not box:
            print("Input bulunamadi!")
            sc = await page.screenshot()
            print(f"Screenshot (base64 ilk 100): {base64.b64encode(sc).decode()[:100]}")
            await browser.close()
            exit(1)

        await box.click()
        await asyncio.sleep(0.5)
        await page.keyboard.type("merhaba", delay=50)
        await asyncio.sleep(1)
        await page.keyboard.press("Enter")
        print("Mesaj gonderildi, cevap bekleniyor (12sn)...")
        await asyncio.sleep(12)

        response = await page.evaluate(
            "() => { const els = document.querySelectorAll('model-response'); return els.length ? els[els.length-1].innerText.trim() : null; }"
        )

        print("=" * 50)
        print("GEMINİ CEVABI:")
        print(response or "Cevap alinamadi")
        print("=" * 50)
        print(f"Sohbet URL: {page.url}")
        await browser.close()

asyncio.run(main())
