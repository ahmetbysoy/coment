"""coment — tam otonom Instagram + Gemini yorum otomasyonu.

Çalışma akışı:
  ayar yükle → Instagram oturumu kur → profil tara → yeni gönderi bul
  → Gemini yorum üret → doğrula → yorum at → state kaydet

Cookie yükleme (kanıtlanan yöntem):
  1. Playwright ile instagram.com'a git
  2. addCookies ile çerezleri yükle
  3. Reload — artık oturum açık
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

# ── Sabitler (HAR analizinden) ──────────────────────────────
IG_UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36"
)
GEMINI_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
)
IG_APP_ID = "1217981644879628"
ASBD_ID   = "359341"
COMMENT_DOC_ID   = "29086430320952860"   # PolarisPostCommentInputRevampedMutation
# PolarisProfilePostsQuery - ileride kullanılabilir
# PROFILE_DOC_ID = "40324269663887674"
# PolarisPostRootQuery - rate limit nedeniyle devre dışı
# POST_DOC_ID    = "29229609313327070"


# ════════════════════════════════════════════════════════════
# Yardımcı fonksiyonlar
# ════════════════════════════════════════════════════════════

def _parse_cookies(raw_str: str) -> list:
    cookies_raw = json.loads(raw_str)
    result = []
    for c in cookies_raw:
        ck = {
            "name": c["name"], "value": c["value"],
            "domain": c["domain"], "path": c.get("path", "/"),
            "secure": c.get("secure", False),
            "httpOnly": c.get("httpOnly", False),
            "sameSite": "None",
        }
        s = c.get("sameSite")
        if s == "lax":    ck["sameSite"] = "Lax"
        elif s == "strict": ck["sameSite"] = "Strict"
        result.append(ck)
    return result


async def _setup_instagram(pw, cookies: list):
    """Kanıtlanan yöntem: önce git, sonra cookie ekle, sonra reload."""
    browser = await pw.chromium.launch(headless=True)
    ctx = await browser.new_context(
        user_agent=IG_UA, locale="tr-TR",
        viewport={"width": 390, "height": 844},
    )
    page = await ctx.new_page()
    await page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=20000)
    await asyncio.sleep(2)
    await ctx.add_cookies(cookies)
    await page.reload(wait_until="networkidle", timeout=30000)
    await asyncio.sleep(4)
    return browser, ctx, page


async def _dismiss_popups(page) -> None:
    for sel in [
        "button:has-text('Şimdi değil')", "button:has-text('Not Now')",
        "[aria-label='Kapat']", "[aria-label='Close']",
        "div[role='dialog'] button:last-child",
    ]:
        try:
            btn = await page.query_selector(sel)
            if btn and await btn.is_visible():
                await btn.click()
                await asyncio.sleep(0.8)
        except Exception:
            pass


async def _get_tokens(page) -> dict:
    return await page.evaluate("""
        () => {
            let fb_dtsg = null, lsd = null;
            for (const s of document.querySelectorAll('script')) {
                const t = s.textContent || '';
                if (!fb_dtsg) {
                    const m = t.match(/"dtsg":\\s*\\{"token":"([^"]+)"/)
                           || t.match(/"fb_dtsg":"([^"]+)"/)
                           || t.match(/DTSGInitialData[^"]*"token":"([^"]+)"/);
                    if (m) fb_dtsg = m[1];
                }
                if (!lsd) {
                    const m = t.match(/"LSD"[^{]*\\{[^}]*"token":"([^"]+)"/)
                           || t.match(/"lsd":"([a-zA-Z0-9_\\-]{6,30})"/);
                    if (m) lsd = m[1];
                }
                if (fb_dtsg && lsd) break;
            }
            const csrf = document.cookie.split(';')
                .map(c => c.trim()).find(c => c.startsWith('csrftoken='));
            const ds = document.cookie.split(';')
                .map(c => c.trim()).find(c => c.startsWith('ds_user_id='));
            return {
                fb_dtsg, lsd,
                csrftoken:  csrf ? csrf.split('=')[1] : null,
                ds_user_id: ds   ? ds.split('=')[1]   : null,
            };
        }
    """)


async def _find_latest_post(page) -> Optional[dict]:
    """Profil sayfasında scroll yaparak ilk gönderi/reel shortcode'unu bulur."""
    await _dismiss_popups(page)
    for _ in range(8):
        await page.evaluate("window.scrollBy(0, 400)")
        await asyncio.sleep(0.6)

    result = await page.evaluate("""
        () => {
            const seen = new Set(), posts = [];
            [['a[href*="/p/"]',    /\\/p\\/([A-Za-z0-9_-]{10,})\\//, 'post'],
             ['a[href*="/reel/"]', /\\/reel\\/([A-Za-z0-9_-]{8,})\\//, 'reel']]
            .forEach(([sel, re, type]) => {
                document.querySelectorAll(sel).forEach(a => {
                    const m = a.href.match(re);
                    if (m && !seen.has(m[1])) {
                        seen.add(m[1]);
                        posts.push({type, code: m[1]});
                    }
                });
            });
            return posts;
        }
    """)
    if result:
        return result[0]

    html = await page.content()
    for pat, ptype in [(r'href="/p/([A-Za-z0-9_-]{10,})/', 'post'),
                       (r'href="/reel/([A-Za-z0-9_-]{8,})/', 'reel')]:
        m = re.findall(pat, html)
        if m:
            return {"type": ptype, "code": m[0]}
    return None


async def _get_post_data(page, item: dict) -> dict:
    """Gönderi sayfasına git; media_id, caption ve tokens döndür.

    Caption alma stratejisi (HAR analizinden, 2026-12-08):
      1. PolarisPostRootQuery (doc_id=29229609313327070) — HAR'dan doğrulanan
         gerçek endpoint. Yanıt: data.xdt_api__v1__media__shortcode__web_info.items[0].caption.text
      2. Script tagları inline JSON — shortcode yakınlık eşleştirmesi ile.
         Rate limit yoktur, her sayfada çalışır.
      3. h1 metni — son çare.

    og:description KULLANILMAZ:
      Instagram bu alana "X likes, Y comments - username, Date" metadata koyar.
    """
    from urllib.parse import urlencode as _urlencode

    url = "https://www.instagram.com/{}/{}/".format(
        "p" if item["type"] == "post" else "reel", item["code"]
    )
    await page.goto(url, wait_until="networkidle", timeout=30000)
    await asyncio.sleep(3)
    await _dismiss_popups(page)

    tokens = await _get_tokens(page)
    shortcode = item["code"]
    caption  = None
    media_id = None

    # ── Öncelik 1: PolarisPostRootQuery (HAR'dan doğrulanmış) ────────
    # HAR'daki tam variables yapısı kullanılıyor
    gql_variables = {
        "shortcode": shortcode,
        "__relay_internal__pv__PolarisDSA16EntrypointEnabledrelayprovider":   False,
        "__relay_internal__pv__PolarisAdDebugToolEnabledrelayprovider":        False,
        "__relay_internal__pv__PolarisShortDramaEnabledrelayprovider":         True,
        "__relay_internal__pv__PolarisProductTagIndicatorEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisThreadsStyleCommentsEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisMultiCaptionCarouselEnabledrelayprovider": True,
    }
    gql_body = _urlencode({
        "av":      tokens.get("ds_user_id") or "0",
        "__user":  "0",
        "__a":     "1",
        "fb_dtsg": tokens.get("fb_dtsg") or "",
        "lsd":     tokens.get("lsd") or "",
        "variables": json.dumps(gql_variables),
        "doc_id":  "29229609313327070",
    })

    gql_result = await page.evaluate("""
        ({url, body, headers}) => new Promise(resolve => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', url, true);
            Object.entries(headers).forEach(([k,v]) => xhr.setRequestHeader(k, v));
            xhr.withCredentials = true;
            xhr.onload  = () => resolve({status: xhr.status, text: xhr.responseText});
            xhr.onerror = () => resolve({status: 0, text: ''});
            xhr.send(body);
        })
    """, {
        "url": "https://www.instagram.com/api/graphql",
        "body": gql_body,
        "headers": {
            "Content-Type":       "application/x-www-form-urlencoded",
            "Accept":             "*/*",
            "X-IG-App-ID":        IG_APP_ID,
            "X-ASBD-ID":          ASBD_ID,
            "X-CSRFToken":        tokens.get("csrftoken") or "",
            "X-FB-LSD":           tokens.get("lsd") or "",
            "X-FB-Friendly-Name": "PolarisPostRootQuery",
            "Referer":            url,
            "Origin":             "https://www.instagram.com",
        },
    })

    if gql_result.get("status") == 200 and gql_result.get("text"):
        try:
            resp_json = json.loads(gql_result["text"])
            if not resp_json.get("errors"):
                items = (
                    (resp_json.get("data") or {})
                    .get("xdt_api__v1__media__shortcode__web_info", {})
                    .get("items", [])
                )
                if items:
                    node     = items[0]
                    media_id = str(node.get("pk") or "")
                    cap_node = node.get("caption") or {}
                    cap_text = cap_node.get("text", "").strip() if isinstance(cap_node, dict) else ""
                    if cap_text:
                        caption = cap_text
        except Exception:
            pass

    # ── Öncelik 2: Script tagları — shortcode yakınlık eşleştirmesi ──
    if caption is None:
        result = await page.evaluate("""
            (shortcode) => {
                for (const script of document.querySelectorAll('script')) {
                    const t = script.textContent || '';
                    if (!t.includes(shortcode)) continue;
                    let searchStart = 0;
                    while (true) {
                        const pos = t.indexOf(shortcode, searchStart);
                        if (pos < 0) break;
                        const region = t.substring(
                            Math.max(0, pos - 200),
                            Math.min(t.length, pos + 3000)
                        );
                        const capM = region.match(
                            /"caption"\\s*:\\s*\\{(?:[^{}]|\\{[^{}]*\\})*"text"\\s*:\\s*"((?:[^"\\\\]|\\\\.)*)"/
                        );
                        if (capM) {
                            let text = capM[1];
                            try { text = JSON.parse('"' + text + '"'); } catch(e) {}
                            const pkM = region.match(/"pk"\\s*:\\s*"?(\\d{10,})"?/);
                            return {caption: text, mediaId: pkM ? pkM[1] : null};
                        }
                        searchStart = pos + 1;
                    }
                }
                return null;
            }
        """, shortcode)
        if result:
            caption  = result.get("caption")
            if not media_id:
                media_id = result.get("mediaId")

    # ── Öncelik 3: h1 / div[dir=auto] ────────────────────────────────
    if caption is None:
        caption = await page.evaluate("""
            () => {
                const h1 = document.querySelector('h1');
                if (h1 && h1.textContent.trim().length > 10) return h1.textContent.trim();
                for (const el of document.querySelectorAll('div[dir="auto"]')) {
                    const t = el.textContent.trim();
                    if (t.length > 20 && t.length < 500) return t;
                }
                return '';
            }
        """)

    # ── media_id script taglarından (caption bulunamasa da) ──────────
    if not media_id:
        media_id = await page.evaluate("""
            () => {
                for (const s of document.querySelectorAll('script')) {
                    const t = s.textContent || '';
                    const m = t.match(/"media_id":"(\\d+)"/) || t.match(/"pk":"(\\d{10,})"/);
                    if (m) return m[1];
                }
                return null;
            }
        """)

    return {
        "media_id": media_id or item["code"],
        "caption":  caption or "",
        "tokens":   tokens,
        "url":      url,
    }


async def _post_comment_graphql(page, media_id: str, comment: str, tokens: dict) -> dict:
    """HAR'dan öğrenilen GraphQL mutation ile yorum atar.

    Dönüş değeri:
        {
            "ok":        bool,   # True = yorum gerçekten oluştu
            "comment_id": str,   # Instagram'ın atadığı yorum pk
            "error":     str,    # hata mesajı (ok=False durumunda)
            "http":      int,    # ham HTTP durum kodu
            "raw":       str,    # ham yanıt gövdesi (debug için)
        }

    Neden HTTP 200 yeterli değil:
        GraphQL her zaman HTTP 200 döner.
        Gerçek sonuç yanıt gövdesindedir:
          Başarı → data.xig_comment_create.__typename ==
                   "XIGCommentCreateMutationSuccessResponse"
          Hata   → errors[] alanı dolu veya __typename farklı
    """
    variables = {
        "data": {"comment_text": comment, "media_id": media_id},
        "root_connections": [
            f"client:POLARIS_{media_id}:__PolarisPostComments__comments_connection_co"
        ],
    }
    body = urlencode({
        "av":      tokens.get("ds_user_id") or "0",
        "__user":  "0",
        "__a":     "1",
        "fb_dtsg": tokens.get("fb_dtsg") or "",
        "lsd":     tokens.get("lsd") or "",
        "variables": json.dumps(variables),
        "doc_id":  COMMENT_DOC_ID,
    })
    raw = await page.evaluate("""
        ({url, body, headers}) => new Promise(resolve => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', url, true);
            Object.entries(headers).forEach(([k,v]) => xhr.setRequestHeader(k, v));
            xhr.withCredentials = true;
            xhr.onload  = () => resolve({status: xhr.status, text: xhr.responseText});
            xhr.onerror = () => resolve({status: 0, text: '', error: 'XHR error'});
            xhr.send(body);
        })
    """, {
        "url":  "https://www.instagram.com/api/graphql",
        "body": body,
        "headers": {
            "Content-Type":        "application/x-www-form-urlencoded",
            "Accept":              "*/*",
            "X-IG-App-ID":         IG_APP_ID,
            "X-ASBD-ID":           ASBD_ID,
            "X-CSRFToken":         tokens.get("csrftoken") or "",
            "X-FB-LSD":            tokens.get("lsd") or "",
            "X-FB-Friendly-Name":  "PolarisPostCommentInputRevampedMutation",
            "Referer":             f"https://www.instagram.com/reel/{media_id}/",
            "Origin":              "https://www.instagram.com",
        },
    })

    http_status = raw.get("status", 0)
    body_text   = raw.get("text", "")

    # HTTP katmanı başarısız
    if http_status == 0:
        return {"ok": False, "comment_id": None,
                "error": raw.get("error", "XHR hatası"), "http": 0, "raw": ""}

    if http_status == 429:
        return {"ok": False, "comment_id": None,
                "error": "rate limit (429)", "http": 429, "raw": body_text}

    if http_status in (401, 403):
        return {"ok": False, "comment_id": None,
                "error": f"yetki hatası ({http_status})", "http": http_status, "raw": body_text}

    # GraphQL gövdesini parse et
    try:
        resp_json = json.loads(body_text)
    except Exception:
        return {"ok": False, "comment_id": None,
                "error": f"JSON parse hatası (HTTP {http_status})",
                "http": http_status, "raw": body_text[:200]}

    # Hata alanı dolu mu?
    errors = resp_json.get("errors") or []
    if errors:
        first = errors[0]
        msg   = first.get("message", "bilinmeyen GraphQL hatası")
        code  = first.get("code", "")
        return {"ok": False, "comment_id": None,
                "error": f"GraphQL hatası {code}: {msg}",
                "http": http_status, "raw": body_text[:200]}

    # Başarı tipi kontrolü
    mutation = (resp_json.get("data") or {}).get("xig_comment_create") or {}
    typename = mutation.get("__typename", "")
    comment_node = mutation.get("comment") or {}
    comment_id   = comment_node.get("pk") or comment_node.get("id")

    if typename == "XIGCommentCreateMutationSuccessResponse" and comment_id:
        return {"ok": True, "comment_id": comment_id,
                "error": None, "http": http_status, "raw": ""}

    # Veri var ama beklenen yapıda değil
    return {"ok": False, "comment_id": None,
            "error": f"beklenmedik GraphQL yanıtı (__typename={typename!r})",
            "http": http_status, "raw": body_text[:200]}


async def _gemini_generate(gem_page, caption: str) -> Optional[str]:
    """Gemini'ye caption vererek doğal Türkçe yorum ürettirir."""
    box = None
    for sel in ["[contenteditable='true'].ql-editor", ".ql-editor", "[contenteditable='true']"]:
        el = await gem_page.query_selector(sel)
        if el and await el.is_visible():
            box = el; break
    if not box:
        return None

    prompt = (
        f'Instagram gönderisi için kısa, doğal ve samimi Türkçe yorum yaz '
        f'(20-150 karakter, max 1 emoji, sadece yorumu yaz): "{caption[:200]}"'
    )
    await box.click()
    await gem_page.keyboard.press("Control+a")
    await gem_page.keyboard.press("Delete")
    await asyncio.sleep(0.3)
    await gem_page.keyboard.type(prompt, delay=20)
    await asyncio.sleep(0.5)
    await gem_page.keyboard.press("Enter")

    for _ in range(15):
        await asyncio.sleep(2)
        done = await gem_page.evaluate("""
            () => {
                const els = document.querySelectorAll('model-response');
                if (!els.length) return false;
                return els[els.length-1].innerText.trim().length > 10;
            }
        """)
        if done:
            break

    return await gem_page.evaluate("""
        () => {
            const els = document.querySelectorAll('model-response');
            if (!els.length) return null;
            const last = els[els.length-1];
            const p = last.querySelector('p');
            if (p && p.innerText.trim().length > 5) return p.innerText.trim();
            return last.innerText.trim().split('\\n')[0];
        }
    """)


# ════════════════════════════════════════════════════════════
# State yönetimi (hafif, bağımsız)
# ════════════════════════════════════════════════════════════

def _load_state() -> dict:
    path = "database/state.json"
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            pass
    return {"processed": [], "runs": []}


def _save_state(state: dict) -> None:
    os.makedirs("database", exist_ok=True)
    with open("database/state.json", "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def _is_processed(state: dict, code: str) -> bool:
    return code in state.get("processed", [])


def _mark_processed(state: dict, code: str) -> None:
    processed = state.get("processed", [])
    if code not in processed:
        processed.append(code)
    state["processed"] = processed[-500:]


def _log_run(state: dict, entry: dict) -> None:
    runs = state.get("runs", [])
    runs.append(entry)
    state["runs"] = runs[-200:]


# ════════════════════════════════════════════════════════════
# Ana akış
# ════════════════════════════════════════════════════════════

async def run_once() -> int:
    # Ayarları oku
    try:
        with open("config/settings.json") as f:
            settings = json.load(f)
    except Exception as e:
        print(f"coment: settings.json okunamadı: {e}", file=sys.stderr)
        return 1

    target    = settings.get("monitor", {}).get("target_username", "").strip()
    publishing = settings.get("execution", {}).get("publishing_enabled", False)
    max_actions = settings.get("execution", {}).get("max_actions_per_run", 1)
    mode      = settings.get("execution", {}).get("mode", "dry_run")

    if not target:
        print("coment: monitor.target_username boş", file=sys.stderr)
        return 1

    ig_str  = os.environ.get("INSTAGRAM_SESSION_COOKIE", "")
    gem_str = os.environ.get("GEMINI_SESSION_COOKIE", "")

    if not ig_str:
        print("coment: INSTAGRAM_SESSION_COOKIE eksik", file=sys.stderr)
        return 1
    if not gem_str:
        print("coment: GEMINI_SESSION_COOKIE eksik", file=sys.stderr)
        return 1

    print(f"coment başlatılıyor | mod={mode} | hedef=@{target} | yayın={publishing}")

    state = _load_state()
    actions_done = 0

    from playwright.async_api import async_playwright

    async with async_playwright() as pw:

        # ── Instagram: gönderi bul ──────────────────────────
        print("\n[Instagram] Gönderi taranıyor...")
        ig_cookies = _parse_cookies(ig_str)
        ig_br, ig_ctx, ig_page = await _setup_instagram(pw, ig_cookies)

        if "login" in ig_page.url.lower():
            print("coment: Instagram cookie geçersiz — login sayfasında", file=sys.stderr)
            await ig_br.close()
            return 1

        profil_url = f"https://www.instagram.com/{target}/"
        await ig_page.goto(profil_url, wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)
        actual_url = ig_page.url
        actual_title = await ig_page.title()
        print(f"[Instagram] Profil URL  : {actual_url}")
        print(f"[Instagram] Profil title: {actual_title}")
        if "login" in actual_url.lower():
            print("coment: Profil sayfasi - login'e yonlendi, cookie gecersiz", file=sys.stderr)
            await ig_br.close()
            return 1

        item = await _find_latest_post(ig_page)
        if not item:
            print("coment: gönderi bulunamadı")
            await ig_br.close()
            return 0

        code  = item["code"]
        ptype = item["type"]
        link  = f"https://www.instagram.com/{'p' if ptype=='post' else 'reel'}/{code}/"
        print(f"[Instagram] Son içerik: {ptype} → {link}")

        # Daha önce işlendiyse geç
        if _is_processed(state, code):
            print(f"coment: {code} zaten işlendi, atlıyorum")
            await ig_br.close()
            return 0

        # Gönderi detayı: media_id, caption, tokens
        post_data = await _get_post_data(ig_page, item)
        media_id = post_data["media_id"]
        caption  = post_data["caption"]
        tokens   = post_data["tokens"]

        print(f"[Instagram] media_id: {media_id}")
        print(f"[Instagram] Caption : {repr(caption)[:150]}")
        print(f"[Instagram] Tokenlar: fb_dtsg={'OK' if tokens.get('fb_dtsg') else 'YOK'}, "
              f"lsd={'OK' if tokens.get('lsd') else 'YOK'}")

        # media_id yoksa shortcode kullan
        if not media_id:
            media_id = code

        # ── Gemini: yorum üret ─────────────────────────────
        print("\n[Gemini] Yorum üretiliyor...")
        gem_br = await pw.chromium.launch(headless=True)
        gem_ctx = await gem_br.new_context(user_agent=GEMINI_UA, locale="tr-TR")
        await gem_ctx.add_cookies(_parse_cookies(gem_str))
        gem_page = await gem_br.new_page()
        await gem_page.goto("https://gemini.google.com/", wait_until="networkidle", timeout=30000)
        await asyncio.sleep(3)

        yorum = await _gemini_generate(gem_page, caption or "Yeni içerik paylaştı")
        await gem_br.close()

        if not yorum or len(yorum) < 10:
            # Caption boş olsa bile genel bir prompt ile yeniden dene
            print("coment: Gemini ilk denemede boş — genel prompt ile yeniden deneniyor...")
            yorum = await _gemini_generate(gem_page, "Yeni bir video paylaşıldı, güzel bir yorum yaz.")
        
        if not yorum or len(yorum) < 10:
            print("coment: Gemini ikinci denemede de boş yanıt — atlanıyor")
            _log_run(state, {
                "at": datetime.now(timezone.utc).isoformat(),
                "code": code, "step": "gemini", "status": "failed"
            })
            _save_state(state)
            return 1

        print(f"[Gemini] Yorum: {yorum}")

        # ── Yorum at ───────────────────────────────────────
        if publishing and actions_done < max_actions:
            print("\n[Instagram] Yorum gönderiliyor...")
            result = await _post_comment_graphql(ig_page, media_id, yorum, tokens)

        if result["ok"]:
            print(f"[Instagram] ✅ Yorum atıldı! (comment_id={result['comment_id']})")
            _mark_processed(state, code)
            _log_run(state, {
                "at": datetime.now(timezone.utc).isoformat(),
                "code": code, "link": link,
                "comment": yorum, "comment_id": result["comment_id"],
                "status": "done"
            })
            actions_done += 1
        elif "rate_limit" in result["error"] or "429" in result["error"]:
            print(f"[Instagram] ⚠️  Rate limit — sonraki run'a bırakıldı")
            _log_run(state, {
                "at": datetime.now(timezone.utc).isoformat(),
                "code": code, "step": "post_comment", "status": "rate_limit"
            })
        else:
            print(f"[Instagram] ❌ {result['error']}")
            _log_run(state, {
                "at": datetime.now(timezone.utc).isoformat(),
                "code": code, "step": "post_comment",
                "status": "failed", "error": result["error"]
            })

        await ig_br.close()

    _save_state(state)
    print(f"\ncoment: tamamlandı | işlenen={actions_done}")
    return 0


def main() -> int:
    return asyncio.run(run_once())


if __name__ == "__main__":
    sys.exit(main())
