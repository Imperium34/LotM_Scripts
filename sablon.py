#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sablon.py -- Bolum Acilis Sablonu'nu Tools/Prompts/ kilavuzlariyla uretir.

Sohbette dosya yuklemek yerine: girdileri yerel LotM klasorunden toplar, tek
bir 'claude -p' oturumu (motorlar.calistir, sabit --session-id) Tools/Prompts/
altindaki en yeni sablon kilavuzlarini uygular, sablonu ve anahtar dosyasini
yazar. Oturum kayitlidir; ardindan sohbet olarak surdurulur:

    cd /home/ali/Projects/LotM && claude --resume <oturum>

Ciktilar Reports/sablon/Ch_N/:
    istem.md        modele giden mesaj (girdi dosyalarinin listesi)
    kaynak.md       ¶ numarali ZH/EN hizalama (cevir.py ile ayni gruplar)
    Ch_N.md         sablon            -> Tools/Schemas/Ch_N.md
    Ch_N_zh.tsv     Cince anahtar     -> Tools/Schemas/Ch_N_zh.tsv
    sohbet.md       sohbet ciktilari: makbuz, F, G, H, ses haritasi bosluklari
                    (sabit '## ' basliklari; oneri isleme bunlari okuyacak)
    oturum.txt      claude oturum kimligi
Sonra once.py N calisir: sablon_denetle -> Reports/once/Ch_N/sablon_denetimi.md.

Kullanim:
    sablon.py 86                  uret, Tools/Schemas'a kopyala, denetle
    sablon.py 86 --kuru           model olmadan istem, kaynak ve yankı adayları
    sablon.py 166-167 --motor claude   bolumleri sirayla uret, yeni terimleri karsilastir
                                 (--kuru plan, --kontrol yalniz karsilastirma; bkz. sablon_parti.py)
    sablon.py 86 --manuel        Reports/sablon/Ch_86-manuel/'e web sohbeti girdilerini yaz
                                 (istem.md'yi yapistir, ekler/'deki dosyalari ekle)
    sablon.py 86 --uzerine-yaz    var olan Tools/Schemas/Ch_86.md'yi yedekleyip degistir
    sablon.py 86 devam            sablon oturumunu sohbet olarak ac (claude --resume <oturum>)
    sablon.py 86 oneriler         sohbet.md'nin F / G / H'sini oneriler.md'ye (bkz. sablon_oneri.py)
    sablon.py 86 incele           oneriler.md'yi inceleme sayfasinda ac (k / r / e, A uygular)
    sablon.py 86 --kararlar       kabul edilenleri words.md / Echo_Notes.md'ye yaz
    sablon.py 86 --kararlar --kuru  kabul edilenlerin dosya farklarını ve engellerini göster
    sablon.py 86 --kopyala        model yok: sohbette duzeltilen Reports/sablon/Ch_86/Ch_86.md'yi
                                  yeniden Tools/Schemas'a koy (yedekler) ve denetle
    sablon.py 86                  (varsayilan antigravity + gemini-4-neon-high; Tarot bolumunde uyarir)
    sablon.py 86 --motor claude   (opus[1m]; LOTM_SABLON_MODEL)
    sablon.py 86 --motor codex    (gpt-6.3-astra; LOTM_SABLON_CODEX_MODEL)
    sablon.py 86 --motor antigravity --deneme
                                  agy ile uret (LOTM_AGY_MODEL ya da --model), Reports/sablon/Ch_86-antigravity/'e
                                  yaz, sablon_denetle calistir; Tools/Schemas'a dokunmaz. agy dosya yazamadigi
                                  icin sablon, anahtar ve sohbet cevapta isaretli bolumlerle gelir.
                                  (--deneme olmadan da calisir: o zaman Tools/Schemas'a konur; 'devam' yok.)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))
sys.path.insert(0, str(BETIKLER / "harita"))

import lotm  # noqa: E402
import motorlar as M  # noqa: E402
import sablon_parti as P  # noqa: E402
import yanki_adaylari  # noqa: E402

KOK = Path(os.environ.get("LOTM_KOK") or BETIKLER.parent)
TOOLS = KOK / "Tools"
HARITALAR = TOOLS / "Voice_Maps"
PROMPTS = TOOLS / "Prompts"
SITE = KOK / "Imperium34.github.io"
KABILIYETLER = SITE / "_data" / "kabiliyetler.yml"
SABLONLAR = Path(os.environ.get("LOTM_SABLONLAR") or TOOLS / "Schemas")
KELIMELER = Path(os.environ.get("LOTM_KELIMELER") or TOOLS / "words.md")
HAZIRLIK = BETIKLER / "Reports" / "hazirlik"
ONCE = Path(os.environ.get("LOTM_ONCE_RAPOR") or BETIKLER / "Reports" / "once")
RAPOR = Path(os.environ.get("LOTM_SABLON_RAPOR") or BETIKLER / "Reports" / "sablon")
BECERI_PARCALARI = ("SKILL", "sartname", "sohbet_ciktilari")

# Antigravity, codex ve web sohbeti ciktiyi cevapta bu isaretlerle verir.
DOSYA_ISARETI = "===== DOSYA: {} ====="
SOHBET_ISARETI = "===== SOHBET ====="
GIRDI_ISARETI = "===== GİRDİ: {} ====="
KILAVUZ_EKI = "kilavuzlar.txt"
ONCEKI_BOLUM_EKI = "onceki_bolum.txt"
# Sablona tam defter (~250 KB) yerine bolume dusen girisler (yanki.bolum_defteri);
# tam defter yeni giris onermeden once aranir ("echo (tam)").
YANKI_SECIM = "yanki_bolum.md"
# kaynak.md yalniz govdeyi tasir: Cince baslik ve sozlerinin gectigi yerler ayri dosyada.
BASLIK_GIRDISI = "baslik.md"
MANUEL_EKLER = {
    "system_core": "sabit_cekirdek.txt",
    "chapter_text": "kaynak.txt",
    "title": "kaynak.txt",
    "term_dump": "terim_dokumu.txt",
    "reserved_index": "dizin_ve_ses_ozeti.txt",
    "schema": "dizin_ve_ses_ozeti.txt",
    "echo": "yanki_defteri.txt",
    "echo_candidates": "yanki_defteri.txt",
    "echo (tam)": "yanki_defteri_tam.txt",
    "previous_template": ONCEKI_BOLUM_EKI,
    "previous_chapter": ONCEKI_BOLUM_EKI,
    "review": ONCEKI_BOLUM_EKI,
    "glossary": "words.txt",
}


# 7 Ara: Neon (araclarla) 121'de Carbon duzeyinde, ~16 dk. On ayarsiz sablon motoru antigravity +
# Neon; Tarot toplantisi gibi agir bolumlerde Neon cagrilmadan once uyarir (Claude/Carbon secilebilsin).
# (27 Ara: motor motorlar.py'nin on ayarindan, model motorlar.sablon_modeli'nden gelir.)
TAROT_KOD_ADLARI = ("愚者", "正义", "倒吊人")
TAROT_ESIK = 6  # 93/94/113/114 toplantilari 15+, 115/118 6-10, siradan bolumler 0-5


def tarot_puani(kaynak_metni: str) -> dict:
    """Kaynakta Tarot kod adlarinin kac kez gectigi (Cince)."""
    return {ad: kaynak_metni.count(ad) for ad in TAROT_KOD_ADLARI}


def tarot_uyarisi(klasor: Path, motor: str, model: str | None, gec: bool) -> bool:
    """True: devam et. Neon disindaki motorlarda ya da --tarot-tamam ile sormaz."""
    if gec or motor != "antigravity" or "neon" not in (model or "").lower():
        return True
    kaynak = klasor / "kaynak.md"
    if not kaynak.exists():
        return True
    say = tarot_puani(kaynak.read_text(encoding="utf-8"))
    if sum(say.values()) < TAROT_ESIK:
        return True
    ozet = ", ".join(f"{k} {v}" for k, v in say.items())
    print(f"UYARI: bu bolum Tarot toplantisi olabilir ({ozet}).", flush=True)
    print("  Agir bolum: --motor claude ya da --model gemini-4-carbon-high dusunulebilir.", flush=True)
    if sys.stdin.isatty():
        # 8 Ara: telefondan (Termius + tmux) baslatilinca soru beklerken haber ver.
        import bildirim  # noqa: PLC0415 -- LOTM_NTFY_TOPIC yoksa hicbir sey gondermez
        bildirim.girdi_bekliyor("sablon " + (re.findall(r"\d+", klasor.name) or ["?"])[0],
                                f"Tarot toplantısı olabilir ({ozet}). Neon ile devam edilsin mi? [e/H]")
        try:
            cevap = input("  Yine de Neon ile devam edilsin mi? [e/H] ").strip().lower()
        except EOFError:
            cevap = ""
        if cevap in ("e", "evet", "y", "yes"):
            return True
    print("  Durduruldu. Neon ile surdurmek icin: --tarot-tamam", flush=True)
    return False


def agy_izinleri(klasor: Path | None = None) -> list:
    """1 Ara: Claude'un sablon araclarinin agy karsiligi (--settings, yalniz bu oturum).
    Basliksiz agy izin soramaz; izinsiz komut ya da calisma klasoru disi okuma cagriyi dusurur.
    agy'de command(...) sonda '*' glob almaz (yalniz command(*) genel jokeri vardir); sol bastan
    kelime on eki eslestirir ('command(grep)' -> 'grep -rn ...'). LOTM_AGY_SABLON_IZIN (JSON
    liste) ile degistirilir; '[]' hic izin eklemez (komutsuz kip)."""
    ortam = os.environ.get("LOTM_AGY_SABLON_IZIN")
    if ortam is not None:
        return json.loads(ortam)
    # 1. Dosya okuma: cwd disi yollar ya da alt .git kokleri (Scripts/, Imperium34.github.io/)
    # yuzunden read_file 'ask' durumuna dusmesin.
    kok = KOK.resolve()
    okuma_kokleri = [kok]
    for aday in (klasor, RAPOR, ONCE, HAZIRLIK, SABLONLAR, KELIMELER):
        if aday is None:
            continue
        cozulmus = Path(aday).resolve()
        if cozulmus != kok and not cozulmus.is_relative_to(kok) and cozulmus not in okuma_kokleri:
            okuma_kokleri.append(cozulmus)
    okuma_yollari = [f"read_file({y})" for y in okuma_kokleri]
    # 2. Salt okunur proje betikleri (python3 ve python; mutlak + goreli yollar).
    betikler = []
    for ad in ("bolum.py", "sozluk_ara.py"):
        tam = (BETIKLER / ad).resolve()
        for py in ("python3", "python"):
            betikler += [
                f"command({py} {tam})",
                f"command({py} Scripts/{ad})",
                f"command({py} ./Scripts/{ad})",
            ]
    # 3. Salt okunur arama ve inceleme komutlari (sed/find/awk/sort/uniq/tee/xargs yok:
    # dosyaya yazabilir ya da alt komut calistirabilir).
    oku = [
        "grep", "egrep", "fgrep", "rg",
        "cat", "nl", "head", "tail", "wc",
        "ls", "stat", "file", "diff", "pwd", "realpath",
    ]
    return okuma_yollari + betikler + [f"command({k})" for k in oku]

# sohbet.md'nin basliklari: oneri isleme bunlari arar, degistirmeyin.
BASLIKLAR = [
    "## Tarama makbuzu",
    "## F — words.md teklifleri",
    "## G — Yankı defteri teklifleri",
    "## H — Ad kararları",
    "## Ses haritası boşlukları",
]


def _oku_metin(yol: Path) -> str:
    return yol.read_text(encoding="utf-8") if yol.exists() else ""


def _oku_oturum(klasor: Path) -> str:
    return _oku_metin(klasor / "oturum.txt").strip()


def _atomik_kopyala(kaynak: Path, hedef: Path) -> None:
    """Atomik kopya + taze mtime (once.py bayatlik denetimi her zaman tetiklensin)."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    fd, gecici = tempfile.mkstemp(prefix=f".{hedef.name}.", dir=hedef.parent)
    os.close(fd)
    try:
        shutil.copyfile(kaynak, gecici)
        os.replace(gecici, hedef)
    except BaseException:
        Path(gecici).unlink(missing_ok=True)
        raise


def beceri_dosyalari(prompts: Path | None = None) -> list[Path]:
    """PROMPTS altindaki en yeni lotm_chapter_template_vX_{SKILL,sartname,sohbet_ciktilari}.md.

    Yalniz PROMPTS klasorune bakar; Prompts/old/ altindaki eski surumler secilmez.
    """
    kok = prompts or PROMPTS
    desen = re.compile(
        r"lotm_chapter_template_v(\d+(?:\.\d+)*)_(" + "|".join(BECERI_PARCALARI) + r")\.md"
    )
    surumler: dict[tuple[int, ...], dict[str, Path]] = {}
    if kok.exists():
        for p in kok.glob("lotm_chapter_template_v*.md"):
            m = desen.fullmatch(p.name)
            if m:
                v = tuple(int(x) for x in m.group(1).split("."))
                surumler.setdefault(v, {})[m.group(2)] = p
    if surumler:
        en_yeni = max(surumler)
        etiket = ".".join(str(x) for x in en_yeni)
        parcalar = surumler[en_yeni]
        return [
            parcalar.get(a, kok / f"lotm_chapter_template_v{etiket}_{a}.md")
            for a in BECERI_PARCALARI
        ]
    return [kok / f"lotm_chapter_template_v5_{a}.md" for a in BECERI_PARCALARI]


def baslik_anahtari(satir: str) -> str:
    """sohbet.md basligini buyuk/kucuk harf, tire ve 'Section' eki farkindan arindirir."""
    s = satir.strip().replace("İ", "i").replace("I", "ı").lower()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"^## (?:section|bölüm) ", "## ", s)
    s = re.sub(r"\s*[—–-]\s*", " — ", s)
    return s


def eksik_basliklar(sohbet: str) -> list[str]:
    """sohbet.md'de sablon_oneri.bolumler()'in bekledigi basliklardan eksikler."""
    satirlar, ic = set(), False
    for s in sohbet.splitlines():
        if s.strip().startswith("```"):
            ic = not ic
            continue
        if not ic:
            satirlar.add(baslik_anahtari(s))
    return [b for b in BASLIKLAR if baslik_anahtari(b) not in satirlar]


def kaynak_metni(no: int) -> str:
    """cevir.hizali_kaynak ile ayni ¶ gruplari (sablon ¶'lari ceviriyle eslessin)."""
    from gruplar import gruplar
    g = gruplar(no, "en")
    if not g:
        raise FileNotFoundError(f"{no}. bolumun ZH/EN metni bulunamadi")
    return "\n\n".join(f"¶{k}\nZH: {v['ZH']}\nEN: {v['EN']}" for k, v in g.items())


# Okunacaklar (tam) ve aranacaklar (Grep / parca Read): ses haritalarinin tamami
# ~400 KB; bolume dusen girisler ses_haritasi.md'de (once.py). words.md dokumun
# ikinci kontroludur (beceri: optional).
def girdiler(no: int, klasor: Path) -> list[tuple[str, Path, str]]:
    """(etiket, yol, kip) -- kip: 'oku' (zorunlu, tam), 'oku?' (varsa tam), 'ara'."""
    onceki = no - 1
    return [
        ("system_core", lotm.cekirdek_istem(), "oku"),
        ("chapter_text", klasor / "kaynak.md", "oku"),
        ("title", klasor / BASLIK_GIRDISI, "oku"),
        ("term_dump", HAZIRLIK / f"Ch_{no}_terimler.md", "oku"),
        ("reserved_index", HAZIRLIK / "ayrilmis_dizin.md", "oku"),
        ("voicemaps: bu bölümün karakterleri, aşamaları ve girişleri (Klein.md + Side_Character_Maps.md'den)",
         ONCE / f"Ch_{no}" / "ses_haritasi.md", "oku"),
        ("echo", klasor / YANKI_SECIM, "oku"),
        ("echo_candidates", klasor / yanki_adaylari.RAPOR_ADI, "oku"),
        ("schema", HARITALAR / "Schema.md", "oku"),
        ("previous_template", SABLONLAR / f"Ch_{onceki}.md", "oku?"),
        ("previous_chapter", SITE / "_chapters" / f"{onceki:04d}.md", "oku?"),
        ("review", BETIKLER / "Reports" / "sonra" / f"Ch_{onceki}" / "5_inceleme.md", "oku?"),
        ("voicemaps (tam)", HARITALAR / "Klein.md", "ara"),
        ("voicemaps (tam)", HARITALAR / "Side_Character_Maps.md", "ara"),
        ("glossary", KELIMELER, "ara"),
        ("abilities", KABILIYETLER, "ara"),
        ("echo (tam)", HARITALAR / "Echo_Notes.md", "ara"),
    ]


def istem_kur(no: int, klasor: Path, liste: list, beceri: list[Path] | None = None,
              motor: str = "claude", izinler: list | None = None,
              *, paket: dict[Path, str] | None = None) -> str:
    manuel = paket is not None
    oku, ara, eksik = [], [], []
    for e, y, k in liste:
        yol = Path(y)
        satir = f"- `<{e}>`: {yol.name if manuel else yol}"
        mevcut = yol in paket if paket is not None else yol.is_file()
        if paket is not None and yol in paket:
            satir += f" (`{paket[yol]}`)"
        if not mevcut:
            eksik.append(satir)
        elif k == "ara":
            ara.append(satir)
        else:
            oku.append(satir)
    beceri_listesi = beceri if beceri is not None else beceri_dosyalari()
    beceri_metin = "\n".join(f"- {b.name if manuel else b}" for b in beceri_listesi)
    if manuel:
        kilavuz_notu = (f"`{KILAVUZ_EKI}` ekindeki aşağıdaki üç şablon kılavuzu bölümünü baştan sona oku "
                        "ve kurallarını eksiksiz uygula:")
        girdi_notu = ("Aşağıda her belgenin bulunduğu ek parantez içinde belirtilir. Belgeler "
                      f"`{GIRDI_ISARETI.format('<dosya adı>')}` satırlarıyla ayrılır. "
                      "Şablonu yazmaya başlamadan önce zorunlu her belgeyi kendi ekinden sonuna kadar oku.")
        sohbet_notu = "Sohbet kısmının biçim kuralları:"
    else:
        kilavuz_notu = ("Aşağıdaki üç şablon kılavuz dosyasını baştan sona oku ve kurallarını eksiksiz uygula "
                        "(yalnızca bu üç dosyayı kullan; `Tools/Prompts/old/` altındaki eski sürümleri okuma ya da arama):")
        girdi_notu = "Girdiler yerel dosyalarda; hepsi verilmiş sayılır, kullanıcıdan dosya isteme."
        sohbet_notu = "Bu cevap bir betik tarafından okunacak:"
    basliklar = "\n".join(BASLIKLAR)
    n = chr(10)
    if motor == "claude" and not manuel:
        teslim_1 = (f"1. Şablonu `{klasor / f'Ch_{no}.md'}` dosyasına, Çince anahtar dosyasını "
                    f"`{klasor / f'Ch_{no}_zh.tsv'}` dosyasına yaz. Başka hiçbir dosyayı yazma ya da "
                    "değiştirme. `sablon_denetle.py`'yi betik kendisi çalıştıracak; hatırlatma satırı gerekmez.")
        teslim_2 = "2. Son cevabın (sohbet kısmı) yalnız şu başlıkları, bu sırayla ve aynen taşır;"
        komut_notu = ""
        ara_notu = "Tamamını okuma; gerektiğinde Grep ile ara ve ilgili kısmı oku"
        bolum_notu = (f"Başka bir bölümün metni gerekirse `Source/` dosyalarını açma (Çince gb18030'dur); "
                      f"`python3 {BETIKLER / 'bolum.py'} <no> --zh --tr` (ya da `--zh --en`) kullan.")
    else:
        teslim_bicimi = (
            "İşaretlerden önce metin yazma. Şablonu bir Markdown kod bloğunda, Çince anahtarı gerçek sekmelerle "
            "bir TSV kod bloğunda ver. Sohbet kısmını normal metin olarak yaz."
            if manuel else
            "Bölümleri kod bloğuna sarma; işaretlerden önce metin yazma. `sablon_denetle.py`'yi betik kendisi çalıştıracak."
        )
        teslim_1 = (
            "1. Hiçbir dosya yazma. Cevabın tamamı üç bölümden oluşur; her bölüm kendi işaret satırıyla "
            "(satırda başka bir şey olmadan) açılır ve bir sonraki işarete ya da cevabın sonuna kadar sürer:\n"
            f"   - `{DOSYA_ISARETI.format(f'Ch_{no}.md')}` ardından şablonun tamamı, dosyaya yazılacağı gibi\n"
            f"   - `{DOSYA_ISARETI.format(f'Ch_{no}_zh.tsv')}` ardından Çince anahtar dosyasının tamamı\n"
            f"   - `{SOHBET_ISARETI}` ardından sohbet kısmı (aşağıda)\n"
            f"   {teslim_bicimi}")
        teslim_2 = "2. Sohbet kısmı yalnız şu başlıkları, bu sırayla ve aynen taşır;"
        komut_notu = ""
        if not manuel and motor == "antigravity" and izinler is None:
            izinler = agy_izinleri(klasor)
        komutlar = [m.group(1) for i in izinler or () if (m := re.fullmatch(r"command\((.+)\)", str(i)))]
        if manuel:
            ara_notu = "Aşağıdaki eklerde gerektiğinde ilgili kısımlara başvur"
            bolum_notu = ("Taramayı bu eklerle yap. Kılavuzlarda geçen yerel dosya yollarını ve kabuk komutlarını "
                          "kullanma. Bulunamayan girdileri tarama makbuzunda belirt.")
        elif motor == "codex":
            ara_notu = "Tamamını okuma; gerektiğinde `rg -n` ya da `grep -n` ile ara ve ilgili kısmı oku"
            bolum_notu = (
                "Kum havuzu salt okunur: kabuk komutlarını yalnız okumak ve aramak için kullan. "
                f"Başka bir bölümün metni gerekirse `Source/` dosyalarını açma (Çince gb18030'dur); "
                f"`python3 -B {BETIKLER / 'bolum.py'} <no> --zh --tr` (ya da `--zh --en`) kullan "
                f"(sözlük araması için `python3 -B {BETIKLER / 'sozluk_ara.py'} <sorgu>`). "
                "Bu iş tek görevdir: AGENTS.md'deki devir notu adımlarını uygulama.")
        elif komutlar:
            ara_notu = ("Tamamını okuma; gerektiğinde `grep -n` ile ara ve ilgili kısmı dosya okuma "
                        "aracıyla oku")
            bolum_notu = (
                f"Başka bir bölümün metni gerekirse `Source/` dosyalarını açma (Çince gb18030'dur); "
                f"`python3 {BETIKLER / 'bolum.py'} <no> --zh --tr` (ya da `--zh --en`) kullan "
                f"(sözlük araması için `python3 {BETIKLER / 'sozluk_ara.py'} <sorgu>`). "
                "Yalnız şu komut ön ekleri izinlidir (ardından argüman verilebilir): " +
                "; ".join(f"`{k}`" for k in komutlar) +
                ". Her komut tek başına çalışır: boru `|`, `;`, `&&`, `||`, `$(...)`, yönlendirme (`>`, `2>`) "
                "ya da başka bir program (python -c, sed, awk, find, sort, uniq, echo dahil) kullanma; izin verilmiyor ve "
                "çağrının tamamını düşürüyor. Emin değilsen komut yerine dosya okuma aracını kullan."
            )
        else:
            # agy basliksiz kipte komut izni soramaz.
            ara_notu = ("Tamamını okumak zorunda değilsin; gerektiğinde dosya okuma aracıyla ilgili kısmı "
                      "(uzunsa parça parça) oku. Grep ya da başka bir komut çalıştırma")
            bolum_notu = ("Hiçbir kabuk komutu çalıştırma (grep, ls, python, cat dahil): izin verilmiyor ve "
                        "çağrıyı düşürüyor. Dosyaları yalnız dosya okuma aracıyla, yukarıdaki yollardan oku; "
                        "`Source/` dosyalarını açma. Başka bir bölümün metni gerekmez: `kaynak.md` ve öteki "
                        "girdiler yeter.")
    return f"""# {no}. bölüm için Bölüm Açılış Şablonu

{kilavuz_notu}
{beceri_metin}

{girdi_notu}

Baştan sona oku (uzunsa parça parça):
{n.join(oku)}

{ara_notu} (ses haritası özeti bir karakteri ince bırakıyorsa, dökümün açık bıraktığı bir terim, [YENİ] satırlarının yeniden denetimi):
{n.join(ara)}
{("Bulunamayanlar (beceri kuralına göre eksik say):" + n + n.join(eksik)) if eksik else ""}

`kaynak.md`'deki ¶ numaraları, çevirmene gidecek hizalama gruplarıdır; şablondaki her ¶ bu numaralarla yazılır.

{bolum_notu}{komut_notu}

## Teslim

{teslim_1}
{teslim_2} her başlığın altı `sohbet_ciktilari.md`'deki kurallarla yazılır, boşsa "yok":

{basliklar}

Başlıklardan önce ya da sonra başka metin yazma. {sohbet_notu}
- F'de var olan bir words.md satırını değiştiren her satır, satırın sonunda `  ← DEĞİŞTİRME: <ne değişti>` taşır; işaret hiçbir zaman kategori başlığına konmaz. Kategori başlıkları words.md'deki başlıkların aynısıdır (`## Ritual & Incantation`, `# XII. Frozen Lines`); words.md'de olmayan başlık açma.
- H'de her ad için, açıklama satırından sonra bir `md` kod bloğu: words.md başlığı ve iki F satırı, önce şablonun kullandığı, sonra öteki seçenek (her biri ötekinin biçimini `yazılmaz` ile yasaklar).
- G'deki girişler tek bir kod bloğunda; kusur raporları ve eşleşme notları kod bloğunun dışında.
"""


def cevabi_ayir(metin: str, no: int) -> dict:
    """Dosya yazamayan motorun cevabi -> {'Ch_N.md': ..., 'Ch_N_zh.tsv': ..., 'sohbet.md': ...}.
    Isaret satirlari tek basina durur; bulunmayan bolum sozlukte yer almaz."""
    adlar = {DOSYA_ISARETI.format(f"Ch_{no}.md"): f"Ch_{no}.md",
             DOSYA_ISARETI.format(f"Ch_{no}_zh.tsv"): f"Ch_{no}_zh.tsv",
             SOHBET_ISARETI: "sohbet.md"}
    out, ad, parca = {}, None, []

    def kapat():
        if ad is not None:
            govde = "\n".join(parca).strip("\n")
            govde = re.sub(r"\A```\w*\n(.*)\n```\Z", r"\1", govde, flags=re.S)
            out[ad] = govde.rstrip() + "\n"

    for satir in metin.splitlines():
        anahtar = satir.strip().strip("`").strip()
        if anahtar in adlar:
            kapat()
            ad, parca = adlar[anahtar], []
        elif ad is not None:
            parca.append(satir)
    kapat()
    return out


def cikti_kurtar(
    klasor: Path, oturum: str, no: int, tmp_kok: Path = Path("/tmp")
) -> list[str]:
    """Yazma izni reddedilirse model dosyalari kendi scratchpad'ine yazar
    (21 Kas, Ch86): /tmp/claude-*/<proje>/<oturum>/scratchpad/. Oradan al."""
    if not oturum or any(c in oturum for c in "*?[]"):
        return []
    kurtarilan = []
    for ad in (f"Ch_{no}.md", f"Ch_{no}_zh.tsv"):
        if (klasor / ad).exists():
            continue
        bulunan = list(tmp_kok.glob(f"claude-*/*/{oturum}/scratchpad/{ad}"))
        if bulunan:
            en_yeni = max(bulunan, key=lambda p: p.stat().st_mtime)
            _atomik_kopyala(en_yeni, klasor / ad)
            kurtarilan.append(ad)
            print(f"  UYARI: {ad} oturumun scratchpad'inden alindi ({en_yeni})")
    return kurtarilan


def _eylem_devam(no: int, klasor: Path) -> int:
    kimlik_yolu = klasor / "oturum.txt"
    oturum = _oku_oturum(klasor)
    if not oturum:
        print(f"HATA: {kimlik_yolu} yok veya bos: once ./calistir.sh sablon {no}")
        return 1
    os.chdir(KOK)  # oturumlar cwd'ye gore kayitli
    os.execvp("claude", ["claude", "--resume", oturum])
    return 0


def _eylem_oneriler(no: int, klasor: Path, yeniden: bool) -> int:
    import sablon_oneri as O
    sohbet, cikti = klasor / "sohbet.md", klasor / "oneriler.md"
    if not sohbet.exists():
        print(f"HATA: {sohbet} yok")
        return 1
    eski = _oku_metin(cikti)
    if not yeniden and any(m["kabul"] or m["ret"] for m in O.maddeleri_oku(eski)):
        print(f"HATA: {cikti} işaretli maddeler taşıyor; yeniden kurmak için --yeniden")
        return 1
    hazir, bolum = O.bolum_durumu(no)
    yeni = O.oneriler_kur(
        no,
        _oku_metin(sohbet),
        _oku_metin(O.KELIMELER),
        _oku_metin(O.YANKI),
        _oku_metin(SABLONLAR / f"Ch_{no}.md"),
        _oku_metin(SABLONLAR / f"Ch_{no}_zh.tsv"),
        bolum if hazir else "",
    )
    if yeniden and eski:
        kayit = json.loads(_oku_metin(klasor / O.ISARET) or "{}")
        yeni, tasinan, tasinamayan = O.kararlari_tasi(eski, yeni, kayit.get("uygulandi", {}))
        print(f"{tasinan} karar korundu · önceki {tasinamayan} karar taşınmadı")
    if yeni != eski:
        lotm.atomik_yaz(cikti, yeni)
    if not hazir:
        print(
            f"UYARI: {no} henüz yayımlanmadı ya da sonra kararları işlenmedi: metin denetimi yok, "
            "uygulama bekler. Çeviri ve sonra'dan sonra 'oneriler --yeniden' daha iyi."
        )
    print(f"{cikti}\nİnceleme: ./calistir.sh sablon {no} incele")
    print(f"Önizleme: ./calistir.sh sablon {no} --kararlar --kuru   Uygula: ./calistir.sh sablon {no} --kararlar")
    return 0


def _eylem_incele(no: int, klasor: Path) -> int:
    yol = klasor / "oneriler.md"
    if not yol.exists():
        print(f"HATA: {yol} yok: once ./calistir.sh sablon {no} oneriler")
        return 1
    rc = subprocess.call([
        sys.executable, str(BETIKLER / "inceleme_sunucu.py"),
        "--dosya", str(yol), "--bolum", str(no), "--tek",
    ])
    import sablon_oneri as O
    kn = O.kuyruk_notu(O.kuyruk_sayisi())
    if kn:
        print(kn)
    return rc


def _hazirla_ve_istem(no: int, klasor: Path, motor: str = "claude",
                      *, manuel: bool = False) -> tuple[str | None, int]:
    """Hazirlik, girdi denetimi ve otomatik ya da web sohbeti icin istem."""
    print(f"hazirlik: once.py {no} --sadece-hazirlik ...", flush=True)
    p = subprocess.run(
        [sys.executable, str(BETIKLER / "once.py"), str(no), "--sadece-hazirlik"],
        capture_output=True, text=True, cwd=BETIKLER,
    )
    if p.returncode != 0 or not (HAZIRLIK / f"Ch_{no}_terimler.md").exists():
        if p.stdout.strip():
            print(p.stdout[-2000:])
        if p.stderr.strip():
            print(p.stderr[-2000:])
        print("HATA: hazirlik / terim dokumu uretilemedi")
        return None, 1

    try:
        metin = kaynak_metni(no)
    except FileNotFoundError as e:
        print(f"HATA: {e}")
        return None, 1

    kaynak = klasor / "kaynak.md"
    aday_yolu = klasor / yanki_adaylari.RAPOR_ADI
    try:
        liste = girdiler(no, klasor)
        if manuel:  # ~1 MB; web ekine girmez, bolumdekiler terim dokumunun 2b'sinde
            liste = [g for g in liste if g[0] != "abilities"]
    except FileNotFoundError as e:
        print(f"HATA: {e}")
        return None, 1

    for e, y, kip in liste:
        if kip == "oku" and y not in (kaynak, aday_yolu, klasor / YANKI_SECIM, klasor / BASLIK_GIRDISI) and not y.is_file():
            print(f"HATA: zorunlu girdi yok: <{e}> {y}")
            return None, 1

    beceri = beceri_dosyalari()
    for b in beceri:
        if not b.is_file():
            print(f"HATA: sablon kilavuz dosyasi yok: {b}")
            return None, 1

    try:
        adaylar = yanki_adaylari.rapor(no, metin, HARITALAR / "Echo_Notes.md", KELIMELER)
    except (OSError, UnicodeError) as e:
        print(f"HATA: yankı adayları hazırlanamadı ({e})")
        return None, 1
    klasor.mkdir(parents=True, exist_ok=True)
    lotm.atomik_yaz(aday_yolu, adaylar)
    try:
        import baslik_yanki
        lotm.atomik_yaz(klasor / BASLIK_GIRDISI, baslik_yanki.blok(no))
    except (OSError, KeyError) as e:
        print(f"HATA: başlığın yankıları hazırlanamadı ({e!r})")
        return None, 1
    try:
        import yanki
        zh = "\n".join(s[4:] for s in metin.splitlines() if s.startswith("ZH: "))
        defter = yanki.defter_oku(HARITALAR / "Echo_Notes.md")
        lotm.atomik_yaz(klasor / YANKI_SECIM, yanki.bolum_defteri(defter, no, zh))
    except (OSError, UnicodeError) as e:
        print(f"HATA: bölümün Yankı girişleri hazırlanamadı ({e})")
        return None, 1

    if not manuel:
        P.bekleyen_yaz(no, klasor, metin)
        if (klasor / P.BEKLEYEN).is_file():
            konum = next(i for i, g in enumerate(liste) if g[0] == "previous_template")
            liste.insert(konum, ("pending_proposals", klasor / P.BEKLEYEN, "oku"))

    paket = None
    if manuel:
        paket = dict.fromkeys(beceri, KILAVUZ_EKI)
        for etiket, yol, kip in liste:
            if kip != "oku" and not yol.is_file():
                continue
            if etiket == "voicemaps (tam)":
                ek_adi = yol.with_suffix(".txt").name
            elif etiket.startswith("voicemaps:"):
                ek_adi = MANUEL_EKLER["schema"]
            else:
                ek_adi = MANUEL_EKLER[etiket]
            paket[yol] = ek_adi
        ekler: dict[str, list[str]] = {}
        try:
            for yol, ek_adi in paket.items():
                govde = metin + "\n" if yol == kaynak else yol.read_text(encoding="utf-8")
                ekler.setdefault(ek_adi, []).append(f"{GIRDI_ISARETI.format(yol.name)}\n{govde}")
        except (OSError, UnicodeError) as e:
            print(f"HATA: web sohbeti girdileri okunamadı ({e})")
            return None, 1
    if paket is None:
        lotm.atomik_yaz(kaynak, metin + "\n")
    istem = istem_kur(no, klasor, liste, beceri=beceri, motor=motor, paket=paket)
    if paket is not None:
        ek_klasoru = klasor / "ekler"
        ek_klasoru.mkdir(exist_ok=True)
        for ad, belgeler in ekler.items():
            lotm.atomik_yaz(ek_klasoru / ad, "\n\n".join(belgeler))
        for ad in {*MANUEL_EKLER.values(), "Klein.txt", "Side_Character_Maps.txt"} - ekler.keys():
            (ek_klasoru / ad).unlink(missing_ok=True)
    lotm.atomik_yaz(klasor / "istem.md", istem)
    return istem, 0


def _onceki_oturumu_yedekle(no: int, klasor: Path) -> None:
    """Yeni model cagrisindan once var olan rapor ciktilarini yedekler."""
    mevcut = [
        klasor / ad
        for ad in (f"Ch_{no}.md", f"Ch_{no}_zh.tsv", "sohbet.md", "oturum.txt")
        if (klasor / ad).exists()
    ]
    if not mevcut:
        return
    yedek = lotm.yedek_klasoru(f"sablon-rapor-{no}")
    yedek.mkdir(parents=True, exist_ok=True)
    for y in mevcut:
        shutil.copy2(y, yedek / y.name)
    print(f"yedek (onceki oturum): {yedek}")


def _kurulu_sablon(no: int) -> dict:
    return {yol: lotm.dosya_anlik(yol) for yol in
            (SABLONLAR / f"Ch_{no}.md", SABLONLAR / f"Ch_{no}_zh.tsv")}


def _yerine_koy_ve_denetle(no: int, klasor: Path, oturum: str, kurulu=None) -> int:
    cikti, cikti_zh = klasor / f"Ch_{no}.md", klasor / f"Ch_{no}_zh.tsv"
    hedef, hedef_zh = SABLONLAR / f"Ch_{no}.md", SABLONLAR / f"Ch_{no}_zh.tsv"
    if kurulu is None:
        kurulu = _kurulu_sablon(no)

    sohbet = _oku_metin(klasor / "sohbet.md")
    eksik_baslik = eksik_basliklar(sohbet)
    if eksik_baslik:
        print("UYARI: sohbet.md'de eksik baslik: " + ", ".join(eksik_baslik))
    if not cikti_zh.exists():
        print(f"UYARI: {cikti_zh.name} yazilmadi")

    girdi = {yol: lotm.dosya_anlik(yol) for yol in (cikti, cikti_zh)}
    p = _aday_denetle(no, klasor)
    if p.returncode:
        print(f"HATA: şablon kurulmadı. Denetim: {klasor / 'sablon_denetimi.md'}")
        return p.returncode
    if girdi[cikti] is None or any(lotm.dosya_anlik(yol) != veri for yol, veri in girdi.items()):
        print("HATA: şablon çıktısı denetim sırasında değişti")
        return 1
    if kurulu != _kurulu_sablon(no):
        print("HATA: kurulu şablon çalıştırma sırasında değişti")
        return 1

    # 3. Tools/Schemas'a atomik kopya (var olan once yedeklenir; taze mtime)
    if any(veri is not None for veri in kurulu.values()):
        yedek = lotm.yedek_klasoru(f"sablon-{no}")
        yedek.mkdir(parents=True, exist_ok=True)
        for yol, veri in kurulu.items():
            if veri is not None:
                lotm.atomik_yaz(yedek / yol.name, veri)
        print(f"yedek: {yedek}")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    lotm.atomik_yaz(hedef, girdi[cikti])
    if girdi[cikti_zh] is not None:
        lotm.atomik_yaz(hedef_zh, girdi[cikti_zh])
    elif hedef_zh.exists():
        hedef_zh.unlink()
        print(f"UYARI: eski {hedef_zh.name} kaldirildi (yedeklendi; yeni calistirmada uretilmedi)")

    # 4. denetim
    p = subprocess.run(
        [sys.executable, str(BETIKLER / "once.py"), str(no)],
        capture_output=True, text=True, cwd=BETIKLER,
    )
    if p.stdout.strip():
        print(p.stdout.strip())
    if p.stderr.strip():
        print(p.stderr.strip(), file=sys.stderr)
    print()
    print(f"Sablon:  {hedef}")
    print(f"Sohbet:  {klasor / 'sohbet.md'}  (F / G / H önerileri)")
    if oturum:
        devam = f"./calistir.sh sablon {no} devam   (= cd {KOK} && claude --resume {oturum})"
        print(f"Oturum:  {oturum}")
        print(f"Sohbete devam:  {devam}")
    print(f"Çeviri ve sonra kararlarından sonra: ./calistir.sh sablon {no} oneriler")
    return p.returncode


def _eylem_kopyala(no: int, klasor: Path) -> int:
    """Model yok: sohbette (claude --resume) duzeltilmis ciktiyi yerine koy, denetle."""
    cikti = klasor / f"Ch_{no}.md"
    oturum = _oku_oturum(klasor)
    cikti_kurtar(klasor, oturum, no)
    if not cikti.exists():
        print(f"HATA: {cikti} yok")
        return 1
    return _yerine_koy_ve_denetle(no, klasor, oturum)


def _aday_denetle(no: int, klasor: Path):
    cikti = klasor / f"Ch_{no}.md"
    p = subprocess.run(
        [sys.executable, str(BETIKLER / "sablon_denetle.py"), str(cikti), "--bolum", str(no),
         "--sablonlar", str(SABLONLAR), "--yapi", "--cikti", str(klasor / "sablon_denetimi.md")],
        capture_output=True, text=True, cwd=BETIKLER,
    )
    if p.stdout.strip():
        print(p.stdout.strip()[-1500:])
    if p.stderr.strip():
        print(p.stderr.strip()[-1500:], file=sys.stderr)
    return p


def _deneme_denetle(no: int, klasor: Path) -> int:
    """--deneme: Tools/Schemas'a dokunmadan sablon_denetle (rapor klasorde)."""
    cikti = klasor / f"Ch_{no}.md"
    p = _aday_denetle(no, klasor)
    print()
    print(f"Deneme sablonu: {cikti}")
    print(f"Denetim:        {klasor / 'sablon_denetimi.md'}")
    print(f"Sohbet:         {klasor / 'sohbet.md'}")
    print(f"Kiyas:          diff {SABLONLAR / f'Ch_{no}.md'} {cikti}")
    return p.returncode


def _eylem_uret(a: argparse.Namespace, klasor: Path) -> int:
    no = a.no
    motor = a.motor
    hedef = SABLONLAR / f"Ch_{no}.md"
    kurulu = _kurulu_sablon(no) if not (a.kuru or a.deneme) else {}
    if kurulu.get(hedef) is not None and not a.uzerine_yaz:
        print(f"HATA: {hedef} zaten var. Yeniden uretmek icin --uzerine-yaz (once yedeklenir).")
        return 1

    istem, kod = _hazirla_ve_istem(no, klasor, motor)
    if kod != 0 or istem is None:
        return kod
    if a.kuru:
        print(f"kuru: {klasor / 'istem.md'}")
        return 0
    if not tarot_uyarisi(klasor, motor, a.model, a.tarot_tamam):
        return 1

    cikti, cikti_zh = klasor / f"Ch_{no}.md", klasor / f"Ch_{no}_zh.tsv"
    _onceki_oturumu_yedekle(no, klasor)
    for ad in (cikti.name, cikti_zh.name, "sohbet.md"):
        (klasor / ad).unlink(missing_ok=True)
    if motor != "claude":
        return _uret_dosyasiz(a, klasor, istem, motor, kurulu)
    oturum = str(uuid.uuid4())
    lotm.atomik_yaz(klasor / "oturum.txt", oturum + "\n")

    izin_yolu = f"//{str(klasor.resolve()).lstrip('/')}/**"
    print(f"sablon: claude -p (oturum {oturum}) ... 15-30 dk surer", flush=True)
    t0 = time.monotonic()
    s = M.calistir(
        istem, "claude", model=a.model, sure=a.sure, cwd=KOK, oturum=oturum,
        araclar=[
            "Read", "Glob", "Grep",
            f"Write({izin_yolu})",
            f"Edit({izin_yolu})",
            f"Bash(python3 {BETIKLER / 'bolum.py'}:*)",
        ],
        ek_argumanlar=["-n", f"LotM şablon {no}"],
    )
    gecen = int(time.monotonic() - t0)
    print(f"sablon: bitti ({gecen // 60} dk {gecen % 60} sn)", flush=True)
    if s.ok:
        lotm.atomik_yaz(klasor / "sohbet.md", s.metin.strip() + "\n")
    cikti_kurtar(klasor, oturum, no)
    if not s.ok or not cikti.exists():
        print(f"HATA: sablon yazilmadi ({s.hata or cikti.name + ' yok'})")
        print(f"Oturuma bakmak icin: cd {KOK} && claude --resume {oturum}")
        return 1
    if not cikti_zh.is_file():
        print(f"HATA: Çince anahtar dosyası eksik: {cikti_zh}")
        return 1
    if a.deneme:
        return _deneme_denetle(no, klasor)
    return _yerine_koy_ve_denetle(no, klasor, oturum, kurulu)


def _uret_dosyasiz(a: argparse.Namespace, klasor: Path, istem: str, motor: str, kurulu: dict) -> int:
    """antigravity / codex: dosya yazmaz; cikti cevapta isaretli gelir."""
    no, model = a.no, a.model
    agy = motor == "antigravity"
    (klasor / "oturum.txt").unlink(missing_ok=True)
    print(f"sablon: {motor} ({model}) ... uzun surebilir", flush=True)
    t0 = time.monotonic()
    izinler = agy_izinleri(klasor) if agy else []
    ayarlar = {"permissions": {"allow": izinler}} if izinler else None
    if izinler:
        print("  agy izinleri (yalniz bu oturum): " + ", ".join(izinler), flush=True)
    # codex git deposu olmayan klasorde (KOK) calismaz; salt okunur kum havuzu her yeri okur.
    s = M.calistir(istem, motor, sure=a.sure, cwd=KOK if agy else BETIKLER, gecici=klasor / ".sablon",
                   agy_dosya_okur=agy, agy_ayarlar=ayarlar, motor_model=model)
    gecen = int(time.monotonic() - t0)
    print(f"sablon: bitti ({gecen // 60} dk {gecen % 60} sn)", flush=True)
    if not s.ok:
        print(f"HATA: sablon yazilmadi ({s.hata})")
        return 1
    lotm.atomik_yaz(klasor / "cevap_ham.md", s.metin)
    parcalar = cevabi_ayir(s.metin, no)
    for ad, govde in parcalar.items():
        lotm.atomik_yaz(klasor / ad, govde)
    lotm.atomik_yaz(klasor / "motor.txt", f"{motor} {model} {gecen} sn\n")
    eksik = {f"Ch_{no}.md", f"Ch_{no}_zh.tsv"} - parcalar.keys()
    if eksik:
        print(f"HATA: cevapta eksik dosya: {', '.join(sorted(eksik))}; ham cevap: {klasor / 'cevap_ham.md'}")
        return 1
    if a.deneme:
        return _deneme_denetle(no, klasor)
    return _yerine_koy_ve_denetle(no, klasor, "", kurulu)


def _arguman_cozumle(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Bolum acilis sablonu (Tools/Prompts kilavuzlari).")
    ap.add_argument("no", type=int)
    ap.add_argument(
        "eylem", nargs="?", choices=["devam", "oneriler", "incele"],
        help="devam: oturumu sohbet olarak ac (claude --resume); oneriler: sohbet.md -> "
             "oneriler.md; incele: oneriler.md'yi inceleme sayfasinda ac",
    )
    ap.add_argument("--kuru", action="store_true",
                    help="şablon girdilerini hazırla veya --kararlar ile dosya farklarını önizle")
    ap.add_argument("--manuel", action="store_true",
                    help="web sohbeti icin girdileri Reports/sablon/Ch_N-manuel/'e yaz")
    ap.add_argument("--uzerine-yaz", action="store_true", help="var olan Tools/Schemas/Ch_N.md'yi yedekleyip degistir")
    ap.add_argument(
        "--kararlar", action="store_true",
        help="oneriler.md'de kabul edilenleri uygula (words.md; Echo_Notes sonra N --kararlar'dan sonra)",
    )
    ap.add_argument("--yeniden", action="store_true", help="oneriler: değişmeyen kararları koruyarak yeniden kur")
    ap.add_argument(
        "--kopyala", action="store_true",
        help="model yok: Reports/sablon/Ch_N/'deki sablonu (sohbette duzeltilmis) Tools/Schemas'a koy, denetle",
    )
    ap.add_argument(
        "--model", default=None,
        help="claude: varsayilan opus[1m] (LOTM_SABLON_MODEL), girdiler ~150k jeton; "
             "antigravity: agy models listesindeki ad; codex: gpt-6.3-astra (LOTM_SABLON_CODEX_MODEL)",
    )
    ap.add_argument("--motor", default=None, choices=list(M.MOTORLAR),
                    help="varsayilan: on ayar (./calistir.sh motor) ya da antigravity; LOTM_MOTOR_SABLON")
    ap.add_argument("--deneme", action="store_true",
                    help="Reports/sablon/Ch_N-<motor>/'e yaz, denetle; Tools/Schemas'a dokunma")
    ap.add_argument("--tarot-tamam", action="store_true",
                    help="Tarot bolumu uyarisini sormadan Neon ile devam et")
    ap.add_argument("--sure", type=int, default=3600, help="saniye (varsayilan 3600)")
    a = ap.parse_args(argv)

    bayraklar = [ad for ad, var in (("--kararlar", a.kararlar), ("--kuru", a.kuru and not a.kararlar),
                                   ("--kopyala", a.kopyala), ("--manuel", a.manuel)) if var]
    if len(bayraklar) > 1:
        ap.error(f"birlikte kullanilamaz: {', '.join(bayraklar)}")
    if a.eylem and (bayraklar or a.uzerine_yaz):
        cakisan = bayraklar + (["--uzerine-yaz"] if a.uzerine_yaz else [])
        ap.error(f"'{a.eylem}' ile birlikte kullanilamaz: {', '.join(cakisan)}")
    if a.yeniden and a.eylem != "oneriler":
        ap.error("--yeniden yalniz 'oneriler' eylemiyle kullanilir")
    if a.kararlar and a.uzerine_yaz:
        ap.error("--kararlar ile --uzerine-yaz birlikte kullanilamaz")
    if a.manuel:
        if a.motor or a.model or a.deneme or a.uzerine_yaz:
            ap.error("--manuel ile --motor, --model, --deneme veya --uzerine-yaz birlikte kullanilamaz")
        return a
    if (a.motor or a.deneme) and (a.eylem or a.kararlar or a.kopyala):
        ap.error("--motor / --deneme yalniz sablon uretirken kullanilir")
    a.motor = M.motor_sec("sablon", {"sablon": a.motor})
    a.model = a.model or M.sablon_modeli(a.motor)
    return a


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and P.ARALIK.fullmatch(argv[0]):
        return P.main(argv)
    a = _arguman_cozumle(argv)
    no = a.no
    if a.manuel:
        klasor = RAPOR / f"Ch_{no}-manuel"
        _, kod = _hazirla_ve_istem(no, klasor, manuel=True)
        if kod == 0:
            print(f"Web sohbeti girdileri: {klasor}")
            print("ekler/ içindeki dosyaları ekleyin, istem.md'yi mesaja yapıştırın.")
        return kod
    klasor = RAPOR / (f"Ch_{no}-{a.motor}" if a.deneme else f"Ch_{no}")

    if a.eylem == "devam":
        return _eylem_devam(no, klasor)
    if a.eylem == "oneriler":
        return _eylem_oneriler(no, klasor, a.yeniden)
    if a.eylem == "incele":
        return _eylem_incele(no, klasor)
    if a.kararlar:
        import sablon_oneri as O
        return O.kararlar(no, klasor, kuru=a.kuru)
    if a.kopyala:
        return _eylem_kopyala(no, klasor)
    return _eylem_uret(a, klasor)


if __name__ == "__main__":
    sys.exit(main())
