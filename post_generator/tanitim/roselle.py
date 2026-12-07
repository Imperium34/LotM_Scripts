"""Roselle'in Günlükleri için yeniden kullanılabilir parşömen-bordo şablon."""

from array import array
import html
import json
import math
from pathlib import Path
import random
import re
import shutil
import wave

from post_generator.generate_carousel import apply_italics
from post_generator.tanitim import medya

DIZIN = Path(__file__).resolve().parent
ROLLER = ("gunluk", "tepki")
EKRAN_ALANLARI = {"ust_baslik", "ana_baslik", "atif"}
TARIH_ONEKI = re.compile(
    r'^((?:["“«]\s*)?\d{1,2}\s+[A-ZÇĞİÖŞÜa-zçğıöşü]+(?:\s+\d{3,4})?[.!?])(?:\s+|$)'
)
HZ = 48000
MIN_BOYUT = 30
MAX_BOYUT = 62
BOYUT_ADIMLARI = (62, 56, 52, 48, 44, 42, 40, 38, 36, 34, 32, 30)
CUMLE_AYIR = re.compile(r'(?<=[.!?…"”])\s+')


def denetle(fikir):
    kaynaklar = fikir["kaynaklar"]
    if any("bolum" not in k for k in kaynaklar):
        raise ValueError("Roselle şablonunda her kaynak bir bölüm alıntısıdır")
    gunluk_var = False
    for k in kaynaklar:
        rol = k.get("rol", "gunluk")
        if rol not in ROLLER:
            raise ValueError(f"Roselle şablonunda geçersiz kaynak rolü: {rol!r} ({', '.join(ROLLER)})")
        if rol == "gunluk":
            gunluk_var = True
        if "kisi" in k and (not isinstance(k["kisi"], str) or not k["kisi"].strip()):
            raise ValueError("kisi boş veya metin değil")
    if not gunluk_var:
        raise ValueError("Roselle şablonu en az bir günlük girdisi gerektirir")
    ekran = fikir.get("ekran", {})
    if not isinstance(ekran, dict) or ekran.keys() - EKRAN_ALANLARI:
        izinli = ", ".join(sorted(EKRAN_ALANLARI))
        raise ValueError(f"Roselle ekran alanları yalnız şunlar olabilir: {izinli}")
    for alan, deger in ekran.items():
        if not isinstance(deger, str) or not deger.strip():
            raise ValueError(f"ekran.{alan} boş veya metin değil")


def _gunluk_html(metin):
    """Birebir alıntının tek bir karakterini bile bozmadan baştaki tarih önekini vurgular."""
    eslesme = TARIH_ONEKI.match(metin)
    if not eslesme:
        return apply_italics(html.escape(metin))
    tarih = eslesme[1]
    kalan = metin[eslesme.end():]
    tarih_html = f'<strong class="tarih">{html.escape(tarih)}</strong>'
    if not kalan:
        return tarih_html
    return tarih_html + apply_italics(html.escape(kalan))


def _tepki_html(metin):
    """Klein tepkisini birebir korur; _italik_ vurgularını <em> ile biçimlendirir."""
    return apply_italics(html.escape(metin))


def _satir_sayisi(metin, karakter_siniri):
    toplam = 0.0
    for satir in metin.split("\n"):
        if not satir.strip():
            toplam += 0.85
            continue
        uzunluk = 0
        for kelime in satir.split():
            ek = len(kelime) if uzunluk == 0 else len(kelime) + 1
            if uzunluk and uzunluk + ek > karakter_siniri:
                toplam += 1
                uzunluk = len(kelime)
            else:
                uzunluk += ek
            while uzunluk > karakter_siniri:
                toplam += 1
                uzunluk -= karakter_siniri
        if uzunluk:
            toplam += 1
    return toplam


def _italik_dengele(parcalar):
    acik = False
    sonuc = []
    for parca in parcalar:
        metin = ("_" + parca) if acik else parca
        tek = len(re.findall(r"(?<!\w)_(?!\w)|(?<!\w)_(?=\S)|(?<=\S)_(?!\w)", metin))
        acik = bool(tek % 2)
        if acik:
            metin += "_"
        sonuc.append(metin)
    return sonuc


def _sayfa_kutusu(bicim, profil):
    x1, y1, x2, y2 = medya.guvenli_alan(bicim, profil)
    guvenli_w = x2 - x1
    guvenli_h = y2 - y1
    # Header + footer (alt boşluk dahil) + parşömen iç kenar payları sonrası metin kutusu.
    ust_alt = 225 if bicim == "karusel" else 265
    ic_w = max(240, int((guvenli_w - 48) * 0.82))
    ic_h = max(170, int((guvenli_h - ust_alt) * 0.84))
    return ic_w, ic_h


def _uzunluk_adimlari(metin):
    uzunluk = len(metin.strip())
    if uzunluk < 65:
        return BOYUT_ADIMLARI
    if uzunluk < 175:
        return (48, 44, 42, 40, 38, 36, 34, 32, 30)
    if uzunluk < 320:
        return (40, 38, 36, 34, 32, 30)
    return (36, 34, 32, 30)


def _parcalara_ayir(metin, bicim, profil, *, bol_izinli=True):
    ic_w, ic_h = _sayfa_kutusu(bicim, profil)

    def sigar_mi(parca, boyut):
        eslesme = TARIH_ONEKI.match(parca)
        if eslesme:
            tarih = eslesme[1]
            kalan = parca[eslesme.end():].strip()
            tarih_karakter = max(10, int(ic_w / (boyut * 1.14 * 0.56)))
            yukseklik = _satir_sayisi(tarih, tarih_karakter) * (boyut * 1.14 * 1.18) + (boyut * 1.18)
            if kalan:
                govde_karakter = max(14, int(ic_w / (boyut * 0.55)))
                yukseklik += _satir_sayisi(kalan, govde_karakter) * (boyut * 1.32)
            return yukseklik <= ic_h
        satir_karakter = max(14, int(ic_w / (boyut * 0.55)))
        return _satir_sayisi(parca, satir_karakter) * (boyut * 1.32) <= ic_h

    def en_buyuk(parca):
        for boyut in _uzunluk_adimlari(parca):
            if sigar_mi(parca, boyut):
                return boyut
        return None

    tek = en_buyuk(metin)
    if tek is not None or not bol_izinli:
        return [(metin, tek or MIN_BOYUT)]

    paragraflar = [p.strip() for p in re.split(r"\n\s*\n", metin.strip()) if p.strip()]
    hedef = 32
    parcalar = []
    mevcut = ""
    for paragraf in paragraflar:
        aday = f"{mevcut}\n\n{paragraf}" if mevcut else paragraf
        if sigar_mi(aday, hedef):
            mevcut = aday
            continue
        if mevcut:
            parcalar.append(mevcut)
            mevcut = ""
        if sigar_mi(paragraf, hedef):
            mevcut = paragraf
        elif sigar_mi(paragraf, MIN_BOYUT):
            parcalar.append(paragraf)
        else:
            cumle_birikim = ""
            satir_parcalari = []
            for cumle in CUMLE_AYIR.split(paragraf):
                aday_c = f"{cumle_birikim} {cumle}".strip() if cumle_birikim else cumle
                if sigar_mi(aday_c, MIN_BOYUT) or not cumle_birikim:
                    cumle_birikim = aday_c
                else:
                    satir_parcalari.append(cumle_birikim)
                    cumle_birikim = cumle
            if cumle_birikim:
                satir_parcalari.append(cumle_birikim)
            parcalar.extend(_italik_dengele(satir_parcalari))
    if mevcut:
        parcalar.append(mevcut)
    ortak = min((en_buyuk(p) or MIN_BOYUT) for p in parcalar)
    return [(p, ortak) for p in parcalar]


def _kunye_metni(fikir):
    ekran = fikir.get("ekran", {})
    if ekran.get("atif"):
        return ekran["atif"].strip()
    bolumler = sorted({k["bolum"] for k in fikir["kaynaklar"]})
    if len(bolumler) == 1:
        b = f"BÖLÜM {bolumler[0]}"
    elif len(bolumler) == 2:
        b = f"BÖLÜM {bolumler[0]} VE {bolumler[1]}"
    else:
        b = "BÖLÜM " + ", ".join(str(n) for n in bolumler[:-1]) + f" VE {bolumler[-1]}"
    return f"{b} · ESRARIN HÜKÜMDARI"


def _ust_basliklar(fikir):
    ekran = fikir.get("ekran", {})
    ust = ekran.get("ust_baslik", "İMPARATORUN DEFTERİ").strip()
    ana = ekran.get("ana_baslik", "Roselle’in\nGünlükleri").strip()
    ana_html = "<br>".join(html.escape(s) for s in ana.splitlines())
    return html.escape(ust), ana_html


def _girdi_suresi(metin, *, tepki=False):
    kelime = len(metin.split())
    if tepki:
        return round(max(4.5, min(11.0, kelime / 2.35 + 2.2)), 2)
    return round(max(3.6, min(11.5, kelime / 2.45 + 1.9)), 2)


def _ses_yaz(hedef, toplam_sure, cevirme_anlari, sis_ani):
    """Önceki Roselle denemesinin kâğıt çevirme ve gri sis tınısını zamanlara göre üretir."""
    def yavas(zaman, bas, bit):
        p = max(0.0, min((zaman - bas) / (bit - bas), 1.0))
        return p * p * (3 - 2 * p)

    def etkin(zaman, bas, sure):
        gecen = zaman - bas
        if not 0 < gecen < sure:
            return 0.0
        return yavas(gecen, 0.0, min(0.06, sure / 3)) * math.exp(-5 * gecen / sure)

    zar = random.Random(86)
    onceki = 0.0
    puruz = 0.0
    ornekler = array("h")
    olaylar = [(0.15, 0.72), *((max(0.2, an - 0.24), 0.54) for an in cevirme_anlari)]
    toplam_ornek = round(HZ * toplam_sure)
    for i in range(toplam_ornek):
        t = i / HZ
        gurultu = zar.uniform(-1.0, 1.0)
        onceki += 0.02 * (gurultu - onceki)
        puruz += 0.28 * (gurultu - puruz)
        s = 0.008 * onceki
        for bas, sure in olaylar:
            s += 0.048 * puruz * etkin(t, bas, sure)
        if sis_ani is not None:
            s += 0.022 * etkin(t, max(0.0, sis_ani - 0.03), 1.6) * math.sin(math.tau * 63 * t)
        s *= 1.0 - yavas(t, max(0.0, toplam_sure - 1.0), toplam_sure)
        ornekler.append(round(32767 * max(-0.98, min(0.98, s))))
    with wave.open(str(hedef), "wb") as dalga:
        dalga.setparams((1, 2, HZ, 0, "NONE", "not compressed"))
        dalga.writeframes(ornekler.tobytes())


def _karusel_hazirla(paket, fikir, profil):
    ust_html, ana_html = _ust_basliklar(fikir)
    kunye_html = html.escape(_kunye_metni(fikir))
    slayt_verileri = []
    for kaynak in fikir["kaynaklar"]:
        rol = kaynak.get("rol", "gunluk")
        if rol == "tepki":
            slayt_verileri.append(("tepki", kaynak["alinti"], 36, kaynak.get("kisi", "KLEIN").strip()))
        else:
            for parca, boyut in _parcalara_ayir(kaynak["alinti"], "karusel", profil, bol_izinli=True):
                slayt_verileri.append(("gunluk", parca, boyut, None))

    toplam = len(slayt_verileri)
    sayfalar = []
    for i, (rol, metin, boyut, kisi) in enumerate(slayt_verileri, 1):
        sayfa = paket / f"slayt-{i:02}.html"
        if rol == "tepki":
            govde = f"""<main data-bicim="karusel" data-slayt="{i}">
  <section class="sis">
    <div class="sis-ic">
      <div class="sandalye-kutu"><div class="sandalye" data-onemli aria-label="Klein’ın yüksek arkalıklı sandalyesi"></div></div>
      <div class="tepki" data-okunur>
        <div class="insan">{html.escape(kisi)}</div>
        <p class="tepki-metin" data-otomatik-alinti data-min-boyut="{MIN_BOYUT}" data-max-boyut="40" style="--tepki-boyut: {boyut}px;">{_tepki_html(metin)}</p>
      </div>
    </div>
  </section>
</main>"""
        else:
            sayfa_no = (
                f'<span class="sayfa-no" aria-label="{toplam} slayttan {i}. slayt">{i} / {toplam}</span>'
                if toplam > 1 else ""
            )
            govde = f"""<main data-bicim="karusel" data-slayt="{i}">
  <div class="cerceve">
    <header data-okunur><small>{ust_html}</small><h1>{ana_html}</h1></header>
    <div class="defter">
      <div class="kapak" data-dekor aria-hidden="true"></div>
      <article class="sayfa" data-okunur data-onemli aria-label="Roselle’in parşömen günlük sayfası">
        <p class="sayfa-metin" data-otomatik-alinti data-min-boyut="{MIN_BOYUT}" data-max-boyut="{boyut}" style="--girdi-boyut: {boyut}px;">{_gunluk_html(metin)}</p>
      </article>
    </div>
    <footer data-okunur><span>{kunye_html}</span>{sayfa_no}</footer>
  </div>
</main>"""
        sayfa.write_text(
            '<!doctype html>\n<html lang="tr">\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{html.escape(fikir["baslik"])}</title>\n'
            '<link rel="stylesheet" href="kadraj.css">\n'
            '<link rel="stylesheet" href="roselle.css">\n'
            f"{govde}\n</html>\n",
            encoding="utf-8",
        )
        sayfalar.append(sayfa)
    return sayfalar


def _video_hazirla(paket, fikir, profil):
    ust_html, ana_html = _ust_basliklar(fikir)
    kunye_html = html.escape(_kunye_metni(fikir))
    gunlukler = []
    tepkiler = []
    for kaynak in fikir["kaynaklar"]:
        rol = kaynak.get("rol", "gunluk")
        if rol == "tepki":
            tepkiler.append((kaynak["alinti"], kaynak.get("kisi", "KLEIN").strip()))
        else:
            for parca, boyut in _parcalara_ayir(kaynak["alinti"], "video", profil, bol_izinli=True):
                gunlukler.append((parca, boyut))

    # Zaman çizelgesi: her günlük sayfası + varsa Klein tepkisi
    gecisler = []
    t_toplam = 0.0
    for parca, _ in gunlukler:
        t_toplam = round(t_toplam + _girdi_suresi(parca, tepki=False), 2)
        gecisler.append(t_toplam)
    defter_bitis = gecisler[-1]
    cevirme_anlari = gecisler[:-1]
    sis_ani = None
    tepki_gecisler = []
    for metin, _ in tepkiler:
        if sis_ani is None:
            sis_ani = defter_bitis
        t_toplam = round(t_toplam + _girdi_suresi(metin, tepki=True), 2)
        tepki_gecisler.append(t_toplam)

    sayfa_ogeleri = []
    for i, (parca, boyut) in enumerate(gunlukler):
        sayfa_ogeleri.append(
            f'      <article class="sayfa" data-okunur data-onemli aria-label="Roselle’in günlük sayfası {i + 1}">'
            f'<p class="sayfa-metin" style="--girdi-boyut: {boyut}px;">{_gunluk_html(parca)}</p></article>'
        )

    sis_html = ""
    if tepkiler:
        tepki_bloklari = []
        for metin, kisi in tepkiler:
            boyut = 34 if len(metin) > 150 else 38
            tepki_bloklari.append(
                f'    <div class="tepki" data-okunur>'
                f'<div class="insan">{html.escape(kisi)}</div>'
                f'<p class="tepki-metin" style="--tepki-boyut: {boyut}px;">{_tepki_html(metin)}</p></div>'
            )
        sis_html = (
            '  <section class="sis">\n'
            '    <div class="sis-ic">\n'
            '      <div class="sandalye-kutu"><div class="sandalye" data-onemli '
            'aria-label="Klein’ın yüksek arkalıklı sandalyesi"></div></div>\n'
            + "\n".join(tepki_bloklari)
            + "\n    </div>\n  </section>"
        )

    zaman_veri = json.dumps({
        "sure": t_toplam,
        "gecisler": gecisler,
        "defterBitis": defter_bitis,
        "sisAni": sis_ani,
        "tepkiGecisler": tepki_gecisler,
    })

    video_html = f"""<!doctype html>
<html lang="tr">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(fikir["baslik"])}</title>
<link rel="stylesheet" href="kadraj.css">
<link rel="stylesheet" href="roselle.css">
<main data-bicim="video" data-sure="{t_toplam:.2f}">
  <div class="cerceve">
    <header data-okunur><small>{ust_html}</small><h1>{ana_html}</h1></header>
    <div class="defter">
      <div class="kapak" data-dekor aria-hidden="true"></div>
{chr(10).join(sayfa_ogeleri)}
    </div>
    <footer data-okunur><span>{kunye_html}</span></footer>
  </div>
{sis_html}
  <div class="kontrol" data-dekor hidden>
    <button type="button">Oynat</button>
    <input type="range" min="0" max="{t_toplam:.2f}" step=".01" value="0" aria-label="Sahnenin zamanı">
  </div>
</main>
<script>
  const veri = {zaman_veri};
  const cerceve = document.querySelector(".cerceve");
  const sayfalar = [...document.querySelectorAll(".sayfa")];
  const sis = document.querySelector(".sis");
  const sandalye = document.querySelector(".sandalye");
  const tepkiler = [...document.querySelectorAll(".tepki")];
  const ease = (x) => {{
    const p = Math.max(0, Math.min(x, 1));
    return p * p * (3 - 2 * p);
  }};

  window.kareyeGit = (t) => {{
    const sisAcik = sis && veri.sisAni !== null && t >= veri.sisAni;
    cerceve.style.visibility = sisAcik ? "hidden" : "visible";
    let aktif = sayfalar.length - 1;
    for (let i = 0; i < veri.gecisler.length; i++) {{
      if (t < veri.gecisler[i]) {{ aktif = i; break; }}
    }}
    sayfalar.forEach((sayfa, i) => {{
      const gorunur = !sisAcik && i === aktif;
      sayfa.style.visibility = gorunur ? "visible" : "hidden";
      if (!gorunur) return;
      const bas = i === 0 ? 0 : veri.gecisler[i - 1];
      const bit = veri.gecisler[i];
      const cikis = (i < sayfalar.length - 1) ? ease((t - (bit - .28)) / .28) : 0;
      const giris = i === 0 ? ease(t / .35) : ease((t - bas) / .26);
      sayfa.style.transform = `rotateY(${{-44 * cikis + 30 * (1 - giris)}}deg)`;
      sayfa.style.opacity = i === 0 ? (0.4 + 0.6 * giris) * (1 - 0.45 * cikis) : (1 - 0.45 * cikis);
    }});
    if (sis) {{
      sis.style.visibility = sisAcik ? "visible" : "hidden";
      if (sisAcik) {{
        const dt = Math.max(0, t - veri.sisAni);
        sis.style.setProperty("--sis-x", `${{37 + 1.1 * dt}}%`);
        sandalye.style.transform = `rotate(${{-1.8 * ease((dt - 1.1) / 1.8)}}deg)`;
        let tAktif = tepkiler.length - 1;
        for (let i = 0; i < veri.tepkiGecisler.length; i++) {{
          if (t < veri.tepkiGecisler[i]) {{ tAktif = i; break; }}
        }}
        tepkiler.forEach((blok, i) => {{
          const g = i === tAktif;
          blok.style.display = g ? "block" : "none";
          if (!g) return;
          const tBas = i === 0 ? veri.sisAni : veri.tepkiGecisler[i - 1];
          blok.style.opacity = ease((t - tBas - .45) / .24);
        }});
      }}
    }}
  }};

  const tParam = new URLSearchParams(location.search).get("t");
  window.kareyeGit(Number(tParam) || 0);
  if (tParam === null) {{
    const kontrol = document.querySelector(".kontrol");
    const dugme = kontrol.querySelector("button");
    const kaydirac = kontrol.querySelector("input");
    let raf;
    const durdur = () => {{
      cancelAnimationFrame(raf);
      raf = undefined;
      dugme.textContent = "Oynat";
    }};
    dugme.onclick = () => {{
      if (raf !== undefined) return durdur();
      const bas = performance.now() - 1000 * (Number(kaydirac.value) >= veri.sure ? 0 : Number(kaydirac.value));
      dugme.textContent = "Duraklat";
      const ilerle = (an) => {{
        const k = Math.min(veri.sure, (an - bas) / 1000);
        kaydirac.value = k;
        window.kareyeGit(k);
        if (k < veri.sure) raf = requestAnimationFrame(ilerle);
        else durdur();
      }};
      raf = requestAnimationFrame(ilerle);
    }};
    kaydirac.oninput = () => {{ durdur(); window.kareyeGit(Number(kaydirac.value)); }};
    kontrol.hidden = false;
  }}
</script>
</html>
"""
    sayfa = paket / "video.html"
    sayfa.write_text(video_html, encoding="utf-8")
    _ses_yaz(paket / "ses.wav", t_toplam, cevirme_anlari, sis_ani)
    return [sayfa]


def hazirla(paket, fikir, profil):
    shutil.copyfile(DIZIN / "roselle.css", paket / "roselle.css")
    if fikir["bicim"] == "karusel":
        return _karusel_hazirla(paket, fikir, profil)
    return _video_hazirla(paket, fikir, profil)
