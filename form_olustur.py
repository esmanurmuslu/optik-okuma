"""
Boş optik formu (yazdırmalık) ve test için doldurulmuş "fotoğraf" üretir.
Gerekli: pip install pillow opencv-python numpy

Komut satırı:
    python form_olustur.py                       # 30 soru, 4 şık
    python form_olustur.py --soru 40 --sik 5
"""
import argparse
import io
import os
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import form_ayar as A

S = 3  # yazdırma kalitesi için büyütme

FONT_ADAYLARI = [
    "C:/Windows/Fonts/arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/DejaVuSans.ttf",
]


def font_bul():
    for path in FONT_ADAYLARI:
        if os.path.exists(path):
            return path
    return None


FONT = font_bul()


def font(px):
    if FONT:
        try:
            return ImageFont.truetype(FONT, int(px * S))
        except OSError:
            pass
    return ImageFont.load_default()


def s(v):
    return int(round(v * S))


def daire(d, cx, cy, r, **kw):
    d.ellipse([s(cx - r), s(cy - r), s(cx + r), s(cy + r)], **kw)


def bos_form(duzen, sinav_adi=""):
    """Boş formu PIL görüntüsü olarak çizer. sinav_adi verilirse 'Sınav Adı' kutusuna yazılır."""
    im = Image.new("RGB", (s(A.W), s(A.H)), "white")
    d = ImageDraw.Draw(im)

    # köşe kareleri
    for cx, cy in A.KOSELER:
        h = A.KOSE_BOYUT / 2
        d.rectangle([s(cx - h), s(cy - h), s(cx + h), s(cy + h)], fill="black")

    # üst bilgi tablosu
    x1, x2, y1, y2 = 85, A.W - 85, 62, 125
    d.rectangle([s(x1), s(y1), s(x2), s(y2)], outline="black", width=S)
    d.line([s(x1), s((y1 + y2) / 2), s(x2), s((y1 + y2) / 2)], fill="black", width=S)
    d.line([s(A.W / 2), s(y1), s(A.W / 2), s(y2)], fill="black", width=S)
    f = font(11)
    d.text((s(x1 + 5), s(y1 + 4)), "Ad Soyad:", fill="black", font=f)
    d.text((s(A.W / 2 + 5), s(y1 + 4)), "Tarih:", fill="black", font=f)
    d.text((s(x1 + 5), s((y1 + y2) / 2 + 4)), "Sınıf:", fill="black", font=f)
    d.text((s(A.W / 2 + 5), s((y1 + y2) / 2 + 4)), "Sınav Adı:", fill="black", font=f)
    if sinav_adi:
        genislik = d.textlength("Sınav Adı: ", font=f) / S
        d.text((s(A.W / 2 + 5 + genislik), s((y1 + y2) / 2 + 4)), sinav_adi[:28], fill="black", font=f)

    # öğrenci numarası
    d.text((s(x1 + 5), s(145)), "Öğrenci No (Student ID)", fill="black", font=font(9))
    for h in range(duzen.hane_sayisi):
        cx = A.ID_X0 + h * A.ID_ADIM_X
        d.rectangle([s(cx - 13), s(A.ID_KUTU_Y[0]), s(cx + 13), s(A.ID_KUTU_Y[1])], outline="black", width=S)
        for r in range(10):
            x, y = duzen.id_merkez(h, r)
            daire(d, x, y, duzen.id_r, outline="black", width=max(1, S // 2 + 1))
            d.text((s(x), s(y)), str(r), fill="black", font=font(7), anchor="mm")

    # sorular (baloncuk küçüldükçe yazılar da küçülür)
    r = duzen.soru_r
    for q in range(duzen.soru_sayisi):
        x0, y0 = duzen.soru_merkez(q, 0)
        d.text((s(x0 - r - 6), s(y0)), f"{q + 1}.", fill="black", font=font(r), anchor="rm")
        for j in range(duzen.sik_sayisi):
            x, y = duzen.soru_merkez(q, j)
            daire(d, x, y, r, outline="black", width=S)
            d.text((s(x), s(y)), duzen.siklar[j], fill="black", font=font(r - 1), anchor="mm")
    # düzen kodu (altta): dolu nokta = 1, halka = 0
    for (x, y), bit in zip(A.kod_konumlari(), A.duzen_kodu(duzen)):
        if bit:
            daire(d, x, y, A.KOD_R, fill="black")
        else:
            daire(d, x, y, A.KOD_R, outline="black", width=S)
    return im


def doldur(im, duzen, cevaplar, ogr_no):
    """cevaplar: her soru için şık indeksi, boş için None, çift işaret için liste"""
    im = im.copy()
    d = ImageDraw.Draw(im)
    for q, c in enumerate(cevaplar):
        if c is None:
            continue
        for j in (c if isinstance(c, list) else [c]):
            x, y = duzen.soru_merkez(q, j)
            daire(d, x, y, duzen.soru_r - 2, fill=(25, 25, 25))
    for h, ch in enumerate(ogr_no):
        x, y = duzen.id_merkez(h, int(ch))
        daire(d, x, y, duzen.id_r - 1, fill=(25, 25, 25))
    return im


def foto_gibi(im, dst=None, doner=0, seed=1):
    """Kâğıdı koyu masaya, eğik ve perspektifli koyar (telefon çekimi gibi).
    dst: kâğıdın fotoğraftaki 4 köşesi; doner: 0/90/180/270 derece döndürülmüş çekim."""
    flat = cv2.cvtColor(np.array(im.resize((A.W, A.H), Image.LANCZOS)), cv2.COLOR_RGB2BGR)
    bw, bh = 1000, 1350
    rng = np.random.default_rng(seed)
    bg = np.full((bh, bw, 3), (40, 55, 70), np.uint8)
    bg = cv2.add(bg, rng.integers(0, 14, bg.shape, dtype=np.uint8))
    src = np.float32([[0, 0], [A.W, 0], [A.W, A.H], [0, A.H]])
    dst = np.float32(dst if dst is not None else [[120, 100], [890, 140], [860, 1230], [150, 1190]])
    M = cv2.getPerspectiveTransform(src, dst)
    warp = cv2.warpPerspective(flat, M, (bw, bh))
    mask = cv2.warpPerspective(np.full((A.H, A.W), 255, np.uint8), M, (bw, bh))
    bg[mask > 0] = warp[mask > 0]
    # hafif ışık farkı
    gx = np.linspace(1.0, 0.85, bw)[None, :, None]
    bg = np.clip(bg * gx, 0, 255).astype(np.uint8)
    bg = cv2.GaussianBlur(bg, (3, 3), 0)
    if doner:
        bg = np.ascontiguousarray(np.rot90(bg, k=(doner // 90) % 4))
    return bg


def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def pdf_bytes(im):
    buf = io.BytesIO()
    im.save(buf, "PDF", resolution=288)   # A4 PDF, yazdırmak için
    return buf.getvalue()


def ornek_cevaplar(duzen, anahtar):
    """Test için: anahtara göre hepsi doğru, sonra birkaç hata + 1 boş + 1 çift işaret."""
    n = duzen.soru_sayisi
    cev = []
    for q in range(n):
        c = anahtar[q] if q < len(anahtar) else "-"
        cev.append(duzen.siklar.index(c) if c in duzen.siklar else None)
    for i in (2, 6, 21):                      # yanlış işaret
        if i < n and cev[i] is not None:
            cev[i] = (cev[i] + 1) % duzen.sik_sayisi
    if 11 < n:                                # boş
        cev[11] = None
    if 17 < n and cev[17] is not None:        # çift işaret
        cev[17] = [cev[17], (cev[17] + 1) % duzen.sik_sayisi]
    return cev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--soru", type=int, default=A.VARSAYILAN_SORU)
    ap.add_argument("--sik", type=int, default=A.VARSAYILAN_SIK)
    ap.add_argument("--hane", type=int, default=A.VARSAYILAN_HANE)
    ap.add_argument("--anahtar", default="")
    a = ap.parse_args()

    duzen = A.Duzen(a.soru, a.sik, a.hane)
    anahtar = a.anahtar or "".join(duzen.siklar[(q * 7 + 3) % duzen.sik_sayisi] for q in range(duzen.soru_sayisi))
    bos = bos_form(duzen)
    bos.save("bos_form.png")
    bos.save("bos_form.pdf", resolution=288)
    dolu = doldur(bos, duzen, ornek_cevaplar(duzen, anahtar), "210400172"[:duzen.hane_sayisi].ljust(duzen.hane_sayisi, "0"))
    dolu.save("dolu_form_duz.png")
    cv2.imwrite("ornek_form.jpg", foto_gibi(dolu))
    print(f"Üretildi: bos_form.png, bos_form.pdf, ornek_form.jpg  ({duzen})")
    print(f"Örnek anahtar: {anahtar}")


if __name__ == "__main__":
    main()
