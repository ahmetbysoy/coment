"""Ücretsiz proxy havuzu testleri."""

from core.proxy_pool import parse_proxy_lines, to_playwright_proxy


def test_parse_adds_default_scheme_and_dedupes():
    text = "1.2.3.4:8080\n1.2.3.4:8080\n# yorum\n\nsocks5://5.6.7.8:1080\nbozuk-satir\n"
    assert parse_proxy_lines(text, "http") == ["http://1.2.3.4:8080", "socks5://5.6.7.8:1080"]


def test_parse_https_becomes_http():
    assert parse_proxy_lines("https://9.9.9.9:3128") == ["http://9.9.9.9:3128"]


def test_playwright_proxy_splits_credentials():
    assert to_playwright_proxy("http://user:pass@10.0.0.1:8000") == {
        "server": "http://10.0.0.1:8000",
        "username": "user",
        "password": "pass",
    }


def test_playwright_proxy_without_credentials():
    assert to_playwright_proxy("socks5://1.1.1.1:1080") == {"server": "socks5://1.1.1.1:1080"}
