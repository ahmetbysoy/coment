# coment

Instagram içeriklerini belirlenen hesaplar için takip eden, yeni gönderileri analiz eden ve Gemini ile içeriğe uygun Türkçe yorum taslakları hazırlayan otomasyon projesi.

> **Başlangıç hedefi:** Tek izlenen hesap + tek yorum hesabı. Sistem GitHub Actions üzerinde çalışır; kullanıcının telefonu veya bilgisayarı sürekli açık kalmaz.

## Proje durumu

**Aşama:** Başlangıç / gereksinim ve altyapı kurulumu

Henüz çalışan Instagram veya Gemini entegrasyonu varmış gibi kabul edilmemelidir. Her entegrasyon, gerçek API davranışı ve test çıktısıyla doğrulanacaktır.

## Temel çalışma akışı

1. GitHub Actions zamanlanmış veya manuel çalışmayı başlatır.
2. Ayarlardaki izlenen hesabın yeni gönderileri, kullanılabilir ve izinli Instagram entegrasyonu üzerinden kontrol edilir.
3. Daha önce işlenmemiş gönderi tespit edilir.
4. Gönderinin açıklaması ve erişilebilen görsel/video bağlamı analiz için hazırlanır.
5. Gemini, proje ayarlarında tanımlanan yönergelere göre Türkçe yorum taslağı üretir.
6. Taslak; uzunluk, dil, alaka, tekrar ve güvenlik kontrollerinden geçer.
7. İlk sürümde taslak onay kuyruğuna alınır. Kullanıcı onayı olmadan yorum yayımlanmaz.
8. Yayımlama yalnızca ilgili hesap ve işlem için resmî Instagram API'sinin izin verdiği bir yöntem doğrulanırsa uygulanır. Desteklenmeyen bir uç nokta varmış gibi kod yazılmaz.
9. Sonuç ve gönderi kimliği geçmişe kaydedilir; aynı gönderi tekrar işlenmez.

## Özellik hedefleri

- JSON üzerinden izlenecek hesap, yorum hesabı, kontrol aralığı ve Gemini ayarları.
- Tek hesapla başlayıp çoklu hesap mimarisine genişleyebilme.
- Yeni gönderi tespiti ve yinelenen gönderi koruması.
- Görsel, açıklama ve erişilebilir içerik bağlamının analizi.
- Türkçe, doğal, kısa ve gönderiyle ilgili yorum taslakları.
- Yorum uzunluğu, üslup, emoji, yasaklı ifade ve tekrar kontrolleri.
- Onay kuyruğu, işlem geçmişi ve hata kayıtları.
- GitHub Actions üzerinden zamanlanmış çalışma.
- API anahtarlarının GitHub Secrets içinde saklanması.
- Test edilebilir servis katmanları ve sağlayıcı adaptörleri.

## Güvenlik ve platform kuralları

- Instagram parolası, oturum çerezi, erişim belirteci veya Gemini API anahtarı kaynak koda, JSON ayar dosyasına ya da loglara yazılmaz.
- Gizli değerler GitHub Actions Secrets üzerinden sağlanır.
- Oturum çerezlerini başka servislere veya Gemini'ye gönderen bir akış kurulmaz.
- Instagram tarafında yalnızca hesap sahibinin yetkilendirdiği, platformun izin verdiği entegrasyon ve işlemler kullanılır. Otomatik yorum yayımlama desteği varsayılmaz; resmî API kapsamı ve hesap uygunluğu geliştirme sırasında doğrulanır.
- Onay modu ilk sürümde zorunludur. İnsan onayı olmadan gönderi yayımlama özelliği varsayılan olarak kapalı kalır.
- Hız sınırları, kota, hata yanıtları ve tekrar denemeler platformun belgelenmiş sınırlarına göre ele alınır. Sınırları aşmaya veya tespit mekanizmalarını atlatmaya yönelik davranış eklenmez.
- Kullanıcıları yanıltan kimlik taklidi, aldatıcı etkileşim veya toplu spam üretimi hedeflenmez. Yorumlar içerikle ilgili taslaklardır ve gerektiğinde insan tarafından düzenlenir.

## Teknoloji

- Python 3.11+
- GitHub Actions
- Gemini API (sunucu tarafında, Secrets ile)
- JSON yapılandırma ve başlangıçta JSON tabanlı durum/geçmiş dosyaları
- pytest
- HTTP istemcisi: httpx

## Depo yapısı (hedef)

```text
coment/
├── .github/
│   └── workflows/
│       └── monitor.yml
├── config/
│   └── settings.example.json
├── core/
│   ├── instagram_monitor.py
│   ├── instagram_client.py
│   ├── gemini_client.py
│   ├── content_analyzer.py
│   ├── comment_generator.py
│   ├── comment_validator.py
│   ├── comment_manager.py
│   └── account_manager.py
├── database/
│   ├── state.json
│   ├── history.json
│   └── queue.json
├── docs/
│   └── TODO_MASTER_PROMPT.md
├── logs/
├── tests/
├── .gitignore
├── main.py
├── requirements.txt
└── README.md
```

Bu ağaç hedef mimaridir. Dosyalar ilgili aşamada gerçek içerikleri ve testleriyle oluşturulacaktır; boş veya çalışıyormuş gibi görünen sahte modüller eklenmeyecektir.

## Geliştirme aşamaları

| Aşama | Kapsam | Tamamlanma ölçütü |
|---|---|---|
| 0 | Depo, Python iskeleti, ayarlar, gizli bilgi yönetimi | Temiz kurulum ve yapılandırma testleri |
| 1 | GitHub Actions | Manuel tetikleme, zamanlama, güvenli log |
| 2 | Instagram erişim araştırması ve adaptörü | Resmî/izinli erişim yolu doğrulanmış, hata durumları test edilmiş |
| 3 | Gönderi izleme ve durum yönetimi | Yeni gönderi tespiti, tekrar işlememe |
| 4 | Gemini istemcisi ve içerik analizi | Gerçek API yanıtı, şema ve hata testleri |
| 5 | Yorum üretimi ve doğrulama | Türkçe, alakalı, uzunluk ve tekrar kontrolleri |
| 6 | Onay kuyruğu ve işlem geçmişi | Taslak onayı, reddetme, denetim izi |
| 7 | İzin verilen yayımlama entegrasyonu | Resmî destek ve yetki doğrulaması; aksi durumda taslak dışa aktarımı |
| 8 | Çoklu hesap | Hesap bazlı ayarlar, izolasyon ve testler |
| 9 | Dayanıklılık ve canlıya hazırlık | Kota, hata, yeniden deneme, gözlemlenebilirlik ve uçtan uca test |

Ayrıntılı uygulama talimatları ve her aşamanın TODO listesi: [docs/TODO_MASTER_PROMPT.md](docs/TODO_MASTER_PROMPT.md).

## Kurulum

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/settings.example.json config/settings.json
```

Windows için sanal ortam etkinleştirme komutu farklıdır: `.venv\\Scripts\\activate`.

Gerçek sırları `settings.json` içine koymayın. Yerel geliştirmede ortam değişkenleri, GitHub Actions'ta Repository Settings → Secrets and variables → Actions kullanın.

## GitHub Actions Secrets

Entegrasyon aşamasında yalnızca gerçekten kullanılan değişkenleri ekleyin. Örnek isimler:

- `GEMINI_API_KEY`
- Instagram resmî entegrasyonunun gerektirdiği yetkilendirme değişkenleri (kapsamı ve adları doğrulandıktan sonra)

Secret değerlerini issue, commit, workflow çıktısı veya log içine yazmayın.

## Geliştirme ilkeleri

1. Önce mevcut dosyaları oku; sonra değişiklik yap.
2. Bir aşamayı bitirmeden sonraki aşamaya geçme.
3. Kullanılmayan bağımlılık veya gereksiz soyutlama ekleme.
4. API uç noktalarını, izinleri ve yanıt şemalarını resmî belgelerden doğrula.
5. Başarılı test görmeden özelliği tamamlandı olarak işaretleme.
6. Her aşama sonunda değişen dosyaları, test komutlarını/sonuçlarını, bilinen sorunları ve sonraki TODO'ları raporla.
7. Hata durumunda sessizce başarılı görünme; anlaşılır log ve güvenli çıkış kodu üret.
8. Varsayılan ayarlar güvenli ve düşük hacimli olsun.

## Lisans

Lisans henüz belirlenmedi.
