# Instagram HAR Analiz Özeti

**Tarih:** 2026-12-08  
**Kaynak:** `Reqable/www.instagram.com_2026_12_08_02_00_06.har`  
**Toplam istek:** 310

---

## Kritik Bulgular

### 1. Doğru x-ig-app-id

Eski kodda `936619743392459` kullanılıyordu. HAR analizi gerçek mobil web değerini ortaya koydu:

```
x-ig-app-id: 1217981644879628
```

Bu değer tüm GraphQL isteklerinde tutarlı biçimde görünüyor.

### 2. Yorum Atma Endpoint'i

Instagram yorumlar için `/api/v1/media/comments/` değil, GraphQL mutation kullanıyor:

```
POST https://www.instagram.com/api/graphql
Content-Type: application/x-www-form-urlencoded
x-fb-friendly-name: PolarisPostCommentInputRevampedMutation
```

**POST body:**
```
av=<ds_user_id>
fb_dtsg=<dinamik>
lsd=<dinamik>
variables={"data":{"comment_text":"...","media_id":"..."},...}
doc_id=29086430320952860
```

### 3. Dinamik Tokenlar

Her oturumda değişen, sayfadan çekilmesi zorunlu iki token:

| Token | Nereden | Nasıl |
|-------|---------|-------|
| `fb_dtsg` | Instagram ana sayfası | `script` taglarından regex ile |
| `lsd` | Instagram ana sayfası | `script` taglarından regex ile |
| `csrftoken` | Cookie | `document.cookie` veya cookie jar |

### 4. Zorunlu Header Seti

```
x-ig-app-id: 1217981644879628
x-asbd-id: 359341
x-csrftoken: <csrftoken cookie>
x-fb-lsd: <lsd token>
x-fb-friendly-name: <mutation adı>
user-agent: Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36
origin: https://www.instagram.com
referer: https://www.instagram.com/
```

### 5. User-Agent

Mobil Android Chrome 158 kullanılıyor. Masaüstü user-agent ile 429/403 alma riski yüksek.

### 6. Çerez Seti

Minimum zorunlu çerezler:
- `sessionid` — kimlik doğrulama
- `csrftoken` — CSRF koruması
- `ds_user_id` — kullanıcı ID
- `ig_did` — cihaz ID
- `mid` — makine ID
- `datr` — Facebook tracking (eksik olunca 429)

### 7. Tespit Edilen Route'lar

| Route | Amaç |
|-------|------|
| `PolarisFeedRoute` | Ana feed |
| `PolarisMobileAllCommentsRouteNext` | Yorum sayfası |
| `PolarisProfilePostsTabRoute` | Profil gönderileri |
| `PolarisPostRouteNext` | Tekil gönderi |
| `PolarisClipsTabRoute` | Reels |

---

## Kod Değişiklikleri

Bu analiz sonucunda güncellenen dosyalar:

- `core/instagram_session.py` — `x-ig-app-id` düzeltmesi, `fb_dtsg/lsd` dinamik çekme, GraphQL yorum mutation
- `scripts/instagram_test.py` — gerçek headerlarla test
