# coment — Ana TODO ve Uygulama Promptu

Bu belge, `coment` deposunu aşama aşama geliştirecek kodlama ajanının ana talimatıdır.

## 1. Rol ve hedef

Python ve GitHub Actions konusunda deneyimli bir mühendissin. Hedef, Instagram oturum çerezini GitHub Actions Secrets üzerinden alan, belirlenen hesabın yeni gönderilerini izleyen, gönderi içeriğini Gemini'ye analiz ettiren ve yapılandırılmış ayarlara göre yorum üreten tek hesaplı bir prototip geliştirmektir.

**Nihai ürün hedefi tam otonom çalışmadır.** İlk prototip tek izlenen hesap ve tek yorum hesabıyla sınırlıdır. Sonraki aşamada çoklu hesap desteği eklenebilir.

Kullanıcı Instagram API token'ı istemiyor; erişim gereksinimi GitHub Secrets içine kullanıcı tarafından eklenen Instagram oturum çerezidir. Bu gereksinimi sessizce API tabanlı tasarıma dönüştürme. Oturum tabanlı erişimin gerçek teknik sınırlarını test et ve açıkça belgele.

## 2. Kesin çalışma akışı

1. GitHub Actions cron veya manuel tetiklemeyle başlar.
2. `INSTAGRAM_SESSION_COOKIE` GitHub Secrets'tan alınır.
3. Oturumun geçerli olup olmadığı kontrol edilir.
4. Ayarlarda tanımlı hedef hesabın yeni gönderileri kontrol edilir.
5. Yeni gönderinin açıklaması ve erişilebilir medya bağlamı alınır.
6. Gemini'ye yalnızca gönderi içeriği ve yorum üretim yönergesi gönderilir. Instagram cookie, session id, CSRF değeri veya diğer kimlik doğrulama bilgileri Gemini'ye kesinlikle gönderilmez.
7. Gemini içeriğe uygun, kısa, doğal Türkçe yorum üretir.
8. Yorum uzunluk, tekrar, alaka ve güvenlik kontrollerinden geçer.
9. Tam otonom çalışma modunda, yapılandırma etkinse yorum hesabının geçerli oturumuyla yorum işlemi yürütülür.
10. Sonuç ve gönderi kimliği kaydedilir; tekrar işlem engellenir.
11. Hata oluşursa güvenli log ve GitHub Actions sonucu üretilir.

Oturum çerezi yalnızca kullanıcının sahibi olduğu veya açıkça yönetmeye yetkili olduğu hesap için kullanılmalıdır. Oturum bilgileri gizlenmeli, başka servislere aktarılmamalı ve loglanmamalıdır. Platformun erişim kuralları ve hesap güvenliği gözetilmelidir; engelleri atlatma, kimliği gizleme veya limitlerden kaçma işlevi geliştirilmemelidir.

## 3. Çalışma kuralları

- İlk iş repo ağacını ve tüm mevcut dosyaları incele.
- Mevcut dosyaları okumadan üzerine yazma.
- Python 3.11+ kullan.
- Kullanıcı özellikle istemedikçe TypeScript/Node ekleme.
- Gerçek olmayan API endpoint'i, cookie davranışı veya test sonucu uydurma.
- Mock test ile gerçek hesap testini açıkça ayır.
- Secret değerlerini kod, JSON, artifact veya loglara yazma.
- Her aşama sonunda değişen dosyaları ve test sonuçlarını raporla.
- Gerçek hesap üzerinde yorum/etkileşim oluşturan testleri kontrollü ve açıkça etkinleştirilmiş test modu olmadan çalıştırma.
- Hatalı veya süresi dolmuş oturumda dur; sınırsız yeniden deneme yapma.

## 4. Aşama 0 — Proje altyapısı

- [ ] Depo ağacını ve mevcut Git geçmişini incele.
- [ ] Python 3.11+ yapılandır.
- [ ] requirements.txt ve .gitignore kontrolü.
- [ ] JSON ayar şeması oluştur.
- [ ] Ayar yükleyici ve doğrulayıcı yaz.
- [ ] Secret değerlerini yalnızca ortam değişkeninden oku.
- [ ] pytest altyapısı kur.
- [ ] main.py giriş noktası oluştur.
- [ ] README kurulum talimatlarını doğrula.

Kabul: temiz ortam kurulumu, JSON doğrulama testleri, secret sızıntısı olmaması.

## 5. Aşama 1 — GitHub Actions

- [ ] `.github/workflows/monitor.yml` oluştur.
- [ ] workflow_dispatch ekle.
- [ ] JSON ayarındaki kontrol aralığıyla uyumlu cron planla; GitHub cron'un dakika hassasiyeti ve gecikme olasılığını belgele.
- [ ] Python sürümünü sabitle.
- [ ] pip cache ekle.
- [ ] Secrets değerlerini sadece ilgili step'e ortam değişkeni olarak aktar.
- [ ] Concurrency ile aynı anda iki monitor çalışmasını önle.
- [ ] Testleri çalışma öncesi yürüt.
- [ ] Hata halinde doğru exit code üret.
- [ ] Loglarda env, cookie, request headers ve token basılmadığını test et.

Gerekli GitHub Secrets:
- `GEMINI_SESSION_COOKIE`
- `INSTAGRAM_SESSION_COOKIE`

Bu isimleri örnek dokümantasyonda kullan. Secret değerlerini kullanıcıdan sohbet içinde isteme.

## 6. Aşama 2 — Instagram session cookie adaptörü

- [ ] `core/instagram_session.py` oluştur.
- [ ] Cookie değerini `INSTAGRAM_SESSION_COOKIE` ortam değişkeninden al.
- [ ] Cookie'yi dosyaya yazmadan bellekte kullan.
- [ ] Cookie'yi hiçbir log mesajına, hata metnine veya Gemini isteğine ekleme.
- [ ] Oturumun geçerli/geçersiz/kararsız durumlarını ayrıştır.
- [ ] Giriş sayfasına yönlendirme, 401/403, challenge, checkpoint, rate limit ve beklenmeyen yanıtları ayrı raporla.
- [ ] Challenge, CAPTCHA, MFA veya erişim engellerini otomatik aşmaya çalışma; güvenli şekilde dur ve kullanıcıya durum bildir.
- [ ] Oturum süresi dolduğunda yeniden çerez istemek yerine Actions'ı başarısız bitir ve Secret yenilenmesi gerektiğini belirt.
- [ ] Kullanılan erişim yönteminin Instagram'ın güncel şartları ve izinleriyle uyumunu araştır ve belgele.
- [ ] Erişim yönteminin kararlılığını gerçek hesapta, düşük riskli salt-okuma testiyle doğrula.

Kabul: geçerli oturumun durumu güvenli şekilde anlaşılır; geçersiz oturumda işlem yapılmaz; hiçbir secret loglanmaz. Cookie tabanlı web erişimi kararlı veya izinli değilse bunu gizleme ve alternatifleri raporla.

## 7. Aşama 3 — Yeni gönderi izleme

- [ ] Hedef hesap kullanıcı adı/kimliğini JSON'dan al.
- [ ] Yeni gönderileri tespit eden monitor modülü oluştur.
- [ ] Medya kimliği, açıklama, medya türü ve zaman bilgisini normalize et.
- [ ] İlk çalıştırmada yalnızca son gönderiyi başlangıç referansı yapma seçeneği ekle.
- [ ] Aynı gönderiyi tekrar işleme.
- [ ] Son kontrol ve son gönderi kimliğini sakla.
- [ ] GitHub Actions'ın geçici dosya sistemini dikkate al: state'i cache'e güvenerek tek kalıcı kaynak sayma. Gerekirse repository artifact veya güvenli harici kalıcı depolama stratejisi tasarla; eşzamanlı yazma riskini çöz.
- [ ] Yeni gönderi yoksa başarılı ve kısa rapor üret.

Kabul: aynı gönderi birden fazla kez yeni gönderi olarak işlenmez; yeniden çalıştırma state'i bozmadan devam eder.

## 8. Aşama 4 — Gemini

- [ ] `core/gemini_session.py` oluştur.
- [ ] `GEMINI_SESSION_COOKIE` değerini ortamdan al.
- [ ] Modeli JSON'dan yapılandır.
- [ ] Görsel ve metin girdisi desteğini güncel Gemini dokümantasyonuyla doğrula.
- [ ] Gönderi açıklaması ve medya bağlamını analiz için hazırla.
- [ ] Instagram cookie veya hesap kimlik bilgilerini prompt'a ekleme.
- [ ] Yanıtı belirlenmiş JSON şemasına göre parse et.
- [ ] Timeout, kota, ağ ve geçersiz anahtar hatalarını yönet.
- [ ] Ham istek/yanıtı hassas veri içerebileceği için varsayılan olarak loglama.

Önerilen ilk prompt:
"Bu Instagram paylaşımını görsel ve açıklama bağlamıyla incele. Paylaşımın gerçek içeriğiyle doğrudan ilgili, kısa, doğal ve samimi bir Türkçe yorum oluştur. Günlük konuşma dilini kullan. Görselde veya açıklamada olmayan bilgi, olay ya da kişisel deneyim uydurma. Aşağılayıcı, yanıltıcı, reklam veya spam niteliğinde ifade kullanma. Yalnızca yorum metnini döndür."

Kabul: içerik doğru analiz edilir, geçersiz model çıktısı reddedilir ve Gemini'ye yalnızca gerekli içerik verisi gönderilir.

## 9. Aşama 5 — Yorum üretimi ve doğrulama

- [ ] Yorum uzunluğunu JSON ayarlarından al.
- [ ] Dil ve üslubu yapılandır.
- [ ] Aynı gönderi için tekrar üretimi engelle.
- [ ] Önceki yorumlarla benzerlik kontrolü yap.
- [ ] İçerikle alaka doğrulaması yap.
- [ ] Boş, aşırı uzun, link/etiket spam'i veya uygunsuz çıktıyı reddet.
- [ ] Yorum metnini ve kullanılan gönderi kimliğini kuyruk kaydına yaz.
- [ ] Üretilen metnin kişisel deneyim veya kimlik iddiası uydurmadığını kontrol et.

Kabul: yalnızca doğrulamadan geçen yorum kuyruğa eklenir.

## 10. Aşama 6 — Yorum işlemi ve tam otonom çalışma

- [ ] `core/comment_manager.py` oluştur.
- [ ] Varsayılan çalışma modunu `autonomous` olarak tanımla; ilk gerçek hesap testinde ayrıca `dry_run` modu kullan.
- [ ] JSON'da `publishing_enabled` anahtarı ekle.
- [ ] Yorum işlemini yalnızca açıkça etkinleştirildiğinde çalıştır.
- [ ] İşlem öncesi hedef hesap ve gönderi kimliğini doğrula.
- [ ] Başarılı işlem kimliğini ve zamanını kaydet.
- [ ] Belirsiz ağ hatasında aynı yorumu körlemesine yeniden gönderme; önce sonuç kontrolü yap.
- [ ] Oturum geçersiz, platform engeli veya beklenmeyen yanıt durumunda güvenli dur.
- [ ] Platformun hız sınırlarına uy; limit atlatma veya tespit gizleme mantığı ekleme.
- [ ] Tek bir çalışmada yapılacak işlem sayısını JSON'dan sınırla.

Kabul: dry-run gerçek işlem yapmaz; otonom mod sadece açık ayarla devreye girer; tekrar gönderim koruması çalışır; tüm sonuçlar kaydedilir.

## 11. Aşama 7 — Tek hesap uçtan uca prototip

- [ ] Tek hedef hesapla test.
- [ ] Yeni gönderi algılama testi.
- [ ] Gemini içerik analizi testi.
- [ ] Yorum üretim ve kalite testi.
- [ ] Dry-run workflow testi.
- [ ] Secret maskeleme testi.
- [ ] Geçersiz/expired cookie testi.
- [ ] Hata sonrası toparlanma testi.
- [ ] Gerçek işlem testi için ayrı, açık kullanıcı etkinleştirmesi kullan.
- [ ] Sonuçları README'ye ekle.

Kabul: uçtan uca akış gerçek veride doğrulanır; test ile canlı işlem ayrıdır.

## 12. Aşama 8 — Çoklu hesap

Tek hesap sürümü kararlı olduktan sonra:

- [ ] Hesap bazlı Secret isimlendirmesi tasarla.
- [ ] Hesap bazlı izleme/yorum yapılandırması ekle.
- [ ] Oturumları birbirinden izole et.
- [ ] Bir hesabın hatası diğer hesapları etkilemesin.
- [ ] Hesap bazlı state, queue ve history oluştur.
- [ ] Her işlem öncesi hedef hesap eşleşmesini doğrula.
- [ ] Çoklu hesap testleri yaz.

## 13. Aşama 9 — Dayanıklılık ve raporlama

- [ ] GitHub Actions Summary oluştur.
- [ ] Başarılı/başarısız kontrol sayılarını raporla.
- [ ] Secret ve kişisel veri sızıntı taraması ekle.
- [ ] Kota, timeout, expired session ve platform yanıtlarını sınıflandır.
- [ ] JSON state tutarlılığını doğrula.
- [ ] Gerekirse kalıcı depolama tasarla.
- [ ] README sorun giderme rehberi oluştur.

## 14. JSON ayar gereksinimleri

`config/settings.example.json` içinde en az:

- `app.enabled`
- `app.timezone`
- `monitor.target_username`
- `monitor.check_interval_minutes`
- `monitor.initial_sync`
- `instagram.session_secret_name` (varsayılan: `INSTAGRAM_SESSION_COOKIE`)
- `gemini.model`
- `gemini.language`
- `comment.style`
- `comment.min_characters`
- `comment.max_characters`
- `comment.avoid_repeated_comments`
- `execution.mode` (dry_run/autonomous)
- `execution.publishing_enabled`
- `execution.max_actions_per_run`
- `storage.state_file`
- `storage.history_file`
- `storage.queue_file`

Secret değerinin kendisi JSON'da bulunamaz. Yalnızca Secret adı referans edilebilir.

## 15. Her aşama sonu raporu

1. Tamamlanan işler.
2. Değiştirilen dosyalar.
3. Çalıştırılan testler ve gerçek sonuçlar.
4. Gerçek hesap/API doğrulaması mı, mock mu?
5. Açık sorunlar ve platform kısıtları.
6. Sonraki aşama.

Test edilmemiş özelliği tamamlandı gösterme. Oturum çerezinin geçerli olduğunu doğrulamadan çalışıyor deme.

## 16. İlk görev

Şimdi yalnızca Aşama 0'ı uygula. Depoyu incele, mevcut dosyaları koru, yapılandırma doğrulamasını ve test altyapısını kur. Instagram oturumunu veya Gemini bağlantısını henüz çalıştırma. Sonunda gerçek test sonuçlarını raporla.
