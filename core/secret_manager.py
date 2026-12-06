"""Self-healing: Yeni çerezleri GitHub Actions Secret'ına geri yazar.

GitHub REST API kullanılır:
  GET  /repos/{owner}/{repo}/actions/secrets/{secret_name}  -> public key
  PATCH /repos/{owner}/{repo}/actions/secrets/{secret_name} -> secret güncelleme

Şifreleme: NaCl (PyNaCl) ile repo public key'i kullanılarak şifrelenir.
"""

from __future__ import annotations

import base64
import os
from typing import Optional

import httpx
from nacl import encoding, public


class SecretManager:
    def __init__(self) -> None:
        self.token = os.environ.get("GH_TOKEN", "")
        self.repo = os.environ.get("GITHUB_REPOSITORY", "")  # owner/repo
        self.api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")

    def is_configured(self) -> bool:
        return bool(self.token and self.repo)

    def _headers(self) -> dict:
        return {
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "coment-automation",
        }

    def _encrypt(self, public_key_b64: str, secret_value: str) -> str:
        """NaCl ile secret değeri şifreler, base64 döndürür."""
        pk = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
        sealed_box = public.SealedBox(pk)
        encrypted = sealed_box.encrypt(secret_value.encode("utf-8"))
        return base64.b64encode(encrypted).decode("utf-8")

    async def update_secret(self, secret_name: str, secret_value: str) -> tuple[bool, str]:
        """GitHub Secret'ını yeni değerle günceller."""
        if not self.is_configured():
            return False, "GH_TOKEN veya GITHUB_REPOSITORY tanımlı değil"

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                # 1. Public key'i al
                resp = await client.get(
                    f"{self.api_url}/repos/{self.repo}/actions/secrets/{secret_name}/public-key",
                    headers=self._headers(),
                )
                if resp.status_code != 200:
                    return False, f"public key alınamadı: {resp.status_code}"

                key_data = resp.json()
                key_id = key_data.get("key_id", "")
                public_key_b64 = key_data.get("key", "")
                if not public_key_b64:
                    return False, "public key bulunamadı"

                # 2. Şifrele
                encrypted_value = self._encrypt(public_key_b64, secret_value)

                # 3. Secret'ı güncelle
                patch = await client.put(
                    f"{self.api_url}/repos/{self.repo}/actions/secrets/{secret_name}",
                    headers=self._headers(),
                    json={
                        "encrypted_value": encrypted_value,
                        "key_id": key_id,
                    },
                )
                if patch.status_code in (201, 204):
                    return True, f"Secret '{secret_name}' güncellendi"
                return False, f"secret güncellenemedi: {patch.status_code}"
        except Exception as exc:
            return False, f"secret güncelleme hatası: {exc}"
