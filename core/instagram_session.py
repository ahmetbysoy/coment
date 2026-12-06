"""Instagram session — instagrapi ile sessionid çerezinden giriş.

- `INSTAGRAM_SESSION_COOKIE` ortam değişkeninden sessionid alınır.
- instagrapi Client'ı kullanılır; session ayarları (device fingerprint + cookie)
  bellekte tutulur, dosyaya yazılmaz.
- Çerez değeri asla loglanmaz.
"""

from __future__ import annotations

from typing import Optional

from instagrapi import Client
from instagrapi.exceptions import (
    ClientError,
    ClientLoginRequired,
    ClientConnectionError,
)

from core.security import get_secret, SecretMask


class InstagramSessionError(Exception):
    pass


class InstagramSession:
    def __init__(self, sessionid: Optional[str] = None) -> None:
        self.sessionid = sessionid or get_secret("INSTAGRAM_SESSION_COOKIE")
        self.client = Client()
        self._logged_in = False

    def login(self) -> None:
        """Sessionid ile Instagram'a giriş yapar."""
        if not self.sessionid:
            raise InstagramSessionError("INSTAGRAM_SESSION_COOKIE tanımlı değil")

        try:
            self.client.login_by_sessionid(self.sessionid)
            self._logged_in = True
        except ClientLoginRequired as exc:
            raise InstagramSessionError("Instagram oturumu geçersiz / süresi dolmuş") from exc
        except ClientConnectionError as exc:
            raise InstagramSessionError(f"Ağ hatası: {SecretMask.mask(str(exc))}") from exc
        except ClientError as exc:
            raise InstagramSessionError(f"Instagram hatası: {exc}") from exc

    def validate_session(self) -> tuple[bool, str]:
        """Oturumun geçerli olup olmadığını kontrol eder (salt okunur)."""
        if not self.sessionid:
            return False, "INSTAGRAM_SESSION_COOKIE tanımlı değil"

        try:
            self.login()
            # Kendi profilimizi çekerek oturumu doğruluyoruz
            self.client.account_info()
            return True, "oturum geçerli"
        except InstagramSessionError as exc:
            return False, str(exc)
        except Exception as exc:  # pragma: no cover
            return False, f"beklenmeyen hata: {SecretMask.mask(str(exc))}"

    def get_client(self) -> Client:
        if not self._logged_in:
            raise InstagramSessionError("Önce login() çağrılmalı")
        return self.client

    def close(self) -> None:
        """instagrapi Client'ı kapatma gerektirmez (isteğe bağlı temizlik)."""
        self._logged_in = False
