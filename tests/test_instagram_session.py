"""Testler: InstagramSession çerez ayrıştırma mantığı."""

import sys

sys.path.insert(0, ".")

from core.instagram_session import InstagramSession


def test_extract_sessionid_plain_value():
    """Sadece değer geldiğinde aynen dönmeli."""
    value = InstagramSession._extract_sessionid("abc123def456")
    assert value == "abc123def456"


def test_extract_sessionid_with_sessionid_prefix():
    """sessionid= ön eki varsa değer çıkarılmalı."""
    value = InstagramSession._extract_sessionid(
        "sessionid=abc123def456; Domain=instagram.com; Path=/"
    )
    assert value == "abc123def456"


def test_extract_sessionid_with_trailing_attributes():
    """Noktalı virgül sonrası atılır."""
    value = InstagramSession._extract_sessionid("abc123def456; extra=stuff")
    assert value == "abc123def456"


def test_extract_sessionid_quoted_value():
    """Çift tırnak içindeyse çıkarılmalı."""
    value = InstagramSession._extract_sessionid('"abc123def456"')
    assert value == "abc123def456"


def test_extract_sessionid_empty():
    """Boş veya None geldiğinde None dönmeli."""
    assert InstagramSession._extract_sessionid(None) is None
    assert InstagramSession._extract_sessionid("") is None
    assert InstagramSession._extract_sessionid("   ") is None


if __name__ == "__main__":
    test_extract_sessionid_plain_value()
    test_extract_sessionid_with_sessionid_prefix()
    test_extract_sessionid_with_trailing_attributes()
    test_extract_sessionid_quoted_value()
    test_extract_sessionid_empty()
    print("Tüm Instagram session testleri geçti ✓")
