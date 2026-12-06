"""
Boş optik formu (yazdırmalık) ve test için doldurulmuş "fotoğraf" üretir.
Gerekli: pip install pillow opencv-python numpy
"""
import os
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import form_ayar as A

S = 3  # yazdırma kalitesi için büyütme

FONT_ADAYLARI = [
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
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


def bos_form():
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

    # öğrenci numarası
    d.text((s(x1 + 5), s(145)), "Öğrenci No (Student ID)", fill="black", font=font(9))
    for h in range(A.HANE_SAYISI):
        cx = A.ID_X0 + h * A.ID_ADIM_X
        d.rectangle([s(cx - 13), s(A.ID_KUTU_Y[0]), s(cx + 13), s(A.ID_KUTU_Y[1])], outline="black", width=S)
        for r in range(10):
            x, y = A.id_merkez(h, r)
            daire(d, x, y, A.ID_R, outline="black", width=max(1, S // 2 + 1))
            d.text((s(x), s(y)), str(r), fill="black", font=font(7), anchor="mm")

    # sorular
    for q in range(A.SORU_SAYISI):
        x0, y0 = A.soru_merkez(q, 0)
        d.text((s(x0 - A.SORU_R - 6), s(y0)), f"{q + 1}.", fill="black", font=font(11), anchor="rm")
        for j in range(A.SIK_SAYISI):
            x, y = A.soru_merkez(q, j)
            daire(d, x, y, A.SORU_R, outline="black", width=S)
            d.text((s(x), s(y)), A.SIKLAR[j], fill="black", font=font(10), anchor="mm")
    return im


def doldur(im, cevaplar, ogr_no):
    """cevaplar: her soru için şık indeksi, boş için None, çift işaret için liste"""
    im = im.copy()
    d = ImageDraw.Draw(im)
    for q, c in enumerate(cevaplar):
        if c is None:
            continue
        for j in (c if isinstance(c, list) else [c]):
            x, y = A.soru_merkez(q, j)
            daire(d, x, y, A.SORU_R - 2, fill=(25, 25, 25))
    for h, ch in enumerate(ogr_no):
        x, y = A.id_merkez(h, int(ch))
        daire(d, x, y, A.ID_R - 1, fill=(25, 25, 25))
    return im


def foto_gibi(im):
    """Kâğıdı koyu masaya, eğik ve perspektifli koyar (telefon çekimi gibi)."""
    flat = cv2.cvtColor(np.array(im.resize((A.W, A.H), Image.LANCZOS)), cv2.COLOR_RGB2BGR)
    bw, bh = 1000, 1350
    rng = np.random.default_rng(1)
    bg = np.full((bh, bw, 3), (40, 55, 70), np.uint8)
    bg = cv2.add(bg, rng.integers(0, 14, bg.shape, dtype=np.uint8))
    src = np.float32([[0, 0], [A.W, 0], [A.W, A.H], [0, A.H]])
    dst = np.float32([[120, 100], [890, 140], [860, 1230], [150, 1190]])
    M = cv2.getPerspectiveTransform(src, dst)
    warp = cv2.warpPerspective(flat, M, (bw, bh))
    mask = cv2.warpPerspective(np.full((A.H, A.W), 255, np.uint8), M, (bw, bh))
    bg[mask > 0] = warp[mask > 0]
    # hafif ışık farkı
    gx = np.linspace(1.0, 0.85, bw)[None, :, None]
    bg = np.clip(bg * gx, 0, 255).astype(np.uint8)
    return cv2.GaussianBlur(bg, (3, 3), 0)


if __name__ == "__main__":
    bos = bos_form()
    bos.save("bos_form.png")
    bos.save("bos_form.pdf", resolution=288)   # A4 PDF, yazdırmak için

    # örnek öğrenci cevapları: hepsi doğru, sonra birkaç hata (soru sayısı ne olursa olsun çalışır)
    n = len(A.ANAHTAR)
    cev = [A.SIKLAR.index(c) for c in A.ANAHTAR] + [None] * (A.SORU_SAYISI - n)
    for i in (2, 6, 21):                      # yanlış işaret
        if i < n:
            cev[i] = (cev[i] + 1) % A.SIK_SAYISI
    if 11 < n:                                # boş
        cev[11] = None
    if 17 < n:                                # çift işaret
        cev[17] = [cev[17], (cev[17] + 1) % A.SIK_SAYISI]
    dolu = doldur(bos, cev, "210400172"[:A.HANE_SAYISI].ljust(A.HANE_SAYISI, "0"))
    dolu.save("dolu_form_duz.png")
    cv2.imwrite("ornek_form.jpg", foto_gibi(dolu))
    print(f"Üretildi: bos_form.png, bos_form.pdf, ornek_form.jpg  ({A.SORU_SAYISI} soru, {A.SIK_SAYISI} şık, {A.SUTUN_SAYISI} sütun)")