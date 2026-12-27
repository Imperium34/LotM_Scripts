#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
motorlar.py -- butun model cagrilari (claude / codex / antigravity) buradan gecer.

sonra.py (yurut), cevir.py, zincir_oku.py, ses_ayari.py bu modulu kullanir.
Yeni bir betikten:

    import motorlar as M
    motor = M.motor_sec("adim", {"adim": "codex"})   # LOTM_MOTOR_ADIM da olur
    s = M.calistir(metin, motor, model=None, sure=1800, cwd=klasor)
    if s.ok: ... s.metin ...       # s.motor: gercekte kosan motor (geri dusme sonrasi)

Motorlar:
    claude       'claude -p' (LOTM_CLAUDE); girdi stdin'den. Model/efor:
                 LOTM_MODEL (opus), LOTM_EFOR (high). araclar -> --allowedTools.
    codex        'codex exec --ephemeral' (LOTM_CODEX); stdin'den okur, son cevabi
                 --output-last-message dosyasina yazar, -s read-only.
                 LOTM_CODEX_EFOR (high), LOTM_CODEX_MODEL.
    antigravity  'agy' (LOTM_AGY); stdin okumaz, istem -p='...' bayragina yapisik.
                 Girdi 128 KB arguman sinirini asabildigi icin gecici dosyaya
                 yazilir, -p ona isaret eder, sonra silinir. Efor model adinda;
                 --effort yalniz LOTM_AGY_EFOR verilirse. LOTM_AGY_MODEL.
                 araclar claude bicimindedir, istenirse claude'a duser; agy'ye arac
                 izni agy_ayarlar ile verilir (sablon, sonra'nin triyaji).

Seviyeler: LOTM_SEVIYE (orta/yuksek; takma adlar mid/high) ya da adim basina
LOTM_SEVIYE_<ADIM> / VARSAYILAN_SEVIYE (MODELLER). LOTM_MODEL /
LOTM_CODEX_MODEL / LOTM_AGY_MODEL acikca verilmisse seviye secimini ezer.

On ayar: './calistir.sh motor claude|codex|antigravity' sablonu secilen motora verir,
oteki adimlari uc motora dagitir (ONAYARLAR); 'varsayilan' on ayarsiz duzene doner. Secim Tools/motor.json'dadir. Sira:
--motor -> LOTM_MOTOR_<ADIM> -> on ayar -> VARSAYILAN_MOTOR.

Kota: KOTA_DOLU bu surecte kotasi dolan motorlar (LOTM_KOTA_DOLU ile ebeveynden
gelir). Kotasi dolan motor bir daha cagrilmaz. Basilan 'HATA' / 'KOTA <motor>'
satirlarini sonra.py'nin paralel ebeveyni kosu.log'da arar: degistirmeyin.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent

# Model ve efor sabit, Claude Code'un o makinedeki varsayilani (/model) hatti
# degistirmesin. "opus" takma adi en yeni Opus'a cozulur. Bos dize = bayrak hic verilmez.
VARSAYILAN_MODEL = os.environ.get("LOTM_MODEL", "opus")
VARSAYILAN_EFOR = os.environ.get("LOTM_EFOR", "high")


def _komut_bol(ortam_adi: str, varsayilan: str) -> list:
    """Ortam degiskenini komut listesine boler; bos dize varsa varsayilana doner."""
    ham = os.environ.get(ortam_adi)
    return shlex.split(ham if ham and ham.strip() else varsayilan)


def claude_komutu(
    model: str | None,
    araclar: list | None = None,
    efor: str | None = None,
    *,
    adim: str | None = None,
) -> list:
    komut = _komut_bol("LOTM_CLAUDE", "claude -p --output-format text")
    model, varsayilan_efor = model_ve_efor("claude", model, adim=adim)
    efor = varsayilan_efor if efor is None else efor
    if model:
        komut += ["--model", model]
    if efor:
        komut += ["--effort", efor]
    if araclar:
        komut += ["--allowedTools", ",".join(araclar)]
    return komut


def claude_calistir(komut: list, girdi: str, sure: int, cwd: Path):
    """subprocess.run; CLI --effort'u tanimiyorsa (eski surum) bir kez onsuz dener."""
    p = subprocess.run(
        komut, input=girdi, capture_output=True, text=True, timeout=sure, cwd=cwd
    )
    if p.returncode != 0 and "--effort" in komut and "effort" in p.stderr.lower():
        print(
            "  UYARI: claude --effort'u tanimadi, efor bayragi olmadan yeniden deneniyor "
            "(Claude Code'u guncelleyin ya da LOTM_EFOR= ile kapatin)",
            flush=True,
        )
        i = komut.index("--effort")
        komut = komut[:i] + komut[i + 2 :]
        p = subprocess.run(
            komut, input=girdi, capture_output=True, text=True, timeout=sure, cwd=cwd
        )
    return p


# Gecis basina motor (3 Kas): LOTM_MOTOR_<ADIM>=codex ya da sonra --motor sadakat=codex.
MOTORLAR = ("claude", "codex", "antigravity")
MOTOR_KOMUTU = {
    "codex": ("LOTM_CODEX", "codex exec --ephemeral"),
    "antigravity": (
        "LOTM_AGY",
        "agy --output-format text --disable-slash-commands --mode plan",
    ),
}
# agy'de efor model adinda (gemini-4-neon-high, claude-opus-5-5-high...), bu yuzden
# --effort varsayilan olarak verilmez; LOTM_AGY_EFOR yalniz acikca istenirse eklenir.
AGY_EFOR = os.environ.get("LOTM_AGY_EFOR", "")
AGY_MODEL = os.environ.get(
    "LOTM_AGY_MODEL", ""
)  # bos: agy'nin varsayilani ('agy models')
CODEX_EFOR = os.environ.get("LOTM_CODEX_EFOR", "high")
CODEX_MODEL = os.environ.get("LOTM_CODEX_MODEL", "")  # bos: codex'in varsayilani

# Seviyeli model secimi (LOTM_SEVIYE / LOTM_SEVIYE_<ADIM>):
# orta (sonnet / gpt-6.2-sol / helium high), yuksek (opus / gpt-6.3-astra / neon high).
SEVIYELER = ("orta", "yuksek")
SEVIYE_TAKMA = {"mid": "orta", "high": "yuksek"}
MODELLER = {
    "claude": {
        "orta": "sonnet",
        "yuksek": "opus",
    },
    "codex": {
        "orta": "gpt-6.2-sol",
        "yuksek": "gpt-6.3-astra",
    },
    "antigravity": {
        "orta": "gemini-helium-high",
        "yuksek": "gemini-4-neon-high",
    },
}

# Adim basina varsayilan seviye (VARSAYILAN_MOTOR ile ayni duzen).
# LOTM_SEVIYE_<ADIM> -> LOTM_SEVIYE -> VARSAYILAN_SEVIYE[adim].
VARSAYILAN_SEVIYE = {
    "okuma": "yuksek",
    "okuma2": "orta",
    "donem": "orta",
    "koku": "orta",
    "sadakat": "orta",
    "sadakat2": "orta",
    "zh": "orta",
    "duzeltme": "orta",
    "triyaj": "yuksek",
    "birlestir": "yuksek",
    "cevir": "yuksek",
    "sablon": "yuksek",
    "ses_ayari": "yuksek",
}

# Varsayilan motorlar: okuma/triyaj/birlestir claude; donem/sadakat/duzeltme
# antigravity; cift sadakatte ikinci okuyucu (sadakat2) codex. Secilen CLI
# yoksa claude'a duser.
VARSAYILAN_MOTOR = {
    "okuma": "claude",
    "okuma2": "codex",
    "donem": "codex",
    "koku": "codex",
    "sadakat": "codex",
    "sadakat2": "antigravity",
    "zh": "antigravity",
    "duzeltme": "codex",
    "triyaj": "claude",
    "birlestir": "claude",
    "cevir": "claude",
    "sablon": "antigravity",
    "ses_ayari": "claude",
}

# On ayarlar (27 Ara): her biri uc motoru karistirir ve adini sablonu yazan motordan alir.
# sadakat hep codex (110-160'ta yalniz codex'in buldugunun %84'u kabul edildi, bolum basina
# ~12); codex ceviri yapmaz, ceviriyi yapan motor sadakatte tek basina kalmaz. triyaj ve
# birlestir sablonu claude yazinca codex'te, otekilerde claude'da (184 denemesi: 71 maddenin 66'si ayni).
ONAYARLAR = {
    "claude": {
        "sablon": "claude", "cevir": "antigravity", "okuma": "codex", "okuma2": "claude",
        "koku": "codex", "donem": "codex", "duzeltme": "codex", "sadakat": "codex", "sadakat2": "antigravity",
        "zh": "antigravity", "triyaj": "codex", "birlestir": "codex", "ses_ayari": "claude",
    },
    "codex": {
        "sablon": "codex", "cevir": "antigravity", "okuma": "claude", "okuma2": "codex",
        "koku": "codex", "donem": "claude", "duzeltme": "antigravity", "sadakat": "codex", "sadakat2": "antigravity",
        "zh": "antigravity", "triyaj": "claude", "birlestir": "claude", "ses_ayari": "claude",
    },
    "antigravity": {
        "sablon": "antigravity", "cevir": "claude", "okuma": "antigravity", "okuma2": "codex",
        "koku": "codex", "donem": "codex", "duzeltme": "codex", "sadakat": "codex", "sadakat2": "antigravity",
        "zh": "antigravity", "triyaj": "claude", "birlestir": "claude", "ses_ayari": "claude",
    },
}
ONAYARSIZ = "varsayilan"
ONAYAR_YOLU = Path(
    os.environ.get("LOTM_MOTOR_AYARI")
    or Path(os.environ.get("LOTM_KOK") or BETIKLER.parent) / "Tools" / "motor.json"
)


def onayar() -> str:
    """Secili on ayar ya da 'varsayilan'. LOTM_ONAYAR dosyayi ezer: hat.py basladigi
    on ayari alt adimlara boyle sabitler. Bozuk dosya hatti durdurmaz."""
    ad = os.environ.get("LOTM_ONAYAR")
    if not ad:
        try:
            ad = json.loads(ONAYAR_YOLU.read_text(encoding="utf-8"))["onayar"]
        except FileNotFoundError:
            return ONAYARSIZ
        except (OSError, ValueError, KeyError, TypeError):
            ad = None
    if ad == ONAYARSIZ or (isinstance(ad, str) and ad in ONAYARLAR):
        return ad
    print(f"  UYARI: motor on ayari okunamadi ({ONAYAR_YOLU}), varsayilan kullaniliyor", file=sys.stderr, flush=True)
    return ONAYARSIZ


def varsayilan_motor(adim: str) -> str | None:
    return ONAYARLAR.get(onayar(), {}).get(adim) or VARSAYILAN_MOTOR.get(adim)


def sablon_modeli(motor: str) -> str:
    """Sablon her motorda en guclu modelle uretilir (claude: 1M baglam)."""
    ortam = {"claude": "LOTM_SABLON_MODEL", "codex": "LOTM_SABLON_CODEX_MODEL",
             "antigravity": "LOTM_SABLON_AGY_MODEL"}[motor]
    return os.environ.get(ortam) or ("opus[1m]" if motor == "claude" else MODELLER[motor]["yuksek"])


def _komut_var(motor: str) -> bool:
    if motor not in MOTOR_KOMUTU:
        return True
    return bool(shutil.which(_komut_bol(*MOTOR_KOMUTU[motor])[0]))


def ikinci_motor(
    birinci: str, secimler: dict | None = None, adim: str = "sadakat"
) -> str:
    """Cift sadakat / cift okumada ikinci okuyucu. --motor <adim>2=... /
    LOTM_MOTOR_<ADIM>2 / varsayilan_motor('<adim>2')."""
    anahtar = f"{adim}2"
    m = (
        (secimler or {}).get(anahtar)
        or os.environ.get(f"LOTM_MOTOR_{anahtar.upper()}")
        or varsayilan_motor(anahtar)
    )
    if m:
        if m not in MOTORLAR:
            raise SystemExit(f"bilinmeyen motor: {m} ({', '.join(MOTORLAR)})")
        if not _komut_var(m):
            print(
                f"  UYARI: {anahtar} icin {m} bulunamadi, baska motor seciliyor",
                flush=True,
            )
            m = None
    if m and m != birinci:
        return m
    return "claude" if birinci != "claude" else "codex"


def cikti_motoru(cikti: Path, varsayilan: str) -> str:
    """2_sadakat_cikti_01.claude.md / 1_okuma_cikti.codex.md -> motor; ekisiz ad varsayilan motorundur."""
    m = re.match(r".*\.([a-z]+)\.md$", cikti.name)
    return m.group(1) if m and m.group(1) in MOTORLAR else varsayilan


def seviye_sec(adim: str, secimler: dict | None = None) -> str:
    """Adim icin seviye secer: secimler[adim] -> LOTM_SEVIYE_<ADIM> -> LOTM_SEVIYE -> VARSAYILAN_SEVIYE[adim]."""
    ham = (
        (secimler or {}).get(adim)
        or os.environ.get(f"LOTM_SEVIYE_{adim.upper()}")
        or os.environ.get("LOTM_SEVIYE")
        or VARSAYILAN_SEVIYE.get(adim, "yuksek")
    )
    secim = SEVIYE_TAKMA.get(ham.strip().lower(), ham.strip().lower())
    if secim not in SEVIYELER:
        raise SystemExit(f"bilinmeyen seviye: {ham} ({', '.join(SEVIYELER)})")
    return secim


def motor_sec(adim: str, secimler: dict | None = None) -> str:
    m = (
        (secimler or {}).get(adim)
        or os.environ.get(f"LOTM_MOTOR_{adim.upper()}")
        or varsayilan_motor(adim)
        or "claude"
    )
    if m in MOTOR_KOMUTU and not _komut_var(m):
        print(f"  UYARI: {adim} icin {m} bulunamadi, claude ile calisiyor", flush=True)
        m = "claude"
    if m not in MOTORLAR:
        raise SystemExit(f"bilinmeyen motor: {m} ({', '.join(MOTORLAR)})")
    return m


def codex_komutu(
    son_mesaj: Path,
    *,
    model: str | None = None,
    sandbox: str = "read-only",
    adim: str | None = None,
) -> list:
    komut = _komut_bol("LOTM_CODEX", "codex exec --ephemeral")
    varsayilan_model, efor = model_ve_efor("codex", adim=adim)
    secilen_model = model or varsayilan_model
    komut += [
        "-",
        "--output-last-message",
        str(son_mesaj),
        "-s",
        sandbox,
        "-c",
        f"model_reasoning_effort={efor}",
    ]
    if secilen_model:
        komut += ["-m", secilen_model]
    return komut


def agy_komutu(
    girdi_dosyasi: Path,
    dosya_okur: bool = False,
    ayarlar: dict | None = None,
    *,
    model: str | None = None,
    yazma_dizini: Path | None = None,
    adim: str | None = None,
) -> list:
    komut = _komut_bol(*MOTOR_KOMUTU["antigravity"])
    if yazma_dizini is not None:
        if "--mode" in komut:
            i = komut.index("--mode")
            if i + 1 < len(komut):
                komut[i + 1] = "accept-edits"
        else:
            komut += ["--mode", "accept-edits"]
    if ayarlar:  # 1 Ara: --settings yalniz bu oturum icin, kaydedilmez (izin kurallari)
        komut += ["--settings", json.dumps(ayarlar, ensure_ascii=False)]
    varsayilan_model, efor = model_ve_efor("antigravity", adim=adim)
    secilen_model = model or varsayilan_model
    if efor:
        komut += ["--effort", efor]
    if secilen_model:
        komut += ["--model", secilen_model]
    if yazma_dizini is not None:
        izinli = ((ayarlar or {}).get("permissions") or {}).get("allow") or []
        komut_izinli = any(str(i).startswith("command(") for i in izinli)
        komut_kurali = (
            "yalnız görevin izin verdiği komutları çalıştır"
            if komut_izinli
            else "kabuk komutu çalıştırma"
        )
        istem = (
            f"{girdi_dosyasi} dosyasını baştan sona eksiksiz oku (uzunsa parça parça) ve "
            f"içindeki görevi yap. Dosya çıktılarının tamamını yalnızca {yazma_dizini.resolve()} "
            f"klasörüne yaz; depo dosyalarını değiştirme. {komut_kurali}. "
            "Bitince kısa bir özet döndür."
        )
    elif dosya_okur:  # sablon: gorev baska yerel dosyalari okumayi gerektirir (30 Kas)
        izinli = ((ayarlar or {}).get("permissions") or {}).get("allow") or []
        komut_izinli = any(str(i).startswith("command(") for i in izinli)
        komut_kurali = (
            "yalnız görevin izin verdiği komutları çalıştır"
            if komut_izinli
            else "kabuk komutu çalıştırma"
        )
        istem = (
            f"{girdi_dosyasi} dosyasını baştan sona eksiksiz oku (uzunsa parça parça) ve "
            "içindeki görevi yap. Görevin saydığı dosyaları dosya okuma aracıyla okuyabilirsin; "
            f"{komut_kurali}, hiçbir dosyayı yazma ya da değiştirme. Cevap olarak yalnız görevin istediği çıktıyı yaz."
        )
    else:
        istem = (
            f"{girdi_dosyasi} dosyasını baştan sona eksiksiz oku (uzunsa parça parça) ve "
            "içindeki görevi yap. Cevap olarak yalnız görevin istediği çıktıyı yaz; "
            "dosyayı okuduğunu anlatma, başka dosya açma, hiçbir şeyi değiştirme."
        )
    return komut + [f"-p={istem}"]


def seviye_modeli(
    motor: str, seviye: str | None = None, *, adim: str | None = None
) -> str:
    """Seviye adina (orta/yuksek; mid/high) gore motorun model adini dondurur.
    seviye verilmezse LOTM_SEVIYE_<ADIM> -> LOTM_SEVIYE -> VARSAYILAN_SEVIYE[adim] bakilir."""
    if seviye is None:
        ham = (
            (os.environ.get(f"LOTM_SEVIYE_{adim.upper()}") if adim else None)
            or os.environ.get("LOTM_SEVIYE", "")
            or (VARSAYILAN_SEVIYE.get(adim, "") if adim else "")
        )
    else:
        ham = seviye
    secim = ham.strip().lower()
    if not secim:
        return ""
    secim = SEVIYE_TAKMA.get(secim, secim)
    if secim not in SEVIYELER:
        raise ValueError(f"bilinmeyen seviye: {secim} ({', '.join(SEVIYELER)})")
    return MODELLER[motor][secim]


def model_ve_efor(
    motor: str,
    model: str | None = None,
    *,
    seviye: str | None = None,
    adim: str | None = None,
) -> tuple[str, str]:
    if motor == "claude":
        if model:
            secilen = model
        elif "LOTM_MODEL" in os.environ:
            secilen = os.environ["LOTM_MODEL"]
        else:
            secilen = seviye_modeli("claude", seviye, adim=adim) or VARSAYILAN_MODEL
        return secilen, os.environ.get("LOTM_EFOR", VARSAYILAN_EFOR)
    if motor == "codex":
        secilen = (
            os.environ["LOTM_CODEX_MODEL"]
            if "LOTM_CODEX_MODEL" in os.environ
            else (seviye_modeli("codex", seviye, adim=adim) or CODEX_MODEL)
        )
        return secilen, os.environ.get("LOTM_CODEX_EFOR", CODEX_EFOR)
    secilen = (
        os.environ["LOTM_AGY_MODEL"]
        if "LOTM_AGY_MODEL" in os.environ
        else (seviye_modeli("antigravity", seviye, adim=adim) or AGY_MODEL)
    )
    return secilen, os.environ.get("LOTM_AGY_EFOR", AGY_EFOR)


def etkin_motor(motor: str, araclar=None) -> str:
    return "claude" if motor == "antigravity" and araclar else motor


def icerik_izi(metin: str) -> str:
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def cevap_ayari(
    girdi: str,
    istem: str,
    motor: str,
    model: str | None,
    *,
    sistem: str = "",
    araclar=None,
    adim: str | None = None,
) -> dict:
    motor = etkin_motor(motor, araclar)
    model, efor = model_ve_efor(motor, model, adim=adim)
    komut = (
        claude_komutu(model, araclar, adim=adim)
        if motor == "claude"
        else _komut_bol(*MOTOR_KOMUTU[motor])
    )
    return {
        "girdi": icerik_izi(girdi),
        "istem": icerik_izi(istem),
        "sistem": icerik_izi(sistem),
        "motor": motor,
        "model": model,
        "efor": efor,
        "komut": icerik_izi(json.dumps(komut)),
    }


def ayar_yolu(cikti: Path) -> Path:
    return cikti.with_name(f"{cikti.name}.ayar.json")


def ayar_oku(cikti: Path) -> dict | None:
    try:
        veri = json.loads(ayar_yolu(cikti).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError:
        return {}
    return veri if isinstance(veri, dict) else {}


def ayar_yaz(cikti: Path, ayarlar: dict) -> None:
    from lotm import atomik_yaz

    atomik_yaz(ayar_yolu(cikti), json.dumps(ayarlar, ensure_ascii=False) + "\n")


# Arac gerektirmeyen gecislere eklenen not (8 Kas; sonra.yurut ekler). Codex
# oturumlarinin cogu AGENTS.md ve bolum dosyasini diskte ariyordu.
DOSYA_ARAMA_NOTU = (
    "\n\n---\nNot: Bu iş için gereken her şey bu mesajda (bölüm metni, şablon, "
    "defter). AGENTS.md'yi, bölüm dosyasını ya da başka bir dosyayı diskte arama "
    "veya açma; doğrudan bu girdiye göre cevap ver.\n"
)

# KOTA       oturum/kullanim kotasi doldu; o motorun kalan cagrilari atlanir.
# HIZ_SINIRI gecici hiz siniri / asiri yuk (sonra'nin paralel kipi paralelligi dusurur).
KOTA = re.compile(
    r"session limit|usage limit|weekly limit|hit your [\w -]{0,20}limit|limit reached|quota|out of (?:usage )?credits",
    re.I,
)
HIZ_SINIRI = re.compile(
    r"rate.?limit|too many requests|\b429\b|\b529\b|overloaded", re.I
)
# Bu surecte kotasi dolan motorlar: {motor: hata metni}. Paralel kipte ebeveyn
# LOTM_KOTA_DOLU=claude,codex ile alt sureclere de bildirir.
KOTA_DOLU = {
    m: "ebeveyn surecte kota doldu"
    for m in (os.environ.get("LOTM_KOTA_DOLU") or "").split(",")
    if m
}


@dataclass
class Sonuc:
    ok: bool
    metin: str = ""
    hata: str = ""
    kota: bool = False
    motor: str = "claude"  # gercekte kosan motor (antigravity+araclar -> claude)


def calistir(
    metin: str,
    motor: str = "claude",
    model: str | None = None,
    sure: int = 1800,
    araclar: list | None = None,
    cwd: Path = BETIKLER,
    ek_argumanlar: list | None = None,
    gecici: Path | None = None,
    kota: dict | None = None,
    oturum: str | None = None,
    agy_dosya_okur: bool = False,
    agy_ayarlar: dict | None = None,
    *,
    motor_model: str | None = None,
    codex_sandbox: str = "read-only",
    agy_yazma_dizini: Path | None = None,
    adim: str | None = None,
) -> Sonuc:
    """Taze bir oturum. model, ek_argumanlar ve oturum yalniz claude icindir.

    motor_model: yalniz istenen motora uygulanan tekil model gecersiz kilmasi;
    motor baska motora duserse (ornegin antigravity+araclar -> claude) silinir.

    oturum: claude oturumuna verilecek UUID (--session-id); sonradan
    'claude --resume <oturum>' ile ayni cwd'den sohbet olarak surdurulur.

    gecici: gecici dosyalarin oneki (<gecici>.codex-son, <gecici>.agy-girdi.md);
    verilmezse cwd'de tempfile. kota: KOTA_DOLU yerine kullanilacak sozluk."""
    if motor not in MOTORLAR:
        raise ValueError(f"bilinmeyen motor: {motor} ({', '.join(MOTORLAR)})")
    if etkin_motor(motor, araclar) != motor:
        print(
            "  UYARI: antigravity arac izni ayarlanamiyor, bu gecis claude ile",
            flush=True,
        )
        motor = "claude"
        motor_model = None
    kota = KOTA_DOLU if kota is None else kota
    if motor in kota:
        print(f"  ATLANDI {motor}: (kota dolu: {kota[motor]})", flush=True)
        return Sonuc(False, hata=kota[motor], kota=True, motor=motor)
    if gecici is None:
        fd, ad = tempfile.mkstemp(prefix=".motor-", dir=cwd)
        os.close(fd)
        os.unlink(ad)
        gecici = Path(ad)
    son = gecici.with_name(gecici.name + ".codex-son")
    try:
        if motor == "codex":
            son.unlink(missing_ok=True)
            p = subprocess.run(
                codex_komutu(son, model=motor_model, sandbox=codex_sandbox, adim=adim),
                input=metin,
                capture_output=True,
                text=True,
                timeout=sure,
                cwd=cwd,
            )
        elif motor == "antigravity":
            agy_girdi = gecici.with_name(gecici.name + ".agy-girdi.md")
            agy_girdi.write_text(metin, encoding="utf-8")
            try:
                p = subprocess.run(
                    agy_komutu(
                        agy_girdi.resolve(),
                        dosya_okur=agy_dosya_okur,
                        ayarlar=agy_ayarlar,
                        model=motor_model,
                        yazma_dizini=agy_yazma_dizini,
                        adim=adim,
                    ),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=sure,
                    cwd=cwd,
                )
            finally:
                try:
                    agy_girdi.unlink(missing_ok=True)
                except OSError:
                    pass
        else:
            p = claude_calistir(
                claude_komutu(motor_model or model, araclar, adim=adim)
                + (["--session-id", oturum] if oturum else [])
                + list(ek_argumanlar or []),
                metin,
                sure,
                cwd,
            )
    except FileNotFoundError:
        print(
            f"  HATA: {motor} komutu bulunamadi (LOTM_CLAUDE / LOTM_CODEX / LOTM_AGY ile verin)"
        )
        return Sonuc(False, hata="komut bulunamadi", motor=motor)
    except subprocess.TimeoutExpired:
        son.unlink(missing_ok=True)
        print(f"  HATA: {sure} sn icinde bitmedi")
        return Sonuc(False, hata="zaman asimi", motor=motor)
    cevap = p.stdout
    if motor == "codex":
        cevap = son.read_text(encoding="utf-8") if son.exists() else ""
        son.unlink(missing_ok=True)
    if p.returncode != 0 or not cevap.strip():
        stderr_t, stdout_t = p.stderr.strip(), p.stdout.strip()
        hata = (stderr_t or stdout_t)[-400:]
        birlesik = "\n".join(x for x in (stdout_t, stderr_t) if x)
        dolu = bool(KOTA.search(birlesik))
        if dolu and not KOTA.search(hata):
            hata = stdout_t[-400:]
        elif not dolu and HIZ_SINIRI.search(birlesik) and not HIZ_SINIRI.search(hata):
            hata = stdout_t[-400:]
        print(f"  HATA (cikis {p.returncode}): {hata}")
        if dolu:
            kota[motor] = hata.replace("\n", " ⏎ ")[-160:]
            # Ebeveyn (paralel kip) bu satiri arar.
            print(f"  KOTA {motor}: {kota[motor]}", flush=True)
        return Sonuc(False, hata=hata, kota=dolu, motor=motor)
    return Sonuc(True, metin=cevap, motor=motor)


def motor_etiketi_yaz(cikti: Path, motor: str) -> None:
    """<cikti>.motor: claude disi motorun yazdigini iz birakir; claude ise silinir."""
    yan = cikti.with_name(cikti.name + ".motor")
    if motor != "claude":
        yan.write_text(motor + "\n", encoding="utf-8")
    else:
        yan.unlink(missing_ok=True)


def etiket_oku(cikti: Path) -> str:
    """motor_etiketi_yaz'in tersi: sidecar yoksa claude."""
    yan = cikti.with_name(cikti.name + ".motor")
    return yan.read_text(encoding="utf-8").strip() if yan.exists() else "claude"


# ---------------------------------------------------------------- on ayar komutu

ADIM_ADLARI = {
    "sablon": "Şablon", "cevir": "Çeviri", "okuma": "Okuma", "okuma2": "Okuma (ikinci)",
    "koku": "Çeviri kokusu", "donem": "Dönem", "ses_ayari": "Ses ayarı", "sadakat": "Sadakat", "sadakat2": "Sadakat (ikinci)",
    "zh": "Çince denetimi", "duzeltme": "Düzeltme", "triyaj": "Triyaj", "birlestir": "Birleştirme",
}


def ozet() -> dict:
    """Etkin on ayar ve adim basina motor/model (widget koprusu ve 'motor' komutu)."""
    adimlar, birinciler = [], {}
    for adim, ad in ADIM_ADLARI.items():
        if adim.endswith("2"):
            motor = ikinci_motor(birinciler[adim[:-1]], adim=adim[:-1])
        else:
            motor = birinciler[adim] = motor_sec(adim)
        model = (sablon_modeli(motor) if adim == "sablon"
                 else model_ve_efor(motor, adim=adim)[0])
        adimlar.append({"adim": adim, "ad": ad, "motor": motor, "model": model or "CLI varsayılanı"})
    return {"onayar": onayar(), "adimlar": adimlar}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="./calistir.sh motor",
        description="Motor ön ayarı: seçilen motor şablonu, çeviriyi, okumayı ve birleştirmeyi yapar; "
                    "denetim öteki ikisinde kalır. Adsız: etkin düzeni gösterir.")
    ap.add_argument("ad", nargs="?", choices=[*ONAYARLAR, ONAYARSIZ])
    a = ap.parse_args(argv)
    if a.ad:
        from lotm import atomik_yaz

        ONAYAR_YOLU.parent.mkdir(parents=True, exist_ok=True)
        atomik_yaz(ONAYAR_YOLU, json.dumps({"onayar": a.ad}) + "\n")
    d = ozet()
    print(f"Ön ayar: {d['onayar']}")
    for x in d["adimlar"]:
        print(f"  {x['ad']:<18} {x['motor']:<12} {x['model']}")
    if a.ad:
        print("Süren hat başladığı ön ayarla biter. Yarım kalmış bir bölümde motoru değişen adımlar yeniden çalışır.")
        if os.environ.get("LOTM_ONAYAR"):
            print("UYARI: LOTM_ONAYAR ayarlı ve kaydedilen seçimi eziyor.")
    return 0


__all__ = [
    "VARSAYILAN_MODEL",
    "VARSAYILAN_EFOR",
    "claude_komutu",
    "claude_calistir",
    "MOTORLAR",
    "MOTOR_KOMUTU",
    "AGY_EFOR",
    "AGY_MODEL",
    "CODEX_EFOR",
    "CODEX_MODEL",
    "SEVIYELER",
    "SEVIYE_TAKMA",
    "MODELLER",
    "VARSAYILAN_SEVIYE",
    "seviye_sec",
    "seviye_modeli",
    "VARSAYILAN_MOTOR",
    "ONAYARLAR",
    "ONAYARSIZ",
    "onayar",
    "varsayilan_motor",
    "sablon_modeli",
    "ikinci_motor",
    "cikti_motoru",
    "motor_sec",
    "codex_komutu",
    "agy_komutu",
    "DOSYA_ARAMA_NOTU",
    "KOTA",
    "HIZ_SINIRI",
    "KOTA_DOLU",
    "Sonuc",
    "calistir",
    "motor_etiketi_yaz",
    "etiket_oku",
]


if __name__ == "__main__":
    sys.exit(main())
