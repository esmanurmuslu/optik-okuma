"""
Form düzeni. form_olustur.py (formu çizer) ve optik_okuma.py (formu okur) bunu kullanır.

Artık sabitler yerine Duzen sınıfı var: soru sayısı, şık sayısı ve öğrenci no hane sayısı
verilince sütun sayısı, baloncuk boyutu, satır ve şık aralıkları otomatik hesaplanır.
Web sitesi her sınav için ayrı bir Duzen üretir.
"""
import math

# ---------------- SABİTLER (kâğıt geometrisi) ----------------
W, H = 794, 1123          # A4, düzleştirilmiş kâğıt boyutu (piksel)
KOSE_BOYUT = 40
KOSELER = [(45, 45), (W - 45, 45), (W - 45, H - 45), (45, H - 45)]  # sol üst, sağ üst, sağ alt, sol alt

SORU_Y0 = 430             # ilk satırın merkezi
SORU_Y_SON = 1020         # son satırın en fazla ineceği yer
SOL, SAG = 85, W - 85
ETIKET_GENISLIK = 40      # "12." yazısı için ayrılan yer
ISARET_FARKI = 0.12       # baloncuk, boş baloncuk seviyesinden en az bu kadar koyuysa işaretli say (0..1)

# ---- öğrenci no ----
ID_R = 6
ID_X0 = 101
ID_ADIM_X = 34
ID_Y0 = 222
ID_ADIM_Y = 16
ID_KUTU_Y = (170, 196)

# ---- sınırlar ----
SORU_MIN, SORU_MAX = 1, 120
SIK_MIN, SIK_MAX = 2, 8
HANE_MIN, HANE_MAX = 4, 14

# ---- varsayılanlar (komut satırı ve test için) ----
VARSAYILAN_SORU = 30
VARSAYILAN_SIK = 4
VARSAYILAN_HANE = 9


class DuzenHatasi(ValueError):
    """İstenen soru/şık sayısı bir A4 kâğıda sığmıyorsa fırlatılır."""


def _yerlestir(n, k):
    """n soru, k şık için (baloncuk yarıçapı, sütun sayısı) bulur. Sığmıyorsa None."""
    for r in (11, 10, 9):                      # önce büyük baloncuk, sığmazsa küçült
        min_adim = 2 * r + 4
        max_satir = int((SORU_Y_SON - SORU_Y0) // min_adim) + 1
        for sutun in range(1, 9):              # en az sütunla sığan düzeni seç
            if math.ceil(n / sutun) > max_satir:
                continue
            slot = (SAG - SOL) / sutun
            adim_x = (slot - ETIKET_GENISLIK - 10 - 2 * r) / max(k - 1, 1)
            if adim_x >= min_adim:
                return r, sutun
    return None


def en_fazla_soru(sik_sayisi):
    """Verilen şık sayısında bir sayfaya sığan en büyük soru sayısı."""
    en_iyi = 0
    for n in range(SORU_MIN, SORU_MAX + 1):
        if _yerlestir(n, sik_sayisi):
            en_iyi = n
    return en_iyi


class Duzen:
    def __init__(self, soru_sayisi=VARSAYILAN_SORU, sik_sayisi=VARSAYILAN_SIK, hane_sayisi=VARSAYILAN_HANE):
        if not SORU_MIN <= soru_sayisi <= SORU_MAX:
            raise DuzenHatasi(f"Soru sayısı {SORU_MIN} ile {SORU_MAX} arasında olmalı.")
        if not SIK_MIN <= sik_sayisi <= SIK_MAX:
            raise DuzenHatasi(f"Şık sayısı {SIK_MIN} ile {SIK_MAX} arasında olmalı.")
        if not HANE_MIN <= hane_sayisi <= HANE_MAX:
            raise DuzenHatasi(f"Öğrenci no hane sayısı {HANE_MIN} ile {HANE_MAX} arasında olmalı.")

        yer = _yerlestir(soru_sayisi, sik_sayisi)
        if yer is None:
            raise DuzenHatasi(
                f"{sik_sayisi} şıklı formda en fazla {en_fazla_soru(sik_sayisi)} soru sığar "
                f"(istenen: {soru_sayisi}).")

        self.soru_sayisi = soru_sayisi
        self.sik_sayisi = sik_sayisi
        self.hane_sayisi = hane_sayisi
        self.siklar = "ABCDEFGH"[:sik_sayisi]

        self.soru_r, self.sutun_sayisi = yer
        self.satir_sayisi = math.ceil(soru_sayisi / self.sutun_sayisi)   # sütunlar dengeli dolar
        self.soru_adim_y = min(44.0, (SORU_Y_SON - SORU_Y0) / max(self.satir_sayisi - 1, 1))
        slot = (SAG - SOL) / self.sutun_sayisi
        self.soru_adim_x = min(41.0, (slot - ETIKET_GENISLIK - 10 - 2 * self.soru_r) / max(sik_sayisi - 1, 1))
        self.sutun_x0 = [SOL + c * slot + ETIKET_GENISLIK + self.soru_r for c in range(self.sutun_sayisi)]
        self.id_r = ID_R

    def soru_merkez(self, q, j):
        """q. sorunun (0'dan başlar) j. şıkkının merkezi (x, y)"""
        sutun, satir = divmod(q, self.satir_sayisi)
        return (int(round(self.sutun_x0[sutun] + j * self.soru_adim_x)),
                int(round(SORU_Y0 + satir * self.soru_adim_y)))

    def id_merkez(self, hane, rakam):
        return ID_X0 + hane * ID_ADIM_X, ID_Y0 + rakam * ID_ADIM_Y

    def anahtar_gecerli_mi(self, anahtar):
        """Anahtar: soru sayısı uzunluğunda, her karakter şık harfi ya da '-' (puanlanmaz)."""
        return len(anahtar) == self.soru_sayisi and all(c in self.siklar + "-" for c in anahtar)

    def __repr__(self):
        return (f"Duzen({self.soru_sayisi} soru, {self.sik_sayisi} şık, {self.hane_sayisi} hane; "
                f"{self.sutun_sayisi} sütun x {self.satir_sayisi} satır, r={self.soru_r})")


# ---------------------------------------------------------------- düzen kodu (formun altındaki küçük nokta dizisi)
# Kâğıdın hangi soru/şık/hane düzeniyle basıldığını taşır; yanlış sınava okutulan kâğıdı yakalamak için.
KOD_Y = 1086
KOD_X0 = 190
KOD_ADIM = 28
KOD_R = 7


def duzen_kodu(duzen):
    """[1 (eşzamanlama), soru(7 bit), şık-2 (3 bit), hane-4 (4 bit), eşlik biti] -> 16 bitlik liste."""
    bitler = [1]
    for deger, genislik in ((duzen.soru_sayisi, 7), (duzen.sik_sayisi - 2, 3), (duzen.hane_sayisi - 4, 4)):
        bitler += [(deger >> (genislik - 1 - i)) & 1 for i in range(genislik)]
    bitler.append(sum(bitler) % 2)
    return bitler


def kod_konumlari():
    return [(KOD_X0 + i * KOD_ADIM, KOD_Y) for i in range(16)]


def kod_coz(bitler):
    """Okunan 16 bitten (soru, sik, hane) üretir; eşzamanlama/eşlik tutmuyorsa None."""
    if len(bitler) != 16 or bitler[0] != 1 or sum(bitler[:-1]) % 2 != bitler[-1]:
        return None
    def say(a, b):
        return int("".join(str(x) for x in bitler[a:b]), 2)
    return say(1, 8), say(8, 11) + 2, say(11, 15) + 4
