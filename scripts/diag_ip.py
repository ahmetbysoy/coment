"""IP teşhisi — GitHub runner'ın Instagram'a erişimini kontrol eder.

Çıktı örnekleri:
  runner_ip: 140.82.112.4
  instagram_login_status: 200

Çıktı asla çerez/token/proxy kimlik bilgisini yazmaz.
"""

from __future__ import annotations

import asyncio
import httpx


async def main() -> None:
    timeout = httpx.Timeout(15.0)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    async with httpx.AsyncClient(timeout=timeout, headers=headers) as c:
        ip = (await c.get("https://api.ipify.org")).text.strip()
        r = await c.get("https://www.instagram.com/accounts/login/")
        print("runner_ip:", ip)
        print("instagram_login_status:", r.status_code)
        print("instagram_final_url:", str(r.url))


if __name__ == "__main__":
    asyncio.run(main())
