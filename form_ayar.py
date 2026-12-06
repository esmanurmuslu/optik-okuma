"""
Form düzeni ayarları. form_olustur.py (formu çizer) ve optik_okuma.py (formu okur) bunu kullanır.

Soru sayısını / şık sayısını değiştirince sütun sayısı, satır aralığı ve şık aralığı
otomatik hesaplanır. Değiştirdikten sonra:  python form_olustur.py  ile formu yeniden üret.
"""
import math

# ---------------- DEĞİŞTİRİLEBİLİR AYARLAR ----------------
SORU_SAYISI = 30          # formdaki toplam soru sayısı
SIK_SAYISI = 4            # 2 ... 8
HANE_SAYISI = 9           # öğrenci numarası hane sayısı
SATIR_MAX = 15            # bir sütunda en fazla kaç soru olsun (30 soru -> 15 + 15)
# Doğru cevaplar. Boş bırakılabilir ("") ya da --anahtarsiz / --anahtar-form kullanılabilir.
# Soru sayısından KISA olabilir (sınav 20 soruysa 20 harf yaz, formdaki fazla sorular puanlanmaz).
ANAHTAR = "BDACBADCBDACDBCABDCADBCABDACBD"
ISARET_ESIGI = 0.5        # baloncuğun içi bu oranın üstünde doluysa işaretli say
# ----------------------------------------------------------

W, H = 794, 1123          # A4, düzleştirilmiş kâğıt boyutu (piksel)
SIKLAR = "ABCDEFGHIJ"[:SIK_SAYISI]

# köşe kareleri (merkezler): sol üst, sağ üst, sağ alt, sol alt
KOSE_BOYUT = 40
KOSELER = [(45, 45), (W - 45, 45), (W - 45, H - 45), (45, H - 45)]

# ---- soru bölgesi (otomatik hesaplanır) ----
SORU_R = 11
SORU_Y0 = 430             # ilk satırın merkezi
SORU_Y_SON = 1020         # son satırın en fazla ineceği yer
SOL, SAG = 85, W - 85
ETIKET_GENISLIK = 40      # "12." yazısı için ayrılan yer

SUTUN_SAYISI = math.ceil(SORU_SAYISI / SATIR_MAX)
SATIR_SAYISI = math.ceil(SORU_SAYISI / SUTUN_SAYISI)          # sütunlar dengeli dolar
SORU_ADIM_Y = min(44.0, (SORU_Y_SON - SORU_Y0) / max(SATIR_SAYISI - 1, 1))
_SLOT = (SAG - SOL) / SUTUN_SAYISI
SORU_ADIM_X = min(41.0, (_SLOT - ETIKET_GENISLIK - 10 - 2 * SORU_R) / max(SIK_SAYISI - 1, 1))
SUTUN_X0 = [SOL + c * _SLOT + ETIKET_GENISLIK + SORU_R for c in range(SUTUN_SAYISI)]

# ---- öğrenci no ----
ID_R = 6
ID_X0 = 101
ID_ADIM_X = 34
ID_Y0 = 222
ID_ADIM_Y = 16
ID_KUTU_Y = (170, 196)

# ---- kontroller ----
assert 2 <= SIK_SAYISI <= 8, "SIK_SAYISI 2 ile 8 arasında olmalı"
assert len(ANAHTAR) <= SORU_SAYISI, "ANAHTAR, SORU_SAYISI'ndan uzun olamaz"
assert all(c in SIKLAR for c in ANAHTAR), f"ANAHTAR'da {SIKLAR} dışında harf var"
assert SORU_ADIM_Y >= 2 * SORU_R + 4, (
    f"Bir sütunda {SATIR_SAYISI} satır sığmıyor. SATIR_MAX'ı küçült (sütun sayısı artar).")
assert SORU_ADIM_X >= 2 * SORU_R + 4, (
    f"{SUTUN_SAYISI} sütun x {SIK_SAYISI} şık yana sığmıyor. SATIR_MAX'ı büyüt (sütun sayısı azalır).")


def soru_merkez(q, j):
    """q. sorunun (0'dan başlar) j. şıkkının merkezi (x, y)"""
    sutun, satir = divmod(q, SATIR_SAYISI)
    return (int(round(SUTUN_X0[sutun] + j * SORU_ADIM_X)),
            int(round(SORU_Y0 + satir * SORU_ADIM_Y)))


def id_merkez(hane, rakam):
    return ID_X0 + hane * ID_ADIM_X, ID_Y0 + rakam * ID_ADIM_Y