# coment

GitHub Actions üzerinde çalışan Instagram yorum otomasyonu.
Belirlenen hesabın yeni gönderilerini izler, Gemini ile Türkçe yorum üretir ve otomatik olarak atar.

## Nasıl çalışır

```
GitHub Actions (cron: her 2 saat)
  │
  ├─ Instagram cookie ile giriş (Playwright)
  ├─ Hedef hesabın son gönderisi/reeli tespit edilir
  ├─ Gönderi caption'ı Gemini'ye gönderilir
  ├─ Doğal Türkçe yorum üretilir
  ├─ GraphQL mutation ile yorum atılır
  └─ state.json güncellenir (aynı gönderi tekrar işlenmez)
```

## Kurulum

### 1. Repoyu fork et veya clone et

```bash
git clone https://github.com/ahmetbysoy/coment
cd coment
pip install playwright
python -m playwright install chromium
```

### 2. GitHub Secrets ekle

Repo → Settings → Secrets → Actions → New repository secret

| Secret | Değer |
|--------|-------|
| `INSTAGRAM_SESSION_COOKIE` | instagram.com çerezleri (Cookie Editor → JSON export) |
| `GEMINI_SESSION_COOKIE` | gemini.google.com çerezleri (Cookie Editor → JSON export) |
| `GH_TOKEN` | GitHub PAT (repo + workflow scope) |

### 3. Hedef hesabı ayarla

`config/settings.json` dosyasında:

```json
{
  "monitor": {
    "target_username": "hedef_instagram_kullanici_adi"
  },
  "execution": {
    "publishing_enabled": true
  }
}
```

### 4. Çalıştır

Actions sekmesi → `coment-monitor` → Run workflow

## Yapılandırma

`config/settings.json` ana ayar dosyasıdır. `config/settings.example.json` şablon olarak kullanılabilir.

Önemli ayarlar:

| Alan | Açıklama | Varsayılan |
|------|----------|------------|
| `monitor.target_username` | İzlenecek hesap | — |
| `execution.publishing_enabled` | `true` = gerçek yorum at, `false` = dry_run | `true` |
| `execution.max_actions_per_run` | Her çalışmada max yorum sayısı | `1` |
| `limits.max_daily_actions` | Günlük max yorum | `5` |
| `comment.min_characters` | Min yorum uzunluğu | `20` |
| `comment.max_characters` | Max yorum uzunluğu | `180` |

## Teknik detaylar

### Cookie yükleme

Instagram standart `addCookies` yöntemini reddeder. Kanıtlanan sıra:

1. `instagram.com`'a git (cookie olmadan)
2. `addCookies` ile çerezleri yükle
3. Sayfayı yenile → oturum aktif

### Yorum endpoint'i

HAR analizi ile tespit edildi (2026-12-08):

```
POST https://www.instagram.com/api/graphql
x-ig-app-id: 1217981644879628
x-fb-friendly-name: PolarisPostCommentInputRevampedMutation
doc_id: 29086430320952860
```

`fb_dtsg` ve `lsd` tokenları her oturumda sayfadan dinamik çekilir.

### State yönetimi

`database/state.json` işlenen gönderi ID'lerini tutar.
Aynı gönderi bir sonraki çalışmada tekrar işlenmez.
Dosya her run sonunda repoya commit edilir.

## Workflow çizelgesi

```
.github/workflows/
  monitor.yml       — Ana workflow (cron + manuel)
  gemini-test.yml   — Geliştirme/test workflow'u
```

## Güvenlik notları

- Ham çerez değerleri asla loglara yazdırılmaz (GitHub Actions `***` ile maskeler)
- Instagram çerezi Gemini'ye gönderilmez
- Yorum sayısı günlük limitlerle kısıtlıdır
- Cookie'ler yaklaşık 2 ayda bir yenilenmelidir

## Çerez yenileme

Çerezler geçersiz olduğunda:

1. Tarayıcıda ilgili siteye giriş yap
2. Cookie Editor eklentisi ile JSON formatında export et
3. GitHub Secret'ını güncelle
