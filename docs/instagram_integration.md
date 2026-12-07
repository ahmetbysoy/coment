# Instagram Entegrasyon Rehberi

**Son güncelleme:** 2026-12-08 (HAR analizi ile)

---

## Genel Bakış

Bu proje Instagram'a Playwright tabanlı tarayıcı otomasyonuyla erişir. Resmi API kullanılmaz — kullanıcının kendi oturum çerezleri GitHub Secrets üzerinden güvenli biçimde sağlanır.

---

## Çerezleri Nasıl Alırsın

1. Chrome veya Firefox'ta `instagram.com`'a giriş yap
2. **Cookie Editor** eklentisini aç (Chrome Web Store'dan)
3. `Export` → `JSON` formatında kopyala
4. Tüm `.instagram.com` domain'li çerezleri içerdiğinden emin ol
5. GitHub repo → **Settings → Secrets → Actions → New repository secret**
   - Name: `INSTAGRAM_SESSION_COOKIE`
   - Value: JSON içeriği (tüm çerezler, array formatında)

### Zorunlu Çerezler

| Çerez | Açıklama |
|-------|----------|
| `sessionid` | Kimlik doğrulama — olmadan hiçbir şey çalışmaz |
| `csrftoken` | CSRF koruması — POST istekleri için zorunlu |
| `ds_user_id` | Kullanıcı ID |
| `ig_did` | Cihaz ID — eksik olunca challenge çıkar |
| `mid` | Makine ID |
| `datr` | Facebook tracking — eksik olunca 429 |

---

## Teknik Detaylar

### Endpoint'ler

**Profil bilgisi:**
```
GET https://www.instagram.com/api/v1/users/web_profile_info/?username=<kullanici_adi>
```

**Yorum atma:**
```
POST https://www.instagram.com/api/graphql
doc_id: 29086430320952860
x-fb-friendly-name: PolarisPostCommentInputRevampedMutation
variables: {"data": {"comment_text": "...", "media_id": "..."}}
```

### Dinamik Token Akışı

```
1. instagram.com'a git (Playwright)
2. Sayfa yüklendikten sonra script taglarından fb_dtsg ve lsd çek
3. Bu tokenları her POST isteğine ekle
4. csrftoken cookie'den al
```

### Rate Limit Koruması

- Günde max 5 yorum (`max_daily_actions: 5`)
- Her run'da max 1 yorum (`max_actions_per_run: 1`)
- İstekler arası 10 saniye bekleme (`retry_base_seconds: 10`)
- 429 alınırsa işlemi durdur, bir sonraki run'a bırak

---

## GitHub Actions Kurulumu

### Gerekli Secrets

| Secret | Açıklama |
|--------|----------|
| `INSTAGRAM_SESSION_COOKIE` | Instagram çerezleri (JSON array) |
| `GEMINI_SESSION_COOKIE` | Gemini çerezleri (JSON array) |
| `GH_TOKEN` | GitHub PAT (repo + workflow scope) |

### Workflow

```yaml
- name: Instagram session test
  env:
    INSTAGRAM_SESSION_COOKIE: ${{ secrets.INSTAGRAM_SESSION_COOKIE }}
  run: python scripts/instagram_test.py
```

---

## Sık Karşılaşılan Sorunlar

| Hata | Neden | Çözüm |
|------|-------|-------|
| HTTP 429 | Rate limit / yabancı IP | Sayfayı önce ziyaret et, fb_dtsg çek |
| HTTP 403 | Yanlış app-id veya eksik header | `x-ig-app-id: 1217981644879628` kullan |
| HTTP 401 | Çerez geçersiz | Yeni çerez al |
| `fb_dtsg bulunamadı` | Sayfa tam yüklenmedi | `wait_until="networkidle"` + 3sn uyku |

---

## Çerez Yenileme

Çerezlerin son kullanma tarihleri yaklaştığında (yaklaşık 2 ay):

1. Instagram'dan çıkış yap
2. Tekrar giriş yap  
3. Cookie Editor ile yeni çerezleri al
4. `INSTAGRAM_SESSION_COOKIE` secret'ını güncelle
