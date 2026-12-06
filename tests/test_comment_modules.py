"""Yeni modüllerin pure-Python testleri (ağa gerek yok)."""

from __future__ import annotations

from core.comment_generator import CommentGenerator
from core.comment_validator import CommentValidator


def test_generator_clean():
    g = CommentGenerator()
    assert g.clean('  "Merhaba güzel paylaşım"  ') == "Merhaba güzel paylaşım"
    assert g.clean("") == ""
    assert g.clean("   ") == ""


def test_generator_prompt_contains_context():
    g = CommentGenerator()
    p = g.build_prompt("Açıklama: kahve", 20, 180)
    assert "kahve" in p
    assert "20" in p and "180" in p


def test_validator_length():
    v = CommentValidator(min_characters=5, max_characters=50)
    ok, reason = v.validate("merhaba", [])
    assert ok is True
    ok, reason = v.validate("hi", [])
    assert ok is False and "çok kısa" in reason
    ok, reason = v.validate("a" * 60, [])
    assert ok is False and "çok uzun" in reason


def test_validator_spam():
    v = CommentValidator()
    assert v.contains_spam("link: http://example.com") is True
    assert v.contains_spam("whatsapp dm at") is True
    assert v.contains_spam("güzel foto") is False


def test_validator_repeat():
    v = CommentValidator(avoid_repeated_comments=True, similarity_threshold=0.5)
    assert v.is_similar_to_previous("güzel foto paylaşmışsın", ["güzel foto paylaşmışsın"]) is True
    assert v.is_similar_to_previous("tamamen farklı bir şey", ["güzel foto"]) is False
    assert v.is_similar_to_previous("x", []) is False
