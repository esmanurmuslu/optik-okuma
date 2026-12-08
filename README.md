# optik-okuma

ZipGrade benzeri optik okuma sistemi — Görüntü İşleme dersi projesi.
Telefona uygulama kurulmaz: telefon tarayıcıdan siteyi açar, kâğıdın fotoğrafını çeker, sunucu OpenCV ile okur.

## Çalıştırma

```bash
pip install -r requirements.txt
python app.py
```

Terminalde iki adres yazar:

- Bilgisayarda: `http://localhost:8080`
- Telefonda: `http://<bilgisayarın-IP'si>:8080` (telefon ve bilgisayar **aynı Wi-Fi**'de olmalı)

> Telefondan açılmazsa bilgisayarın güvenlik duvarı 8080 portuna izin vermiyordur.
> Sınıf ağlarında cihazlar birbirini görmeyebilir; bu durumda telefondan hotspot açıp bilgisayarı ona bağla.

## Kullanım akışı

1. **Yeni sınav:** sınav adı, soru sayısı, şık sayısı (2–8) ve öğrenci no hane sayısını seç. Form canlı önizlenir.
   Seçim kâğıda sığmıyorsa site nedenini ve sığan en fazla soru sayısını söyler (ör. 4–5 şıkta 108, 8 şıkta 54 soru).
2. **Cevap anahtarı:** doğru şıklara dokun, ya da doğru cevaplarla doldurulmuş formun fotoğrafını çekip anahtarı otomatik al.
   Boş bırakılan soru puanlanmaz. Anahtarı sonradan değiştirirsen eski okumalar da yeni anahtarla yeniden puanlanır.
3. **Formu yazdır:** PDF/PNG indir, A4 olarak yazdır, öğrencilere dağıt.
4. **Okut:** telefondan kâğıdın fotoğrafını çek (veya galeriden birden fazla seç). Doğru/yanlış/boş işaretli sonuç anında gelir.
   Okunamayan öğrenci no hanesi (`?`) elle düzeltilebilir.
5. **Sonuçlar:** tablo, ortalama ve Excel'de doğrudan açılan CSV.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `form_ayar.py` | `Duzen` sınıfı: soru/şık/hane sayısından sütun, satır, baloncuk boyutu ve aralıkları hesaplar |
| `form_olustur.py` | Boş formu çizer (PNG/PDF); test için dolu form ve "telefon fotoğrafı" üretir |
| `optik_okuma.py` | Görüntü işleme: köşe bulma → perspektif düzeltme → yön bulma → baloncuk doluluğu → puanlama |
| `app.py` | Flask web sitesi ve API |
| `templates/`, `static/` | Arayüz (mobil öncelikli, saf HTML/CSS/JS) |
| `test_okuma.py`, `test_web.py` | Otomatik testler |

## Okuma hattı (rapor için)

1. **Küçültme:** fotoğraf en uzun kenarı 1800 px olacak şekilde küçültülür.
2. **Köşe bulma:** Gaussian bulanıklık + Otsu eşikleme → kontur → alan, kareye benzerlik (en/boy oranı, dolgunluk) ve koyuluk filtresi → görüntü köşelerine en yakın 4 aday.
3. **Perspektif düzeltme:** 4 köşe `getPerspectiveTransform` ile 794×1123 px'lik düz A4'e çevrilir.
4. **Yön bulma:** 4 köşe kare aynı olduğundan kâğıt 90° dönük çekilmiş olabilir. 4 dönüşün hepsi denenir; üst bilgi tablosunun çizgilerinin üstüne en çok mürekkep düşen yön seçilir.
5. **Koyuluk haritası:** kâğıdın arka plan rengi morfolojik kapama (closing) ile kestirilir, her piksel arka plana oranlanır (0 = kâğıt rengi, 1 = simsiyah). İkili eşik kullanılmadığı için gölge, ışık farkı, bulanıklık ve soluk kalem daha az sorun çıkarır.
6. **Baloncuk okuma:** her baloncuğun merkezi `Duzen`den bilinir; iç dairedeki ortalama koyuluk ölçülür. Formdaki tüm baloncukların alt çeyreği "boş baloncuk seviyesi" (taban) kabul edilir. Taban + `ISARET_FARKI` (0,12) ve satırdaki en koyunun %60'ı aşılırsa işaretli sayılır. Hiçbiri yoksa boş, birden fazlası varsa çift işaret.

## Testler

```bash
python test_okuma.py   # farklı soru/şık sayıları, eğik ve 90/180/270° dönük çekimler
python test_web.py     # tüm API uçları, HEIC dahil (geçici klasörde çalışır)
python test_zor.py     # soluk kalem, gölge, bulanıklık, düşük çözünürlük, çok karanlık/parlak çekimler
```

Komut satırından tek fotoğraf okumak da mümkün: `python optik_okuma.py foto.jpg --soru 40 --sik 5 --anahtar ABCDE...`

## Fotoğraf formatları

Site, fotoğrafı yüklemeden önce tarayıcıda JPEG'e çevirip küçültür (HEIC dahil). Tarayıcı çeviremezse sunucu `pillow-heif` ile HEIC'i kendisi açar.

## Bilinen sınırlar

- Kâğıt ~45° gibi çok eğik çevrilmişse köşe sıralaması bozulabilir (90° katları sorun değil).
- Çok soluk işaretler okunmuyorsa ya da silgi izleri işaretli sayılıyorsa `form_ayar.py` içindeki `ISARET_FARKI` ayarlanır (küçültmek hassaslığı artırır).
- Sitede kullanıcı girişi yok; sadece güvendiğin yerel ağda çalıştır, internete açma.
## Son eklenenler
- Formun altındaki nokta dizisi düzeni (soru/şık/hane) taşır; yanlış sınava okutulan kâğıt reddedilir. (Eski basılmış formlarda nokta yoktur, kontrol atlanır; yeni formu yazdır.)
- Aynı öğrenci numarası artık kaydı silmez; ⚠ ile işaretlenir, fazlayı sen silersin.
- Elle soru düzeltme, yanlış cezası (net), .xlsx çıktısı, soru bazlı doğru %, CSV'de "Uyarı" sütunu.
- Erişim şifresi: `set OPTIK_PIN=1234` (Windows) / `export OPTIK_PIN=1234` sonra `python app.py`; tarayıcı şifre sorar (kullanıcı adı boş olabilir).
- Okuma eşiği: boş baloncuk seviyesine +0,12 ve satırdaki en koyunun %72'si. Öğrenci no ve sorular için ayrı taban kullanılır.

