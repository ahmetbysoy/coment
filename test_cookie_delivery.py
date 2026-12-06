"""Çerez teslimat teşhisi.

Instagram'a document.cookie ile sessionid çerezi set eder,
sonra API isteği atıp gerçek yanıtı ve çerez durumunu raporlar.
CI'de çalıştırılmak üzere yazıldı.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from typing import Any

from playwright.async_api import async_playwright


SECRET_NAME = "INSTAGRAM_SESSION_COOKIE"


async def diagnose() -> dict[str, Any]:
    """Çerez teslimatını adım adım test eder."""
    report: dict[str, Any] = {
        "cookie_present": False,
        "cookie_length": 0,
        "page_load_status": None,
        "cookie_after_set": None,
        "api_status": None,
        "api_body_preview": None,
        "api_headers": None,
        "error": None,
    }

    import os

    raw_cookie = os.environ.get(SECRET_NAME)
    if not raw_cookie:
        report["error"] = f"{SECRET_NAME} ortam değişkeni tanımlı değil"
        return report

    # sessionid değerini çıkar
    value = raw_cookie.strip()
    if "sessionid=" in value.lower():
        idx = value.lower().index("sessionid=")
        value = value[idx + len("sessionid="):]
    for sep in [";", ","]:
        if sep in value:
            value = value.split(sep, 1)[0]
    value = value.strip().strip('"')

    report["cookie_present"] = True
    report["cookie_length"] = len(value)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="tr-TR",
        )
        page = await context.new_page()

        # 1. Instagram ana sayfaya git
        try:
            resp = await page.goto(
                "https://www.instagram.com",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            report["page_load_status"] = resp.status if resp else None
        except Exception as exc:
            report["error"] = f"page.goto hatası: {type(exc).__name__}: {str(exc)[:200]}"
            await browser.close()
            return report

        # 2. sessionid çerezi set et
        try:
            await page.evaluate(
                "(sid) => { document.cookie = 'sessionid=' + sid + '; domain=.instagram.com; path=/; secure; samesite=Lax'; return document.cookie; }",
                value,
            )
        except Exception as exc:
            report["error"] = f"document.cookie set hatası: {type(exc).__name__}: {str(exc)[:200]}"
            await browser.close()
            return report

        # 3. Çerezin gerçekten set olup olmadığını kontrol et
        cookies_on_page = await page.evaluate("() => document.cookie")
        report["cookie_after_set"] = cookies_on_page[:200] if cookies_on_page else ""

        # 4. API isteği at (sayfa üzerinden fetch, credentials include)
        api_result = await page.evaluate(
            """async (url) => {
                try {
                    const resp = await fetch(url, {
                        method: 'GET',
                        credentials: 'include',
                        redirect: 'manual',
                        headers: {
                            'Accept': '*/*',
                            'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
                            'Referer': 'https://www.instagram.com/',
                            'X-IG-App-ID': '936619743392459',
                            'X-Requested-With': 'XMLHttpRequest',
                            'Origin': 'https://www.instagram.com',
                        },
                    });
                    const text = await resp.text();
                    const headers = {};
                    resp.headers.forEach((v, k) => { headers[k] = v; });
                    return { ok: true, status: resp.status, text: text.substring(0, 2000), headers: headers, url: resp.url };
                } catch (e) {
                    return { ok: false, error: String(e) };
                }
            }""",
            "https://www.instagram.com/api/v1/users/web_profile_info/?username=instagram",
        )

        if api_result.get("ok"):
            report["api_status"] = api_result["status"]
            report["api_body_preview"] = api_result.get("text", "")[:500]
            report["api_headers"] = api_result.get("headers", {})
        else:
            report["api_status"] = None
            report["error"] = f"API fetch hatası: {api_result.get('error', 'bilinmeyen')}"

        await browser.close()

    return report


if __name__ == "__main__":
    print("=== Çerez Teslimat Teşhisi ===")
    print(f"Zaman: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    r = asyncio.run(diagnose())

    for key, val in r.items():
        print(f"{key}: {val}")

    print()
    if r["error"]:
        print("SONUÇ: HATA —", r["error"])
        sys.exit(1)
    elif r["api_status"] == 200:
        print("SONUÇ: Çerez teslimatı çalışıyor, API 200 döndü.")
        sys.exit(0)
    elif r["api_status"] in (401, 403):
        print("SONUÇ: Çerez geçersiz (401/403) — sessionid süresi dolmuş olabilir.")
        sys.exit(1)
    elif r["api_status"] == 429:
        print("SONUÇ: Rate limit (429) — çerez gönderiliyor ama Instagram sınır koydu.")
        sys.exit(1)
    elif r["api_status"] == 404:
        print("SONUÇ: 404 — endpoint veya cookie domain problemi.")
        sys.exit(1)
    elif r["api_status"] is None:
        print("SONUÇ: API yanıtı yok — ağ veya fetch hatası.")
        sys.exit(1)
    else:
        print(f"SONUÇ: Beklenmeyen durum {r['api_status']}.")
        sys.exit(1)
