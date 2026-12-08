"""GraphQL yanıt doğrulama testi — hata senaryoları."""
import asyncio, json

def parse_graphql_result(http_status, body_text):
    """main.py _post_comment_graphql'deki doğrulama mantığının standalone versiyonu."""
    if http_status == 0:
        return {"ok": False, "error": "XHR hatası"}
    if http_status == 429:
        return {"ok": False, "error": "rate limit (429)"}
    if http_status in (401, 403):
        return {"ok": False, "error": f"yetki hatası ({http_status})"}

    try:
        resp_json = json.loads(body_text)
    except Exception:
        return {"ok": False, "error": f"JSON parse hatası (HTTP {http_status})"}

    errors = resp_json.get("errors") or []
    if errors:
        first = errors[0]
        return {"ok": False, "error": f"GraphQL hatası {first.get('code','')}: {first.get('message','')}"}

    mutation = (resp_json.get("data") or {}).get("xig_comment_create") or {}
    typename = mutation.get("__typename", "")
    comment_node = mutation.get("comment") or {}
    comment_id = comment_node.get("pk") or comment_node.get("id")

    if typename == "XIGCommentCreateMutationSuccessResponse" and comment_id:
        return {"ok": True, "comment_id": comment_id}

    return {"ok": False, "error": f"beklenmedik tip: {typename!r}"}


# Test senaryoları
scenarios = [
    ("HTTP 200 + errors[]",     200, '{"errors":[{"message":"Unauthorized logged out query.","code":1675002}],"extensions":{"is_final":true}}'),
    ("HTTP 200 + başarı",       200, '{"data":{"xig_comment_create":{"__typename":"XIGCommentCreateMutationSuccessResponse","comment":{"pk":"18122412197585708","text":"Test"}}},"extensions":{"is_final":true}}'),
    ("HTTP 429",                429, ""),
    ("HTTP 200 + boş data",     200, '{"data":null,"extensions":{"is_final":true}}'),
    ("HTTP 200 + yanlış tip",   200, '{"data":{"xig_comment_create":{"__typename":"XIGCommentCreateMutationErrorResponse"}},"extensions":{}}'),
    ("HTTP 0 (ağ hatası)",       0, ""),
]

print("=== GraphQL Doğrulama Testi ===\n")
all_pass = True
for name, status, body in scenarios:
    result = parse_graphql_result(status, body)
    ok = result.get("ok", False)
    # Beklenen: sadece "başarı" senaryosu ok=True olmalı
    expected_ok = "başarı" in name
    passed = ok == expected_ok
    if not passed: all_pass = False
    icon = "✅" if passed else "❌"
    print(f"{icon} {name}")
    print(f"   ok={ok}  {'comment_id='+result.get('comment_id','') if ok else 'error='+result.get('error','')}")
    print()

print(f"{'✅ Tüm senaryolar geçti' if all_pass else '❌ Bazı senaryolar başarısız'}")
