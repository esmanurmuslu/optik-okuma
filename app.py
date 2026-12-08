"""
Optik okuma web sitesi (Flask).

    pip install -r requirements.txt
    python app.py            ->  bilgisayarda http://localhost:8080
                                 telefonda  http://<bilgisayarın-IP'si>:8080  (aynı Wi-Fi)

Telefona uygulama kurulmaz: telefon tarayıcıdan siteyi açar, kâğıdın fotoğrafını çeker, sunucu okur.
Veriler data/ klasöründe JSON + JPEG olarak tutulur (veritabanı gerekmez).
"""
import csv
import io
import json
import os
import re
import socket
import threading
import uuid
from datetime import datetime
from pathlib import Path

import cv2
from flask import Flask, Response, abort, jsonify, render_template, request, send_file

import form_ayar as A
import form_olustur as F
import optik_okuma as O

VERI = Path(__file__).parent / "data"
SINAV_DIR = VERI / "sinavlar"
TARAMA_DIR = VERI / "taramalar"
for p in (SINAV_DIR, TARAMA_DIR):
    p.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024   # telefon fotoğrafı için 30 MB
kilit = threading.Lock()


# ---------------------------------------------------------------- depolama
def sinav_yolu(sid):
    if not sid.isalnum():
        abort(404)
    return SINAV_DIR / f"{sid}.json"


def sinav_yukle(sid):
    p = sinav_yolu(sid)
    if not p.exists():
        abort(404, "Sınav bulunamadı.")
    return json.loads(p.read_text(encoding="utf-8"))


def sinav_kaydet(sinav):
    sinav_yolu(sinav["id"]).write_text(json.dumps(sinav, ensure_ascii=False, indent=1), encoding="utf-8")


def duzen_of(sinav):
    return A.Duzen(sinav["soru_sayisi"], sinav["sik_sayisi"], sinav["hane_sayisi"])


def sinav_json(sinav, ozet=True):
    """Tarayıcıya gidecek hâl."""
    cikti = {k: sinav[k] for k in ("id", "ad", "soru_sayisi", "sik_sayisi", "hane_sayisi", "anahtar", "olusturma")}
    cikti["siklar"] = "ABCDEFGH"[:sinav["sik_sayisi"]]
    cikti["anahtar_hazir"] = any(c != "-" for c in sinav["anahtar"])
    cikti["tarama_sayisi"] = len(sinav["sonuclar"])
    cikti["ogrenciler"] = sinav.get("ogrenciler", {})
    cikti["ogrenci_sayisi"] = len(cikti["ogrenciler"])
    return cikti


def sonuc_json(sinav, sonuc):
    d = duzen_of(sinav)
    ozet = O.degerlendir(sonuc["secimler"], sinav["anahtar"], d)
    adim_mevcut = (TARAMA_DIR / sinav["id"] / f"{sonuc['id']}_adim1_kose.jpg").exists()
    ogrenciler = sinav.get("ogrenciler", {})
    return {
        "id": sonuc["id"],
        "ogr_no": sonuc["ogr_no"],
        "ad_soyad": ogrenciler.get(sonuc["ogr_no"], ""),
        "zaman": sonuc["zaman"],
        "belirsiz_haneler": sonuc["belirsiz_haneler"],
        "secimler": sonuc["secimler"],
        "supheli_sorular": sonuc.get("supheli_sorular", []),
        "adimlar_var": adim_mevcut,
        **ozet,
    }


def hata(mesaj, kod=400):
    return jsonify({"hata": mesaj}), kod


@app.errorhandler(404)
def bulunamadi(e):
    if request.path.startswith("/api/"):
        return hata("Bulunamadı.", 404)
    return e


@app.errorhandler(413)
def cok_buyuk(e):
    return hata("Dosya çok büyük (en fazla 30 MB).", 413)


# ---------------------------------------------------------------- sayfa
@app.get("/")
def ana_sayfa():
    return render_template("index.html")


# ---------------------------------------------------------------- düzen önizleme
def duzen_parametreleri():
    try:
        return int(request.args["soru"]), int(request.args["sik"]), int(request.args.get("hane", A.VARSAYILAN_HANE))
    except (KeyError, ValueError):
        abort(400)


@app.get("/api/duzen")
def duzen_bilgi():
    """Seçilen düzene kaç soru sığar, sığıyor mu?"""
    soru, sik, hane = duzen_parametreleri()
    cevap = {"en_fazla_soru": A.en_fazla_soru(sik) if A.SIK_MIN <= sik <= A.SIK_MAX else 0}
    try:
        d = A.Duzen(soru, sik, hane)
        cevap.update(gecerli=True, sutun=d.sutun_sayisi, satir=d.satir_sayisi)
    except A.DuzenHatasi as e:
        cevap.update(gecerli=False, mesaj=str(e))
    return jsonify(cevap)


@app.get("/api/onizleme.png")
def onizleme():
    soru, sik, hane = duzen_parametreleri()
    try:
        d = A.Duzen(soru, sik, hane)
    except A.DuzenHatasi as e:
        return hata(str(e))
    im = F.bos_form(d, request.args.get("ad", ""))
    im = im.resize((A.W, A.H))
    return Response(F.png_bytes(im), mimetype="image/png")


# ---------------------------------------------------------------- sınavlar
@app.get("/api/sinavlar")
def sinavlari_listele():
    liste = [json.loads(p.read_text(encoding="utf-8")) for p in SINAV_DIR.glob("*.json")]
    liste.sort(key=lambda s: s["olusturma"], reverse=True)
    return jsonify([sinav_json(s) for s in liste])


@app.post("/api/sinavlar")
def sinav_olustur():
    veri = request.get_json(silent=True) or {}
    try:
        soru, sik = int(veri.get("soru_sayisi", 0)), int(veri.get("sik_sayisi", 0))
        hane = int(veri.get("hane_sayisi", A.VARSAYILAN_HANE))
        d = A.Duzen(soru, sik, hane)
    except (TypeError, ValueError) as e:
        return hata(str(e) if isinstance(e, A.DuzenHatasi) else "Sayıları kontrol edin.")
    ad = str(veri.get("ad", "")).strip()[:60] or f"Sınav {datetime.now():%d.%m.%Y %H:%M}"
    sinav = {
        "id": uuid.uuid4().hex[:8], "ad": ad,
        "soru_sayisi": d.soru_sayisi, "sik_sayisi": d.sik_sayisi, "hane_sayisi": d.hane_sayisi,
        "anahtar": "-" * d.soru_sayisi,
        "olusturma": datetime.now().isoformat(timespec="seconds"),
        "ogrenciler": {},
        "sonuclar": [],
    }
    with kilit:
        sinav_kaydet(sinav)
    return jsonify(sinav_json(sinav)), 201


@app.get("/api/sinavlar/<sid>")
def sinav_getir(sid):
    return jsonify(sinav_json(sinav_yukle(sid)))


@app.delete("/api/sinavlar/<sid>")
def sinav_sil(sid):
    with kilit:
        sinav_yukle(sid)
        sinav_yolu(sid).unlink()
        klasor = TARAMA_DIR / sid
        if klasor.exists():
            for f in klasor.iterdir():
                f.unlink()
            klasor.rmdir()
    return "", 204


@app.put("/api/sinavlar/<sid>/anahtar")
def anahtar_kaydet(sid):
    veri = request.get_json(silent=True) or {}
    anahtar = str(veri.get("anahtar", "")).upper()
    with kilit:
        sinav = sinav_yukle(sid)
        if not duzen_of(sinav).anahtar_gecerli_mi(anahtar):
            return hata("Anahtar geçersiz.")
        sinav["anahtar"] = anahtar
        sinav_kaydet(sinav)
    return jsonify(sinav_json(sinav))


# ---------------------------------------------------------------- sınıf listesi (.xlsx / .csv)
def _sinif_satirlarini_ayristir(satirlar, hane_sayisi):
    """Başlıklı veya başlıksız tablo satırlarından {ogr_no: ad_soyad} sözlüğü üretir."""
    temiz_satirlar = []
    for s in satirlar:
        hucreler = [str(c).strip() if c is not None else "" for c in s]
        if any(hucreler):
            temiz_satirlar.append(hucreler)
    if not temiz_satirlar:
        return {}

    ilk = [h.lower().replace("ı", "i").replace("ö", "o").replace("ü", "u").replace("ş", "s").replace("ğ", "g").replace("ç", "c")
           for h in temiz_satirlar[0]]
    no_idx = ad_idx = soyad_idx = None
    baslik_var = False

    for i, h in enumerate(ilk):
        if any(k in h for k in ("no", "numara", "id")):
            no_idx = i
            baslik_var = True
        elif "soyad" in h:
            soyad_idx = i
            baslik_var = True
        elif "ad" in h or "isim" in h:
            ad_idx = i
            baslik_var = True

    veri_satirlari = temiz_satirlar[1:] if baslik_var else temiz_satirlar
    ogrenciler = {}

    for satir in veri_satirlari:
        ogr_no = ""
        if no_idx is not None and no_idx < len(satir):
            ham_no = re.sub(r"\.0$", "", satir[no_idx])
            ogr_no = re.sub(r"\D", "", ham_no)
        else:
            for c in satir:
                ham_no = re.sub(r"\.0$", "", c)
                rakamlar = re.sub(r"\D", "", ham_no)
                if len(rakamlar) == hane_sayisi:
                    ogr_no = rakamlar
                    break

        if len(ogr_no) != hane_sayisi:
            continue

        parcalar = []
        if ad_idx is not None and ad_idx < len(satir) and satir[ad_idx]:
            parcalar.append(satir[ad_idx])
        if soyad_idx is not None and soyad_idx < len(satir) and satir[soyad_idx]:
            parcalar.append(satir[soyad_idx])
        if not parcalar:
            for i, c in enumerate(satir):
                if i == no_idx:
                    continue
                temiz = re.sub(r"\.0$", "", c)
                if temiz and not temiz.isdigit():
                    parcalar.append(temiz)

        ad_soyad = " ".join(" ".join(parcalar).split())[:80]
        if ad_soyad:
            ogrenciler[ogr_no] = ad_soyad

    return ogrenciler


@app.post("/api/sinavlar/<sid>/ogrenciler")
def sinif_listesi_yukle(sid):
    sinav = sinav_yukle(sid)
    dosya = request.files.get("dosya")
    if dosya is None or not dosya.filename:
        return hata("Lütfen .xlsx veya .csv uzantılı bir sınıf listesi seçin.")

    ad = dosya.filename.lower()
    icerik = dosya.read()
    satirlar = []

    if ad.endswith(".xlsx"):
        try:
            import openpyxl
        except ImportError:
            return hata("Sunucuda openpyxl kütüphanesi kurulu değil. Terminalde 'pip install openpyxl' çalıştırın.", 500)
        try:
            wb = openpyxl.load_workbook(io.BytesIO(icerik), read_only=True, data_only=True)
            ws = wb.active
            satirlar = list(ws.iter_rows(values_only=True))
            wb.close()
        except Exception:
            return hata("Excel (.xlsx) dosyası okunamadı. Dosyanın bozuk olmadığından emin olun.")
    elif ad.endswith(".csv") or ad.endswith(".txt"):
        metin = None
        for enc in ("utf-8-sig", "cp1254", "latin-1"):
            try:
                metin = icerik.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if metin is None:
            return hata("CSV dosyasının karakter kodlaması okunamadı.")
        ayrac = ";" if metin.count(";") >= metin.count(",") else ","
        satirlar = list(csv.reader(io.StringIO(metin), delimiter=ayrac))
    else:
        return hata("Desteklenmeyen dosya formatı. Yalnızca .xlsx veya .csv yükleyebilirsiniz.")

    ogrenciler = _sinif_satirlarini_ayristir(satirlar, sinav["hane_sayisi"])
    if not ogrenciler:
        return hata(f"Dosyada {sinav['hane_sayisi']} haneli öğrenci numarası ve ad-soyad eşleşmesi bulunamadı.")

    with kilit:
        sinav = sinav_yukle(sid)
        sinav["ogrenciler"] = ogrenciler
        sinav_kaydet(sinav)

    return jsonify(sinav_json(sinav))


@app.delete("/api/sinavlar/<sid>/ogrenciler")
def sinif_listesi_sil(sid):
    with kilit:
        sinav = sinav_yukle(sid)
        sinav["ogrenciler"] = {}
        sinav_kaydet(sinav)
    return jsonify(sinav_json(sinav))


# ---------------------------------------------------------------- form indirme
@app.get("/sinavlar/<sid>/form.<bicim>")
def form_indir(sid, bicim):
    sinav = sinav_yukle(sid)
    if bicim not in ("pdf", "png"):
        abort(404)
    im = F.bos_form(duzen_of(sinav), sinav["ad"])
    if bicim == "pdf":
        veri, tur = F.pdf_bytes(im), "application/pdf"
    else:
        veri, tur = F.png_bytes(im), "image/png"
    return send_file(io.BytesIO(veri), mimetype=tur, as_attachment=request.args.get("indir") == "1",
                     download_name=f"optik_form_{sid}.{bicim}")


# ---------------------------------------------------------------- tarama
def yuklenen_foto():
    dosya = request.files.get("foto")
    if dosya is None:
        raise O.FormHatasi("Fotoğraf gelmedi.")
    return O.goruntu_yukle(dosya.read())


@app.post("/api/sinavlar/<sid>/tara")
def tara(sid):
    sinav = sinav_yukle(sid)
    try:
        cozum = O.formu_coz(yuklenen_foto(), duzen_of(sinav), adimlar=True)
    except O.FormHatasi as e:
        return hata(str(e), 422)

    rid = uuid.uuid4().hex[:8]
    klasor = TARAMA_DIR / sid
    klasor.mkdir(exist_ok=True)
    cv2.imwrite(str(klasor / f"{rid}.jpg"), cozum["kagit"], [cv2.IMWRITE_JPEG_QUALITY, 88])   # düzleştirilmiş, işaretsiz
    adim_gorselleri = cozum.get("adim_gorselleri") or {}
    for adim_adi in ("adim1_kose", "adim2_duz", "adim3_arka", "adim4_koyuluk"):
        if adim_adi in adim_gorselleri and adim_gorselleri[adim_adi] is not None:
            cv2.imwrite(str(klasor / f"{rid}_{adim_adi}.jpg"), adim_gorselleri[adim_adi], [cv2.IMWRITE_JPEG_QUALITY, 85])

    sonuc = {
        "id": rid,
        "ogr_no": cozum["ogr_no"],
        "belirsiz_haneler": cozum["belirsiz_haneler"],
        "secimler": cozum["secimler"],
        "supheli_sorular": cozum.get("supheli_sorular", []),
        "zaman": datetime.now().isoformat(timespec="seconds"),
    }
    guncellendi = False
    with kilit:
        sinav = sinav_yukle(sid)
        ogr_no = sonuc["ogr_no"]
        if ogr_no and "?" not in ogr_no:
            for i, eski in enumerate(sinav["sonuclar"]):
                if eski.get("ogr_no") == ogr_no:
                    (klasor / f"{eski['id']}.jpg").unlink(missing_ok=True)
                    for adim_adi in ("adim1_kose", "adim2_duz", "adim3_arka", "adim4_koyuluk"):
                        (klasor / f"{eski['id']}_{adim_adi}.jpg").unlink(missing_ok=True)
                    sinav["sonuclar"][i] = sonuc
                    guncellendi = True
                    break
        if not guncellendi:
            sinav["sonuclar"].append(sonuc)
        sinav_kaydet(sinav)

    cevap = sonuc_json(sinav, sonuc)
    cevap["guncellendi"] = guncellendi
    return jsonify(cevap), 201


@app.post("/api/sinavlar/<sid>/anahtar-oku")
def anahtar_oku(sid):
    """Doğru cevapları işaretlenmiş bir formu okuyup anahtar önerir (kaydetmez; kullanıcı onaylar)."""
    sinav = sinav_yukle(sid)
    d = duzen_of(sinav)
    try:
        cozum = O.formu_coz(yuklenen_foto(), d)
    except O.FormHatasi as e:
        return hata(str(e), 422)
    anahtar, belirsiz = O.anahtar_olustur(cozum["secimler"], d)
    return jsonify({"anahtar": anahtar, "belirsiz_sorular": belirsiz})


# ---------------------------------------------------------------- sonuçlar
@app.get("/api/sinavlar/<sid>/sonuclar")
def sonuclar(sid):
    sinav = sinav_yukle(sid)
    liste = [sonuc_json(sinav, s) for s in sinav["sonuclar"]]
    for s in liste:
        s["detay"] = None
    return jsonify(liste[::-1])


def sonuc_bul(sinav, rid):
    for s in sinav["sonuclar"]:
        if s["id"] == rid:
            return s
    abort(404)


@app.get("/api/sinavlar/<sid>/sonuclar/<rid>")
def sonuc_getir(sid, rid):
    sinav = sinav_yukle(sid)
    return jsonify(sonuc_json(sinav, sonuc_bul(sinav, rid)))


@app.get("/api/sinavlar/<sid>/sonuclar/<rid>/resim.jpg")
def sonuc_resim(sid, rid):
    """Düzleştirilmiş kâğıdın üzerine, GÜNCEL anahtara göre doğru/yanlışı çizer."""
    sinav = sinav_yukle(sid)
    sonuc = sonuc_bul(sinav, rid)
    if not rid.isalnum():
        abort(404)
    kagit = cv2.imread(str(TARAMA_DIR / sid / f"{rid}.jpg"))
    if kagit is None:
        abort(404)
    cizim = O.sonuc_ciz(
        kagit,
        sonuc["ogr_no"],
        sonuc["secimler"],
        sinav["anahtar"],
        duzen_of(sinav),
        sonuc.get("supheli_sorular", []),
    )
    ok, buf = cv2.imencode(".jpg", cizim, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return Response(buf.tobytes(), mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/sinavlar/<sid>/sonuclar/<rid>/adim/<adim_adi>.jpg")
def sonuc_adim_resim(sid, rid, adim_adi):
    """Görüntü işleme hattının ara aşama görselini döndürür."""
    if adim_adi not in ("adim1_kose", "adim2_duz", "adim3_arka", "adim4_koyuluk") or not rid.isalnum():
        abort(404)
    sinav = sinav_yukle(sid)
    sonuc_bul(sinav, rid)
    dosya = TARAMA_DIR / sid / f"{rid}_{adim_adi}.jpg"
    if not dosya.exists():
        abort(404)
    return send_file(dosya, mimetype="image/jpeg")


@app.patch("/api/sinavlar/<sid>/sonuclar/<rid>")
def sonuc_duzenle(sid, rid):
    """Okunamayan ('?') öğrenci numarasını elle düzeltmek için."""
    veri = request.get_json(silent=True) or {}
    ogr_no = str(veri.get("ogr_no", "")).strip()
    with kilit:
        sinav = sinav_yukle(sid)
        sonuc = sonuc_bul(sinav, rid)
        if len(ogr_no) != sinav["hane_sayisi"] or not all(c.isdigit() or c == "?" for c in ogr_no):
            return hata(f"Öğrenci no {sinav['hane_sayisi']} haneli olmalı (okunamayan haneler için ?).")
        sonuc["ogr_no"] = ogr_no
        sonuc["belirsiz_haneler"] = [i + 1 for i, c in enumerate(ogr_no) if c == "?"]
        sinav_kaydet(sinav)
    return jsonify(sonuc_json(sinav, sonuc))


@app.delete("/api/sinavlar/<sid>/sonuclar/<rid>")
def sonuc_sil(sid, rid):
    with kilit:
        sinav = sinav_yukle(sid)
        sonuc_bul(sinav, rid)
        sinav["sonuclar"] = [s for s in sinav["sonuclar"] if s["id"] != rid]
        sinav_kaydet(sinav)
        (TARAMA_DIR / sid / f"{rid}.jpg").unlink(missing_ok=True)
        for adim_adi in ("adim1_kose", "adim2_duz", "adim3_arka", "adim4_koyuluk"):
            (TARAMA_DIR / sid / f"{rid}_{adim_adi}.jpg").unlink(missing_ok=True)
    return "", 204


@app.get("/sinavlar/<sid>/sonuclar.csv")
def sonuclar_csv(sid):
    """Excel'de (Türkçe) doğrudan açılır: ; ayracı + UTF-8 BOM."""
    sinav = sinav_yukle(sid)
    d = duzen_of(sinav)
    ogrenciler = sinav.get("ogrenciler", {})
    cikti = io.StringIO()
    w = csv.writer(cikti, delimiter=";")
    w.writerow(["Öğrenci No", "Ad Soyad", "Doğru", "Yanlış", "Boş", "Çift işaret", "Puan (%)", "Zaman"]
               + [f"S{i}" for i in range(1, d.soru_sayisi + 1)])
    w.writerow(["ANAHTAR", "", "", "", "", "", "", ""] + list(sinav["anahtar"]))
    for s in sinav["sonuclar"]:
        o = O.degerlendir(s["secimler"], sinav["anahtar"], d)
        ad_soyad = ogrenciler.get(s["ogr_no"], "")
        w.writerow([s["ogr_no"], ad_soyad, o["dogru"], o["yanlis"], o["bos"], o["cift"],
                    "" if o["yuzde"] is None else str(o["yuzde"]).replace(".", ","), s["zaman"]] + s["secimler"])
    veri = "\ufeff" + cikti.getvalue()
    return Response(veri, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="sonuclar_{sid}.csv"'})


# ---------------------------------------------------------------- çalıştır
def yerel_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"\n  Bilgisayardan : http://localhost:{port}")
    print(f"  Telefondan    : http://{yerel_ip()}:{port}   (aynı Wi-Fi'de olmalı)\n")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)