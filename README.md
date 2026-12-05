# coment

GitHub Actions üzerinde çalışan, Instagram oturumunu GitHub Secrets üzerinden alan ve Gemini ile yeni gönderilere uygun Türkçe yorum hazırlayan otomasyon projesi.

**İlk prototip:** tek izlenen Instagram hesabı + tek yorum hesabı. **Nihai hedef:** yapılandırılabilir, tam otonom çalışma. Instagram erişim yaklaşımı bu projenin gereksinimi doğrultusunda API token'ı değil, kullanıcının GitHub Secrets içine kendisinin eklediği oturum çerezidir.

## Çalışma akışı

1. GitHub Actions zamanlanmış veya manuel olarak çalışır.
2. İzlenecek hedef hesabın yeni gönderileri kontrol edilir.
3. Daha önce işlenmemiş gönderinin açıklaması ve erişilebilir medya içeriği alınır.
4. Yalnızca gönderi içeriği Gemini'ye gönderilir. Instagram oturum çerezi Gemini'ye hiçbir koşulda gönderilmez.
5. Gemini, yapılandırılmış yönergeye göre gönderiyle alakalı, doğal Türkçe yorum üretir.
6. Yorum; uzunluk, tekrar, içerikle alaka ve güvenlik kontrollerinden geçer.
7. Nihai çalışma modunda, kullanıcı tarafından etkinleştirilen otomatik işlem ayarı doğrultusunda yorum hesabının oturumu üzerinden işlem denenir.
8. Sonuç, gönderi kimliği ve zaman damgası geçmişe kaydedilir. Aynı gönderi tekrar işlenmez.

Instagram'ın web arayüzü/oturum davranışı değişebilir ve oturum çerezleri sona erebilir. Entegrasyon gerçek hesapta doğrulanmadan başarılı veya kararlı kabul edilmez. Platformun kullanım şartları, hesap güvenliği ve geçerli hız sınırları gözetilir; erişim engellerini aşma veya gizleme mekanizması geliştirilmez.

## Nihai hedefler

- Tamamı GitHub Actions üzerinde çalışan zamanlanmış otomasyon.
- İlk sürümde tek hesap, daha sonra çoklu hesap desteğine genişleyebilen tasarım.
- Instagram oturum çerezinin GitHub Actions Secrets üzerinden alınması.
- Gemini ile görsel/açıklama bağlamı analizi ve yorum üretimi.
- JSON üzerinden hedef hesap, yorum hesabı, kontrol aralığı, üslup, yorum uzunluğu ve çalışma modu ayarları.
- Yeni gönderi tespiti, tekrar koruması, kuyruk, geçmiş ve hata raporları.
- Başarısız oturum, sona ermiş çerez, geçici ağ hatası ve platform yanıtlarının ayrıştırılması.
- Gizli değerleri loglamayan güvenli çalışma.

## GitHub Secrets

Repository → Settings → Secrets and variables → Actions bölümünde:

| Secret | Açıklama |
|---|---|
| `INSTAGRAM_SESSION_COOKIE` | Instagram oturum çerezi |
| `GEMINI_SESSION_COOKIE` | Gemini web oturum çerezi |

Proje API anahtarı veya API token'ı kullanmayacak; iki servis için de kullanıcı tarafından GitHub Secrets'a eklenen oturum çerezleri hedeflenmektedir. Web oturum çerezleri hassas kimlik bilgileridir. Bunların web arayüzü üzerinden otomatik kullanımının teknik olarak mümkün ve hizmet şartlarına uygun olduğu varsayılmaz; entegrasyon geliştirilmeden önce doğrulanmalıdır. Çerezler birbirinden ayrı tutulur ve asla diğer servise gönderilmez.

Çerez değerini kaynak koda, JSON ayarlarına, commit'e, issue'ya veya loglara yazmayın. Değeri Gemini'ye göndermeyin. Workflow loglarında HTTP başlıkları, cookie değerleri veya tam istek nesneleri yazdırılmamalıdır. Çerez sızarsa GitHub Secret'ı güncelleyin ve Instagram oturumunu güvenlik ayarlarından sonlandırıp yenileyin.

GitHub Actions makineleri geçicidir. Oturum çerezinin kalıcı depolamaya yazılması gerekmez; her çalışmada Secret'tan belleğe alınmalı ve işlem sonunda bellek kapsamından çıkarılmalıdır. Çerez süresi dolarsa otomasyon güvenli biçimde durmalı ve hata raporu vermelidir.

## Yapılandırma

Örnek dosya: `config/settings.example.json`. Gerçek ayarlar `config/settings.json` içinde tutulabilir; bu dosya .gitignore kapsamındadır. Hiçbir gizli değer JSON'a yazılmaz.

## Depo yapısı

```text
coment/
├── .github/workflows/monitor.yml
├── config/settings.example.json
├── core/
│   ├── instagram_session.py
│   ├── instagram_monitor.py
│   ├── gemini_session.py
│   ├── content_analyzer.py
│   ├── comment_generator.py
│   ├── comment_validator.py
│   └── comment_manager.py
├── database/
│   ├── state.json
│   ├── history.json
│   └── queue.json
├── docs/TODO_MASTER_PROMPT.md
├── tests/
├── main.py
├── requirements.txt
└── README.md
```

## Yol haritası

| Aşama | Kapsam |
|---|---|
| 0 | Python iskeleti, JSON ayarları, secret güvenliği |
| 1 | GitHub Actions zamanlama, manuel tetikleme, cache ve log |
| 2 | Instagram oturum çereziyle oturum kontrolü ve erişim adaptörü |
| 3 | Hedef hesapta yeni gönderi tespiti ve durum saklama |
| 4 | Gemini bağlantısı ve medya/açıklama analizi |
| 5 | Yorum üretimi, doğrulama ve tekrar kontrolü |
| 6 | Otomatik işlem kuyruğu, sonuç takibi ve hata yönetimi |
| 7 | Tek hesap uçtan uca test ve güvenilirlik |
| 8 | Çoklu hesap desteği |
| 9 | İzleme, raporlama ve canlıya hazırlık |

Ayrıntılı görevler: [docs/TODO_MASTER_PROMPT.md](docs/TODO_MASTER_PROMPT.md).

## Kurulum

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/settings.example.json config/settings.json
```

Gerçek Secret değerlerini yerel dosyalara veya repoya eklemeyin. GitHub Actions Secrets kullanın.

## Geliştirme ilkeleri

- Önce mevcut dosyaları oku, sonra değiştir.
- Gerçek hesapla doğrulanmamış entegrasyonu çalışıyor olarak sunma.
- Çerez, oturum çerezi veya kişisel veriyi loglama.
- Hata ve oturum süresi dolma durumunda körlemesine tekrar deneme yapma.
- Aynı gönderiyi/yorumu iki kez işleme.
- Her aşamada testleri çalıştır ve gerçek sonuçları raporla.
- Kullanıcının istediği nihai hedef tam otonom çalışmadır; test aşamaları tamamlandıkça manuel onay bağımlılığı kaldırılabilir. Platform ve hesap güvenliği kısıtları her zaman geçerlidir.

## Lisans

Lisans henüz belirlenmedi.
