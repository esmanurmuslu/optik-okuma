"""
Optik okuma (köşe kareli form, çoklu sütun, öğrenci no, dinamik soru/şık sayısı)

Web sitesi bu dosyadaki fonksiyonları kullanır. Komut satırından da çalışır:
    python optik_okuma.py ornek_form.jpg --soru 30 --sik 4 --anahtar BDAC...
    python optik_okuma.py ornek_form.jpg --anahtarsiz
    python optik_okuma.py http://TELEFON_IP:8080/video     ('s' ile kare al, 'q' ile çık)
    python optik_okuma.py 0                                (bilgisayar / sanal webcam)
"""
import argparse
import io
import sys
import cv2
import numpy as np
import form_ayar as A

MAX_KENAR = 1800   # telefon fotoğrafları bu boyuta küçültülür (hız + sabit eşikler için)


class FormHatasi(Exception):
    """Form okunamadığında (köşeler bulunamadı vb.) fırlatılır; mesaj kullanıcıya gösterilir."""


# ---------------------------------------------------------------- görüntü yükleme
def goruntu_yukle(veri):
    """Bayt dizisinden (yüklenen dosya) görüntü açar.
    Önce OpenCV (JPEG/PNG...; EXIF dönüşünü kendisi uygular), olmazsa Pillow (HEIC/HEIF, WebP, TIFF...)."""
    img = cv2.imdecode(np.frombuffer(veri, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        img = _pillow_ile_ac(veri)
    if img is None:
        raise FormHatasi("Dosya görüntü olarak açılamadı. Telefon fotoğrafı HEIC ise kamera ayarından "
                         "'En uyumlu' (JPEG) formatı seç ya da fotoğrafı doğrudan siteden çek.")
    return kucult(img)


def _pillow_ile_ac(veri):
    try:
        from PIL import Image, ImageOps
        try:                                   # iPhone HEIC/HEIF için (pip install pillow-heif)
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            pass
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(veri))).convert("RGB")
        return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
    except Exception:
        return None


def kucult(img):
    h, w = img.shape[:2]
    olcek = MAX_KENAR / max(h, w)
    if olcek < 1:
        img = cv2.resize(img, (int(w * olcek), int(h * olcek)), interpolation=cv2.INTER_AREA)
    return img


# ---------------------------------------------------------------- köşe bulma
def kose_sirala(noktalar):
    """4 köşe noktasını [sol üst, sağ üst, sağ alt, sol alt] sırasına dizer."""
    pts = np.array(noktalar, dtype=np.float32)
    toplam = pts.sum(axis=1)
    fark = np.diff(pts, axis=1).reshape(-1)

    sol_ust = pts[np.argmin(toplam)]
    sag_alt = pts[np.argmax(toplam)]
    sag_ust = pts[np.argmin(fark)]
    sol_alt = pts[np.argmax(fark)]
    return np.float32([sol_ust, sag_ust, sag_alt, sol_alt])


def _kare_adaylari(gray, ikili, kagit_parlakligi):
    """İkili görüntüdeki, siyah köşe karesine benzeyen konturların (merkez, alan) listesi."""
    cnts = cv2.findContours(ikili, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[-2]
    img_alan = gray.shape[0] * gray.shape[1]
    adaylar = []
    for c in cnts:
        alan = cv2.contourArea(c)
        if not (0.0004 * img_alan < alan < 0.02 * img_alan):
            continue
        (cx, cy), (rw, rh), _ = cv2.minAreaRect(c)
        if rw == 0 or rh == 0 or not (0.7 < rw / rh < 1.43):
            continue
        if alan / (rw * rh) < 0.85:
            continue
        maske = np.zeros(gray.shape, np.uint8)
        cv2.drawContours(maske, [c], -1, 255, -1)
        if cv2.mean(gray, mask=maske)[0] > 0.45 * kagit_parlakligi:
            continue
        adaylar.append((cx, cy, alan))
    return adaylar


def _dortlu_sec(adaylar, iw, ih):
    """Alanları birbirine yakın kareler arasından görüntü köşelerine en yakın 4'ünü seçer."""
    if len(adaylar) < 4:
        return None
    en_iyi = []
    for _, _, a0 in adaylar:
        grup = [p for p in adaylar if 0.3 * a0 <= p[2] <= 3.3 * a0]
        if len(grup) > len(en_iyi):
            en_iyi = grup
    if len(en_iyi) < 4:
        return None
    secilen = []
    for hx, hy in [(0, 0), (iw, 0), (iw, ih), (0, ih)]:
        p = min(en_iyi, key=lambda p: (p[0] - hx) ** 2 + (p[1] - hy) ** 2)
        if p not in secilen:
            secilen.append(p)
    if len(secilen) < 4:
        return None
    pts = kose_sirala([(p[0], p[1]) for p in secilen])
    if cv2.contourArea(pts) < 0.08 * iw * ih:
        return None
    return pts


def kose_bul(img):
    """4 siyah köşe karesinin merkezini bulur: sol üst, sağ üst, sağ alt, sol alt."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    ih, iw = gray.shape
    kagit = float(np.percentile(blur, 90))

    denemeler = [
        cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1],
        (blur < 0.35 * kagit).astype(np.uint8) * 255,
        cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV,
                              blockSize=max(31, (min(ih, iw) // 8) | 1), C=25),
    ]
    for ikili in denemeler:
        pts = _dortlu_sec(_kare_adaylari(gray, ikili, kagit), iw, ih)
        if pts is not None:
            return pts
    return None


# ---------------------------------------------------------------- yön bulma
def _bilgi_tablosu_maskesi():
    """Üst bilgi tablosunun çizgilerinin olması gereken yerler (yön tayini için)."""
    m = np.zeros((A.H, A.W), np.uint8)
    x1, x2, y1, y2 = 85, A.W - 85, 62, 125
    for y in (y1, (y1 + y2) // 2, y2):
        cv2.line(m, (x1, y), (x2, y), 255, 5)
    for x in (x1, A.W // 2, x2):
        cv2.line(m, (x, y1), (x, y2), 255, 5)
    return m


_TABLO_MASKE = _bilgi_tablosu_maskesi()


def _esikle(kagit):
    gray = cv2.GaussianBlur(cv2.cvtColor(kagit, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV,
                                 blockSize=31, C=10)


def duzelt(img, kose):
    """Kâğıdı düzleştirir ve 4 yön arasından doğru yönü bulur."""
    adaylar = []
    for r in range(4):
        k = np.roll(kose, -r, axis=0)
        M = cv2.getPerspectiveTransform(k, np.float32(A.KOSELER))
        kagit = cv2.warpPerspective(img, M, (A.W, A.H))
        thresh = _esikle(kagit)
        adaylar.append((float((thresh[_TABLO_MASKE > 0] > 0).mean()), kagit, thresh))
    adaylar.sort(key=lambda x: -x[0])
    (skor, kagit, thresh), ikinci = adaylar[0], adaylar[1][0]
    if skor < 0.12 or skor < 2 * ikinci:
        raise FormHatasi("Form tanınamadı. Kâğıdın tamamı ve 4 siyah köşe karesi görünsün, "
                         "ışık yeterli ve görüntü net olsun.")
    return kagit, thresh


# ---------------------------------------------------------------- baloncuk okuma
def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def koyuluk_haritasi(kagit, arka_dondur=False):
    """Her piksel için 'kâğıt rengine göre ne kadar koyu' (0 = kâğıt, 1 = simsiyah).
    Arka plan, morfolojik kapama (closing) ile kalem izleri silinerek kestirilir."""
    gray = cv2.cvtColor(kagit, cv2.COLOR_BGR2GRAY)
    cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    arka = cv2.GaussianBlur(cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cekirdek), (0, 0), 6)
    oran = gray.astype(np.float32) / np.maximum(arka.astype(np.float32), 1.0)
    koyuluk = np.clip(1.0 - oran, 0.0, 1.0)
    if arka_dondur:
        return koyuluk, arka
    return koyuluk


def doluluk(koyuluk, cx, cy, r):
    """Baloncuğun iç dairesindeki ortalama koyuluk (0..1)."""
    r = int(round(r * 0.8))
    cx, cy = int(round(cx)), int(round(cy))
    h, w = koyuluk.shape
    x1, x2 = max(0, cx - r), min(w, cx + r + 1)
    y1, y2 = max(0, cy - r), min(h, cy + r + 1)
    patch = koyuluk[y1:y2, x1:x2]
    if patch.size == 0:
        return 0.0
    m = disk(r)[(y1 - (cy - r)):(y2 - (cy - r)), (x1 - (cx - r)):(x2 - (cx - r))]
    if m.size == 0 or not np.any(m):
        return 0.0
    return float(patch[m].mean())


def isaretlenler(oranlar, taban):
    """Boş baloncuk seviyesinin (taban) en az ISARET_FARKI kadar üstünde olan VE satırdaki
    en koyunun %60'ından büyük olanlar işaretlidir."""
    if not oranlar:
        return []
    fark = [o - taban for o in oranlar]
    mx = max(fark)
    return [i for i, f in enumerate(fark) if f >= A.ISARET_FARKI and f >= 0.72 * mx]


def supheli_analiz(oranlar, taban, isaretli_idx):
    """Silgi izi, yarım karalama veya iki şık arasında düşük kontrast farkı olup olmadığını kontrol eder."""
    if not oranlar:
        return None
    farklar = sorted([(o - taban, i) for i, o in enumerate(oranlar)], reverse=True)
    en_koyu, _ = farklar[0]
    ikinci_koyu = farklar[1][0] if len(farklar) > 1 else 0.0

    # Durum 1: Tek şık seçilmiş ama başka bir şıkta da belirgin silgi/karalama izi var
    # (gerçek telefon fotoğraflarında boş baloncuk gürültüsü ~0.02-0.05; yanlış alarmı önlemek için eşik yüksek tutulur)
    if len(isaretli_idx) == 1 and ikinci_koyu >= max(0.10, 0.25 * en_koyu):
        return "Silinti / ikinci iz"

    # Durum 2: Hiçbir şık tam eşiği geçmemiş (boş sayılmış) ama eşiğe yakın yarım/silik iz var
    if len(isaretli_idx) == 0 and en_koyu >= max(0.08, A.ISARET_FARKI * 0.70):
        return "Çok silik / yarım iz"

    return None


def _adim_gorselleri_olustur(img, kose, kagit, arka, koy):
    """Web arayüzünde göstermek üzere 4 aşamalı görüntü işleme çıktılarını (BGR) üretir."""
    # 1. Orijinal görüntü üzerinde köşe kareleri ve perspektif çerçevesi
    g1 = img.copy()
    pts = kose.astype(int)
    cv2.polylines(g1, [pts], True, (0, 220, 0), 4)
    for idx, (px, py) in enumerate(pts):
        cv2.circle(g1, (px, py), 12, (0, 0, 240), -1)
        cv2.putText(g1, str(idx + 1), (px + 14, py + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 240), 2)

    # 2. Perspektif düzeltme sonrası kâğıt
    g2 = kagit.copy()

    # 3. Morfolojik kapama ile arka plan / gölge haritası
    g3 = cv2.cvtColor(arka, cv2.COLOR_GRAY2BGR)

    # 4. Gölgeden arındırılmış koyuluk haritası (kontrastı netleştirilmiş)
    koy_u8 = np.clip(koy * 255.0 * 1.4, 0, 255).astype(np.uint8)
    g4 = cv2.cvtColor(koy_u8, cv2.COLOR_GRAY2BGR)

    return {
        "adim1_kose": g1,
        "adim2_duz": g2,
        "adim3_arka": g3,
        "adim4_koyuluk": g4,
    }


def formu_coz(img, duzen, debug=False, adimlar=False):
    """Köşeleri bulur, düzleştirir; öğrenci numarasını, seçimleri ve şüpheli soruları döndürür."""
    kose = kose_bul(img)
    if kose is None:
        raise FormHatasi("4 köşe karesi bulunamadı. Kâğıdın dört köşesi görünsün, ışık yeterli olsun.")

    kagit, thresh = duzelt(img, kose)
    koy, arka = koyuluk_haritasi(kagit, arka_dondur=True)

    if debug:
        cv2.imwrite("debug_kagit.jpg", kagit)
        cv2.imwrite("debug_thresh.jpg", thresh)
        cv2.imwrite("debug_koyuluk.jpg", (koy * 255).astype(np.uint8))

    # düzen kodu: kâğıt seçili sınavın düzeniyle basılmış mı?
    kod = A.kod_coz([1 if doluluk(koy, x, y, A.KOD_R) > 0.5 else 0 for x, y in A.kod_konumlari()])
    if kod is not None and kod != (duzen.soru_sayisi, duzen.sik_sayisi, duzen.hane_sayisi):
        raise FormHatasi(
            f"Bu kâğıt {kod[0]} soru × {kod[1]} şık × {kod[2]} haneli formla basılmış; "
            f"seçili sınav {duzen.soru_sayisi} × {duzen.sik_sayisi} × {duzen.hane_sayisi}. Doğru sınavı seçtiğinden emin ol.")

    id_oranlar = [[doluluk(koy, *duzen.id_merkez(h, r), duzen.id_r) for r in range(10)]
                  for h in range(duzen.hane_sayisi)]
    soru_oranlar = [[doluluk(koy, *duzen.soru_merkez(q, j), duzen.soru_r) for j in range(duzen.sik_sayisi)]
                    for q in range(duzen.soru_sayisi)]

    # ID baloncukları küçük ve içinde rakam var; sorulardan ayrı boş-baloncuk seviyesi kullanılır
    taban_id = float(np.percentile([o for s_ in id_oranlar for o in s_], 25))
    taban = float(np.percentile([o for s_ in soru_oranlar for o in s_], 25))

    ogr_no = ""
    belirsiz_haneler = []
    for h, oranlar in enumerate(id_oranlar):
        isaretli = isaretlenler(oranlar, taban_id)
        if len(isaretli) == 1:
            ogr_no += str(isaretli[0])
        else:
            ogr_no += "?"
            belirsiz_haneler.append(h + 1)

    secimler = []
    supheli_sorular = []
    for q, oranlar in enumerate(soru_oranlar):
        isaretli = isaretlenler(oranlar, taban)
        if len(isaretli) == 1:
            secimler.append(duzen.siklar[isaretli[0]])
        elif len(isaretli) == 0:
            secimler.append("-")
        else:
            secimler.append("ÇİFT")

        neden = supheli_analiz(oranlar, taban, isaretli)
        if neden:
            supheli_sorular.append({"soru": q + 1, "neden": neden})

    sonuc = {
        "kagit": kagit,
        "ogr_no": ogr_no,
        "belirsiz_haneler": belirsiz_haneler,
        "secimler": secimler,
        "supheli_sorular": supheli_sorular,
    }
    if adimlar:
        sonuc["adim_gorselleri"] = _adim_gorselleri_olustur(img, kose, kagit, arka, koy)
    return sonuc


# ---------------------------------------------------------------- puanlama
def degerlendir(secimler, anahtar, duzen):
    """Seçimleri anahtarla karşılaştırır. anahtar: soru sayısı uzunluğunda metin, '-' = puanlanmaz."""
    detay = []
    dogru = yanlis = bos = cift = 0
    for q, secim in enumerate(secimler):
        dogru_harf = anahtar[q] if q < len(anahtar) else "-"
        if dogru_harf not in duzen.siklar:
            durum = "atla"
        elif secim == "-":
            durum, bos = "bos", bos + 1
        elif secim == "ÇİFT":
            durum, cift = "cift", cift + 1
        elif secim == dogru_harf:
            durum, dogru = "dogru", dogru + 1
        else:
            durum, yanlis = "yanlis", yanlis + 1
        detay.append({"soru": q + 1, "secim": secim, "dogru": dogru_harf, "durum": durum})
    toplam = dogru + yanlis + bos + cift
    return {
        "dogru": dogru, "yanlis": yanlis, "bos": bos, "cift": cift, "toplam": toplam,
        "yuzde": round(100 * dogru / toplam, 1) if toplam else None,
        "detay": detay,
    }


# ---------------------------------------------------------------- görsel
YESIL, KIRMIZI, SARI, MAVI = (0, 170, 0), (0, 0, 230), (0, 190, 230), (220, 120, 0)


def sonuc_ciz(kagit, ogr_no, secimler, anahtar, duzen, supheli_sorular=None):
    """Düzleştirilmiş kâğıdın üzerine sonucu ve şüpheli/silinti işaretlerini çizer."""
    kagit = kagit.copy()
    r = duzen.soru_r + 4
    supheli_set = {s["soru"] for s in (supheli_sorular or [])}
    cv2.putText(kagit, f"No: {ogr_no}", (440, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (180, 30, 30), 2)

    for q, secim in enumerate(secimler):
        dogru_harf = anahtar[q] if q < len(anahtar) else "-"
        secili = [duzen.siklar.index(secim)] if secim in duzen.siklar else []
        if dogru_harf not in duzen.siklar:
            for j in secili:
                cv2.circle(kagit, duzen.soru_merkez(q, j), r, MAVI, 2)
        else:
            dj = duzen.siklar.index(dogru_harf)
            if secim == dogru_harf:
                cv2.circle(kagit, duzen.soru_merkez(q, dj), r, YESIL, 2)
            elif secim == "-":
                cv2.circle(kagit, duzen.soru_merkez(q, dj), r, SARI, 2)
            else:
                cv2.circle(kagit, duzen.soru_merkez(q, dj), r, YESIL, 1)
                if secim == "ÇİFT":
                    cv2.putText(kagit, "x", (duzen.soru_merkez(q, duzen.sik_sayisi - 1)[0] + 25,
                                             duzen.soru_merkez(q, 0)[1] + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, KIRMIZI, 2)
                for j in secili:
                    cv2.circle(kagit, duzen.soru_merkez(q, j), r, KIRMIZI, 2)

        # Şüpheli / silinti uyarısı varsa satırın sağına turuncu '?' koy
        if (q + 1) in supheli_set:
            sx, sy = duzen.soru_merkez(q, duzen.sik_sayisi - 1)
            cv2.putText(kagit, "?", (sx + r + 8, sy + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 130, 255), 2)

    ozet = degerlendir(secimler, anahtar, duzen)
    if ozet["toplam"]:
        cv2.putText(kagit, f"{ozet['dogru']}/{ozet['toplam']}", (A.W - 220, 48), cv2.FONT_HERSHEY_SIMPLEX, 1.0, KIRMIZI, 2)
    else:
        okunan = sum(1 for x in secimler if x in duzen.siklar)
        cv2.putText(kagit, f"Okunan: {okunan}/{duzen.soru_sayisi}", (A.W - 260, 48),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, MAVI, 2)
    return kagit


def anahtar_olustur(secimler, duzen):
    """Doldurulmuş bir formdan cevap anahtarı çıkarır. Geçerli tek işaret yoksa '-' (puanlanmaz) yazar."""
    harfler, uyarilar = [], []
    for q, s in enumerate(secimler, start=1):
        if s in duzen.siklar:
            harfler.append(s)
        else:
            harfler.append("-")
            uyarilar.append(q)
    return "".join(harfler), uyarilar


# ---------------------------------------------------------------- komut satırı
def cli_oku(img, duzen, anahtar, debug):
    cozum = formu_coz(img, duzen, debug=debug)
    ogr_no, secimler = cozum["ogr_no"], cozum["secimler"]
    print(f"Öğrenci No: {ogr_no}")
    if cozum["belirsiz_haneler"]:
        print(f"Uyarı: Öğrenci no'da okunamayan/çift işaretli haneler: {cozum['belirsiz_haneler']}")
    if cozum["supheli_sorular"]:
        print("Şüpheli / silinti izi tespit edilen sorular:",
              ", ".join(f"S{s['soru']} ({s['neden']})" for s in cozum["supheli_sorular"]))

    ozet = degerlendir(secimler, anahtar, duzen)
    print("\nSoru | Seçilen | Doğru | Sonuç")
    isaret = {"dogru": "✔", "yanlis": "✘", "cift": "✘ (çift)", "bos": "○ (boş)", "atla": "-"}
    for d in ozet["detay"]:
        print(f"{d['soru']:4d} | {d['secim']:7s} | {d['dogru']:5s} | {isaret[d['durum']]}")
    if ozet["toplam"]:
        print(f"\nPuan: {ozet['dogru']}/{ozet['toplam']}  (%{ozet['yuzde']:.0f}) | "
              f"Yanlış: {ozet['yanlis']}, Boş: {ozet['bos']}, Çift: {ozet['cift']}")

    sonuc = sonuc_ciz(cozum["kagit"], ogr_no, secimler, anahtar, duzen, cozum["supheli_sorular"])
    cv2.imwrite("sonuc.jpg", sonuc)
    print("sonuc.jpg kaydedildi.")
    try:
        cv2.imshow("sonuc (kapatmak icin bir tusa bas)", sonuc)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    except cv2.error:
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kaynak", help="resim dosyası, http video adresi ya da kamera numarası")
    ap.add_argument("--soru", type=int, default=A.VARSAYILAN_SORU)
    ap.add_argument("--sik", type=int, default=A.VARSAYILAN_SIK)
    ap.add_argument("--hane", type=int, default=A.VARSAYILAN_HANE)
    ap.add_argument("--anahtar", default="", help="doğru cevaplar, örn. BDAC...; '-' puanlanmaz")
    ap.add_argument("--anahtarsiz", action="store_true")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    duzen = A.Duzen(a.soru, a.sik, a.hane)
    anahtar = "" if a.anahtarsiz else a.anahtar.upper()
    if anahtar and not duzen.anahtar_gecerli_mi(anahtar.ljust(duzen.soru_sayisi, "-")):
        sys.exit(f"Anahtar geçersiz: {duzen.soru_sayisi} karakter, yalnızca {duzen.siklar} ve '-' olabilir.")

    def isle(frame):
        try:
            cli_oku(kucult(frame), duzen, anahtar, a.debug)
        except FormHatasi as e:
            print(e)

    if a.kaynak.startswith("http") or a.kaynak.isdigit():
        cap = cv2.VideoCapture(int(a.kaynak) if a.kaynak.isdigit() else a.kaynak)
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Görüntü alınamadı.")
                break
            goster = frame.copy()
            kucuk = kucult(frame)
            kose = kose_bul(kucuk)
            if kose is not None:
                olcek = frame.shape[1] / kucuk.shape[1]
                cv2.polylines(goster, [(kose * olcek).astype(int)], True, (0, 255, 0), 3)
            cv2.imshow("canli  (s: oku, q: cik)", goster)
            tus = cv2.waitKey(1) & 0xFF
            if tus == ord("s"):
                cap.release()
                cv2.destroyAllWindows()
                isle(frame)
                return
            if tus == ord("q"):
                break
        cap.release()
        cv2.destroyAllWindows()
    else:
        img = cv2.imread(a.kaynak)
        if img is None:
            sys.exit(f"Dosya açılamadı: {a.kaynak}")
        isle(img)


if __name__ == "__main__":
    main()