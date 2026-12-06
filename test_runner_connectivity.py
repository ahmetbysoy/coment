"""GitHub runner'dan instagram.com'a bağlantı testi.

Bu script CI ortamında çalıştırılarak runner IP'sinin
Instagram'ı görebilir mi göremez mi diye tespit eder.
"""

from __future__ import annotations

import sys
import time

import httpx


def test_instagram_connectivity() -> dict:
    """Instagram ana sayfasına GET atıp durum kodunu döner."""
    results: dict = {}

    try:
        resp = httpx.get(
            "https://www.instagram.com/",
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
            follow_redirects=True,
            timeout=30,
        )
        results["status_code"] = resp.status_code
        results["final_url"] = str(resp.url)
        results["redirect_count"] = len(resp.history)
        results["has_login_redirect"] = "/accounts/login/" in str(resp.url)
        results["has_challenge"] = "/challenge/" in str(resp.url)
        results["body_length"] = len(resp.content)
        results["error"] = None
    except Exception as exc:
        results["status_code"] = None
        results["final_url"] = None
        results["redirect_count"] = None
        results["has_login_redirect"] = None
        results["has_challenge"] = None
        results["body_length"] = None
        results["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"

    return results


if __name__ == "__main__":
    print("=== Instagram Bağlantı Teşhisi ===")
    print(f"Zaman: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    r = test_instagram_connectivity()

    print(f"Durum kodu: {r['status_code']}")
    print(f"Son URL: {r['final_url']}")
    print(f"Yönlendirme sayısı: {r['redirect_count']}")
    print(f"Login sayfasına yönlendirildi: {r['has_login_redirect']}")
    print(f"Challenge sayfasına yönlendirildi: {r['has_challenge']}")
    print(f"Gövde uzunluğu: {r['body_length']}")
    if r["error"]:
        print(f"Hata: {r['error']}")

    # Teşhis sonucu
    print()
    if r["error"]:
        print("SONUÇ: Ağ hatası — runner'dan Instagram'a erişim yok.")
        sys.exit(2)
    elif r["has_login_redirect"]:
        print("SONUÇ: IP engeli veya cookie gereksinimi — /accounts/login/ yönlendirmesi var.")
        sys.exit(1)
    elif r["has_challenge"]:
        print("SONUÇ: Challenge duvarı — /challenge/ yönlendirmesi var.")
        sys.exit(1)
    elif r["status_code"] == 200:
        print("SONUÇ: Instagram'a erişim var (200 OK). IP engeli yok.")
        sys.exit(0)
    else:
        print(f"SONUÇ: Beklenmeyen durum kodu {r['status_code']}.")
        sys.exit(1)
