"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#app");

async function api(url, opt = {}) {
  const r = await fetch(url, opt);
  if (r.status === 204) return null;
  let j = null;
  try { j = await r.json(); } catch { /* gövde yok */ }
  if (!r.ok) throw new Error((j && j.hata) || `Sunucu hatası (${r.status})`);
  return j;
}
const jsonOpt = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

let toastZamani;
function toast(mesaj, hata = false) {
  const t = $("#toast");
  t.textContent = mesaj;
  t.className = "toast goster" + (hata ? " hata" : "");
  clearTimeout(toastZamani);
  toastZamani = setTimeout(() => (t.className = "toast"), 3500);
}

async function fotoHazirla(dosya) {
  try {
    const bmp = await createImageBitmap(dosya, { imageOrientation: "from-image" });
    const olcek = Math.min(1, 2200 / Math.max(bmp.width, bmp.height));
    const tuval = document.createElement("canvas");
    tuval.width = Math.round(bmp.width * olcek);
    tuval.height = Math.round(bmp.height * olcek);
    tuval.getContext("2d").drawImage(bmp, 0, 0, tuval.width, tuval.height);
    bmp.close && bmp.close();
    const blob = await new Promise(r => tuval.toBlob(r, "image/jpeg", 0.92));
    if (blob) return new File([blob], (dosya.name || "foto").replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch (e) { /* çözülemedi: orijinali gönder */ }
  return dosya;
}

/* ============================================================ yönlendirme */
function route() {
  const m = location.hash.match(/^#\/sinav\/(\w+)/);
  if (m) sinavSayfasi(m[1]); else anaSayfa();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
route();

/* ============================================================ ana sayfa: yeni sınav + liste */
async function anaSayfa() {
  app.innerHTML = `
    <h1>Yeni sınav</h1>
    <p class="soluk">Soru ve şık sayısını seç; form buna göre otomatik çizilir. Sonra yazdırıp öğrencilere dağıt, telefondan okut.</p>
    <form id="yeni" class="kart yeni">
      <div>
        <label class="alan"><span>Sınav adı</span><input type="text" name="ad" maxlength="60" placeholder="Örn. Görüntü İşleme Vize" autocomplete="off"></label>
        <div class="satir2">
          <label class="alan"><span>Soru sayısı</span><input type="number" name="soru_sayisi" value="30" min="1" max="120" inputmode="numeric" required></label>
          <label class="alan"><span>Öğrenci no hane sayısı</span><input type="number" name="hane_sayisi" value="9" min="4" max="14" inputmode="numeric" required></label>
        </div>
        <div class="alan"><span style="display:block;margin-bottom:5px;font-weight:600">Şık sayısı</span>
          <div class="segment" id="siklar">
            ${[2, 3, 4, 5, 6, 7, 8].map(n => `<label><input type="radio" name="sik_sayisi" value="${n}" ${n === 4 ? "checked" : ""}><span>${n}</span></label>`).join("")}
          </div>
          <div class="soluk" id="sikHarf" style="margin-top:6px"></div>
        </div>
        <div id="duzenDurum"></div>
        <button class="btn" id="olustur" type="submit">Sınavı oluştur</button>
      </div>
      <div class="onizleme-kutu"><img class="onizleme" id="onizleme" alt="Formun önizlemesi"></div>
    </form>
    <h1>Sınavlarım</h1>
    <ul class="sinav-liste" id="liste"><li class="soluk">Yükleniyor…</li></ul>`;

  const form = $("#yeni");
  const deger = () => ({
    soru: +form.soru_sayisi.value, sik: +form.sik_sayisi.value, hane: +form.hane_sayisi.value, ad: form.ad.value.trim(),
  });
  let zamanlayici;
  async function guncelle() {
    const { soru, sik, hane, ad } = deger();
    $("#sikHarf").textContent = "Şıklar: " + "ABCDEFGH".slice(0, sik).split("").join(" – ");
    if (!soru || !hane) return;
    try {
      const b = await api(`/api/duzen?soru=${soru}&sik=${sik}&hane=${hane}`);
      const kutu = $("#duzenDurum");
      if (b.gecerli) {
        kutu.innerHTML = `<p class="uyari tamam">Sığıyor: ${b.sutun} sütun × ${b.satir} satır. (${sik} şıkta en fazla ${b.en_fazla_soru} soru.)</p>`;
        $("#onizleme").src = `/api/onizleme.png?soru=${soru}&sik=${sik}&hane=${hane}&ad=${encodeURIComponent(ad)}`;
      } else {
        kutu.innerHTML = `<p class="uyari hata">${esc(b.mesaj)}</p>`;
      }
      $("#olustur").disabled = !b.gecerli;
    } catch (e) { /* ağ hatası: sessiz */ }
  }
  form.addEventListener("input", () => { clearTimeout(zamanlayici); zamanlayici = setTimeout(guncelle, 250); });
  guncelle();

  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    const { soru, sik, hane, ad } = deger();
    try {
      const s = await api("/api/sinavlar", jsonOpt("POST", { ad, soru_sayisi: soru, sik_sayisi: sik, hane_sayisi: hane }));
      location.hash = `#/sinav/${s.id}`;
    } catch (e) { toast(e.message, true); }
  });

  try {
    const liste = await api("/api/sinavlar");
    $("#liste").innerHTML = liste.length ? liste.map(s => `
      <li><a href="#/sinav/${s.id}">
        <span><b>${esc(s.ad)}</b><span class="soluk">${s.soru_sayisi} soru · ${s.sik_sayisi} şık · ${s.tarama_sayisi} kâğıt okundu${s.ogrenci_sayisi ? ` · ${s.ogrenci_sayisi} kayıtlı öğrenci` : ""}</span></span>
        <span class="rozet">${s.anahtar_hazir ? "anahtar hazır" : "anahtar yok"}</span>
      </a></li>`).join("") : `<li class="soluk">Henüz sınav yok. Yukarıdan oluştur.</li>`;
  } catch (e) { toast(e.message, true); }
}

/* ============================================================ sınav sayfası */
let S = null;

async function sinavSayfasi(id) {
  app.innerHTML = `<p class="soluk">Yükleniyor…</p>`;
  let sinav;
  try { sinav = await api(`/api/sinavlar/${id}`); }
  catch (e) { app.innerHTML = `<div class="kart"><p>${esc(e.message)}</p><a href="#/">← Sınavlara dön</a></div>`; return; }
  S = { sinav, anahtar: sinav.anahtar.split(""), sekme: sinav.anahtar_hazir ? "tara" : "anahtar", kirli: false };
  cizSinav();
}

function cizSinav() {
  const { sinav: s } = S;
  app.innerHTML = `
    <a href="#/">← Tüm sınavlar</a>
    <h1>${esc(s.ad)}</h1>
    <div class="soluk">${s.soru_sayisi} soru · ${s.sik_sayisi} şık (${s.siklar.split("").join(" ")}) · ${s.hane_sayisi} haneli öğrenci no${s.ogrenci_sayisi ? ` · <b>${s.ogrenci_sayisi} öğrenci yüklü</b>` : ""}</div>
    <div class="btnler">
      <a class="btn ikincil" href="/sinavlar/${s.id}/form.pdf" target="_blank" rel="noopener">Formu aç / yazdır (PDF)</a>
      <a class="btn ikincil" href="/sinavlar/${s.id}/form.png?indir=1">PNG indir</a>
      <label class="btn ikincil" for="sinifDosya">📋 ${s.ogrenci_sayisi ? `Sınıf Listesini Güncelle (${s.ogrenci_sayisi})` : "Sınıf Listesi Yükle (.xlsx / .csv)"}</label>
      <input id="sinifDosya" class="dosya-gizli" type="file" accept=".xlsx,.csv,.txt">
      <button class="btn tehlike" id="sinavSil" type="button">🗑 Sınavı sil</button>
    </div>
    <div class="sekmeler" role="tablist">
      <button role="tab" data-sekme="anahtar">1 · Anahtar</button>
      <button role="tab" data-sekme="tara">2 · Okut</button>
      <button role="tab" data-sekme="sonuc">3 · Sonuçlar</button>
    </div>
    <div id="sekme"></div>`;

  $("#sinavSil").addEventListener("click", async () => {
    if (!confirm(`"${s.ad}" sınavı ve ${s.tarama_sayisi} okunmuş kâğıdı kalıcı olarak silinsin mi? Bu geri alınamaz.`)) return;
    try { await api(`/api/sinavlar/${s.id}`, { method: "DELETE" }); toast("Sınav silindi"); location.hash = "#/"; }
    catch (e) { toast(e.message, true); }
  });

  $("#sinifDosya").addEventListener("change", async ev => {
    const f = ev.target.files[0];
    if (!f) return;
    toast("Sınıf listesi yükleniyor…");
    try {
      const fd = new FormData();
      fd.append("dosya", f);
      S.sinav = await api(`/api/sinavlar/${s.id}/ogrenciler`, { method: "POST", body: fd });
      toast(`${S.sinav.ogrenci_sayisi} öğrenci eşleştirildi.` + (S.sinav.uyari ? ` Uyarı: ${S.sinav.uyari}` : ""), !!S.sinav.uyari);
      cizSinav();
    } catch (e) { toast(e.message, true); }
    ev.target.value = "";
  });

  $$(".sekmeler button").forEach(b => b.addEventListener("click", () => sekmeGit(b.dataset.sekme)));
  sekmeGit(S.sekme);
}

function sekmeGit(ad) {
  if (S.sekme === "anahtar" && ad !== "anahtar" && S.kirli && !confirm("Anahtardaki değişiklikler kaydedilmedi. Yine de geç?")) return;
  if (ad !== "anahtar") S.kirli = false;
  S.sekme = ad;
  $$(".sekmeler button").forEach(b => b.setAttribute("aria-selected", b.dataset.sekme === ad));
  ({ anahtar: anahtarSekmesi, tara: taraSekmesi, sonuc: sonucSekmesi })[ad]();
}

/* ------------------------------------------------------------ anahtar */
function anahtarSekmesi() {
  const s = S.sinav;
  const girilen = () => S.anahtar.filter(c => c !== "-").length;
  $("#sekme").innerHTML = `
    <div class="kart">
      <p class="soluk" style="margin-top:0">Her soru için doğru şıkka dokun (tekrar dokunursan silinir). Boş bırakılan soru <b>puanlanmaz</b>.</p>
      <div class="btnler" style="margin:0 0 12px">
        <label class="btn ikincil" for="anahtarFoto">📷 Anahtarı formdan oku</label>
        <input id="anahtarFoto" class="dosya-gizli" type="file" accept="image/*" capture="environment">
      </div>
      <p class="soluk" style="margin:0 0 10px">Öğretmen formunu doğru cevaplarla doldurup fotoğrafını çekersen anahtar otomatik gelir.</p>
      <div class="anahtar" id="grid">
        ${S.anahtar.map((c, q) => `
          <div class="soru" data-q="${q}"><span class="no">${q + 1}</span>
            <div class="chips">${s.siklar.split("").map(l => `<button type="button" class="chip ${c === l ? "on" : ""}" data-l="${l}" aria-label="${q + 1}. soru ${l}" aria-pressed="${c === l}">${l}</button>`).join("")}</div>
          </div>`).join("")}
      </div>
    </div>
    <div class="yapiskan">
      <button class="btn" id="kaydet">Anahtarı kaydet</button>
      <span class="soluk" id="sayac"></span>
    </div>`;
  const sayac = () => { $("#sayac").textContent = `${girilen()} / ${s.soru_sayisi} soru girildi` + (S.kirli ? " · kaydedilmedi" : ""); };
  sayac();

  $("#grid").addEventListener("click", ev => {
    const b = ev.target.closest(".chip");
    if (!b) return;
    const q = +b.closest(".soru").dataset.q;
    S.anahtar[q] = S.anahtar[q] === b.dataset.l ? "-" : b.dataset.l;
    $$(".chip", b.closest(".soru")).forEach(x => {
      const acik = x.dataset.l === S.anahtar[q];
      x.classList.toggle("on", acik);
      x.setAttribute("aria-pressed", acik);
    });
    S.kirli = true;
    sayac();
  });

  $("#kaydet").addEventListener("click", async () => {
    try {
      S.sinav = await api(`/api/sinavlar/${s.id}/anahtar`, jsonOpt("PUT", { anahtar: S.anahtar.join("") }));
      S.kirli = false;
      sayac();
      toast("Anahtar kaydedildi");
    } catch (e) { toast(e.message, true); }
  });

  $("#anahtarFoto").addEventListener("change", async ev => {
    const f = ev.target.files[0];
    if (!f) return;
    toast("Form okunuyor…");
    try {
      const v = new FormData(); v.append("foto", await fotoHazirla(f));
      const c = await api(`/api/sinavlar/${s.id}/anahtar-oku`, { method: "POST", body: v });
      S.anahtar = c.anahtar.split("");
      S.kirli = true;
      anahtarSekmesi();
      toast(c.belirsiz_sorular.length ? `Okundu. Şu sorular net değil (puanlanmaz): ${c.belirsiz_sorular.join(", ")}` : "Anahtar okundu, kontrol edip kaydet.",
            c.belirsiz_sorular.length > 0);
    } catch (e) { toast(e.message, true); }
    ev.target.value = "";
  });
}

/* ------------------------------------------------------------ tara */
function taraSekmesi() {
  const s = S.sinav;
  $("#sekme").innerHTML = `
    ${s.anahtar_hazir ? "" : `<p class="uyari">Cevap anahtarı henüz girilmedi. Okutabilirsin ama puan hesaplanmaz; anahtarı sonra girersen sonuçlar kendiliğinden güncellenir.</p>`}
    <div class="kart">
      <label class="btn buyuk" for="foto">📷 Kâğıdın fotoğrafını çek</label>
      <input id="foto" class="dosya-gizli" type="file" accept="image/*" capture="environment">
      <div class="btnler">
        <label class="btn ikincil" for="galeri">Galeriden seç (birden fazla olabilir)</label>
        <input id="galeri" class="dosya-gizli" type="file" accept="image/*" multiple>
      </div>
      <ul class="ipucu">
        <li>Kâğıdın <b>4 siyah köşe karesi</b> da görünsün; kâğıdı düz bir yüzeye koy.</li>
        <li>Gölge düşmesin, telefon mümkün olduğunca kâğıda dik olsun. Kâğıt yan dönük çekilse de okunur.</li>
        <li>Kalemle baloncuğu tam doldur; silinmiş ya da çift işaret "çift" sayılır.</li>
      </ul>
    </div>
    <div id="okunanlar"></div>`;
  const isle = async dosyalar => {
    for (const f of dosyalar) await tekTara(f);
  };
  $("#foto").addEventListener("change", ev => { isle([...ev.target.files]); ev.target.value = ""; });
  $("#galeri").addEventListener("change", ev => { isle([...ev.target.files]); ev.target.value = ""; });
}

async function tekTara(dosya) {
  const kutu = document.createElement("div");
  kutu.className = "kart yukleniyor";
  kutu.innerHTML = `<div class="donen"></div><span>Okunuyor… (${esc(dosya.name)})</span>`;
  $("#okunanlar").prepend(kutu);
  try {
    const v = new FormData(); v.append("foto", await fotoHazirla(dosya));
    const r = await api(`/api/sinavlar/${S.sinav.id}/tara`, { method: "POST", body: v });
    kutu.className = "kart";
    kutu.innerHTML = sonucKarti(r);
    sonucOlaylari(kutu, r, () => { kutu.remove(); });
    if (r.tekrar_no) {
      toast(`Dikkat: ${r.ogr_no} numaralı öğrenci için birden fazla okuma var. Yanlış olanı sil.`, true);
    }
  } catch (e) {
    kutu.className = "kart uyari hata";
    kutu.innerHTML = `<b>Okunamadı:</b> ${esc(e.message)}`;
  }
}

/* ------------------------------------------------------------ sonuç kartı (tarama + ayrıntı penceresi) */
function pipelineHtml(s, r) {
  if (!r.adimlar_var) return "";
  const adimlar = [
    { kod: "adim1_kose", baslik: "1. Köşe Tespiti", aciklama: "4 siyah referans karesi ve perspektif çerçevesi bulundu." },
    { kod: "adim2_duz", baslik: "2. Perspektif Düzeltme", aciklama: "Homography dönüşümüyle kâğıt kuşbakışı düzleme oturtuldu." },
    { kod: "adim3_arka", baslik: "3. Morfolojik Arka Plan", aciklama: "31×31 Closing ile kalem izleri silinip gölge haritası çıkarıldı." },
    { kod: "adim4_koyuluk", baslik: "4. Koyuluk Haritası", aciklama: "Arka plan normalizasyonu sonrası gölgeden arındırılmış sinyal." },
  ];
  return `
    <details class="pipeline-kutu">
      <summary>Görüntü İşleme Aşamalarını Gör (4 Adım)</summary>
      <div class="pipeline-grid">
        ${adimlar.map(a => `
          <figure class="pipeline-kart">
            <a href="/api/sinavlar/${s.id}/sonuclar/${r.id}/adim/${a.kod}.jpg" target="_blank" rel="noopener" title="Büyütmek için tıkla">
              <img loading="lazy" src="/api/sinavlar/${s.id}/sonuclar/${r.id}/adim/${a.kod}.jpg" alt="${esc(a.baslik)}">
            </a>
            <figcaption><b>${esc(a.baslik)}</b><span>${esc(a.aciklama)}</span></figcaption>
          </figure>
        `).join("")}
      </div>
    </details>`;
}

function sonucKarti(r) {
  const s = S.sinav;
  const puanli = r.toplam > 0;
  const belirsiz = r.belirsiz_haneler.length > 0;
  const supheliler = r.supheli_sorular || [];
  const yanlisler = r.detay ? r.detay.filter(d => d.durum === "yanlis" || d.durum === "cift") : [];
  const adSoyad = r.ad_soyad || (s.ogrenciler && s.ogrenciler[r.ogr_no]) || "";
  return `
    <div class="sonuc-ust">
      ${puanli ? `<div class="puan">${r.dogru}<small> / ${r.toplam}</small></div><div class="soluk">%${r.yuzde}</div>`
               : `<div class="soluk">Anahtar yok: ${r.secimler.filter(x => s.siklar.includes(x)).length} / ${s.soru_sayisi} soru işaretli okundu</div>`}
    </div>
    ${adSoyad ? `<p style="margin:4px 0 8px;font-size:1.05rem"><b>Öğrenci:</b> ${esc(adSoyad)}</p>` : ""}
    ${puanli ? `<div class="sayilar"><span class="sayi d">Doğru ${r.dogru}</span><span class="sayi y">Yanlış ${r.yanlis}</span>
      <span class="sayi b">Boş ${r.bos}</span>${r.cift ? `<span class="sayi y">Çift işaret ${r.cift}</span>` : ""}</div>` : ""}
    ${r.tekrar_no ? `<p class="uyari hata"><b>Aynı numaralı başka bir okuma daha var.</b> Numarayı kontrol et ya da fazla olanı sil; hiçbir kayıt otomatik silinmez.</p>` : ""}
    ${(r.elle_duzeltildi || []).length ? `<p class="soluk">Elle düzeltilen sorular: ${r.elle_duzeltildi.join(", ")}</p>` : ""}
    ${belirsiz ? `<p class="uyari">Öğrenci numarasında okunamayan hane var (${r.belirsiz_haneler.join(", ")}. hane). Aşağıdan elle düzelt.</p>` : ""}
    ${supheliler.length ? `<p class="uyari"><b>Şüpheli / silinti izi tespit edilen sorular:</b> ${supheliler.map(x => `${x.soru}. soru (${esc(x.neden)})`).join(" · ")}</p>` : ""}
    <div class="no-duzenle"><label for="no_${r.id}"><b>Öğrenci no</b></label>
      <input id="no_${r.id}" type="text" inputmode="numeric" maxlength="${s.hane_sayisi}" value="${esc(r.ogr_no)}" class="${belirsiz ? "belirsiz" : ""}">
      <button class="btn ikincil" data-islem="no">Kaydet</button></div>
    <div class="no-duzenle" style="margin-top:10px"><label><b>Soru düzelt</b></label>
      <input id="dq_${r.id}" type="number" min="1" max="${s.soru_sayisi}" placeholder="Soru no" style="width:6.5em;flex:0 0 auto">
      <select id="ds_${r.id}">${s.siklar.split("").concat(["-", "ÇİFT"]).map(x => `<option value="${x}">${x === "-" ? "Boş" : x}</option>`).join("")}</select>
      <button class="btn ikincil" data-islem="cevap">Uygula</button></div>
    <a href="/api/sinavlar/${s.id}/sonuclar/${r.id}/resim.jpg?t=${Date.now()}" target="_blank" rel="noopener" title="Büyütmek için dokun">
      <img class="kagit" loading="lazy" alt="Okunan kâğıt: yeşil doğru, kırmızı yanlış, sarı boş" src="/api/sinavlar/${s.id}/sonuclar/${r.id}/resim.jpg?t=${Date.now()}"></a>
    <p class="soluk" style="margin:0">Yeşil halka: doğru · Kırmızı: yanlış işaret (ince yeşil: doğrusu) · Sarı: boş bırakılan · Turuncu (?): silinti/şüpheli iz</p>
    ${yanlisler.length ? `<p class="soluk">Yanlış: ${yanlisler.map(d => `${d.soru}(${d.secim === "ÇİFT" ? "çift" : d.secim}→${d.dogru})`).join(" · ")}</p>` : ""}
    ${pipelineHtml(s, r)}
    <div class="btnler"><button class="btn tehlike" data-islem="sil">Bu okumayı sil</button></div>`;
}

function sonucOlaylari(kok, r, silinince) {
  kok.querySelector('[data-islem="no"]').addEventListener("click", async () => {
    try {
      const guncel = await api(`/api/sinavlar/${S.sinav.id}/sonuclar/${r.id}`, jsonOpt("PATCH", { ogr_no: kok.querySelector("input").value.trim() }));
      toast(guncel.ad_soyad ? `Güncellendi: ${guncel.ad_soyad}` : "Öğrenci no güncellendi");
      kok.querySelector("input").classList.remove("belirsiz");
    } catch (e) { toast(e.message, true); }
  });
  kok.querySelector('[data-islem="cevap"]').addEventListener("click", async () => {
    const soru = kok.querySelector(`#dq_${r.id}`).value, secim = kok.querySelector(`#ds_${r.id}`).value;
    try {
      await api(`/api/sinavlar/${S.sinav.id}/sonuclar/${r.id}`, jsonOpt("PATCH", { soru: +soru, secim }));
      toast(`${soru}. soru "${secim}" olarak düzeltildi`);
      const g = await api(`/api/sinavlar/${S.sinav.id}/sonuclar/${r.id}`);
      kok.innerHTML = (kok.id === "detay" ? `<div class="btnler" style="margin:0 0 8px"><button class="btn ikincil" id="kapat">Kapat</button></div>` : "") + sonucKarti(g);
      const kp = kok.querySelector("#kapat"); if (kp) kp.addEventListener("click", () => { kok.close(); sonucSekmesi(); });
      sonucOlaylari(kok, g, silinince);
    } catch (e) { toast(e.message, true); }
  });
  kok.querySelector('[data-islem="sil"]').addEventListener("click", async () => {
    if (!confirm("Bu okuma silinsin mi?")) return;
    try {
      await api(`/api/sinavlar/${S.sinav.id}/sonuclar/${r.id}`, { method: "DELETE" });
      silinince();
      toast("Silindi");
    } catch (e) { toast(e.message, true); }
  });
}

/* ------------------------------------------------------------ sonuçlar */
async function sonucSekmesi() {
  const s = S.sinav;
  $("#sekme").innerHTML = `<p class="soluk">Yükleniyor…</p>`;
  let liste;
  try { liste = await api(`/api/sinavlar/${s.id}/sonuclar`); } catch (e) { toast(e.message, true); return; }

  const ogrenciler = s.ogrenciler || {};
  const listeVar = Object.keys(ogrenciler).length > 0;
  const okunanNolar = new Set(liste.map(r => r.ogr_no));
  const eksikOgrenciler = Object.entries(ogrenciler).filter(([no]) => !okunanNolar.has(no));

  if (!liste.length) {
    $("#sekme").innerHTML = `
      <div class="kart"><p>Henüz okunan kâğıt yok.</p><button class="btn" id="gotara">Kâğıt okut</button></div>
      ${eksikOgrenciler.length ? `<div class="kart"><b>Sınıf Listesi (${eksikOgrenciler.length} öğrenci bekliyor)</b><p class="soluk" style="margin-bottom:0">${eksikOgrenciler.map(([no, ad]) => `${esc(no)} (${esc(ad)})`).join(", ")}</p></div>` : ""}`;
    $("#gotara").addEventListener("click", () => sekmeGit("tara"));
    return;
  }
  const puanlilar = liste.filter(r => r.toplam > 0);
  const ort = puanlilar.length ? (puanlilar.reduce((t, r) => t + r.yuzde, 0) / puanlilar.length).toFixed(1) : null;
  $("#sekme").innerHTML = `
    <div class="kart">
      <div class="sonuc-ust"><div class="puan">${liste.length}<small> kâğıt</small></div>${ort !== null ? `<div class="soluk">Ortalama: %${ort}</div>` : ""}</div>
      <div class="btnler"><button class="btn" id="xlsxIndir" type="button">Excel (.xlsx) indir</button></div>
      <label class="alan" style="margin:12px 0 0"><span>Yanlış cezası (4 yanlış 1 doğruyu götürür vb.)</span>
        <select id="ceza">${[[0, "Yok"], [0.25, "4 yanlış = 1 doğru"], [0.3333, "3 yanlış = 1 doğru"], [0.5, "2 yanlış = 1 doğru"]].map(([v, ad]) => `<option value="${v}" ${Math.abs((s.ceza || 0) - v) < 0.001 ? "selected" : ""}>${ad}</option>`).join("")}</select></label>
    </div>
    <div class="kart" style="padding:6px 10px;overflow-x:auto">
      <table><thead><tr><th>Öğrenci no</th>${listeVar ? "<th>Ad Soyad</th>" : ""}<th class="sag">Doğru</th><th class="sag">Yanlış</th><th class="sag">Boş</th><th class="sag">%</th></tr></thead>
      <tbody>${liste.map(r => {
        const adSoyad = r.ad_soyad || ogrenciler[r.ogr_no] || "";
        return `
        <tr data-id="${r.id}"><td class="${r.belirsiz_haneler.length || r.tekrar_no ? "belirsiz" : ""}">${esc(r.ogr_no)}${r.tekrar_no ? " ⚠" : ""}</td>
          ${listeVar ? `<td>${adSoyad ? esc(adSoyad) : `<span class="soluk">Listede yok</span>`}</td>` : ""}
          <td class="sag">${r.toplam ? r.dogru : "–"}</td><td class="sag">${r.toplam ? r.yanlis + r.cift : "–"}</td>
          <td class="sag">${r.toplam ? r.bos : "–"}</td><td class="sag"><b>${r.toplam ? r.yuzde : "–"}</b></td></tr>`;
      }).join("")}</tbody></table>
    </div>
    ${eksikOgrenciler.length ? `
      <details class="kart" style="margin-top:12px">
        <summary style="cursor:pointer;font-weight:600">Kâğıdı Okunmayan / Sınava Girmeyen Öğrenciler (${eksikOgrenciler.length})</summary>
        <ul style="margin:8px 0 0;padding-left:18px">${eksikOgrenciler.map(([no, ad]) => `<li>${esc(no)} – ${esc(ad)}</li>`).join("")}</ul>
      </details>` : ""}
    <p class="soluk">Ayrıntı ve düzeltme için satıra dokun.</p>`;
  $("#xlsxIndir").addEventListener("click", async () => {
    try {
      const r = await fetch(`/sinavlar/${s.id}/sonuclar.xlsx`);
      if (!r.ok) throw new Error("Excel dosyası oluşturulamadı.");
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a");
      a.href = url; a.download = `sonuclar_${s.id}.xlsx`;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (e) { toast(e.message, true); }
  });
  $("#ceza").addEventListener("change", async ev => {
    try { S.sinav = await api(`/api/sinavlar/${s.id}/ayar`, jsonOpt("PUT", { ceza: +ev.target.value })); toast("Puanlama güncellendi"); sonucSekmesi(); }
    catch (e) { toast(e.message, true); }
  });
  $$("tbody tr").forEach(tr => tr.addEventListener("click", async () => {
    try {
      const r = await api(`/api/sinavlar/${s.id}/sonuclar/${tr.dataset.id}`);
      const dlg = $("#detay");
      dlg.innerHTML = `<div class="btnler" style="margin:0 0 8px"><button class="btn ikincil" id="kapat">Kapat</button></div>${sonucKarti(r)}`;
      sonucOlaylari(dlg, r, () => { dlg.close(); sonucSekmesi(); });
      $("#kapat").addEventListener("click", () => { dlg.close(); sonucSekmesi(); });
      dlg.showModal();
    } catch (e) { toast(e.message, true); }
  }));
}