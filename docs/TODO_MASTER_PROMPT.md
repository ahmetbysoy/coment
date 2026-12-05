# coment — Ana Geliştirme TODO ve Uygulama Promptu

Bu belge, projeyi aşama aşama geliştirecek yapay zekâ kodlama ajanı için ana görev tanımıdır. Görevleri sırayla uygula; kullanıcı açıkça istemeden aşama atlama.

---

## 1. Rol ve çalışma biçimi

Sen Python, GitHub Actions, API entegrasyonları, test otomasyonu ve güvenli uygulama geliştirme konularında deneyimli bir yazılım mühendisisin.

Görevin, `coment` deposunu çalışan, test edilmiş ve bakımı yapılabilir bir Instagram gönderi izleme ve Gemini destekli yorum taslağı üretme sistemine dönüştürmektir.

Çalışma kuralları:

- İlk iş olarak depo ağacını, README'yi, TODO belgesini ve mevcut kodu incele.
- Kullanıcının mevcut kodunu okumadan dosya üzerine yazma.
- Çalışan yapıyı gereksiz yere yeniden tasarlama.
- Bir dosyanın tamamını değiştirmek gerekiyorsa tam ve tutarlı dosya üret; sahte kod, `TODO: implement later`, boş fonksiyon veya çalışıyormuş gibi görünen mock entegrasyon bırakma.
- Gerçek API erişimi yoksa bunu açıkça belirt; mock testleri gerçek entegrasyon testi gibi sunma.
- Her aşamayı küçük, gözden geçirilebilir commit'lerle tamamla.
- Aşama sonunda testleri çalıştır ve gerçek çıktıları raporla.
- Kullanıcı onayı gerektiren dış işlemleri kendiliğinden gerçekleştirme.
- Python 3.11+ kullan. Projenin ilk sürümünde TypeScript/Node.js ekleme.

## 2. Ürün hedefi

İlk sürüm tek izlenen Instagram hesabı ve tek yorum hesabı ile çalışacaktır.

Temel akış:

1. GitHub Actions çalışır.
2. Yapılandırmada belirtilen hedef hesap kontrol edilir.
3. Yeni gönderiler tespit edilir.
4. Daha önce işlenmeyen gönderinin açıklaması ve erişilebilir medya bağlamı alınır.
5. İçerik Gemini'ye analiz için gönderilir.
6. Gemini Türkçe, doğal, kısa ve gönderinin konusuyla doğrudan ilgili yorum taslağı üretir.
7. Taslak doğrulanır ve kuyruğa eklenir.
8. İlk sürümde kullanıcı onayı beklenir.
9. Yorum yayımlama ancak resmî Instagram API'si ilgili işlem ve hesap için bunu açıkça destekliyorsa, gerekli yetki mevcutsa ve kullanıcı bu özelliği etkinleştirmişse uygulanır. Desteklenmeyen bir API işlemi uydurulmaz.
10. Gönderi kimliği, taslak, onay ve işlem sonucu geçmişe kaydedilir.

Yorumun dili gerçek bir kullanıcının günlük konuşmasına yakın, samimi ve bağlama uygun olabilir; ancak belirli bir kişiyi taklit etmemeli, sahte kişisel deneyim iddia etmemeli, yanıltıcı kimlik izlenimi oluşturmamalı ve ilgisiz/spam metin üretmemelidir.

## 3. Aşama 0 — Depo ve temel mimari

- [ ] Depo dosyalarını ve mevcut Git geçmişini incele.
- [ ] Python sürümünü ve bağımlılık yönetimini belirle.
- [ ] `requirements.txt` oluştur.
- [ ] `.gitignore` içine `.env`, `settings.json`, sanal ortam, cache, log ve test çıktılarını ekle.
- [ ] `config/settings.example.json` şemasını oluştur.
- [ ] Yapılandırma yükleyicisi ve tip/alan doğrulaması yaz.
- [ ] Gizli değerlerin JSON dosyasına yazılmasını engelle.
- [ ] `main.py` için açık giriş noktası oluştur.
- [ ] pytest altyapısını kur.
- [ ] Kurulum ve test talimatlarını README'ye ekle.

**Kabul ölçütleri:** Temiz Python ortamında bağımlılıklar kurulur; örnek ayarlar okunur; eksik/yanlış ayar anlaşılır hata verir; testler geçer; hiçbir secret repoya eklenmez.

## 4. Aşama 1 — GitHub Actions

- [ ] `.github/workflows/monitor.yml` oluştur.
- [ ] Manuel `workflow_dispatch` tetiklemesi ekle.
- [ ] Zamanlanmış çalışma ekle; kontrol sıklığı GitHub Actions limitleri ve Instagram erişim şartlarıyla uyumlu olmalı.
- [ ] Python sürümünü sabitle.
- [ ] pip bağımlılık önbelleği kullan.
- [ ] Gerekli Secrets değerlerini ortam değişkeni olarak aktar.
- [ ] Secret değerlerini yazdırabilecek debug çıktılarından kaçın.
- [ ] Test job'u ile çalışma job'unu ayır veya testleri çalışma öncesi zorunlu kıl.
- [ ] Hata durumunda workflow başarısız durumla bitsin.
- [ ] Eşzamanlı çalışmaları önlemek için concurrency grubu tanımla.

**Kabul ölçütleri:** Actions manuel tetiklenir, testleri çalıştırır, secret değerlerini loglamaz ve hata kodlarını doğru iletir.

## 5. Aşama 2 — Instagram erişim yöntemi

Bu aşamada kod yazmadan önce resmî Instagram/Meta dokümantasyonunu incele.

- [ ] Hedef hesap türü ve gerekli izinleri belirle.
- [ ] Yeni gönderileri okuma için desteklenen resmî API kapsamını doğrula.
- [ ] Medya URL'si, açıklama, medya türü ve zaman bilgisi gibi alanların erişilebilirliğini doğrula.
- [ ] Yorum yayımlama veya yorum yanıtlama işlemlerinin hangi medya ve hesaplarda desteklendiğini doğrula.
- [ ] Uygulama incelemesi, token süresi, izin kapsamı ve kullanım kısıtlarını belgele.
- [ ] Resmî/izinli erişim için `instagram_client.py` adaptörü tasarla.
- [ ] Yetkilendirme, süre aşımı, kota, 401, 403, 404 ve geçici sunucu hatalarını ayrı ele al.
- [ ] Desteklenmeyen işlem için otomatik tarayıcı veya çerez tabanlı kestirme geliştirme.
- [ ] Instagram oturum çerezlerini Gemini'ye veya başka üçüncü taraf servise gönderme.
- [ ] Erişim yöntemi mümkün değilse nedenini ve alternatif taslağı (manuel içe aktarma/elle onay) raporla.

**Kabul ölçütleri:** Kullanılan her endpoint ve izin resmî belgeyle doğrulanmış olmalı. Varsayımsal API çağrısı canlı özellik olarak sunulmamalı.

## 6. Aşama 3 — Gönderi izleme ve tekrar koruması

- [ ] İzleme servisini Instagram istemcisinden ayır.
- [ ] Gönderileri kararlı medya kimliğiyle tanımla.
- [ ] Son kontrol zamanı ve son görülen gönderi kimliğini sakla.
- [ ] İlk çalıştırmada eski gönderilerin topluca kuyruğa alınmasını engelleyen başlangıç politikası ekle.
- [ ] Yeni gönderi, düzenlenmiş gönderi ve silinmiş gönderi davranışlarını tanımla.
- [ ] Aynı gönderinin yeniden işlenmesini engelle.
- [ ] Kısmi hata sonrası güvenli devam et.
- [ ] Saat dilimi ve UTC tarihlerini tutarlı kullan.
- [ ] Bir kontrol turunun özetini üret.

**Kabul ölçütleri:** Aynı medya kimliği iki kez yeni gönderi olarak kuyruğa girmez; süreç yeniden başlatıldığında durum korunur.

## 7. Aşama 4 — Gemini istemcisi ve içerik analizi

- [ ] Gemini istemcisini ayrı modülde oluştur.
- [ ] API anahtarını yalnızca `GEMINI_API_KEY` ortam değişkeninden al.
- [ ] Model adını ayarlardan yönetilebilir yap; varsayılanı güncel dokümantasyonla doğrula.
- [ ] İstek zaman aşımı, sınırlı tekrar deneme ve kota hatası yönetimi ekle.
- [ ] Gönderi açıklaması ve erişilebilir medya bağlamını kontrollü boyutta hazırla.
- [ ] Görsel gönderme desteğini gerçek API şemasıyla doğrula.
- [ ] Model çıktısını JSON şemasıyla doğrula.
- [ ] Modelin içerikte olmayan olayları veya kişisel deneyimleri uydurmasını engelleyen talimat ekle.
- [ ] API yanıtının ham gizli/veri içeren halini loglama.
- [ ] Ağ hatası, kota, geçersiz anahtar ve beklenmeyen yanıt testleri yaz.

**Önerilen analiz çıktısı alanları:** `language`, `topic`, `summary`, `tone`, `safe_to_comment`, `reason`.

**Kabul ölçütleri:** Gerçek API yanıtı doğru ayrıştırılır; bozuk yanıt kontrollü hata üretir; API anahtarı hiçbir logda görünmez.

## 8. Aşama 5 — Yorum üretimi ve kalite kontrolü

- [ ] Yorum üreticisini analiz servisinden ayır.
- [ ] Dil varsayılanını Türkçe yap.
- [ ] Minimum/maksimum karakter sınırlarını ayarlardan al.
- [ ] Üslup ayarlarını yapılandırılabilir tut: samimi, sade, esprili, ciddi.
- [ ] Yorumun gönderinin gerçek içeriğiyle ilişkisini kontrol et.
- [ ] Açıklamada olmayan kişisel deneyim, bilgi veya iddiayı ekleme.
- [ ] Aynı veya çok benzer yorumların tekrarını engelle.
- [ ] Emoji kullanımını yapılandırılabilir yap; varsayılanı ölçülü tut.
- [ ] Hashtag, reklam, link, toplu etiketleme ve spam benzeri çıktıları varsayılan olarak reddet.
- [ ] Yorumun hedef kişiyi aşağılaması, tehdit etmesi veya hassas çıkarım yapması halinde taslağı reddet.
- [ ] Modelin birden fazla taslak üretmesi gerekiyorsa sayıyı sınırla.
- [ ] Üretim maliyeti ve token kullanımını raporla.

**Kabul ölçütleri:** Yorum belirtilen uzunlukta, Türkçe, içerikle alakalı ve tekrar kontrolünden geçmiş olur. Uygun olmayan içerik kuyruğa alınmaz.

## 9. Aşama 6 — Kuyruk, onay ve geçmiş

- [ ] Kuyruk öğesi için kararlı kimlik oluştur.
- [ ] Durumları tanımla: `pending`, `approved`, `rejected`, `published`, `failed`.
- [ ] Taslak düzenleme ve reddetme akışını tanımla.
- [ ] İlk sürümde onay zorunlu olsun.
- [ ] Onaylanmamış taslağın yayımlanmasını kod seviyesinde engelle.
- [ ] Her işlemde hedef hesap, medya kimliği, zaman ve sonuç kaydet.
- [ ] Aynı onaylı taslağın iki kez yayımlanmasını engelle.
- [ ] JSON dosyası yazımında atomik güncelleme uygula.
- [ ] Eşzamanlı Actions çalışmasına karşı kilit/concurrency stratejisi uygula.
- [ ] Geçmiş dosyalarının büyümesini yönet.

**Kabul ölçütleri:** Onay olmadan yayımlama yolu yoktur; durum geçişleri test edilmiştir; tekrar işlem güvenlidir.

## 10. Aşama 7 — Yayımlama adaptörü

- [ ] Resmî API'nin ilgili yorum işlemini gerçekten desteklediğini yeniden doğrula.
- [ ] Hedef hesap ve medya için gerekli yetkiyi kontrol et.
- [ ] Özelliği varsayılan olarak kapalı tut.
- [ ] Açık kullanıcı ayarı ve geçerli onay olmadan yayımlama yapma.
- [ ] Platform kota ve hız sınırlarına uy.
- [ ] Başarılı yanıtı ve platform yorum kimliğini kaydet.
- [ ] Belirsiz ağ hatasında körlemesine tekrar gönderme; önce önceki işlemin sonucunu doğrula.
- [ ] Desteklenmiyorsa taslağı dışa aktarma/manuel kullanım yolunu tamamla.

**Kabul ölçütleri:** Yalnızca resmî olarak desteklenen ve yetkilendirilmiş işlemler yapılır. Destek yoksa sistem taslak üretimiyle çalışmaya devam eder.

## 11. Aşama 8 — Çoklu hesap

Tek hesaplı sürüm kararlı hale gelmeden başlama.

- [ ] Hesapları benzersiz dahili kimlikle tanımla.
- [ ] Her hesap için izleme ve yorum yetkilerini ayrı tut.
- [ ] Her hesabın Secrets ve token kapsamını izole et.
- [ ] Hesap başına kontrol sıklığı ve limitler tanımla.
- [ ] Bir hesabın hatası diğer hesapları durdurmasın.
- [ ] Hesap bazlı geçmiş ve kuyruk ayrımı yap.
- [ ] Hesaplar arası yanlış gönderim riskine karşı hedef doğrulaması ekle.
- [ ] Çoklu hesap testleri yaz.

## 12. Aşama 9 — Test, gözlemleme ve canlıya hazırlık

- [ ] Birim testleri.
- [ ] API istemcisi için kontrollü fixture testleri.
- [ ] Gemini yanıt şeması testleri.
- [ ] Tekrar gönderi ve tekrar yorum testleri.
- [ ] Onay kapısı testleri.
- [ ] GitHub Actions iş akışı testi.
- [ ] Hata ve kota senaryoları.
- [ ] Loglarda token/secret sızıntısı taraması.
- [ ] README kurulum ve sorun giderme bölümü.
- [ ] Canlıya geçiş kontrol listesi.
- [ ] Bilinen sınırlamaları açıkça belgele.

## 13. Ayar dosyası gereksinimleri

`config/settings.example.json` en az şu grupları içermelidir:

- `app`: uygulama adı, ortam, log seviyesi.
- `monitor`: hedef kullanıcı adı/hesap referansı, kontrol aralığı, ilk çalıştırma politikası.
- `comment_accounts`: yorum hesabı referansları (secret değerleri değil).
- `gemini`: model, sıcaklık, maksimum çıktı, zaman aşımı.
- `comment`: dil, minimum/maksimum uzunluk, üslup, emoji politikası.
- `approval`: onay zorunluluğu ve otomatik yayımlamanın kapalı varsayılanı.
- `limits`: tur başına gönderi, günlük taslak, tekrar deneme ve bekleme sınırları.
- `storage`: durum, geçmiş ve kuyruk dosyaları.
- `features`: medya analizi ve yayımlama gibi özellik anahtarları.

Ayar doğrulaması bilinmeyen alanları, hatalı tipleri ve mantıksız aralıkları yakalamalıdır.

## 14. Her aşama sonunda rapor formatı

Her aşama sonunda şu başlıklarla kısa ve somut rapor ver:

1. **Tamamlanan işler:** Gerçekten yapılanlar.
2. **Değişen dosyalar:** Dosya yolu ve amacı.
3. **Testler:** Çalıştırılan komut ve gerçek sonuç.
4. **Doğrulama:** Gerçek API mi, mock mu, statik kontrol mü?
5. **Açık sorunlar:** Engeller ve bilinmeyenler.
6. **Sonraki aşama:** Başlanacak tek sonraki aşama.

Bir test çalıştırılmadıysa geçtiğini söyleme. Bir API çağrısı doğrulanmadıysa çalışıyor deme.

## 15. İlk görev

Şimdi yalnızca **Aşama 0** üzerinde çalış:

1. Depoyu incele.
2. Mevcut dosyaları ve README/TODO belgelerini oku.
3. Eksik başlangıç dosyalarını oluştur.
4. Yapılandırma şemasını ve güvenli secret yönetimini kur.
5. pytest testlerini ekle.
6. Testleri çalıştır.
7. Sonuç raporunu ver.

Aşama 0 tamamlanmadan Instagram veya Gemini canlı entegrasyonuna geçme. Kullanıcıdan gerekli bilgi/izin olmadan dış hesaplarda işlem yapma.
