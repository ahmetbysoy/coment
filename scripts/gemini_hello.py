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
        await asyncio.sleep(3)

        box = await page.wait_for_selector("[aria-label='Gemini icin bir istem girin']", timeout=15000)
        await box.click()
        await page.keyboard.type("merhaba", delay=50)
        await asyncio.sleep(1)
        await page.keyboard.press("Enter")

        print("Cevap bekleniyor...")
        await asyncio.sleep(12)

        response = await page.evaluate(
            "() => { const els = document.querySelectorAll('model-response'); return els.length ? els[els.length-1].innerText.trim() : null; }"
        )
        print("=" * 50)
        print("GEMINİ CEVABI:")
        print(response or "Cevap alinamadi")
        print("=" * 50)
        print(f"URL: {page.url}")
        await browser.close()

asyncio.run(main())
