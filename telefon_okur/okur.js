"use strict";

const el = (id) => document.getElementById(id);
const metin = el("metin");
const araclar = el("araclar");
const durum = el("okur-durum");
const secim = el("bolum-sec");
const duzenle = el("duzenle");
let bolum;
let okuma = { okundu: [], yer: null };
let duzenleme = false;
let etkin;
let konumKuyrugu = false;
let sonKonum;
let yaziBoyutu = Number(oku("boyut")) || 20;

function oku(anahtar) {
  try {
    return JSON.parse(localStorage.getItem("lotm.telefon." + anahtar));
  } catch {
    return null;
  }
}

function sakla(anahtar, veri) {
  try {
    const ad = "lotm.telefon." + anahtar;
    if (veri === null) localStorage.removeItem(ad);
    else localStorage.setItem(ad, JSON.stringify(veri));
    return true;
  } catch {
    return false;
  }
}

async function istek(yol, veri) {
  const yanit = await fetch(yol, veri === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(veri),
  });
  const sonuc = await yanit.json();
  if (!yanit.ok) {
    const hata = new Error(sonuc.hata);
    hata.durum = yanit.status;
    throw hata;
  }
  return sonuc;
}

const bolumAdresi = (no) => "/?bolum=" + no;
const taslakAnahtari = () => "taslak." + bolum.no;
const konumAnahtari = () => "konum." + bolum.no;

function konum() {
  const sinir = araclar.getBoundingClientRect().bottom + 8;
  if (window.scrollY < 16 || !metin.firstElementChild ||
      metin.firstElementChild.getBoundingClientRect().top > sinir) return null;

  let bas = 0;
  let son = metin.children.length - 1;
  while (bas < son) {
    const orta = Math.floor((bas + son) / 2);
    if (metin.children[orta].getBoundingClientRect().bottom <= sinir) bas = orta + 1;
    else son = orta;
  }
  return { sira: bas, fark: Math.round(sinir - metin.children[bas].getBoundingClientRect().top) };
}

function konumaGit(kayit) {
  if (!kayit || !metin.children.length) return;
  const blok = metin.children[Math.min(kayit.sira, metin.children.length - 1)];
  if (!blok || !Number.isFinite(kayit.fark)) return;
  const kutu = blok.getBoundingClientRect();
  const sinir = araclar.getBoundingClientRect().bottom + 8;
  window.scrollBy(0, kutu.top - sinir + Math.min(kayit.fark, kutu.height - 1));
}

function konumuKaydet() {
  if (!bolum || araclar.hidden) return;
  const kayit = konum();
  const imza = JSON.stringify(kayit);
  if (imza !== sonKonum) {
    sakla(konumAnahtari(), kayit);
    sonKonum = imza;
  }
  const mesafe = document.documentElement.scrollHeight - window.innerHeight;
  el("ilerleme").value = mesafe > 0 ? Math.min(1, Math.max(0, window.scrollY / mesafe)) : 1;
}

function kaydedecegiz() {
  if (konumKuyrugu) return;
  konumKuyrugu = true;
  requestAnimationFrame(() => {
    konumKuyrugu = false;
    konumuKaydet();
  });
}

function yaziAyarla(fark = 0) {
  const yer = konum();
  yaziBoyutu = Math.min(30, Math.max(16, yaziBoyutu + fark));
  document.documentElement.style.setProperty("--okuma-boyutu", yaziBoyutu + "px");
  el("yazi-kucult").disabled = yaziBoyutu <= 16;
  el("yazi-buyut").disabled = yaziBoyutu >= 30;
  if (fark) sakla("boyut", yaziBoyutu);
  konumaGit(yer);
  kaydedecegiz();
}

function paragrafDoldur(hedef, yazi) {
  let bas = 0;
  for (const eslesme of yazi.matchAll(/_([^_\n]+)_|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*/g)) {
    hedef.append(yazi.slice(bas, eslesme.index));
    const bicim = document.createElement(eslesme[2] ? "strong" : "em");
    bicim.textContent = eslesme[1] || eslesme[2] || eslesme[3];
    hedef.append(bicim);
    bas = eslesme.index + eslesme[0].length;
  }
  hedef.append(yazi.slice(bas));
}

function paragrafGoster(blok, sira) {
  const yazi = bolum.paragraflar[sira];
  const p = document.createElement(duzenleme ? "button" : "p");
  p.className = "paragraf";
  if (/^(?:\.{3}|…)$/.test(yazi.trim())) p.classList.add("ayrac");
  paragrafDoldur(p, yazi);
  if (duzenleme) {
    p.type = "button";
    p.addEventListener("click", () => duzenleyiciyiAc(sira));
  }
  blok.replaceChildren(p);
}

function paragraflariGoster() {
  const govde = document.createDocumentFragment();
  bolum.paragraflar.forEach((_, sira) => {
    const blok = document.createElement("div");
    blok.className = "blok";
    paragrafGoster(blok, sira);
    govde.append(blok);
  });
  metin.replaceChildren(govde);
}

function kipAyarla(acik, mesaj = "Düzenlemek istediğin paragrafa dokun.") {
  if (etkin) {
    etkin.durum.textContent = "Önce açık paragrafı kaydet veya vazgeç.";
    etkin.alan.focus();
    return;
  }
  const yer = konum();
  duzenleme = acik;
  duzenle.classList.toggle("acik", acik);
  duzenle.textContent = acik ? "Okumaya dön" : "Düzenle";
  durum.textContent = acik ? mesaj : "";
  paragraflariGoster();
  konumaGit(yer);
  kaydedecegiz();
}

function duzenleyiciyiAc(sira, taslak, odak = true) {
  if (etkin) {
    etkin.alan.focus();
    return;
  }
  const blok = metin.children[sira];
  const form = el("duzenleyici").content.firstElementChild.cloneNode(true);
  const alan = form.querySelector("textarea");
  const eski = bolum.paragraflar[sira];
  const vazgec = form.querySelector("[data-vazgec]");
  const yenile = form.querySelector("[data-yenile]");
  const kaydet = form.querySelector('[type="submit"]');
  const editorDurum = form.querySelector('[role="status"]');
  function taslagiSakla() {
    return sakla(taslakAnahtari(), alan.value === eski ? null : {
      surum: bolum.surum, sira, eski, yeni: alan.value,
    });
  }
  etkin = { alan, durum: editorDurum, taslagiSakla };
  alan.value = taslak ?? eski;
  alan.addEventListener("input", taslagiSakla);
  vazgec.addEventListener("click", () => {
    sakla(taslakAnahtari(), null);
    etkin = null;
    paragrafGoster(blok, sira);
    blok.firstElementChild.focus({ preventScroll: true });
    kaydedecegiz();
  });
  yenile.addEventListener("click", () => {
    if (taslagiSakla()) location.reload();
    else editorDurum.textContent = "Tarayıcı taslağı saklayamıyor. Yenilemeden önce metni kopyala.";
  });
  form.addEventListener("submit", async (olay) => {
    olay.preventDefault();
    if (kaydet.disabled) return;
    if (!alan.value.trim()) {
      editorDurum.textContent = "Paragraf metni gerekli.";
      return;
    }
    taslagiSakla();
    kaydet.disabled = vazgec.disabled = alan.readOnly = true;
    yenile.hidden = true;
    editorDurum.textContent = "Kaydediliyor…";
    try {
      const sonuc = await istek("/api/bolum/" + bolum.no, {
        sira, metin: alan.value, surum: bolum.surum,
      });
      const tepe = blok.getBoundingClientRect().top;
      const degisti = sonuc.surum !== bolum.surum;
      bolum = sonuc;
      sakla(taslakAnahtari(), null);
      etkin = null;
      durum.textContent = degisti ? "Kaydedildi." : "Değişiklik yok.";
      paragraflariGoster();
      const guncel = metin.children[sira];
      window.scrollBy(0, guncel.getBoundingClientRect().top - tepe);
      guncel.firstElementChild.focus({ preventScroll: true });
      kaydedecegiz();
    } catch (hata) {
      editorDurum.textContent = hata.durum ? hata.message : "Bağlantı kesildi. Tekrar kaydetmeyi dene.";
      yenile.hidden = hata.durum !== 401 && hata.durum !== 409;
      kaydet.disabled = vazgec.disabled = alan.readOnly = false;
    }
  });
  blok.replaceChildren(form);
  if (odak) {
    alan.focus({ preventScroll: true });
    blok.scrollIntoView({ block: "nearest" });
  }
  kaydedecegiz();
}

function taslagiGetir() {
  const taslak = oku(taslakAnahtari());
  if (!taslak || typeof taslak.eski !== "string" || typeof taslak.yeni !== "string") return;
  const sira = taslak.sira;
  if (bolum.surum === taslak.surum && bolum.paragraflar[sira] === taslak.eski) {
    kipAyarla(true, "Kaydedilmemiş taslak açıldı.");
    duzenleyiciyiAc(sira, taslak.yeni, false);
    konumaGit({ sira, fark: 0 });
  } else {
    const kutu = el("eski-taslak");
    kutu.querySelector("textarea").value = taslak.yeni;
    kutu.hidden = false;
    duzenle.disabled = true;
    el("taslak-sil").onclick = () => {
      sakla(taslakAnahtari(), null);
      kutu.hidden = true;
      duzenle.disabled = false;
      duzenle.focus({ preventScroll: true });
    };
    kutu.scrollIntoView({ block: "nearest" });
  }
}

function okumaGoster(liste) {
  const okunan = new Set(okuma.okundu);
  for (const secenek of secim.options) {
    const bilgi = liste.find((b) => String(b.no) === secenek.value);
    if (bilgi) secenek.textContent = bilgi.baslik + (okunan.has(bilgi.no) ? " ✓" : "");
  }
  const yer = el("kaldigim-yer");
  yer.hidden = !okuma.yer || okuma.yer === bolum.no;
  if (okuma.yer) {
    yer.textContent = "🔖 " + okuma.yer;
    yer.title = yer.ariaLabel = "Kaldığım yere git: Bölüm " + okuma.yer;
  }
  const dugme = el("okundu");
  const bu = okunan.has(bolum.no);
  dugme.hidden = false;
  dugme.classList.toggle("okundu", bu);
  dugme.textContent = bu ? "Okundu ✓ · geri al" : "Okundu olarak işaretle";
}

async function okumaIsaretle(liste) {
  const dugme = el("okundu");
  const deger = !okuma.okundu.includes(bolum.no);
  dugme.disabled = true;
  try {
    okuma = await istek("/api/okundu/" + bolum.no, { okundu: deger });
    durum.textContent = deger ? "Okundu olarak işaretlendi." : "Okundu işareti kaldırıldı.";
    okumaGoster(liste);
  } catch (hata) {
    durum.textContent = hata.durum ? hata.message : "Bağlantı kesildi. Tekrar dene.";
  } finally {
    dugme.disabled = false;
  }
}

function gecis(id, bilgi) {
  const bag = el(id);
  bag.hidden = !bilgi;
  if (bilgi) bag.href = bolumAdresi(bilgi.no);
}

async function baslat() {
  const yukleme = el("yukleme");
  yukleme.textContent = "Bölüm yükleniyor…";
  yukleme.hidden = false;
  try {
    const liste = await istek("/api/bolumler");
    if (!liste.length) {
      yukleme.textContent = "Okunacak bölüm bulunamadı.";
      return;
    }
    const istenen = new URLSearchParams(location.search).get("bolum");
    const no = Number(istenen || oku("son-bolum"));
    const sira = Math.max(0, liste.findIndex((bilgi) => bilgi.no === no));
    bolum = await istek("/api/bolum/" + liste[sira].no);
    history.scrollRestoration = "manual";
    history.replaceState(null, "", bolumAdresi(bolum.no));
    sakla("son-bolum", bolum.no);
    for (const bilgi of liste) secim.add(new Option(bilgi.baslik, bilgi.no));
    secim.value = bolum.no;
    el("bolum-baslik").textContent = bolum.baslik;
    document.title = bolum.baslik + " · Telefon Okuru";
    gecis("onceki", liste[sira - 1]);
    gecis("sonraki", liste[sira + 1]);
    paragraflariGoster();
    try {
      okuma = await istek("/api/okundu");
      okumaGoster(liste);
      el("okundu").onclick = () => okumaIsaretle(liste);
      el("kaldigim-yer").onclick = () => location.assign(bolumAdresi(okuma.yer));
    } catch {
      durum.textContent = "Okuma kaydı yüklenemedi.";
    }
    yukleme.hidden = true;
    araclar.hidden = el("okur").hidden = false;
    yaziAyarla();
    konumaGit(oku(konumAnahtari()));
    taslagiGetir();
    konumuKaydet();
  } catch (hata) {
    if (hata.durum === 401) {
      yukleme.hidden = true;
      el("oturum").hidden = false;
    } else {
      yukleme.textContent = hata.durum ? hata.message : "Bölüm yüklenemedi. Sayfayı yenile.";
    }
  }
}

el("giris").addEventListener("submit", async (olay) => {
  olay.preventDefault();
  const dugme = olay.currentTarget.querySelector("button");
  dugme.disabled = true;
  try {
    await istek("/api/oturum", { kod: el("kod").value.trim() });
    location.reload();
  } catch (hata) {
    el("giris-durum").textContent = hata.durum ? hata.message : "Sunucuya bağlanılamadı.";
    dugme.disabled = false;
  }
});
secim.addEventListener("change", () => location.assign(bolumAdresi(secim.value)));
duzenle.addEventListener("click", () => kipAyarla(!duzenleme));
el("yazi-kucult").addEventListener("click", () => yaziAyarla(-2));
el("yazi-buyut").addEventListener("click", () => yaziAyarla(2));
window.addEventListener("scroll", kaydedecegiz, { passive: true });
window.addEventListener("resize", kaydedecegiz);
window.addEventListener("pagehide", () => {
  etkin?.taslagiSakla();
  konumuKaydet();
});

// Widget'ın açtığı sunucu boşta kapanır; görünen sayfa onu açık tutar.
const ULASILMADI = "Sunucuya ulaşılamıyor. Kapandıysa widget'tan ya da terminalden yeniden aç.";
async function acikBildir() {
  if (document.hidden) return;
  try {
    await fetch("/api/acik");
    if (durum.textContent === ULASILMADI) durum.textContent = "";
  } catch {
    durum.textContent = ULASILMADI;
  }
}
setInterval(acikBildir, 300000);
document.addEventListener("visibilitychange", acikBildir);
baslat();
