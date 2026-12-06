import sys; sys.path.insert(0,'.')
import numpy as np, cv2
import form_ayar as A, form_olustur as F, optik_okuma as O, test_okuma as T
from PIL import Image

def senaryo(ad, soru, sik, doldurma=(25,25,25), golge=None, bulanik=0, jpeg=95, kucult=1.0, dst=T.DST_NORMAL, gurultu=0, parlak=1.0):
    d=A.Duzen(soru,sik,9)
    anahtar="".join(d.siklar[(q*7+3)%sik] for q in range(soru))
    cev=F.ornek_cevaplar(d,anahtar)
    im=F.bos_form(d)
    # özel doldurma rengi
    from PIL import ImageDraw
    dr=ImageDraw.Draw(im)
    for q,c in enumerate(cev):
        if c is None: continue
        for j in (c if isinstance(c,list) else [c]):
            x,y=d.soru_merkez(q,j); F.daire(dr,x,y,d.soru_r-2,fill=doldurma)
    for h,ch in enumerate("210400172"):
        x,y=d.id_merkez(h,int(ch)); F.daire(dr,x,y,d.id_r-1,fill=doldurma)
    foto=F.foto_gibi(im,dst=dst).astype(np.float32)
    if golge=="diyagonal":
        h,w=foto.shape[:2]; yy,xx=np.mgrid[0:h,0:w]
        foto*= (0.45+0.55*np.clip((xx/w*0.8+yy/h*0.2),0,1))[...,None]
    if golge=="el":   # kâğıdın bir bölgesine yumuşak gölge
        h,w=foto.shape[:2]; yy,xx=np.mgrid[0:h,0:w]
        foto*= (1-0.55*np.exp(-(((xx-500)/220)**2+((yy-800)/260)**2)))[...,None]
    foto=foto*parlak
    if gurultu: foto+=np.random.default_rng(3).normal(0,gurultu,foto.shape)
    foto=np.clip(foto,0,255).astype(np.uint8)
    if bulanik: foto=cv2.GaussianBlur(foto,(0,0),bulanik)
    if kucult!=1.0: foto=cv2.resize(foto,None,fx=kucult,fy=kucult,interpolation=cv2.INTER_AREA)
    ok,buf=cv2.imencode(".jpg",foto,[cv2.IMWRITE_JPEG_QUALITY,jpeg]); img=O.goruntu_yukle(buf.tobytes())
    beklenen=["-" if c is None else ("ÇİFT" if isinstance(c,list) else d.siklar[c]) for c in cev]
    try:
        co=O.formu_coz(img,d)
    except O.FormHatasi as e:
        return f"✘ {ad}: {e}"
    hat=[q+1 for q,(a,b) in enumerate(zip(co['secimler'],beklenen)) if a!=b]
    no_ok = co['ogr_no']=="210400172"
    return f"{'✔' if not hat and no_ok else '✘'} {ad}: hatalı soru {hat} no={co['ogr_no']}"

"""Zor çekim koşulları: soluk kalem, gölge, bulanıklık, düşük çözünürlük, aşırı karanlık/parlak.
    python test_zor.py"""
SENARYOLAR=[
 ("normal",dict()),
 ("soluk kurşun kalem (gri 110)",dict(doldurma=(110,110,110))),
 ("çok soluk kalem (gri 150)",dict(doldurma=(150,150,150))),
 ("çapraz gölge",dict(golge="diyagonal")),
 ("el gölgesi",dict(golge="el")),
 ("bulanık (sigma 2)",dict(bulanik=2.0)),
 ("bulanık+gürültü+düşük jpeg",dict(bulanik=1.5,gurultu=12,jpeg=40)),
 ("küçük çözünürlük (0.5x)",dict(kucult=0.5)),
 ("karanlık foto",dict(parlak=0.45)),
 ("aşırı parlak",dict(parlak=1.5)),
 ("soluk+gölge",dict(doldurma=(120,120,120),golge="el")),
 ("çok bulanık (sigma 3)",dict(bulanik=3.0)),
 ("egik perspektif + soluk",dict(dst=T.DST_EGIK,doldurma=(130,130,130))),
 ("çok soluk (gri 170)",dict(doldurma=(170,170,170))),
]
hata=0
for soru,sik in ((30,4),(60,5),(20,2),(40,8),(100,4)):
    print(f"--- {soru} soru {sik} şık")
    for ad,kw in SENARYOLAR:
        r=senaryo(ad,soru,sik,**kw); print(r); hata+=r.startswith('✘')
print('\nTÜM ZOR TESTLER GEÇTİ' if not hata else f'\n{hata} zor test BAŞARISIZ')
