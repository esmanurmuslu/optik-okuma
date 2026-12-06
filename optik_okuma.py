"""
Optik okuma (köşe kareli form, çoklu sütun, öğrenci no, dinamik şık sayısı)
Kullanım:
    python optik_okuma.py ornek_form.jpg
    python optik_okuma.py ornek_form.jpg --anahtarsiz
    python optik_okuma.py anahtar_form.jpg --anahtar-form
    python optik_okuma.py http://TELEFON_IP:8080/video     ('s' ile kare al, 'q' ile çık)
    python optik_okuma.py 0                                (bilgisayar / sanal webcam)
Ayarlar form_ayar.py dosyasında.
"""
import json
import sys
from pathlib import Path
import cv2
import numpy as np
import form_ayar as A

ANAHTAR_DOSYASI = Path("kayitli_anahtar.json")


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


def kose_bul(img):
    """4 siyah köşe karesinin merkezini bulur: sol üst, sağ üst, sağ alt, sol alt."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    cnts = cv2.findContours(thresh, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[-2]

    ih, iw = gray.shape
    img_alan = ih * iw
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
        if cv2.mean(gray, mask=maske)[0] > 90:
            continue
        adaylar.append((cx, cy))

    if len(adaylar) < 4:
        return None

    secilen = []
    for hx, hy in [(0, 0), (iw, 0), (iw, ih), (0, ih)]:
        en_yakin = min(adaylar, key=lambda p: (p[0] - hx) ** 2 + (p[1] - hy) ** 2)
        if en_yakin not in secilen:
            secilen.append(en_yakin)

    if len(secilen) < 4:
        return None

    return kose_sirala(secilen)


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def doluluk(thresh, cx, cy, r):
    r = int(round(r * 0.8))
    cx, cy = int(round(cx)), int(round(cy))
    h, w = thresh.shape
    x1, x2 = max(0, cx - r), min(w, cx + r + 1)
    y1, y2 = max(0, cy - r), min(h, cy + r + 1)
    patch = thresh[y1:y2, x1:x2] > 0
    if patch.size == 0:
        return 0.0
    m = disk(r)[(y1 - (cy - r)):(y2 - (cy - r)), (x1 - (cx - r)):(x2 - (cx - r))]
    if m.size == 0 or not np.any(m):
        return 0.0
    return float(patch[m].mean())


def isaretlenler(oranlar):
    """Eşiği aşan VE satırdaki en koyu baloncuğa yakın olanlar."""
    if not oranlar:
        return []
    mx = max(oranlar)
    return [i for i, o in enumerate(oranlar) if o > A.ISARET_ESIGI and o >= 0.7 * mx]


def formu_coz(img, debug=False):
    """Köşeleri bulur, düzleştirir, öğrenci numarasını ve her soru için seçimi döndürür."""
    kose = kose_bul(img)
    if kose is None:
        print("4 köşe karesi bulunamadı. Kâğıdın dört köşesi görünsün, ışık yeterli olsun.")
        return None

    M = cv2.getPerspectiveTransform(kose, np.float32(A.KOSELER))
    kagit = cv2.warpPerspective(img, M, (A.W, A.H))

    gray = cv2.GaussianBlur(cv2.cvtColor(kagit, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    thresh = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        blockSize=31,
        C=10,
    )

    if debug:
        cv2.imwrite("debug_kagit.jpg", kagit)
        cv2.imwrite("debug_thresh.jpg", thresh)

    # ---- öğrenci numarası ----
    ogr_no = ""
    belirsiz_haneler = []
    for h in range(A.HANE_SAYISI):
        oranlar = [doluluk(thresh, *A.id_merkez(h, r), A.ID_R) for r in range(10)]
        isaretli = isaretlenler(oranlar)
        if len(isaretli) == 1:
            ogr_no += str(isaretli[0])
        else:
            ogr_no += "?"
            belirsiz_haneler.append(h + 1)

    # ---- sorular ----
    secimler = []  # her soru için: tek harf ("A"), boş ("-"), veya "ÇİFT"
    for q in range(A.SORU_SAYISI):
        oranlar = [doluluk(thresh, *A.soru_merkez(q, j), A.SORU_R) for j in range(A.SIK_SAYISI)]
        isaretli = isaretlenler(oranlar)
        if len(isaretli) == 1:
            secimler.append(A.SIKLAR[isaretli[0]])
        elif len(isaretli) == 0:
            secimler.append("-")
        else:
            secimler.append("ÇİFT")

    return {
        "kagit": kagit,
        "ogr_no": ogr_no,
        "belirsiz_haneler": belirsiz_haneler,
        "secimler": secimler,
    }


def anahtar_form_kaydet(img, debug=False):
    """Okunan formu cevap anahtarı olarak kaydeder."""
    sonuc = formu_coz(img, debug=debug)
    if sonuc is None:
        return

    harfler = []
    for idx, s in enumerate(sonuc["secimler"], start=1):
        if s in A.SIKLAR:
            harfler.append(s)
        else:
            print(f"Uyarı: {idx}. soruda geçerli tek işaret yok ({s}), 'A' varsayıldı.")
            harfler.append("A")

    anahtar_str = "".join(harfler)
    ANAHTAR_DOSYASI.write_text(
        json.dumps({"anahtar": anahtar_str, "soru_sayisi": A.SORU_SAYISI}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Cevap anahtarı kaydedildi ({ANAHTAR_DOSYASI}): {anahtar_str}")


def aktif_anahtari_yukle(anahtarsiz=False):
    if anahtarsiz:
        return ""
    if ANAHTAR_DOSYASI.exists():
        try:
            veri = json.loads(ANAHTAR_DOSYASI.read_text(encoding="utf-8"))
            if veri.get("anahtar"):
                return veri["anahtar"][:A.SORU_SAYISI]
        except Exception:
            pass
    return A.ANAHTAR[:A.SORU_SAYISI]


def oku(img, debug=False, anahtarsiz=False):
    cozum = formu_coz(img, debug=debug)
    if cozum is None:
        return

    kagit = cozum["kagit"]
    ogr_no = cozum["ogr_no"]
    belirsiz = cozum["belirsiz_haneler"]
    secimler = cozum["secimler"]
    anahtar = aktif_anahtari_yukle(anahtarsiz=anahtarsiz)

    print(f"Öğrenci No: {ogr_no}")
    if belirsiz:
        print(f"Uyarı: Öğrenci no'da okunamayan/çift işaretli haneler: {belirsiz}")

    # Öğrenci numarasını üst kısımda görünür alana yazdır
    cv2.putText(
        kagit,
        f"No: {ogr_no}",
        (85, 162),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (180, 30, 30),
        2,
    )

    if not anahtar:
        print("\n[Anahtarsız Mod] Soru | Seçilen")
        bos_adet = 0
        cift_adet = 0
        for q, secim in enumerate(secimler):
            if secim == "-":
                bos_adet += 1
            elif secim == "ÇİFT":
                cift_adet += 1
            elif secim in A.SIKLAR:
                j = A.SIKLAR.index(secim)
                x, y = A.soru_merkez(q, j)
                cv2.circle(kagit, (x, y), A.SORU_R + 4, (220, 120, 0), 2)
            print(f"{q + 1:4d} | {secim}")

        okunan_adet = A.SORU_SAYISI - bos_adet - cift_adet
        print(f"\nÖzet: {okunan_adet} işaretli, {bos_adet} boş, {cift_adet} çift")
        cv2.putText(
            kagit,
            f"Okunan: {okunan_adet}/{A.SORU_SAYISI}",
            (A.W - 260, 48),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (220, 120, 0),
            2,
        )
    else:
        dogru = 0
        yanlis = 0
        bos = 0
        toplam = len(anahtar)
        print("\nSoru | Seçilen | Doğru | Sonuç")
        for q in range(toplam):
            secim = secimler[q]
            dogru_harf = anahtar[q]
            anahtar_idx = A.SIKLAR.index(dogru_harf)

            if secim == "-":
                bos += 1
                ok = False
                durum_ikon = "○"
                renk = (0, 200, 220)   # sarı: boş
            elif secim == dogru_harf:
                dogru += 1
                ok = True
                durum_ikon = "✔"
                renk = (0, 180, 0)     # yeşil: doğru
            else:
                yanlis += 1
                ok = False
                durum_ikon = "✘"
                renk = (0, 0, 230)     # kırmızı: yanlış / çift

            x, y = A.soru_merkez(q, anahtar_idx)
            cv2.circle(kagit, (x, y), A.SORU_R + 4, renk, 2)
            print(f"{q + 1:4d} | {secim:7s} | {dogru_harf:5s} | {durum_ikon}")

        yuzde = (100 * dogru / toplam) if toplam > 0 else 0.0
        print(f"\nPuan: {dogru}/{toplam}  (%{yuzde:.0f}) | Doğru: {dogru}, Yanlış: {yanlis}, Boş: {bos}")
        cv2.putText(
            kagit,
            f"{dogru}/{toplam}",
            (A.W - 220, 48),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 0, 230),
            2,
        )

    cv2.imwrite("sonuc.jpg", kagit)
    cv2.imshow("sonuc (kapatmak icin bir tusa bas)", kagit)
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def main():
    if len(sys.argv) < 2:
        print("Kullanım: python optik_okuma.py form.jpg [--anahtarsiz | --anahtar-form] [--debug]")
        return

    bayraklar = {"--debug", "--anahtarsiz", "--anahtar-form"}
    debug = "--debug" in sys.argv
    anahtarsiz = "--anahtarsiz" in sys.argv
    anahtar_form_modu = "--anahtar-form" in sys.argv

    args = [a for a in sys.argv[1:] if a not in bayraklar]
    if not args:
        print("Kaynak belirtilmedi.")
        return
    kaynak = args[0]

    def kare_isle(frame):
        if anahtar_form_modu:
            anahtar_form_kaydet(frame, debug=debug)
        else:
            oku(frame, debug=debug, anahtarsiz=anahtarsiz)

    if kaynak.startswith("http") or kaynak.isdigit():
        cap = cv2.VideoCapture(int(kaynak) if kaynak.isdigit() else kaynak)
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Görüntü alınamadı.")
                break
            goster = frame.copy()
            kose = kose_bul(frame)
            if kose is not None:
                cv2.polylines(goster, [kose.astype(int)], True, (0, 255, 0), 3)
            cv2.imshow("canli  (s: oku, q: cik)", goster)
            tus = cv2.waitKey(1) & 0xFF
            if tus == ord("s"):
                cap.release()
                cv2.destroyAllWindows()
                kare_isle(frame)
                return
            if tus == ord("q"):
                break
        cap.release()
        cv2.destroyAllWindows()
    else:
        img = cv2.imread(kaynak)
        if img is None:
            print("Dosya açılamadı:", kaynak)
            return
        kare_isle(img)


if __name__ == "__main__":
    main()