"""GitHub Actions Secret'larını ayarlar.

Değerleri ortam değişkeninden alır, asla konsola yazdırmaz.
PyNaCl ile repo public key'i kullanılarak şifreleme yapar.
"""

from __future__ import annotations

import base64
import os
import sys

import httpx
from nacl import encoding, public


def encrypt_secret(public_key_b64: str, secret_value: str) -> str:
    pk = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    sealed_box = public.SealedBox(pk)
    encrypted = sealed_box.encrypt(secret_value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("utf-8")


def main() -> int:
    token = os.environ.get("GH_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY", "ahmetbysoy/coment")
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")

    if not token:
        print("GH_TOKEN ortam değişkeni gerekli", file=sys.stderr)
        return 1

    secrets_to_set = {}
    ig_cookie = os.environ.get("INSTAGRAM_SESSION_COOKIE")
    if ig_cookie:
        secrets_to_set["INSTAGRAM_SESSION_COOKIE"] = ig_cookie

    gemini_cookie = os.environ.get("GEMINI_SESSION_COOKIE")
    if gemini_cookie:
        secrets_to_set["GEMINI_SESSION_COOKIE"] = gemini_cookie

    if not secrets_to_set:
        print("Ayarlanacak secret yok", file=sys.stderr)
        return 1

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "coment-setup",
    }

    try:
        # 1. Public key'i al
        resp = httpx.get(
            f"{api_url}/repos/{repo}/actions/secrets/public-key",
            headers=headers,
            timeout=30,
        )
        if resp.status_code != 200:
            print(f"Public key alınamadı: {resp.status_code}", file=sys.stderr)
            return 1

        key_data = resp.json()
        key_id = key_data.get("key_id", "")
        public_key_b64 = key_data.get("key", "")
        if not public_key_b64:
            print("Public key bulunamadı", file=sys.stderr)
            return 1

        # 2. Her secret'ı şifrele ve ayarla
        for name, value in secrets_to_set.items():
            encrypted = encrypt_secret(public_key_b64, value)
            put_resp = httpx.put(
                f"{api_url}/repos/{repo}/actions/secrets/{name}",
                headers=headers,
                json={"encrypted_value": encrypted, "key_id": key_id},
                timeout=30,
            )
            if put_resp.status_code in (201, 204):
                print(f"✓ {name} ayarlandı")
            else:
                print(f"✗ {name} ayarlanamadı: {put_resp.status_code}", file=sys.stderr)
                return 1

        print(f"Tüm secret'lar ayarlandı: {', '.join(secrets_to_set.keys())}")
        return 0
    except Exception as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
