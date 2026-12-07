"""Tanıtım fikrini kaynakla denetle, onayı kaydet ve yerel çıktı al."""

import argparse
import html
from html.parser import HTMLParser
import json
import math
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from playwright.sync_api import Error as TarayiciHatasi

DIZIN = Path(__file__).resolve().parent
BETIKLER = DIZIN.parent.parent
ARSIV = BETIKLER / "Reports/tanitim"
sys.path.insert(0, str(BETIKLER))
from lotm import BOLUMLER_TR, FRONT_MATTER, KOK, SOZLUK_YOLU, yaml_yukle  # noqa: E402
from post_generator.generate_carousel import apply_italics  # noqa: E402
from post_generator.tanitim import medya, roselle  # noqa: E402
from takvim_denetle import on_madde  # noqa: E402

KIMLIK = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
KABILIYET_YOLU = SOZLUK_YOLU.with_name("kabiliyetler.yml")
ALINTI_MIN_BOYUT = 30
ALINTI_MAX_BOYUT = 38
ALINTI_ADIMLAR = (38, 36, 34, 32, 30)
ARKA_PLAN_KROPLARI = (
    ("50% 50%", "cover"),
    ("50% 24%", "118% auto"),
    ("50% 72%", "130% auto"),
    ("34% 40%", "124% auto"),
    ("68% 58%", "122% auto"),
    ("44% 18%", "136% auto"),
)
CUMLE_AYIR = re.compile(r'(?<=[.!?…"”])\s+')
AYRILAN_DOSYALAR = (
    "onay.json", "render.json", "video.mp4", "kadraj.css",
    "onizleme.html", "kapanis.html", "paylasim.md",
)


def kimlik(deger):
    if not isinstance(deger, str) or not KIMLIK.fullmatch(deger):
        raise ValueError(f"Geçersiz kimlik: {deger!r}")
    return deger


def yazi(veri, alan):
    metin = veri.get(alan)
    if not isinstance(metin, str) or not metin.strip():
        raise ValueError(f"{alan} boş veya metin değil")
    return metin


def bolum_no(deger):
    if type(deger) is not int or deger < 1:
        raise ValueError(f"Geçersiz bölüm numarası: {deger!r}")
    return deger


def bolum_dosyasi(no, simdi=None):
    yol = BOLUMLER_TR / f"{no:04d}.md"
    ham = yol.read_text(encoding="utf-8")
    fm = FRONT_MATTER.match(ham)
    if fm is None:
        raise ValueError(f"{yol.name} künyesi eksik")
    bilgi = on_madde(fm[0])
    tarih = datetime.strptime(bilgi.get("date", ""), "%Y-%m-%d %H:%M:%S %z")
    if simdi is not None and (tarih > simdi or bilgi.get("published", "true").lower() == "false"):
        raise ValueError(f"{yol.name} yerel takvime göre yayıma açık değil")
    return yol, ham, fm.end(), tarih


def bolum_kaynagi(kaynak, simdi):
    no = bolum_no(kaynak["bolum"])
    yol, ham, govde, tarih = bolum_dosyasi(no, simdi)
    alinti = yazi(kaynak, "alinti")
    bas = ham.find(alinti, govde)
    if bas < 0 or ham.find(alinti, bas + 1) >= 0:
        raise ValueError(f"{yol.name}: alıntı bölüm gövdesinde birebir ve tekil bulunmalı")
    return {
        "dosya": str(yol.relative_to(KOK)),
        "satir": ham.count("\n", 0, bas) + 1,
        "sinir": no,
        "yayin": tarih.isoformat(),
    }


def sozluk_kaynagi(kaynak, sozluk):
    cince = yazi(kaynak, "cince")
    adaylar = [m for m in sozluk if m.get("cince") == cince]
    terim = yazi(kaynak, "terim")
    eslesenler = [m for m in adaylar if m.get("terim") == terim]
    if len(eslesenler) != 1:
        adlar = ", ".join(m["terim"] for m in adaylar)
        raise ValueError(f"{cince} için sözlük kaydı tekil bulunamadı. Güncel adlar: {adlar}")
    ana = madde = eslesenler[0]
    sinir = ana.get("bolum_siniri") or 0
    if "mertebe" in kaynak:
        madde = mertebe_bul(ana, "seviye", kaynak["mertebe"])
        sinir = max(sinir, madde.get("bolum_siniri") or 0)
    alan = kaynak["alan"]
    if alan in ("cevirmen_notu", "cevirmen_notu_ek"):
        mertebe_siniri = max(
            ((m.get("bolum_siniri") or 0) for m in madde.get("mertebeler", [])), default=0,
        )
        not_siniri = madde.get("cevirmen_notu_sinir")
        if not_siniri is None:
            not_siniri = sinir or mertebe_siniri
        sinir = max(sinir, not_siniri)
    if alan == "cevirmen_notu_ek":
        ekler = [
            ek for ek in madde.get("cevirmen_notu_ek", []) if ek.get("baslik") == kaynak["ek_baslik"]
        ]
        if len(ekler) != 1:
            raise ValueError(f"Sözlük eki tekil bulunamadı: {kaynak['ek_baslik']}")
        sinir = max(sinir, ekler[0]["sinir"])
        metin = yazi(ekler[0], "metin")
    elif alan in ("aciklama", "cevirmen_notu", "isim"):
        metin = yazi(madde, alan)
    else:
        raise ValueError(f"Bu pilotta desteklenmeyen sözlük alanı: {alan}")
    return {
        "dosya": str(SOZLUK_YOLU.relative_to(KOK)),
        "sinir": sinir,
        "kaynak": madde.get("kaynak", ana.get("kaynak")),
        "mudahale": madde.get("mudahale", ana.get("mudahale")),
        "denetim": madde.get("denetim", ana.get("denetim")),
        "iz": sha256(metin.encode("utf-8")).hexdigest(),
    }


def mertebe_bul(yol, alan, seviye):
    eslesenler = [m for m in yol.get("mertebeler", []) if m.get(alan) == seviye]
    if type(seviye) is not int or len(eslesenler) != 1:
        raise ValueError(f"Mertebe tekil bulunamadı: {seviye!r}")
    return eslesenler[0]


def fihrist_kaynagi(kaynak, fihrist):
    cince = yazi(kaynak, "fihrist")
    yollar = [yol for yol in fihrist if yol.get("cince") == cince]
    if len(yollar) != 1 or yollar[0]["yol"] != yazi(kaynak, "yol"):
        raise ValueError(f"Fihristte güncel Yol adı ile eşleşen tekil anahtar gerekli: {cince}")
    madde = mertebe_bul(yollar[0], "mertebe", kaynak["mertebe"])
    kayit = {"isim": madde["isim"], "sinir": madde["bolum_siniri"]}
    if "kabiliyet" in kaynak:
        ad = yazi(kaynak, "kabiliyet")
        eslesenler = [k for k in madde.get("kabiliyetler", []) if k.get("ad") == ad]
        if len(eslesenler) != 1:
            raise ValueError(f"Fihristte kabiliyet tekil bulunamadı: {ad}")
        kabiliyet = eslesenler[0]
        kayit["dogrulama"] = kabiliyet.get("dogrulama")
        kayit["iz"] = sha256(yazi(kabiliyet, "tarif").encode("utf-8")).hexdigest()
    return {"dosya": str(KABILIYET_YOLU.relative_to(KOK)), **kayit}


def denetle(fikir, son_yayim=None, *, taslak=False):
    kimlik(fikir["kimlik"])
    for alan in ("baslik", "fikir"):
        yazi(fikir, alan)
    if "dizi" in fikir:
        yazi(fikir, "dizi")
    for alan in ("arastirma_eforu", "yapim_eforu"):
        if alan in fikir and yazi(fikir, alan) not in ("dusuk", "orta", "yuksek"):
            raise ValueError(f"{alan} için düşük, orta veya yüksek efor kodu gerekli")
    spoiler = bolum_no(fikir["spoiler"])
    if not taslak and spoiler > bolum_no(son_yayim):
        raise ValueError(f"Fikir {spoiler}. bölüme kadar spoiler içeriyor. Teyit edilen sınır {son_yayim}.")
    # Yerel takvim, kullanıcının teyit ettiği kamuya açık sınırın yerine geçmez.
    simdi = None if taslak else datetime.now().astimezone()
    if not taslak:
        bolum_dosyasi(spoiler, simdi)
    kaynaklar = fikir["kaynaklar"]
    if not isinstance(kaynaklar, list) or not kaynaklar:
        raise ValueError("En az bir kaynak gerekli")
    turler = {"bolum", "cince", "fihrist"}
    if any(not isinstance(k, dict) or len(turler & k.keys()) != 1 for k in kaynaklar):
        raise ValueError("Her kaynak bir bölüm alıntısı, Çince sözlük anahtarı veya fihrist kaydı göstermeli")
    sozluk = []
    fihrist = []
    if any("cince" in k for k in kaynaklar):
        sozluk = yaml_yukle(SOZLUK_YOLU.read_text(encoding="utf-8"))
    if any("fihrist" in k for k in kaynaklar):
        fihrist = yaml_yukle(KABILIYET_YOLU.read_text(encoding="utf-8"))
    dayanaklar = []
    for kaynak in kaynaklar:
        if "bolum" in kaynak:
            dayanaklar.append(bolum_kaynagi(kaynak, simdi))
        elif "cince" in kaynak:
            dayanaklar.append(sozluk_kaynagi(kaynak, sozluk))
        else:
            dayanaklar.append(fihrist_kaynagi(kaynak, fihrist))
    if any(k.get("dogrulama") in {"wiki", "wiki_en"} for k in dayanaklar) and not any(
        "bolum" in k for k in kaynaklar
    ):
        raise ValueError("Wiki kabiliyeti için bölüm dayanağı da gerekli")
    gereken = max(k["sinir"] for k in dayanaklar)
    if gereken > spoiler:
        raise ValueError(f"Kaynakların spoiler sınırı {gereken}. Fikirde belirtilen sınır {spoiler}.")
    if "kadraj" in fikir:
        medya.kadraj_sec(fikir["bicim"], yazi(fikir, "kadraj"))
    if fikir.get("sablon") == "roselle":
        if fikir["bicim"] not in ("karusel", "video"):
            raise ValueError(f"Geçersiz biçim: {fikir['bicim']}")
        if "arka_plan" in fikir:
            raise ValueError("Roselle şablonu kendi parşömen-bordo tasarımını kullanır; arka_plan vermeyin")
        roselle.denetle(fikir)
    elif fikir["bicim"] == "karusel":
        if "arka_plan" in fikir:
            if any("bolum" not in k for k in kaynaklar):
                raise ValueError("Alıntı karuselinde her kaynak bir bölüm alıntısıdır")
            arka_plan(fikir)
    elif fikir["bicim"] == "video":
        ekran = fikir.get("ekran", {})
        if not isinstance(ekran, dict) or ekran.keys() & (fikir.keys() | {"dizi"}):
            raise ValueError("ekran, fikir alanlarıyla çakışmayan bir metin eşlemesi olmalı")
        for alan in ekran:
            yazi(ekran, alan)
    else:
        raise ValueError(f"Geçersiz biçim: {fikir['bicim']}")
    return dayanaklar


def arka_plan(fikir):
    ad = yazi(fikir, "arka_plan")
    if not re.fullmatch(r"(?:bg_[a-zA-Z0-9_-]+|backgrounds_slide1/[a-zA-Z0-9_-]+)\.png", ad):
        raise ValueError(f"Geçersiz arka plan: {ad}")
    yol = DIZIN.parent / ad
    if not yol.is_file():
        raise FileNotFoundError(yol)
    return yol


def json_yaz(yol, veri):
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@contextmanager
def yeni_klasor(hedef):
    if hedef.exists():
        raise FileExistsError(f"Arşivde zaten var: {hedef}")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{hedef.name}-", dir=hedef.parent) as gecici:
        yol = Path(gecici)
        yield yol
        yol.rename(hedef)


def sablon(metin, degerler):
    """{{alan}} yer tutucularını güvenli biçimde doldur; JS ${...} ifadelerine dokunma."""
    alanlar = {ad: html.escape(str(deger)) for ad, deger in {"dizi": "", **degerler}.items()}
    if "{{" in metin:
        def degistir(eslesme):
            anahtar = eslesme[1]
            if anahtar not in alanlar:
                raise KeyError(anahtar)
            return alanlar[anahtar]

        return re.sub(r"\{\{([a-zA-Z0-9_]+)\}\}", degistir, metin)
    # Eski tek-dosyalık HTML şablonları için yalnız bilinen ${alan} anahtarlarını doldur.
    return re.sub(
        r"\$\{([a-zA-Z0-9_]+)\}",
        lambda e: alanlar[e[1]] if e[1] in alanlar else e[0],
        metin,
    )


def _satir_sayisi(metin, karakter_siniri):
    toplam = 0.0
    for satir in metin.split("\n"):
        if not satir.strip():
            toplam += 0.85
            continue
        kelimeler = satir.split()
        uzunluk = 0
        for kelime in kelimeler:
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
    """Paragraf ortasından bölünmüş _italik_ vurgusunu iki parça arasında koru."""
    acik = False
    sonuc = []
    for parca in parcalar:
        metin = parca
        if acik:
            metin = "_" + metin
        tek_isaret = len(re.findall(r"(?<!\w)_(?!\w)|(?<!\w)_(?=\S)|(?<=\S)_(?!\w)", metin))
        acik = bool(tek_isaret % 2)
        if acik:
            metin = metin + "_"
        sonuc.append(metin)
    return sonuc


def alinti_slaytlara_bol(alinti, profil="ortak", baslik="", dizi=""):
    """Alıntıyı okunaklı alt sınırın (30 px) altına düşmeden sığdır; gerekirse slaytlara böl."""
    x1, y1, x2, y2 = medya.guvenli_alan("karusel", profil)
    ic_genislik = max(240, (x2 - x1) - 52)
    ic_yukseklik = max(240, (y2 - y1) - 26)
    baslik_karakter = max(10, int(ic_genislik / 34))
    baslik_satir = max(1, math.ceil(len(baslik) / baslik_karakter))
    ust_yukseklik = (34 if dizi else 0) + baslik_satir * 66 + 18
    kalan_yukseklik = max(170, ic_yukseklik - ust_yukseklik - 86)

    def sigar_mi(parca, boyut):
        satir_karakter = max(14, int(ic_genislik / (boyut * 0.54)))
        return _satir_sayisi(parca, satir_karakter) * (boyut * 1.27) <= kalan_yukseklik

    def en_buyuk_boyut(parca):
        for boyut in ALINTI_ADIMLAR:
            if sigar_mi(parca, boyut):
                return boyut
        return None

    tek = en_buyuk_boyut(alinti)
    if tek is not None:
        return [(alinti, tek)]

    def cumlelere_bol(paragraf, hedef_boyut):
        parcalar = []
        mevcut = ""
        for cumle in CUMLE_AYIR.split(paragraf.strip()):
            aday = f"{mevcut} {cumle}".strip() if mevcut else cumle
            if sigar_mi(aday, hedef_boyut):
                mevcut = aday
            elif mevcut:
                parcalar.append(mevcut)
                if sigar_mi(cumle, hedef_boyut):
                    mevcut = cumle
                else:
                    mevcut = ""
                    parcalar.extend(kelimelere_bol(cumle, hedef_boyut))
            else:
                parcalar.extend(kelimelere_bol(cumle, hedef_boyut))
        if mevcut:
            parcalar.append(mevcut)
        return _italik_dengele(parcalar)

    def kelimelere_bol(cumle, hedef_boyut):
        parcalar = []
        mevcut = ""
        for kelime in cumle.split():
            aday = f"{mevcut} {kelime}".strip() if mevcut else kelime
            if sigar_mi(aday, hedef_boyut) or not mevcut:
                mevcut = aday
            else:
                parcalar.append(mevcut)
                mevcut = kelime
        if mevcut:
            parcalar.append(mevcut)
        return parcalar

    hedef_boyut = 32
    paragraflar = [p.strip() for p in re.split(r"\n\s*\n", alinti.strip()) if p.strip()]
    slaytlar = []
    mevcut = ""
    for paragraf in paragraflar:
        aday = f"{mevcut}\n\n{paragraf}" if mevcut else paragraf
        if sigar_mi(aday, hedef_boyut):
            mevcut = aday
            continue
        if mevcut:
            slaytlar.append(mevcut)
            mevcut = ""
        if sigar_mi(paragraf, hedef_boyut):
            mevcut = paragraf
        elif sigar_mi(paragraf, ALINTI_MIN_BOYUT):
            slaytlar.append(paragraf)
        else:
            slaytlar.extend(cumlelere_bol(paragraf, ALINTI_MIN_BOYUT))
    if mevcut:
        slaytlar.append(mevcut)

    ortak_boyut = min((en_buyuk_boyut(p) or ALINTI_MIN_BOYUT) for p in slaytlar)
    return [(parca, ortak_boyut) for parca in slaytlar]


def hazirla(paket, fikir, sahne, *, profil=None):
    profil_adi, _ = medya.kadraj_sec(fikir["bicim"], profil or fikir.get("kadraj"))
    if sahne is not None and sahne.is_dir():
        if paket.resolve().is_relative_to(sahne.resolve()):
            raise ValueError("Sahne klasörünü çıktı arşivinin dışında tutun")
        sayfalar = (
            [sahne / "video.html"] if fikir["bicim"] == "video"
            else sorted(sahne.glob("slayt-*.html"))
        )
        if not sayfalar or any(not s.is_file() for s in sayfalar):
            raise ValueError("Sahne klasöründe video.html veya slayt-*.html gerekli")
        if any((sahne / ad).exists() for ad in AYRILAN_DOSYALAR):
            raise ValueError("Sahne klasörü kaynak dosyalarını içermeli. Paketin ortak dosyalarını ayırın.")
        if any(s.is_symlink() for s in sahne.rglob("*")):
            raise ValueError("Sahne varlıklarını klasöre dosya olarak ekleyin")
        shutil.copytree(sahne, paket, dirs_exist_ok=True)
        return [paket / s.name for s in sayfalar]
    if sahne is None and fikir.get("sablon") == "roselle":
        return roselle.hazirla(paket, fikir, profil_adi)
    shutil.copyfile(DIZIN / "tasarim.css", paket / "tasarim.css")
    if fikir["bicim"] == "karusel":
        if sahne is not None or "arka_plan" not in fikir:
            raise ValueError("Özel karusel için slayt-*.html içeren bir --sahne klasörü gerekli")
        shutil.copyfile(arka_plan(fikir), paket / "arka-plan.png")
        kalip = (DIZIN / "karusel.html").read_text(encoding="utf-8")
        parcalar = []
        for kaynak in fikir["kaynaklar"]:
            for metin_parcasi, boyut in alinti_slaytlara_bol(
                kaynak["alinti"], profil_adi, fikir["baslik"], fikir.get("dizi", ""),
            ):
                parcalar.append((kaynak["bolum"], metin_parcasi, boyut))
        toplam = len(parcalar)
        sayfalar = []
        for i, (bolum, metin_parcasi, boyut) in enumerate(parcalar, 1):
            sayfa = paket / f"slayt-{i:02}.html"
            konum, arka_boyut = ARKA_PLAN_KROPLARI[(i - 1) % len(ARKA_PLAN_KROPLARI)]
            metin = sablon(kalip, {
                **fikir, "bolum": bolum, "sira": i, "toplam": toplam,
                "arka_konum": konum, "arka_boyut": arka_boyut,
                "alinti_boyut": boyut, "min_boyut": ALINTI_MIN_BOYUT, "max_boyut": ALINTI_MAX_BOYUT,
            })
            alinti_html = apply_italics(html.escape(metin_parcasi))
            sayfa.write_text(metin.replace("<!-- alıntı -->", alinti_html, 1), encoding="utf-8")
            sayfalar.append(sayfa)
        return sayfalar
    if sahne is None:
        raise ValueError("Video için bir --sahne HTML dosyası gerekli")
    sayfa = paket / "video.html"
    sayfa.write_text(
        sablon(sahne.read_text(encoding="utf-8"), {**fikir, **fikir.get("ekran", {})}),
        encoding="utf-8",
    )
    return [sayfa]


class _HtmlMetinCikarici(HTMLParser):
    _BOS_ETIKETLER = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source"}

    def __init__(self):
        super().__init__()
        self._derinlik = 0
        self._atla_derinlik = None
        self.metinler = []
        self.etiketler = []

    def handle_starttag(self, tag, attrs):
        ozellik = dict(attrs)
        siniflar = set((ozellik.get("class") or "").split())
        gizli = (
            tag in ("script", "style", "template", "noscript", "title")
            or "data-dekor" in ozellik
            or "sayfa-no" in siniflar
        )
        if self._atla_derinlik is None and ozellik.get("aria-label") and not gizli:
            self.etiketler.append(ozellik["aria-label"].strip())
        if tag in self._BOS_ETIKETLER:
            return
        self._derinlik += 1
        if self._atla_derinlik is None and gizli:
            self._atla_derinlik = self._derinlik

    def handle_endtag(self, tag):
        if tag in self._BOS_ETIKETLER or self._derinlik == 0:
            return
        if self._atla_derinlik == self._derinlik:
            self._atla_derinlik = None
        self._derinlik -= 1

    def handle_data(self, data):
        if self._atla_derinlik is None:
            parca = " ".join(data.split())
            if parca:
                self.metinler.append(parca)


def _html_ozetle(yol):
    ayristirici = _HtmlMetinCikarici()
    ayristirici.feed(yol.read_text(encoding="utf-8"))
    metin = " ".join(ayristirici.metinler).strip()
    etiket = "; ".join(dict.fromkeys(e for e in ayristirici.etiketler if e))
    return metin, etiket


def _kaynak_ozeti(fikir):
    bolumler = sorted({k["bolum"] for k in fikir["kaynaklar"] if "bolum" in k})
    terimler = list(dict.fromkeys(
        k.get("terim") or k.get("yol") for k in fikir["kaynaklar"] if "bolum" not in k
    ))
    parcalar = []
    if len(bolumler) == 1:
        parcalar.append(f"Bölüm {bolumler[0]}")
    elif len(bolumler) == 2:
        parcalar.append(f"Bölüm {bolumler[0]} ve {bolumler[1]}")
    elif bolumler:
        parcalar.append("Bölüm " + ", ".join(str(b) for b in bolumler[:-1]) + f" ve {bolumler[-1]}")
    if terimler:
        parcalar.append(", ".join(terimler))
    return " · ".join(parcalar)


def paylasim_hazirla(paket, onay, sayfalar):
    """Kısa paylaşım metni, kaynak künyesi ve erişilebilirlik betimlemelerini yaz."""
    fikir = onay["fikir"]
    ozel = {}
    ozel_yol = paket / "paylasim.json"
    if ozel_yol.is_file():
        ozel = json.loads(ozel_yol.read_text(encoding="utf-8"))
        if not isinstance(ozel, dict):
            raise ValueError("paylasim.json bir JSON nesnesi olmalı")

    kaynak_satiri = _kaynak_ozeti(fikir)
    dizi = fikir.get("dizi", "").strip()
    baslik = fikir["baslik"].strip()
    aciklama_govde = (ozel.get("aciklama") or fikir["fikir"]).strip()
    baslik_satiri = f"{dizi} — {baslik}" if dizi else baslik
    kunye = " · ".join(p for p in ("Esrarın Hükümdarı", kaynak_satiri, "Çeviri: Imperium") if p)

    satirlar = [
        f"# Paylaşım paketi · {baslik}", "",
        "## Açıklama", "",
        baslik_satiri, "",
        aciklama_govde, "",
        kunye, "",
        "## Kaynaklar", "",
    ]
    for kaynak in fikir["kaynaklar"]:
        if "bolum" in kaynak:
            satirlar.append(f"- Bölüm {kaynak['bolum']}")
        elif "cince" in kaynak:
            ek = f" · Mertebe {kaynak['mertebe']}" if "mertebe" in kaynak else ""
            satirlar.append(f"- Sözlük: {kaynak['terim']}{ek} ({kaynak['alan']})")
        else:
            ek = f" · {kaynak['kabiliyet']}" if "kabiliyet" in kaynak else ""
            satirlar.append(f"- Kabiliyet Fihristi: {kaynak['yol']} · Mertebe {kaynak['mertebe']}{ek}")

    satirlar.extend(["", "## Erişilebilirlik", ""])
    if fikir["bicim"] == "karusel":
        alt_liste = ozel.get("alt_metinler") if isinstance(ozel.get("alt_metinler"), list) else []
        for i, yol in enumerate(sayfalar, 1):
            if i <= len(alt_liste) and isinstance(alt_liste[i - 1], str) and alt_liste[i - 1].strip():
                betim = alt_liste[i - 1].strip()
            else:
                metin, etiket = _html_ozetle(yol)
                parcalar = [p for p in (etiket, metin) if p]
                betim = " — ".join(parcalar) if parcalar else baslik
            satirlar.append(f"- **Slayt {i:02}:** {betim}")
        kapanis_no = len(sayfalar) + 1
        satirlar.append(
            f"- **Slayt {kapanis_no:02} (Kapanış):** Koyu zemin üzerinde altın çizgi ve "
            "«Esrarın Hükümdarı — Çeviriyi okumak için bağlantı profilde.» metni."
        )
    else:
        metin, etiket = _html_ozetle(sayfalar[0])
        ses_var = (paket / "ses.wav").is_file()
        ses_notu = (ozel.get("ses_notu") or (
            "Sözsüz yerel ses tasarımı; kapanış bölümü sessiz." if ses_var else "Sessiz video."
        )).strip()
        if isinstance(ozel.get("video_betimleme"), str) and ozel["video_betimleme"].strip():
            video_betim = ozel["video_betimleme"].strip()
        else:
            parcalar = [p for p in (fikir.get("gorsel_akis"), etiket, metin) if p]
            video_betim = " ".join(parcalar).strip() or aciklama_govde
        satirlar.append(f"- **Görsel akış ve metin:** {video_betim}")
        satirlar.append(f"- **Ses:** {ses_notu}")
        satirlar.append(
            "- **Kapanış (son 4 sn):** Koyu zemin üzerinde altın çizgi ve "
            "«Esrarın Hükümdarı — Çeviriyi okumak için bağlantı profilde.» metni."
        )

    hedef = paket / "paylasim.md"
    hedef.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    return hedef


def onay_oku(onay_yolu):
    onay = json.loads(onay_yolu.read_text(encoding="utf-8"))
    if onay.get("karar") != "kabul":
        raise ValueError("Üretim için kabul edilmiş bir onay kaydı gerekli")
    fikir = onay["fikir"]
    if onay_yolu.name != "onay.json" or onay_yolu.parent.name != fikir["kimlik"]:
        raise ValueError("Fikir klasöründeki onay.json kaydını verin")
    kaynaklar = denetle(fikir, onay["son_yayim"])
    # Üst satırlardaki bağımsız değişiklikler alıntının satırını kaydırabilir.
    eski = [{k: v for k, v in d.items() if k != "satir"} for d in onay["kaynaklar"]]
    yeni = [{k: v for k, v in d.items() if k != "satir"} for d in kaynaklar]
    if eski != yeni:
        raise ValueError("Onaylanan kaynak değişti. Fikri tekrar gözden geçirin.")
    return {**onay, "kaynaklar": kaynaklar}


def onay_yaz(arsiv, fikir, kaynaklar, son_yayim, *, deneme=False):
    arsiv = arsiv.resolve()
    if deneme and arsiv.is_relative_to(ARSIV):
        raise ValueError("Deneme için ayrı bir --arsiv seçin")
    hedef = arsiv / fikir["kimlik"]
    with yeni_klasor(hedef) as paket:
        json_yaz(paket / "onay.json", {
            "karar": "kabul", "deneme": deneme, "fikir": fikir,
            "son_yayim": son_yayim, "kaynaklar": kaynaklar,
            "tarih": datetime.now().astimezone().isoformat(timespec="seconds"),
        })
    return hedef / "onay.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    alt = parser.add_subparsers(dest="komut", required=True)
    kontrol = alt.add_parser("denetle")
    kontrol.add_argument("fikir", type=Path)
    kapsam = kontrol.add_mutually_exclusive_group(required=True)
    kapsam.add_argument("--son-yayim", type=int)
    kapsam.add_argument("--taslak", action="store_true", help="Dayanağı ve spoiler sınırını denetle")
    onay = alt.add_parser("onayla")
    onay.add_argument("fikir", type=Path)
    onay.add_argument("--son-yayim", required=True, type=int)
    onay.add_argument("--arsiv", type=Path, default=ARSIV)
    onay.add_argument("--deneme", action="store_true", help="Örnek kullanıcı kararını arşivde işaretle")
    uret = alt.add_parser("uret")
    uret.add_argument("onay", type=Path)
    uret.add_argument("--surum", required=True, type=kimlik)
    uret.add_argument("--sahne", type=Path)
    uret.add_argument("--kadraj", help="Kadraj profili (ör. ortak, instagram, tiktok)")
    uret.add_argument("--tarayici", choices=medya.TARAYICILAR, default="auto")
    uret.add_argument("--yalniz-html", action="store_true")
    uret.add_argument("--chromium", default=shutil.which("chromium"))
    args = parser.parse_args(argv)

    try:
        if args.komut in ("denetle", "onayla"):
            fikir = yaml_yukle(args.fikir.read_text(encoding="utf-8"))
            kaynaklar = denetle(fikir, args.son_yayim, taslak=getattr(args, "taslak", False))
            if args.komut == "denetle":
                print(json.dumps(kaynaklar, ensure_ascii=False, indent=2))
                return 0
            print(onay_yaz(args.arsiv, fikir, kaynaklar, args.son_yayim, deneme=args.deneme))
            return 0

        onay_yolu = args.onay.resolve()
        onay = onay_oku(onay_yolu)
        fikir = onay["fikir"]
        profil, _ = medya.kadraj_sec(fikir["bicim"], args.kadraj or fikir.get("kadraj"))
        hedef = onay_yolu.parent / args.surum
        with yeni_klasor(hedef) as paket:
            sayfalar = hazirla(paket, fikir, args.sahne, profil=profil)
            medya.onizleme_hazirla(paket, sayfalar, fikir["bicim"], profil=profil)
            paylasim_hazirla(paket, onay, sayfalar)
            json_yaz(paket / "onay.json", onay)
            if not args.yalniz_html:
                bilgi = medya.render(
                    paket, sayfalar, fikir["bicim"], args.chromium,
                    profil=profil, tarayici=args.tarayici,
                )
                json_yaz(paket / "render.json", bilgi)
        print(hedef)
    except TarayiciHatasi as hata:
        satirlar = str(hata).splitlines()
        ayrinti = next((s for s in satirlar if "[err]" in s), "")
        print(f"Tarayıcı hatası: {satirlar[0]}\n{ayrinti}".rstrip(), file=sys.stderr)
        return 1
    except (ValueError, TypeError, KeyError, AttributeError, OSError, yaml.YAMLError,
            subprocess.CalledProcessError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
