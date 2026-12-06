"""
Uçtan uca test: farklı soru/şık sayılarında form üretir, telefon fotoğrafı gibi bozar
(perspektif, ışık farkı, 90° dönük çekim) ve okuyup beklenenle karşılaştırır.
    python test_okuma.py
"""
import cv2
import form_ayar as A
import form_olustur as F
import optik_okuma as O

DST_NORMAL = [[120, 100], [890, 140], [860, 1230], [150, 1190]]
DST_EGIK = [[200, 160], [820, 90], [900, 1180], [110, 1250]]

# (soru, şık, hane, foto parametreleri)
SENARYOLAR = [
    (30, 4, 9, dict(dst=DST_NORMAL)),
    (20, 5, 9, dict(dst=DST_NORMAL)),
    (40, 5, 9, dict(dst=DST_EGIK)),
    (50, 4, 10, dict(dst=DST_NORMAL, doner=90)),
    (60, 4, 9, dict(dst=DST_EGIK, doner=270)),
    (10, 2, 9, dict(dst=DST_NORMAL, doner=180)),
    (45, 6, 9, dict(dst=DST_NORMAL)),
    (80, 4, 9, dict(dst=DST_NORMAL)),
]


def calistir(soru, sik, hane, foto):
    d = A.Duzen(soru, sik, hane)
    anahtar = "".join(d.siklar[(q * 7 + 3) % sik] for q in range(soru))
    cev = F.ornek_cevaplar(d, anahtar)
    ogr = "210400172"[:hane].ljust(hane, "5")
    dolu = F.doldur(F.bos_form(d), d, cev, ogr)
    img = O.kucult(F.foto_gibi(dolu, **foto))

    cozum = O.formu_coz(img, d)
    beklenen = []
    for c in cev:
        beklenen.append("-" if c is None else ("ÇİFT" if isinstance(c, list) else d.siklar[c]))
    hatalar = [q + 1 for q, (a, b) in enumerate(zip(cozum["secimler"], beklenen)) if a != b]
    ozet = O.degerlendir(cozum["secimler"], anahtar, d)
    return d, cozum, ogr, hatalar, ozet


if __name__ == "__main__":
    kotu = 0
    for soru, sik, hane, foto in SENARYOLAR:
        try:
            d, cozum, ogr, hatalar, ozet = calistir(soru, sik, hane, foto)
        except Exception as e:
            print(f"✘ {soru}x{sik}: {type(e).__name__}: {e}")
            kotu += 1
            continue
        tamam = not hatalar and cozum["ogr_no"] == ogr
        kotu += not tamam
        print(f"{'✔' if tamam else '✘'} {soru:3d} soru x {sik} şık, {d.sutun_sayisi} sütun, r={d.soru_r}, "
              f"dönük={foto.get('doner', 0):3d} | no {cozum['ogr_no']} | "
              f"doğru {ozet['dogru']} yanlış {ozet['yanlis']} boş {ozet['bos']} çift {ozet['cift']}"
              + (f" | HATALI sorular: {hatalar}" if hatalar else ""))
        if not tamam:
            cv2.imwrite(f"debug_test_{soru}x{sik}.jpg", cozum["kagit"])

    # sığmayan düzen düzgün hata vermeli
    for soru, sik in ((200, 4), (100, 8)):
        try:
            A.Duzen(soru, sik)
            print(f"✘ {soru}x{sik} sığmamalıydı")
            kotu += 1
        except A.DuzenHatasi as e:
            print(f"✔ {soru}x{sik} reddedildi: {e}")
    print("\nTÜM TESTLER GEÇTİ" if not kotu else f"\n{kotu} test BAŞARISIZ")
    raise SystemExit(1 if kotu else 0)
