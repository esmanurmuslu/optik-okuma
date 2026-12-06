"""
Web API uçtan uca testi (geçici klasörde çalışır, data/ klasörüne dokunmaz).
    python test_web.py
"""
import io
import tempfile
from pathlib import Path
import cv2
import app as W
import form_ayar as A
import form_olustur as F
import test_okuma as T


def jpeg(img):
    return io.BytesIO(cv2.imencode(".jpg", img)[1].tobytes())


def kontrol(ad, kosul, ayrinti=""):
    print(f"{'✔' if kosul else '✘'} {ad} {ayrinti}")
    if not kosul:
        raise SystemExit(1)


tmp = Path(tempfile.mkdtemp())
W.SINAV_DIR, W.TARAMA_DIR = tmp / "s", tmp / "t"
W.SINAV_DIR.mkdir(); W.TARAMA_DIR.mkdir()
c = W.app.test_client()

# --- sınav oluştur (40 soru, 5 şık) ---
r = c.post("/api/sinavlar", json={"ad": "Vize <b>1</b>", "soru_sayisi": 40, "sik_sayisi": 5, "hane_sayisi": 9})
kontrol("sınav oluşturuldu", r.status_code == 201, r.json.get("ad", ""))
sid = r.json["id"]
kontrol("geçersiz düzen reddedildi", c.post("/api/sinavlar", json={"soru_sayisi": 100, "sik_sayisi": 8}).status_code == 400)
kontrol("saçma giriş reddedildi", c.post("/api/sinavlar", json={"soru_sayisi": "x", "sik_sayisi": 4}).status_code == 400)

# --- form indir ---
pdf = c.get(f"/sinavlar/{sid}/form.pdf")
kontrol("PDF form", pdf.status_code == 200 and pdf.data[:4] == b"%PDF", f"{len(pdf.data) // 1024} KB")
png = c.get(f"/sinavlar/{sid}/form.png")
kontrol("PNG form", png.status_code == 200 and png.data[:4] == b"\x89PNG")
kontrol("önizleme", c.get("/api/onizleme.png?soru=40&sik=5&hane=9").status_code == 200)

# --- anahtar ---
d = A.Duzen(40, 5, 9)
anahtar = "".join(d.siklar[(q * 7 + 3) % 5] for q in range(40))
kontrol("kötü anahtar reddedildi", c.put(f"/api/sinavlar/{sid}/anahtar", json={"anahtar": "ABC"}).status_code == 400)
kontrol("harf dışı anahtar reddedildi", c.put(f"/api/sinavlar/{sid}/anahtar", json={"anahtar": "Z" * 40}).status_code == 400)

# --- anahtarsız tarama ---
cev = F.ornek_cevaplar(d, anahtar)
dolu = F.doldur(F.bos_form(d), d, cev, "210400172")
foto = F.foto_gibi(dolu, dst=T.DST_EGIK, doner=90)
r = c.post(f"/api/sinavlar/{sid}/tara", data={"foto": (jpeg(foto), "k.jpg")}, content_type="multipart/form-data")
kontrol("anahtarsız tarama", r.status_code == 201 and r.json["toplam"] == 0 and r.json["ogr_no"] == "210400172")

# --- anahtarı kaydet → eski tarama kendiliğinden puanlanır ---
r = c.put(f"/api/sinavlar/{sid}/anahtar", json={"anahtar": anahtar})
kontrol("anahtar kaydedildi", r.status_code == 200 and r.json["anahtar_hazir"])
sonuclar = c.get(f"/api/sinavlar/{sid}/sonuclar").json
kontrol("sonuç yeni anahtarla puanlandı", sonuclar[0]["dogru"] == 35 and sonuclar[0]["yanlis"] == 3,
        f"{sonuclar[0]['dogru']}/{sonuclar[0]['toplam']}")

# --- ikinci öğrenci, ID okunamayan ---
dolu2 = F.doldur(F.bos_form(d), d, [d.siklar.index(ch) for ch in anahtar], "123456789")
r = c.post(f"/api/sinavlar/{sid}/tara", data={"foto": (jpeg(F.foto_gibi(dolu2)), "k2.jpg")}, content_type="multipart/form-data")
kontrol("tam puan", r.json["dogru"] == 40 and r.json["ogr_no"] == "123456789", f"{r.json['dogru']}/40")
rid = r.json["id"]

# --- resim, düzenleme, CSV ---
img = c.get(f"/api/sinavlar/{sid}/sonuclar/{rid}/resim.jpg")
kontrol("işaretli resim", img.status_code == 200 and img.data[:2] == b"\xff\xd8")
kontrol("no düzelt", c.patch(f"/api/sinavlar/{sid}/sonuclar/{rid}", json={"ogr_no": "987654321"}).json["ogr_no"] == "987654321")
kontrol("hatalı no reddedildi", c.patch(f"/api/sinavlar/{sid}/sonuclar/{rid}", json={"ogr_no": "12"}).status_code == 400)
csv_ = c.get(f"/sinavlar/{sid}/sonuclar.csv").data.decode("utf-8-sig")
kontrol("CSV", csv_.count("\n") >= 4 and "987654321;40;0;0;0;100" in csv_, csv_.splitlines()[2][:40])

# --- bozuk girdiler ---
r = c.post(f"/api/sinavlar/{sid}/tara", data={"foto": (io.BytesIO(b"bu resim degil"), "x.jpg")}, content_type="multipart/form-data")
kontrol("bozuk dosya anlamlı hata verir", r.status_code == 422, r.json["hata"])
bos = cv2.imencode(".jpg", (255 * __import__("numpy").ones((800, 600, 3))).astype("uint8"))[1].tobytes()
r = c.post(f"/api/sinavlar/{sid}/tara", data={"foto": (io.BytesIO(bos), "b.jpg")}, content_type="multipart/form-data")
kontrol("köşesiz fotoğraf anlamlı hata verir", r.status_code == 422, r.json["hata"])
kontrol("olmayan sınav 404", c.get("/api/sinavlar/yok").status_code == 404)
kontrol("yol gezme engellendi", c.get("/api/sinavlar/..%2f..%2fetc").status_code == 404)

# --- HEIC fotoğraf (iPhone galerisi) ---
try:
    import pillow_heif
    from PIL import Image
    pillow_heif.register_heif_opener()
    buf = io.BytesIO()
    Image.fromarray(cv2.cvtColor(F.foto_gibi(dolu2), cv2.COLOR_BGR2RGB)).save(buf, "HEIF")
    buf.seek(0)
    r = c.post(f"/api/sinavlar/{sid}/tara", data={"foto": (buf, "IMG_0001.HEIC")}, content_type="multipart/form-data")
    kontrol("HEIC fotoğraf okundu", r.status_code == 201 and r.json["dogru"] == 40, f"{r.json.get('dogru')}/40")
    c.delete(f"/api/sinavlar/{sid}/sonuclar/{r.json['id']}")
except ImportError:
    print("- HEIC testi atlandı (pip install pillow-heif)")

# --- anahtar formdan oku ---
r = c.post(f"/api/sinavlar/{sid}/anahtar-oku", data={"foto": (jpeg(F.foto_gibi(dolu2)), "a.jpg")}, content_type="multipart/form-data")
kontrol("anahtar formdan okundu", r.json["anahtar"] == anahtar, "")

# --- sil ---
kontrol("okuma silindi", c.delete(f"/api/sinavlar/{sid}/sonuclar/{rid}").status_code == 204)
kontrol("sınav silindi", c.delete(f"/api/sinavlar/{sid}").status_code == 204 and c.get(f"/api/sinavlar/{sid}").status_code == 404)
print("\nTÜM WEB TESTLERİ GEÇTİ")
