"""Tanıtım fikirleri, kullanıcı onayı ve yerel yapım."""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

import yaml

import lotm
import motorlar
from post_generator.tanitim import medya
from post_generator.tanitim import uret as T

RAPOR = Path(os.environ.get("LOTM_TANITIM_RAPOR") or T.BETIKLER / "Reports").resolve()
FIKIRLER = RAPOR / "tanitim-fikirleri"
CIKTILAR = RAPOR / "tanitim"
EFOR = {"dusuk": "düşük", "orta": "orta", "yuksek": "yüksek"}
SABLONLAR = {"siraze": T.DIZIN / "ornek/siraze.html"}
KOD_BLOGU = re.compile(r"```([a-zA-Z0-9_-]*)[ \t]*\n(.*?)\n```", re.S)


def eforlar(deger):
    if deger == "karisik":
        return tuple(EFOR)
    secim = tuple(dict.fromkeys(s.strip() for s in deger.split(",")))
    if any(s not in EFOR for s in secim):
        raise argparse.ArgumentTypeError("dusuk, orta, yuksek, virgüllü liste veya karisik")
    return secim


def motor_sec(alt):
    grup = alt.add_argument_group("Model ayarları")
    grup.add_argument(
        "--motor", choices=motorlar.MOTORLAR,
        help="Kullanılacak model motoru (varsayılan: LOTM_MOTOR_TANITIM_* veya claude)",
    )
    grup.add_argument(
        "--model", metavar="MODEL",
        help="Yalnız seçilen motora uygulanacak model adı (motor düşüşünde sıfırlanır)",
    )
    grup.add_argument(
        "--sure", type=int, default=1800, metavar="SN",
        help="Model oturumu zaman aşımı, saniye (varsayılan: 1800)",
    )


def kod_blogu_ayikla(metin, tercih=("yaml", "yml", "json")):
    """Önsöz/sonsöz veya büyük harfli çit etiketlerine toleranslı blok ayıklama."""
    ham = metin.strip()
    tam = re.fullmatch(r"```[a-zA-Z0-9_-]*[ \t]*\n(.*)\n```", ham, re.S)
    if tam:
        return tam[1].strip()
    bloklar = [(e[1].lower(), e[2].strip()) for e in KOD_BLOGU.finditer(ham) if e[2].strip()]
    if not bloklar:
        return ham
    for etiket in tercih:
        eslesen = [icerik for ad, icerik in bloklar if ad == etiket]
        if eslesen:
            return max(eslesen, key=len)
    return max((icerik for _, icerik in bloklar), key=len)


# 7 Ara: özel yapımda Claude'un python3 komutları işletim sistemi düzeyinde
# sahne/ klasörüne hapsedilir. Korumalı alan kurulamazsa Claude çalışmaz
# (failIfUnavailable), komutlar korumasız yeniden denenmez.
CLAUDE_KORUMALI_ALAN = {"sandbox": {
    "enabled": True,
    "allowUnsandboxedCommands": False,
    "failIfUnavailable": True,
}}
# Depo izinde yürünmeyen klasör adları (önbellek, derleme, git iç yapısı).
IZ_DISI_ADLAR = {".git", "__pycache__", ".pytest_cache", "node_modules", ".jekyll-cache",
                 "_site", ".sass-cache"}


def claude_korumali_alan_denetle():
    """Linux'ta Claude Code korumalı alanı bubblewrap ve socat ister."""
    if not sys.platform.startswith("linux"):
        return
    eksik = [k for k in ("bwrap", "socat") if not shutil.which(k)]
    if eksik:
        raise ValueError(
            "Claude ile özel yapım korumalı alan gerektirir; eksik: " + ", ".join(eksik)
            + ". Kurmak için: sudo apt-get install bubblewrap socat (ya da --motor codex)."
        )


def depo_izi(*haric):
    """Depo dosyalarının {göreli yol: (mtime_ns, boyut)} izi.

    yedek/ ve Scripts/Reports/ (handoff/ dışında) başka işlerin çıktısıdır, izlenmez."""
    kok = lotm.KOK.resolve()
    atla = {kok / "yedek", *(Path(h).resolve() for h in haric)}
    raporlar = kok / "Scripts/Reports"
    iz = {}
    for yer, klasorler, dosyalar in os.walk(kok):
        yer = Path(yer)
        klasorler[:] = [
            k for k in klasorler
            if k not in IZ_DISI_ADLAR and yer / k not in atla
            and not (yer == raporlar and k != "handoff")
        ]
        if yer == raporlar:
            continue
        for ad in dosyalar:
            yol = yer / ad
            try:
                st = yol.lstat()
            except OSError:
                continue
            iz[str(yol.relative_to(kok))] = (st.st_mtime_ns, st.st_size)
    return iz


def iz_farki(once, sonra):
    return sorted(k for k in once.keys() | sonra.keys() if once.get(k) != sonra.get(k))


def _motor_secenekleri(motor, dizin, *, staging=None):
    if staging is not None:
        staging_coz = staging.resolve()
        dizin_coz = dizin.resolve()
        if motor == "claude":
            claude_korumali_alan_denetle()
            izin_yolu = f"//{str(staging_coz).lstrip('/')}/**"
            return dict(
                # cwd sahne/: Claude Code korumalı alanı kabuk komutlarına (python3)
                # yalnız çalışma klasörüne ve geçici klasöre yazma izni verir.
                cwd=staging_coz,
                araclar=[
                    "Read", "Glob", "Grep",
                    f"Write({izin_yolu})", f"Edit({izin_yolu})",
                    "Bash(python3:*)",
                ],
                ek_argumanlar=[
                    "--tools", "Read,Glob,Grep,Write,Edit,Bash",
                    "--settings", json.dumps(CLAUDE_KORUMALI_ALAN),
                ],
            )
        if motor == "codex":
            return dict(cwd=staging_coz, codex_sandbox="workspace-write")
        return dict(
            cwd=staging_coz,
            agy_dosya_okur=True,
            agy_yazma_dizini=staging_coz,
            agy_ayarlar={"permissions": {"allow": [
                f"read_file({lotm.KOK.resolve()})",
                f"read_file({dizin_coz})",
                f"read_file({staging_coz})",
                f"write_file({staging_coz})",
                f"edit_file({staging_coz})",
                "command(python3)",
                "command(python)",
                "command(ffmpeg)",
                "command(ffprobe)",
                "command(ls)",
                "command(cat)",
                "command(head)",
                "command(tail)",
                "command(wc)",
                "command(stat)",
                "command(file)",
                "command(pwd)",
                "command(rg)",
                "command(grep)",
            ]}},
        )
    if motor == "claude":
        return dict(cwd=lotm.KOK, araclar=["Read", "Glob", "Grep"], ek_argumanlar=["--tools", "Read,Glob,Grep"])
    if motor == "antigravity":
        return dict(
            cwd=lotm.KOK,
            agy_dosya_okur=True,
            agy_ayarlar={"permissions": {"allow": [
                f"read_file({lotm.KOK.resolve()})", f"read_file({dizin.resolve()})", "command(rg)",
            ]}},
        )
    return dict(cwd=lotm.KOK)


def model_cevabi(istem, a, dizin, adim, *, staging=None, ayikla=True):
    dizin.mkdir(parents=True, exist_ok=True)
    (dizin / "istem.md").write_text(istem, encoding="utf-8")
    motor = motorlar.motor_sec(adim, {adim: a.motor})
    model = a.model
    if a.motor and motor != a.motor and model:
        print(f"  UYARI: {a.motor} bulunamadı, {motor} varsayılan modeliyle çalışıyor", flush=True)
        model = None

    denenen = []
    sonuc = None
    while True:
        denenen.append(motor)
        print(f"{adim}: {motor}", flush=True)
        secenek = _motor_secenekleri(motor, dizin, staging=staging)
        sonuc = motorlar.calistir(
            istem, motor, motor_model=model, sure=a.sure, gecici=dizin / ".motor", **secenek,
        )
        if sonuc.ok:
            break
        if sonuc.kota and not a.motor:
            yedek = next(
                (m for m in motorlar.MOTORLAR
                 if m not in denenen and m not in motorlar.KOTA_DOLU and motorlar._komut_var(m)),
                None,
            )
            if yedek is not None:
                print(f"  UYARI: {motor} kotası doldu, {yedek} varsayılan modeliyle deneniyor", flush=True)
                motor = yedek
                model = None
                continue
        raise ValueError(f"{sonuc.motor}: {sonuc.hata}. İstem: {dizin / 'istem.md'}")

    (dizin / "cevap.md").write_text(sonuc.metin, encoding="utf-8")
    motorlar.motor_etiketi_yaz(dizin / "cevap.md", sonuc.motor)
    return kod_blogu_ayikla(sonuc.metin) if ayikla else sonuc.metin


def parti_dizinleri():
    return sorted(p for p in FIKIRLER.iterdir() if p.is_dir() and not p.name.startswith(".")) if FIKIRLER.is_dir() else []


def dosyalar(parti=None):
    partiler = [FIKIRLER / T.kimlik(parti)] if parti else parti_dizinleri()
    return [p for d in partiler for p in sorted((d / "fikirler").glob("*.yml"))]


def fikir_dosyasi(secim, parti=None):
    yol = Path(secim)
    if yol.is_file():
        return yol.resolve()
    eslesenler = [p for p in dosyalar(parti) if p.stem == T.kimlik(secim)]
    if len(eslesenler) != 1:
        raise ValueError(f"{secim} için tek bir fikir dosyası bulunmalı. --parti veya YAML yolu verin.")
    return eslesenler[0]


def fikir_girdisi(a):
    bolumler = list(dict.fromkeys(no for q in a.bolum for no in lotm.bolum_listesi(q)))
    for no in bolumler:
        if not (lotm.BOLUMLER_TR / f"{no:04}.md").is_file():
            raise ValueError(f"Türkçe bölüm dosyası bulunamadı: {no}")
    export = lotm.SITE / "entegrasyon/v1/bolumler.json"
    tarama = None
    if export.is_file():
        veri = json.loads(export.read_text(encoding="utf-8"))
        tarama = max((b["number"] for b in veri["chapters"]), default=None)
    secim = dict(
        bolumler=bolumler, terimler=a.terim, konular=a.konu, dizi=a.dizi,
        sayi=a.sayi, arastirma_eforu=a.arastirma_eforu, yapim_eforu=a.yapim_eforu,
        yerel_tarama_siniri=tarama,
    )
    prompt = lotm.KOK / "Tools/Prompts/lotm_tanitim_fikir.md"
    adlar = "\n".join(f"- {p.stem}" for p in dosyalar())
    return f"""{prompt.read_text(encoding='utf-8')}

## Bu çağrının kapsamı
{json.dumps(secim, indent=2, ensure_ascii=False)}
Bölüm, terim, konu veya dizi verildiyse bunları keşfin odağı yap. Dördü de boşsa depoda serbestçe keşfet.
Yerel tarama sınırı bir canlı yayım teyidi değildir.
Birden çok efor kodu verildiyse fikir sayısı elverdiğince kodlara dağıt.
Şu fikir kimlikleri zaten kullanılmıştır:
{adlar}

Dosya yazma. Cevabın yalnızca tam {a.sayi} fikir içeren bir YAML listesi olsun.
Her fikirde farklı ASCII kısa çizgili kimlik, iki efor alanı, baslik, fikir, bicim,
spoiler, ilgi ve kaynaklar bulunmalı. İsteğe bağlı yapım alanları gorsel_akis,
teknikler ve karusel kadraj profili için kadraj (ortak, instagram veya tiktok).
Bölüm kaydı: bolum ve birebir alinti. Sözlük kaydı: cince, terim,
alan (aciklama, cevirmen_notu, cevirmen_notu_ek veya Mertebe için isim), gerekirse
mertebe ve not eki için ek_baslik.
Fihrist kaydı: fihrist (Çince Yol anahtarı), yol, mertebe ve isteğe bağlı kabiliyet.
Düşük yapım eforlu bir alıntı için mevcut arka_plan kullan (ör. backgrounds_slide1/1.png).
Roselle'in Günlükleri için sablon: roselle kullan (hem karusel hem video; isteğe bağlı
rol: tepki ile Klein tepkisi ve ekran altında ust_baslik, ana_baslik, atif desteklenir).
Yeniden kullanılacak Şiraze sahnesi için sablon: siraze ve ekran altında giris,
sonuc ve atif gerekir. Kalıbın yalnız Şiraze hareketine uygun fikirlerde yeri var.
Kaynağı ya da alıntıyı tahmin etme. Her yeni kimlik ayrı bir fikir belirtir.
"""


def _mevcut_kararlar(dizin):
    """inceleme.md yeniden yazılırken kullanıcının ret/beklet/değiştir işaretlerini koru."""
    dosya = dizin / "inceleme.md"
    if not dosya.is_file():
        return {}
    bulunan = {}
    for blok in re.split(r"(?m)^### ", dosya.read_text(encoding="utf-8")):
        ad_m = re.search(r"\(fikirler/([^/)]+)\.yml\)", blok)
        karar_m = re.search(r"(?m)^\*\*Karar\*\*\s*[—-]\s*(.+)$", blok)
        if ad_m and karar_m:
            bulunan[ad_m[1]] = karar_m[1].strip()
    return bulunan


def parti_yaz(dizin, fikirler, reddedilenler=(), *, eski_kararlar=None, uzerine_yaz=False):
    eski_kararlar = eski_kararlar or {}
    satirlar = [
        "# Tanıtım fikirleri", "",
        "Karar satırına değiştir, ret veya beklet yazılabilir. Kabul için açıkça onayla komutunu kullanın.", "",
    ]
    if fikirler:
        for alan, etiket in (("arastirma_eforu", "Araştırma"), ("yapim_eforu", "Yapım")):
            adet = [f"{etiket_adi} {sum(f.get(alan) == kod for f, _ in fikirler)}" for kod, etiket_adi in EFOR.items()]
            satirlar.append(f"**{etiket} eforu** — {', '.join(adet)}")
        satirlar.append("")
    if reddedilenler:
        satirlar.extend([
            f"**Doğrulama özeti** — {len(fikirler)} geçerli, {len(reddedilenler)} reddedilen aday ([reddedilenler.yml](reddedilenler.yml)).",
            "",
        ])

    hedef_klasor = dizin / "fikirler"
    if uzerine_yaz and hedef_klasor.exists():
        shutil.rmtree(hedef_klasor)
    if fikirler:
        with T.yeni_klasor(hedef_klasor) as hedef:
            for i, (fikir, kaynaklar) in enumerate(fikirler, 1):
                ad = fikir["kimlik"]
                (hedef / f"{ad}.yml").write_text(
                    yaml.safe_dump(fikir, allow_unicode=True, sort_keys=False), encoding="utf-8",
                )
                satirlar.extend([
                    f"### {i:02}. {fikir['baslik']}", "",
                    f"[Düzenlenebilir öneri](fikirler/{ad}.yml) · Okuma sınırı **{fikir['spoiler']}**",
                    f"{fikir['bicim']} · {fikir.get('dizi', 'Tekil fikir')}", "",
                    f"Araştırma **{EFOR[fikir['arastirma_eforu']]}** · Yapım **{EFOR[fikir['yapim_eforu']]}**", "",
                    fikir["fikir"], "",
                ])
                for alan, etiket in (("gorsel_akis", "Görsel akış"), ("teknikler", "Teknik"),
                                      ("ilgi", "Neden ilginç"), ("editoryal_not", "Editoryal not")):
                    if fikir.get(alan):
                        satirlar.extend([f"**{etiket}** — {fikir[alan]}", ""])
                for ilk, kaynak in zip(fikir["kaynaklar"], kaynaklar, strict=True):
                    yol = lotm.KOK / kaynak["dosya"]
                    link = os.path.relpath(yol, dizin)
                    etiket = f"Bölüm {ilk['bolum']}" if "bolum" in ilk else ilk.get("terim", ilk.get("yol"))
                    if "mertebe" in ilk:
                        etiket += f" · Mertebe {ilk['mertebe']}"
                    if "satir" in kaynak:
                        etiket += f", satır {kaynak['satir']}"
                        link += f"#L{kaynak['satir']}"
                    satirlar.append(f"- [{etiket}]({link})")
                karar_metni = eski_kararlar.get(ad, "Bekliyor")
                satirlar.extend(["", f"**Karar** — {karar_metni}", ""])

    red_yol = dizin / "reddedilenler.yml"
    if reddedilenler:
        red_yol.write_text(
            yaml.safe_dump(list(reddedilenler), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        satirlar.extend(["## Doğrulamadan geçmeyen adaylar", ""])
        for i, kayit in enumerate(reddedilenler, 1):
            aday = kayit.get("aday")
            ad = aday.get("kimlik") if isinstance(aday, dict) else None
            baslik = aday.get("baslik") if isinstance(aday, dict) else None
            etiket = ad or baslik or f"Aday {i}"
            satirlar.append(f"- **{etiket}:** {kayit['hata']}")
        satirlar.append("")
    elif red_yol.exists():
        red_yol.unlink()

    (dizin / "inceleme.md").write_text("\n".join(satirlar), encoding="utf-8")


def _aday_ayikla(ham_veri):
    """cevap.md (YAML listesi) veya reddedilenler.yml ({hata, aday} listesi) okur."""
    if not isinstance(ham_veri, list):
        raise ValueError("Fikir listesi içeren geçerli bir YAML dizisi gerekli.")
    adaylar = []
    for oge in ham_veri:
        if isinstance(oge, dict) and set(oge.keys()) == {"hata", "aday"} and isinstance(oge["aday"], dict):
            adaylar.append(oge["aday"])
        else:
            adaylar.append(oge)
    return adaylar


def _mevcut_fikirler(dizin):
    klasor = dizin / "fikirler"
    if not klasor.is_dir():
        return []
    return [lotm.yaml_yukle(p.read_text(encoding="utf-8")) for p in sorted(klasor.glob("*.yml"))]


def cevap_isle(dizin, ham_metin, *, a=None, uzerine_yaz=False, mevcutlari_koru=False):
    eski_kararlar = _mevcut_kararlar(dizin) if uzerine_yaz else {}
    ayrilan = {
        p.stem for p in dosyalar()
        if not (uzerine_yaz and p.parent.parent.resolve() == dizin.resolve())
    } | {p.name for p in CIKTILAR.glob("*/")}

    yeni_adaylar = _aday_ayikla(lotm.yaml_yukle(kod_blogu_ayikla(ham_metin)))
    if mevcutlari_koru:
        yeni_kimlikler = {
            o.get("kimlik") for o in yeni_adaylar if isinstance(o, dict) and o.get("kimlik")
        }
        mevcutlar = [
            m for m in _mevcut_fikirler(dizin)
            if isinstance(m, dict) and m.get("kimlik") not in yeni_kimlikler
        ]
        cevap = mevcutlar + yeni_adaylar
    else:
        cevap = yeni_adaylar
    if a is not None and len(cevap) != a.sayi:
        print(f"Uyarı: {a.sayi} fikir istendi, model {len(cevap)} aday döndürdü.", file=sys.stderr)

    fikirler = []
    reddedilenler = []
    for oge in cevap:
        try:
            if not isinstance(oge, dict):
                raise ValueError("Aday bir YAML nesnesi olmalı")
            fikir = dict(oge)
            kaynak = T.denetle(fikir, taslak=True)
            if fikir["kimlik"] in ayrilan:
                raise ValueError(f"Fikir kimliği kullanılıyor: {fikir['kimlik']}")
            T.yazi(fikir, "ilgi")
            for alan in ("arastirma_eforu", "yapim_eforu"):
                izinli = (getattr(a, alan, None) if a is not None else None) or EFOR
                if fikir.get(alan) not in izinli:
                    raise ValueError(f"{fikir['kimlik']}: {alan} istenen kapsamda değil")
            if a is not None and a.dizi and fikir.setdefault("dizi", a.dizi) != a.dizi:
                raise ValueError(f"Yanlış seri: {fikir['dizi']}")
            ayrilan.add(fikir["kimlik"])
            fikirler.append((fikir, kaynak))
        except (ValueError, TypeError, KeyError, AttributeError, FileNotFoundError) as exc:
            reddedilenler.append({"hata": str(exc), "aday": oge})

    parti_yaz(dizin, fikirler, reddedilenler, eski_kararlar=eski_kararlar, uzerine_yaz=uzerine_yaz)
    if reddedilenler:
        print(
            f"Doğrulama: {len(fikirler)} geçerli, {len(reddedilenler)} reddedilen ({dizin / 'reddedilenler.yml'})",
            file=sys.stderr,
        )
    if not fikirler:
        raise ValueError(
            f"Hiçbir aday doğrulamadan geçmedi. Ayrıntılar: {dizin / 'reddedilenler.yml'} "
            f"(düzeltip --yeniden-oku ile tekrar işleyin)"
        )
    return fikirler, reddedilenler


def _yeniden_okuma_kaynagi(hedef):
    yol = Path(hedef)
    if yol.is_file():
        return yol.parent if yol.parent.parent == FIKIRLER else None, yol.resolve()
    dizin = yol if yol.is_dir() else FIKIRLER / T.kimlik(hedef)
    if dizin.is_dir():
        for ad in ("cevap.md", "reddedilenler.yml"):
            aday = dizin / ad
            if aday.is_file():
                return dizin.resolve(), aday.resolve()
    raise FileNotFoundError(f"Yeniden okunacak parti veya cevap dosyası bulunamadı: {hedef}")


def fikir_uret(a):
    if a.yeniden_oku:
        kaynak_dizin, kaynak_dosya = _yeniden_okuma_kaynagi(a.yeniden_oku)
        if a.ad:
            dizin = FIKIRLER / a.ad
            dizin.mkdir(parents=True, exist_ok=True)
            uzerine_yaz = (dizin / "fikirler").exists()
        elif kaynak_dizin is not None:
            dizin = kaynak_dizin
            uzerine_yaz = True
        else:
            dizin = FIKIRLER / datetime.now().strftime("%Y-%m-%d-%H%M%S")
            dizin.mkdir(parents=True, exist_ok=False)
            uzerine_yaz = False
        ham = kaynak_dosya.read_text(encoding="utf-8")
        if kaynak_dosya.resolve() != (dizin / "cevap.md").resolve() and not (dizin / "cevap.md").exists():
            (dizin / "cevap.md").write_text(ham, encoding="utf-8")
        mevcutlari_koru = (
            uzerine_yaz
            and kaynak_dosya.name == "reddedilenler.yml"
            and (dizin / "fikirler").is_dir()
        )
        cevap_isle(dizin, ham, a=None, uzerine_yaz=uzerine_yaz, mevcutlari_koru=mevcutlari_koru)
        print(dizin / "inceleme.md")
        return

    if a.sayi < 1:
        raise ValueError("Fikir sayısı pozitif olmalı")
    istem = fikir_girdisi(a)
    ad = a.ad or datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dizin = FIKIRLER / ad
    dizin.mkdir(parents=True, exist_ok=False)
    if a.kuru:
        (dizin / "istem.md").write_text(istem, encoding="utf-8")
        print(dizin / "istem.md")
        return
    cevap_metni = model_cevabi(istem, a, dizin, "tanitim_fikir", ayikla=False)
    cevap_isle(dizin, cevap_metni, a=a, uzerine_yaz=False)
    print(dizin / "inceleme.md")


def karar(oner):
    if (CIKTILAR / oner.stem / "onay.json").is_file():
        return "kabul"
    dosya = oner.parent.parent / "inceleme.md"
    if not dosya.is_file():
        return "bekliyor"
    for blok in re.split(r"(?m)^### ", dosya.read_text(encoding="utf-8")):
        if f"(fikirler/{oner.name})" in blok:
            eslesme = re.search(r"(?m)^\*\*Karar\*\*\s*[—-]\s*(\S+)", blok)
            if eslesme and eslesme[1].lower().rstrip(".") in ("ret", "beklet", "değiştir"):
                return eslesme[1].lower().rstrip(".")
    return "bekliyor"


def incele(a):
    if a.kimlik:
        p = fikir_dosyasi(a.kimlik, a.parti)
        print(p.read_text(encoding="utf-8").rstrip())
        print(p)
        return
    bekleyenler = [(p, durum) for p in dosyalar(a.parti) if (durum := karar(p)) in ("bekliyor", "değiştir")]
    for p, durum in bekleyenler:
        fikir = lotm.yaml_yukle(p.read_text(encoding="utf-8"))
        print(f"{p.stem} · {durum} · {fikir['baslik']} · {fikir['spoiler']} · {p}")
    for p in sorted({p.parent.parent / "inceleme.md" for p, _ in bekleyenler}):
        if p.is_file():
            print(p)
    if not bekleyenler:
        print("İnceleme bekleyen fikir yok.")


def onayla(a):
    secimler = {}
    for s in a.kimlikler:
        p = fikir_dosyasi(s, a.parti)
        fikir = lotm.yaml_yukle(p.read_text(encoding="utf-8"))
        kaynaklar = T.denetle(fikir, a.son_yayim)
        ad = fikir["kimlik"]
        if ad in secimler or (CIKTILAR / ad).exists():
            raise ValueError(f"Fikir zaten seçilmiş veya onaylanmış: {ad}. Düzenleme için yeni kimlik kullanın.")
        secimler[ad] = (fikir, kaynaklar)
    for fikir, kaynaklar in secimler.values():
        print(T.onay_yaz(CIKTILAR, fikir, kaynaklar, a.son_yayim))


def sahne_secimleri(a):
    secimler = {}
    for deger in a.sahne:
        if "=" in deger:
            ad, yol = deger.split("=", 1)
        elif len(a.kimlikler) == 1:
            ad, yol = a.kimlikler[0], deger
        else:
            raise ValueError("Toplu yapımda --sahne KİMLİK=YOL kullanın")
        p = Path(yol).resolve()
        if ad not in a.kimlikler or ad in secimler or not p.exists():
            raise ValueError(f"Geçersiz sahne seçimi: {deger}")
        secimler[ad] = p
    return secimler


def _sahne_giris_sayfalari(staging, bicim):
    if bicim == "video":
        yol = staging / "video.html"
        return [yol] if yol.is_file() else []
    return sorted(staging.glob("slayt-*.html"))


def _yapim_istemi(onay, staging, profil):
    bicim = onay["fikir"]["bicim"]
    profil_adi, kadraj = medya.kadraj_sec(bicim, profil)
    w, h = kadraj["boyut"]
    x1, y1, x2, y2 = medya.guvenli_alan(bicim, profil_adi)
    mx1, mx2 = medya.optik_merkez_bandi(bicim, profil_adi)
    kilavuz = (lotm.KOK / "Tools/Prompts/lotm_tanitim_yapim.md").read_text(encoding="utf-8")
    return f"""{kilavuz}

## Bu yapımın bağlamı

- **Çalışma (staging) klasörü:** `{staging.resolve()}`
- **Biçim ve kadraj profili:** `{bicim}` · `{profil_adi}` (`{w} × {h}` px)
- **Güvenli içerik alanı:** `x = {x1}–{x2}`, `y = {y1}–{y2}` px
- **Optik yatay merkez bandı (`--merkez-yan`):** `x = {mx1}–{mx2}` px (tuval orta ekseni `x = {w // 2}`)
- **Referans `kadraj.css`:** `{staging.parent.resolve() / 'kadraj.css'}` (aynı dosya nihai pakete otomatik yazılır; `sahne/` klasörüne `kadraj.css` kopyalama, HTML'den `href="kadraj.css"` ile bağla)

### Onaylı fikir ve doğrulanmış kaynaklar (`onay.json`)

```json
{json.dumps(onay, ensure_ascii=False, indent=2)}
```

Bütün sahne dosyalarını (`{'video.html' if bicim == 'video' else 'slayt-01.html, slayt-02.html, ...'}` ve varsa ortak CSS/JS, görsel, `ses.wav`, `paylasim.json`) doğrudan `{staging.resolve()}` içine yaz.
"""


def ozel_sahne(a, onay, dizin, *, profil=None):
    bicim = onay["fikir"]["bicim"]
    hedef = dizin / "sahne"
    istem = _yapim_istemi(onay, hedef, profil)
    istem_ozeti = hashlib.sha256(istem.encode("utf-8")).hexdigest()
    # yapim.json yalnız model oturumu ve sahne denetimi bittikten sonra yazılır.
    # İşaretsiz bir sahne/ yarım kalmış (zaman aşımı, hata, depo ihlali) demektir.
    isaret = dizin / "yapim.json"
    if hedef.is_dir() and any(hedef.iterdir()):
        kayit = json.loads(isaret.read_text(encoding="utf-8")) if isaret.is_file() else None
        if kayit is not None:
            if kayit.get("istem_sha256") == istem_ozeti and _sahne_giris_sayfalari(hedef, bicim):
                return hedef
            raise ValueError(f"Kayıtlı sahnenin girdisi değişti: {hedef}. Yeni sürüm seçin.")
        yarim = dizin / f"sahne.yarim-{datetime.now():%Y%m%d-%H%M%S}"
        hedef.rename(yarim)
        print(f"  UYARI: önceki yapım tamamlanmamış, yarım sahne {yarim} klasörüne alındı; "
              "yapım yeniden çalışıyor", flush=True)

    dizin.mkdir(parents=True, exist_ok=True)
    hedef.mkdir(parents=True, exist_ok=True)
    T.json_yaz(dizin / "onay.json", onay)
    (dizin / "kadraj.css").write_text(medya.kadraj_css_metni(bicim, profil), encoding="utf-8")

    once = depo_izi(dizin, CIKTILAR)
    try:
        metin = model_cevabi(istem, a, dizin, "tanitim_yapim", staging=hedef, ayikla=False)
    finally:
        degisen = iz_farki(once, depo_izi(dizin, CIKTILAR))
        if degisen:
            liste = "\n".join(f"    {k}" for k in degisen[:20])
            if len(degisen) > 20:
                liste += f"\n    … {len(degisen) - 20} dosya daha"
            raise ValueError(
                f"Yapım sırasında sahne/ dışındaki {len(degisen)} depo dosyası değişti:\n{liste}\n"
                "  Sahne tamamlanmış sayılmadı. Değişiklikleri git ile denetle. Değişikliği "
                "başka bir iş yaptıysa sahneyi gözden geçirip --sahne KİMLİK=YOL ile kullanabilirsin: "
                f"{hedef}"
            )
    # Ajan referans kadraj.css'yi sahneye kopyaladıysa (aynı içerikse) pakete çakışmaması için temizle.
    sahne_kadraj = hedef / "kadraj.css"
    if sahne_kadraj.is_file() and sahne_kadraj.read_text(encoding="utf-8") == (dizin / "kadraj.css").read_text(encoding="utf-8"):
        sahne_kadraj.unlink()

    sayfalar = _sahne_giris_sayfalari(hedef, bicim)
    if not sayfalar:
        # Geriye dönük uyumluluk: dosya yazamayan basit metin yanıtından HTML listesi ayıkla.
        try:
            ham = json.loads(kod_blogu_ayikla(metin, tercih=("json",)))
        except ValueError as exc:
            raise ValueError(
                f"Sahne dosyaları {hedef} içine yazılmadı ve cevap geçerli HTML listesi değil. "
                f"Ham cevap: {dizin / 'cevap.md'}"
            ) from exc
        if (not isinstance(ham, list) or not ham or (bicim == "video" and len(ham) != 1)
                or not all(isinstance(x, str) and re.search(r"<main(?:\s|>)", x, re.I) for x in ham)):
            raise ValueError(f"Geçerli HTML sahnesi bekleniyor. Ham cevap: {dizin / 'cevap.md'}")
        for i, sayfa in enumerate(ham, 1):
            ad = "video.html" if bicim == "video" else f"slayt-{i:02}.html"
            (hedef / ad).write_text(sayfa, encoding="utf-8")
        sayfalar = _sahne_giris_sayfalari(hedef, bicim)

    if any(not re.search(r"<main(?:\s|>)", s.read_text(encoding="utf-8"), re.I) for s in sayfalar):
        raise ValueError(f"Her sahne sayfasında <main> öğesi bulunmalı: {hedef}")
    T.json_yaz(isaret, {"istem_sha256": istem_ozeti, "tamamlandi": datetime.now().isoformat(timespec="seconds")})
    return hedef


def uret(a):
    sahneler = sahne_secimleri(a)
    bekleyenler = []
    for ad in dict.fromkeys(a.kimlikler):
        kok = CIKTILAR / T.kimlik(ad)
        onay_yolu = kok / "onay.json"
        if not onay_yolu.is_file():
            raise ValueError(f"{ad} için onay kaydı bulunamadı. Önce kullanıcı seçimiyle onayla komutunu çalıştırın.")
        onay = T.onay_oku(onay_yolu)
        if onay.get("deneme"):
            raise ValueError(f"Deneme kaydı olağan yapımda kullanılamaz: {ad}")
        if (kok / a.surum).exists():
            raise FileExistsError(kok / a.surum)
        fikir = onay["fikir"]
        profil, _ = medya.kadraj_sec(fikir["bicim"], a.kadraj or fikir.get("kadraj"))
        sahne = sahneler.get(ad)
        yerlesik_sablon = False
        if sahne is None and "sablon" in fikir:
            sablon = fikir["sablon"]
            if sablon == "roselle":
                yerlesik_sablon = True
            elif sablon in SABLONLAR and fikir["bicim"] == "video":
                sahne = SABLONLAR[sablon]
            else:
                raise ValueError(f"Geçersiz sahne kalıbı: {sablon}")
        alinti_karuseli = fikir["bicim"] == "karusel" and "arka_plan" in fikir
        model = sahne is None and not alinti_karuseli and not yerlesik_sablon
        bekleyenler.append((kok, onay_yolu, onay, sahne, model, profil))
    hata = 0
    for kok, onay_yolu, onay, sahne, model, profil in bekleyenler:
        print(f"{kok.name} · {'özel sahne oturumu' if model else 'yerel şablon / sahne'} ({profil})", flush=True)
        if a.kuru:
            continue
        try:
            if model:
                sahne = ozel_sahne(a, onay, kok / f"yapim-{a.surum}", profil=profil)
            argv = ["uret", str(onay_yolu), "--surum", a.surum, "--kadraj", profil, "--tarayici", a.tarayici]
            if sahne:
                argv.extend(["--sahne", str(sahne)])
            if a.yalniz_html:
                argv.append("--yalniz-html")
            if a.chromium:
                argv.extend(["--chromium", a.chromium])
            hata |= T.main(argv)
        except (OSError, ValueError) as exc:
            print(f"Hata: {exc}", file=sys.stderr)
            hata = 1
    return hata


def ciktilar(a):
    kokler = [CIKTILAR / T.kimlik(k) for k in a.kimlikler] if a.kimlikler else sorted(CIKTILAR.glob("*/"))
    for kok in kokler:
        dosya = kok / "onay.json"
        if not dosya.is_file():
            if a.kimlikler:
                raise FileNotFoundError(dosya)
            continue
        print(f"{kok.name} · {dosya}")
        for surum in sorted(kok.glob("*/onay.json")):
            d = surum.parent
            medya_dosyalari = sorted([*d.glob("slayt-*.png"), *d.glob("video.mp4")])
            print(f"  {d.name} · {'render' if medya_dosyalari else 'HTML'} · {d}")
            for p in medya_dosyalari:
                print(f"    {p}")
            for p in (d / "paylasim.md", d / "onizleme.html", d / "onizleme.jpg",
                      d / "video.html", d / "slayt-01.html", d / "kapanis.html"):
                if p.is_file():
                    print(f"    {p}")


def arsiv(a):
    print(FIKIRLER)
    for p in dosyalar(a.parti):
        print(f"{p.stem} · {karar(p)} · {p}")
    print(CIKTILAR)


def main(argv=None):
    bicim = argparse.RawDescriptionHelpFormatter
    p = argparse.ArgumentParser(
        prog="./calistir.sh tanitim",
        description="Esrarın Hükümdarı tanıtım hattı: kaynaklı fikir keşfi, kullanıcı onayı ve yerel yapım.",
        formatter_class=bicim,
        epilog="""İş akışı:
  1. fikir     Kaynaklı fikir partisi üret (veya --yeniden-oku ile kayıtlı cevabı işle)
  2. incele    Bekleyen fikirleri listele / YAML içeriğini oku
  3. onayla    Canlı sitede teyit edilen --son-yayim sınırı ile seçimleri dondur
  4. uret      Onaylı fikirleri yerelde HTML/PNG/MP4 ve paylasim.md olarak üret
  5. ciktilar  Onay kayıtlarını, sürümleri ve üretilen medya dosyalarını listele

Örnekler:
  ./calistir.sh tanitim fikir --bolum 1-70 --sayi 5 --yapim-eforu karisik
  ./calistir.sh tanitim incele
  ./calistir.sh tanitim onayla roselle-23-eylul --son-yayim 70
  ./calistir.sh tanitim uret roselle-23-eylul --surum v1 --kadraj instagram
  ./calistir.sh tanitim uret pazarin-iki-saati --surum v1 --motor antigravity

Ortam değişkenleri:
  LOTM_MOTOR_TANITIM_FIKIR / LOTM_MOTOR_TANITIM_YAPIM   Varsayılan motor seçimi
  LOTM_TANITIM_RAPOR                                     Alternatif rapor/arşiv kökü

Alt komut ayrıntıları için: ./calistir.sh tanitim <komut> --help""",
    )
    alt = p.add_subparsers(dest="komut", metavar="KOMUT", required=True)

    f = alt.add_parser(
        "fikir",
        help="Model oturumuyla kaynaklı fikir grubu hazırla",
        description="Depodaki bölüm, sözlük ve fihrist kaynaklarından doğrulanmış tanıtım fikirleri üretir.\n"
                    "Kapsam verilmezse depoda serbestçe keşfeder. Geçersiz tekil adaylar reddedilenler.yml\n"
                    "dosyasına ayrılır; geçerli öneriler korunur.",
        formatter_class=bicim,
        epilog="""Örnekler:
  ./calistir.sh tanitim fikir --sayi 5
  ./calistir.sh tanitim fikir --bolum 21 --dizi "Roselle'in Günlükleri" --yapim-eforu dusuk
  ./calistir.sh tanitim fikir --terim 'Seyirci' --konu 'gözlem' --arastirma-eforu orta
  ./calistir.sh tanitim fikir --yeniden-oku Reports/tanitim-fikirleri/PARTI/reddedilenler.yml""",
    )
    f.add_argument("--bolum", action="append", default=[], metavar="N|A-B|N,M",
                   help="Odaklanılacak bölüm, aralık veya virgüllü liste (tekrarlanabilir)")
    f.add_argument("--terim", action="append", default=[], metavar="TERİM",
                   help="Odaklanılacak sözlük/kavram terimi (tekrarlanabilir)")
    f.add_argument("--konu", action="append", default=[], metavar="KONU",
                   help="Odaklanılacak tema veya anlatı konusu (tekrarlanabilir)")
    f.add_argument("--dizi", metavar="DİZİ", help="Önerileri bu seri başlığı için geliştir")
    f.add_argument("--sayi", type=int, default=5, metavar="N", help="Üretilecek fikir adedi (varsayılan: 5)")
    f.add_argument("--arastirma-eforu", type=eforlar, metavar="EFOR",
                   help="Araştırma kapsamı: dusuk, orta, yuksek, virgüllü liste veya karisik")
    f.add_argument("--yapim-eforu", type=eforlar, metavar="EFOR",
                   help="Yapım kapsamı: dusuk, orta, yuksek, virgüllü liste veya karisik")
    f.add_argument("--ad", type=T.kimlik, metavar="AD",
                   help="Fikir partisi klasör adı (ASCII kısa çizgili; varsayılan: tarih-saat)")
    f.add_argument("--yeniden-oku", metavar="PARTİ|DOSYA",
                   help="Kayıtlı cevap.md veya düzeltilmiş reddedilenler.yml dosyasını model çağırmadan tekrar işle")
    f.add_argument("--kuru", action="store_true", help="Model çağırmadan yalnız istem.md dosyasını kaydet")
    motor_sec(f)

    i = alt.add_parser(
        "incele",
        help="Bekleyen önerileri veya bir fikir dosyasını göster",
        description="Karar bekleyen ya da 'değiştir' işaretli önerileri listeler; kimlik verilirse\n"
                    "ilgili YAML dosyasının tamamını ekrana yazar.",
        formatter_class=bicim,
    )
    i.add_argument("kimlik", nargs="?", metavar="KİMLİK",
                   help="İçeriği gösterilecek fikir kimliği veya YAML dosya yolu (boşsa bekleyenleri listeler)")
    i.add_argument("--parti", metavar="PARTİ", help="Aramayı belirli bir fikir partisiyle sınırla")

    k = alt.add_parser(
        "onayla",
        help="Kullanıcı tarafından seçilen fikirleri dondur",
        description="Seçilen fikirlerin alıntı, sözlük, fihrist ve yerel takvim kontrollerini canlı sitede\n"
                    "teyit edilen --son-yayim sınırına göre doğrular ve onay.json olarak dondurur.",
        formatter_class=bicim,
        epilog="""Örnek:
  ./calistir.sh tanitim onayla pazarin-iki-saati roselle-23-eylul --son-yayim 70""",
    )
    k.add_argument("kimlikler", nargs="+", metavar="KİMLİK|YAML",
                   help="Onaylanacak bir veya daha fazla fikir kimliği ya da YAML dosya yolu")
    k.add_argument("--parti", metavar="PARTİ", help="Kimlikleri belirli bir fikir partisinde ara")
    k.add_argument("--son-yayim", required=True, type=int, metavar="N",
                   help="Canlı sitede kesintisiz yayımda olduğu teyit edilen son bölüm numarası (zorunlu)")

    u = alt.add_parser(
        "uret",
        help="Seçilen onaylı fikirleri yerelde üret",
        description="Onaylı fikirleri kaynak izi yeniden doğrulanarak sürümlü çıktı klasörüne üretir.\n"
                    "Yerleşik kalıplar (arka_plan karuseli, sablon: roselle, sablon: siraze) model çağırmadan\n"
                    "yerelde hazırlanır; özel sahneler izole yapim-<surum>/sahne/ klasöründe üretilir.\n"
                    "Her sürümde onizleme.html, ortak kapanis.html ve paylasim.md birlikte yazılır.",
        formatter_class=bicim,
        epilog="""Örnekler:
  ./calistir.sh tanitim uret roselle-23-eylul --surum v1 --kadraj instagram
  ./calistir.sh tanitim uret pazarin-iki-saati --surum v1 --motor antigravity
  ./calistir.sh tanitim uret pazarin-iki-saati --surum v2 --sahne ./ozel-sahne
  ./calistir.sh tanitim uret roselle-23-eylul --kuru""",
    )
    u.add_argument("kimlikler", nargs="+", metavar="KİMLİK",
                   help="Üretilecek bir veya daha fazla onaylı fikir kimliği")
    u.add_argument("--surum", type=T.kimlik, default="v1", metavar="SÜRÜM",
                   help="Yeni çıktı sürüm klasörü adı (varsayılan: v1; mevcut sürüm üzerine yazılmaz)")
    u.add_argument("--sahne", action="append", default=[], metavar="[KİMLİK=]YOL",
                   help="Elden hazırlanmış sahne klasörü veya HTML dosyası (toplu yapımda KİMLİK=YOL)")
    u.add_argument("--kadraj", metavar="PROFİL",
                   help="Kadraj profili: karusel için ortak (varsayılan), instagram veya tiktok; video için ortak")
    u.add_argument("--tarayici", choices=medya.TARAYICILAR, default="auto",
                   help="Playwright tarayıcı motoru (varsayılan: auto)")
    u.add_argument("--chromium", metavar="YOL", help="Özel Chromium çalıştırılabilir dosya yolu")
    u.add_argument("--kuru", action="store_true",
                   help="Model çağırmadan ve dosya yazmadan yalnız üretim planını göster")
    u.add_argument("--yalniz-html", action="store_true",
                   help="Tarayıcı render'ını atla; HTML, önizleme ve paylasim.md paketini kur")
    motor_sec(u)

    c = alt.add_parser(
        "ciktilar",
        help="Onay kayıtlarını, sürümleri ve medyayı göster",
        description="Onaylı fikirlerin bütün sürümlerini, PNG/MP4 çıktılarını, paylasim.md ve\n"
                    "onizleme.html yollarını listeler.",
        formatter_class=bicim,
    )
    c.add_argument("kimlikler", nargs="*", metavar="KİMLİK",
                   help="Yalnız belirtilen fikir kimliklerini göster (boşsa tümünü listeler)")

    ar = alt.add_parser(
        "arsiv",
        help="Fikir arşivini ve karar durumlarını göster",
        description="Fikir partilerindeki tüm önerileri karar durumlarıyla (bekliyor, kabul, ret,\n"
                    "beklet, değiştir) ve arşiv dizin yollarıyla listeler.",
        formatter_class=bicim,
    )
    ar.add_argument("--parti", metavar="PARTİ", help="Yalnız belirtilen fikir partisini listele")
    args = p.parse_args(argv)
    try:
        islemler = {"fikir": fikir_uret, "incele": incele, "onayla": onayla,
                    "uret": uret, "ciktilar": ciktilar, "arsiv": arsiv}
        return islemler[args.komut](args) or 0
    except (OSError, ValueError, TypeError, AttributeError, KeyError, yaml.YAMLError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
