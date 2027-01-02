#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
yanki.py -- Yanki Defteri (Tools/Voice_Maps/Echo_Notes.md) icin TEK kaynak:
ayristirma, kesin Donmus bicimi, metne karsi dogrulama ve sapma denetimi.

UST DUZEY SORU: "Defterde dondurdugumuz sozcukler yayimlanmis metinde
gercekten oyle mi, ve kaynak ayni seyi tekrar ettiginde ceviri de ediyor mu?"

KESIN BICIM (Donmus alani)
    - **Donmuş:**
      - «şans artırma ritüeli» `2–19` ← 转运仪式
      - «şans artırma ayini» `25–` ← 转运仪式
      - «yakalan-» ← 抓住
    - **Donmuş notu:** serbest aciklama (kapsam, gerekce, kullanici karari)

    Her alt madde tek bir denetlenebilir dizedir: «» icinde Turkce (sonda '-'
    govde demektir, ek alabilir), istege bagli `A–B` bolum araligi (`25–` acik
    uclu, `–19` 19'a kadar), istege bagli '← ' ardindan Cince karsiligi.
    Cumle ici '...' ayni paragrafta sirali parcalar demektir.
    Denetlenecek sozcuk yoksa (Bicim/Kalip tarifi): '- **Donmuş:** —' ve
    aciklama Donmus notu'na.

    Eski (serbest) bicimdeki girisler de okunur; dizeler=None olur.

DOGRULAMA
    Kurulum bolumleri (bolum_numaralari) yayimlanmissa her dize, dize
    araligina giren kurulum bolumlerinin ZH/TR hizalama gruplarinda
    (harita/gruplar.py; defterdeki ¶ numaralari bu gruplardir) aranir. Cince
    karsilik TR'nin bulundugu grupta (ya da bir komsusunda) olmalidir.

SAPMA
    odeme_denetle  Odeme alanindaki yayimlanmis bolumlerde: Cince capali dize
                   yalniz Cincesi o bolumde gectiginde, ayni grupta (+-1)
                   aranir; capasiz dizelerden hicbiri gecmiyorsa bulgu.
    izle           Kurulum/odeme disindaki yayimlanmis bolumlerde, en az
                   IZLE_SERBEST karakterlik Cince capa gectiginde ayni
                   grubun Turkcesinde dize var mi.

MODEL ILE DONUSTURME (pilot; gercek deftere yazmaz)
    Betik her giris icin kurulum gruplarini (ZH+TR) toplar, model yalnizca
    verilen metinden secer; her oneri yukaridaki dogrulamadan gecer.

Kullanim:
    yanki.py ozet                          giris sayilari: kesin / mekanik / serbest / bekleyen
    yanki.py goster 7                      bir girisin ayristirilmis hali + baglam gruplari
    yanki.py denetle [--bolum N]           kesin girislerin dogrulamasi + sapma
    yanki.py donustur 1,7,281 --model sonnet --efor low
                                           model onerisi + dogrulama (Reports/yanki/)
    yanki.py pilot --ornek 30              haiku/high, sonnet/low, sonnet/medium karsilastirmasi
    yanki.py oneri <yapilandirma>          pilot sonucundan onerilen Echo_Notes + fark
    yanki.py tam [--yapilandirma agy-hydrogen-high]
                                           kesin olmayan butun girisler: ozet + onerilen
                                           defter + fark + INCELE listesi (Reports/yanki/)
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))
sys.path.insert(0, str(BETIKLER / "harita"))

import lotm  # noqa: E402

KOK = lotm.KOK
DEFTER = Path(os.environ.get("LOTM_YANKI") or KOK / "Tools" / "Voice_Maps" / "Echo_Notes.md")
RAPOR = Path(os.environ.get("LOTM_YANKI_RAPOR") or BETIKLER / "Reports" / "yanki")

# ------------------------------------------------------------------ ayristirma

BASLIK = re.compile(r"^### #(\d+) · (.*)$", re.M)
ETIKET = re.compile(r"^`([^`]+)`\s*$", re.M)
ALAN = re.compile(r"^- \*\*([^*]+?):\*\*[ \t]?(.*)$")
ALT_MADDE = re.compile(r"^[ \t]+- ")
DIZE_SATIRI = re.compile(
    r"^[ \t]+- «(?P<tr>[^»]+)»"
    r"(?:[ \t]+`(?P<bas>\d*)[–-](?P<son>\d*)`)?"
    r"(?:[ \t]+←[ \t]+(?P<zh>.+?))?[ \t]*$"
)
BOS = {"—", "-", "–", ""}


def bolum_numaralari(alan: str) -> set:
    """Bir Kurulum/Odeme hucresindeki BOLUM numaralari.

    Paragraf numaralari (¶N), giris gondermeleri (#N), yil/tarih, 'CoI N' ve 'N. Asama' atilir; 'A–B'
    araligi yalniz dar ise (<=3) acilir: '115–116' iki bolumdur, '220–1165'
    bir donem tanimidir.
    """
    alan = re.sub(r"¶\d+(?:\s*[–-]\s*¶?\d+)?", " ", alan)
    alan = re.sub(r"\d{4}-\d{2}-\d{2}|\b20\d\d\b|CoI\s*\d+|\d+\.\s*Aşama", " ", alan)
    alan = re.sub(r"#\d+", " ", alan)  # giris gondermesi (bkz. #153), bolum degil
    nolar = set()
    for m in re.finditer(r"(\d+)(?:\s*[–-]\s*(\d+))?", alan):
        a, b = int(m.group(1)), m.group(2)
        if b is None:
            nolar.add(a)
        elif 0 <= int(b) - a <= 3:
            nolar.update(range(a, int(b) + 1))
    return nolar


@dataclass
class Dize:
    tr: str
    bas: int | None = None
    son: int | None = None
    zh: str = ""

    def kapsar(self, no: int) -> bool:
        return (self.bas is None or no >= self.bas) and (self.son is None or no <= self.son)

    def satir(self) -> str:
        s = f"  - «{self.tr}»"
        if self.bas is not None or self.son is not None:
            s += f" `{'' if self.bas is None else self.bas}–{'' if self.son is None else self.son}`"
        if self.zh:
            s += f" ← {self.zh}"
        return s


@dataclass
class Giris:
    no: int
    baslik: str
    tur: str = ""
    oncelik: str = ""
    durum: str = ""
    alanlar: dict = field(default_factory=dict)  # ad -> tek satirlik deger
    altlar: dict = field(default_factory=dict)  # ad -> alt madde satirlari
    blok: str = ""

    def alan(self, ad: str) -> str:
        return self.alanlar.get(ad, "")

    @property
    def kurulum(self) -> str:
        return self.alan("Kurulum")

    @property
    def odeme(self) -> str:
        return self.alan("Ödeme")

    @property
    def donmus_ham(self) -> str:
        return self.alan("Donmuş")

    @property
    def donmus_notu(self) -> str:
        return self.alan("Donmuş notu")

    @property
    def dizeler(self) -> list | None:
        """Kesin bicimde Dize listesi ([] = denetlenecek sozcuk yok); serbest bicimde None."""
        if "Donmuş" not in self.alanlar:
            return None
        deger, altlar = self.donmus_ham.strip(), self.altlar.get("Donmuş", [])
        if deger in BOS and not altlar:
            return []
        if deger or not altlar:
            return None
        out = []
        for satir in altlar:
            m = DIZE_SATIRI.match(satir)
            if not m:
                return None
            out.append(Dize(m["tr"].strip(),
                            int(m["bas"]) if m["bas"] else None,
                            int(m["son"]) if m["son"] else None,
                            (m["zh"] or "").strip()))
        return out

    @property
    def kesin(self) -> bool:
        return self.dizeler is not None

    def kurulum_bolumleri(self) -> list:
        return sorted(bolum_numaralari(self.kurulum))

    def odeme_bolumleri(self) -> list:
        return sorted(bolum_numaralari(self.odeme) - set(self.kurulum_bolumleri()))


def girisler(metin: str) -> dict:
    """Echo_Notes.md -> {no: Giris}. Defteri okuyan her betik bunu kullanir."""
    out = {}
    for parca in re.split(r"(?=^### #\d+ · )", metin, flags=re.M):
        m = BASLIK.match(parca)
        if not m:
            continue
        blok = re.split(r"\n## ", parca)[0].rstrip()
        g = Giris(int(m[1]), m[2].strip(), blok=blok)
        e = ETIKET.search(blok)
        if e:
            parcalar = [p.strip() for p in e[1].split("·")]
            g.tur, g.oncelik, g.durum = (parcalar + ["", "", ""])[:3]
        son = None
        for satir in blok.splitlines()[1:]:
            a = ALAN.match(satir)
            if a:
                son = a[1].strip()
                g.alanlar[son] = a[2].strip()
                g.altlar[son] = []
            elif son and ALT_MADDE.match(satir):
                g.altlar[son].append(satir.rstrip())
            elif not satir.strip():
                continue
            else:
                son = None
        out[g.no] = g
    return out


def defter_oku(yol: Path | None = None) -> dict:
    return girisler((yol or DEFTER).read_text(encoding="utf-8"))


def basliklar(metin: str) -> set:
    """Defterdeki giris basliklari (kucuk harf) -- ayni baslikli yeni giris uyarisi icin."""
    return {g.baslik.lower() for g in girisler(metin).values()}


def giris_sayisi(metin: str) -> int:
    return len(BASLIK.findall(metin))


def donmus_eksik(blok: str, bolum: str) -> list:
    """Yeni (sablon G) girisin Donmus dizelerinden biri bolumde geciyorsa bos,
    hicbiri gecmiyorsa eksik dizeler. Serbest ("..." / “...”) ve kesin («...»)
    bicimi okur; blok numarasiz ('### # ·') olabilir."""
    m = re.search(r"^- \*\*Donmuş:\*\*(.*)((?:\n[ \t]+- .*)*)", blok, re.M)
    if not m:
        return ["Donmuş satırı yok"]
    norm = lambda s: s.replace("’", "'").replace("‘", "'")  # noqa: E731
    metin = lotm.tr_kucult(norm(bolum))
    eksik = []
    for d in re.findall(r"\"([^\"]+)\"|“([^”]+)”|«([^»]+)»", m.group(1) + m.group(2)):
        d = norm((d[0] or d[1] or d[2]).strip()).rstrip("-").rstrip(".")
        if not d:
            continue
        if lotm.tr_kucult(d) in metin:
            return []
        eksik.append(d)
    return eksik


def bosluk_doldur(blok: str, bolum: str) -> tuple:
    """Donmuş satırındaki «a...b» / «a … b» kalıplarını bölümdeki sözle değiştirir.

    Yeni giriş çeviriden önce, şablondan yazılır; boşluklu kalıp bu yüzden
    yayımlanmış metinde harfi harfine bulunamaz (211, #512). Parçalar tek bir
    yerde, aynı cümlede sırayla geçiyorsa oradaki metin alınır, yoksa kalıba
    dokunulmaz. (blok, [(kalıp, metin)]) döndürür."""
    m = re.search(r"^- \*\*Donmuş:\*\*(.*)((?:\n[ \t]+- .*)*)", blok, re.M)
    if not m:
        return blok, []
    dolan = []

    def doldur(d: re.Match) -> str:
        parcalar = [x.strip().rstrip("-") for x in re.split(r"\s*(?:\.\.\.|…)\s*", d.group(1))]
        if len(parcalar) < 2 or not all(parcalar):
            return d.group(0)
        desen_ = r"(?<!\w)" + r"[^.!?\n]*?".join(re.escape(x) for x in parcalar) + r"\w*"
        bulunan = {x.group(0) for x in re.finditer(desen_, bolum)}
        if len(bulunan) != 1:
            return d.group(0)
        metin = bulunan.pop()
        dolan.append((d.group(1), metin))
        return f"«{metin}»"

    yeni = re.sub(r"«([^»]+)»", doldur, m.group(0))
    return blok[:m.start()] + yeni + blok[m.end():], dolan


def ekle(metin: str, giris: str) -> str:
    """Yeni girisi siradaki numarayla son girisin ardina, defter sonundaki
    eklerden ('## ...') once koy. Birlestirilen kayitlarin numaralari da dolu sayilir."""
    basliklar_ = list(re.finditer(r"^### #(\d+)", metin, re.M))
    numaralar = [int(b[1]) for b in basliklar_]
    birlesimler = re.search(
        r"^## Birleştirilen kayıtlar[ \t]*\n(.*?)(?=^## |\Z)", metin, re.M | re.S
    )
    if birlesimler:
        for satir in re.findall(r"^- (#[\d#, ]+ → #\d+)[ \t]*$", birlesimler[1], re.M):
            numaralar.extend(map(int, re.findall(r"#(\d+)", satir)))
    if basliklar_:
        son = basliklar_[-1].end()
        ek = re.search(r"^## ", metin[son:], re.M)
        kesim = son + ek.start() if ek else len(metin)
    else:
        kesim = birlesimler.start() if birlesimler else len(metin)

    sira = max(numaralar, default=0) + 1
    blok = re.sub(r"^### #?\d*\s*·", f"### #{sira} ·", giris, count=1)
    blok = re.sub(r"^(### .*)\n(?!\n)", r"\1\n\n", blok, count=1)
    ana = metin[:kesim].rstrip("\n")
    ekler = metin[kesim:]
    return (ana + "\n\n" if ana else "") + blok.rstrip("\n") + "\n" + ("\n" + ekler if ekler else "")


# ------------------------------------------------------------------ serbest bicimden dize ayiklama

_HARF_SON = r"(?![^\W\d_])"
TIRNAK = re.compile(
    r"«(?P<a>[^»]+)»"
    r"|“(?P<b>[^”]+)”"
    r"|\"(?P<c>[^\"]+)\""
    # Tek tirnak Turkce kesme isaretiyle cakisir: acan tirnagin onunde harf,
    # kapayanin ardinda harf olamaz ('Ay'a dikkat' tek dizedir).
    r"|(?<![^\W_])'(?P<d>[^\n]+?)'" + _HARF_SON +
    r"|(?<![^\W_])_(?P<e>[^_\n]+)_(?![^\W_])"
)


def tirnakli(metin: str) -> list:
    """Serbest bir Donmus degerindeki tirnakli dizeler, siralı ve tekrarsiz."""
    out = []
    for m in TIRNAK.finditer(metin):
        d = next(v for v in m.groups() if v is not None)
        d = d.strip().rstrip(".").strip()
        # "'Cambaz', 'Hokkabaz'" gibi ic ice tirnak: icteki dizeler ayri ayri.
        ic = tirnakli(d) if re.match(r"^[«“\"'_]", d) else []
        for x in ic or [d]:
            if x and x not in out:
                out.append(x)
    return out


_CJK = re.compile(r"[\u3400-\u9fff]")
_BAGLAC = {"ve", "veya", "ya", "da", "de", "ile"}


def mekanik(g: Giris) -> tuple | None:
    """Serbest Donmus yalniz tirnakli dizelerden olusuyorsa (dizeler, not); degilse None.

    Bolum numarasi, kapsam ya da aciklama iceren her deger modele kalir.
    Parantez icindeki rakamsiz aciklamalar nota tasinir.
    """
    if g.kesin or "Donmuş" not in g.alanlar:
        return None
    ham = g.donmus_ham
    dizeler = tirnakli(ham)
    if not dizeler or any(_CJK.search(d) for d in dizeler):
        return None
    kalan = TIRNAK.sub(" ", ham)
    notlar = re.findall(r"\(([^()]*)\)", kalan)
    kalan = re.sub(r"\([^()]*\)", " ", kalan)
    if any(re.search(r"\d", n) for n in notlar) or re.search(r"\d", kalan):
        return None
    sozcukler = re.findall(r"[^\W\d_]+", kalan)
    if any(lotm.tr_kucult(s) not in _BAGLAC for s in sozcukler):
        return None
    return [Dize(d) for d in dizeler], "; ".join(n.strip() for n in notlar if n.strip())


# ------------------------------------------------------------------ eslestirme

_YUMUSAMA = {"k": "[kğg]", "p": "[pb]", "t": "[td]", "ç": "[çc]"}
_SAPKA = str.maketrans("âîû", "aiu")


def tr_norm(s: str) -> str:
    s = (s or "").replace("’", "'").replace("‘", "'")
    s = re.sub(r"[“”«»\"]", '"', s)
    s = s.replace("…", "...").replace("*", "")
    s = re.sub(r"(?<![^\W_])_|_(?![^\W_])", "", s)
    return lotm.tr_kucult(re.sub(r"\s+", " ", s)).translate(_SAPKA)


def zh_norm(s: str) -> str:
    return re.sub(r"[^\u3400-\u9fffA-Za-z0-9]", "", s or "")


@lru_cache(maxsize=None)
def desen(tr: str) -> re.Pattern:
    """Dize -> normallestirilmis metinde arama deseni.

    Sondaki '-' govde isaretidir (ek alir, zaten alt dize). Govdesiz dizenin
    son unsuzu yumusayabilir (senet -> senedi) ya da unlusu dusebilir
    (hukum -> hukmu). '...' parcalari ayni paragrafta sirayla gelir.
    """
    d = tr_norm(tr).strip()
    govde = d.endswith("-")
    d = d.rstrip("-").rstrip(".").strip()
    parcalar = [p.strip() for p in re.split(r"\s*\.\.\.\s*", d) if p.strip()]
    kaliplar = [re.escape(p).replace(r"\ ", r"\s+") for p in parcalar]
    if kaliplar and not govde:
        son_sozcuk = parcalar[-1].rsplit(None, 1)[-1]
        dusmus = lotm._dusmus_desen(son_sozcuk)
        if dusmus:
            son_kalip = re.escape(son_sozcuk)
            kaliplar[-1] = kaliplar[-1][:-len(son_kalip)] + f"(?:{son_kalip}|{dusmus})"
        elif parcalar[-1][-1:] in _YUMUSAMA:
            kaliplar[-1] = kaliplar[-1][:-1] + _YUMUSAMA[parcalar[-1][-1]]
    return re.compile(r".{0,400}?".join(kaliplar) or r"(?!)", re.S)


def tr_gecer(tr: str, metin: str) -> bool:
    return bool(desen(tr).search(tr_norm(metin)))


# ------------------------------------------------------------------ bolum verisi

@lru_cache(maxsize=1)
def yayimlanmis() -> frozenset:
    import bolum
    try:
        return frozenset(bolum.kaynagi_getir("tr"))
    except FileNotFoundError:
        return frozenset()


@lru_cache(maxsize=None)
def gruplar(no: int) -> dict:
    """{¶: {"ZH", "TR"}} -- yayimlanmamis bolumde bos."""
    if no not in yayimlanmis():
        return {}
    from gruplar import gruplar as _g
    return _g(no, "tr")


@lru_cache(maxsize=None)
def basliklar_bolum(no: int) -> tuple[str, str]:
    """(ZH baslik, TR baslik) -- baslikta kurulan girisler icin."""
    tr_b = ""
    if no in yayimlanmis():
        import bolum
        b = bolum.kaynagi_getir("tr").get(no)
        tr_b = b.baslik if b else ""
    try:
        zb = lotm.bolum_sozlugu(lotm.bolumler_zh()).get(no)
        zh_b = zb.baslik if zb else ""
    except (FileNotFoundError, OSError):
        zh_b = ""
    return zh_b, tr_b


_PARAGRAF = re.compile(r"¶\s*(\d+)(?:\s*[–-]\s*¶?\s*(\d+))?|(?<![\d¶])(\d+)(?!\d)")


def paragraf_ipuclari(alan: str) -> dict:
    """'101 ¶4, ¶5, ¶59; 102 ¶3–¶6' -> {101: {4, 5, 59}, 102: {3, 4, 5, 6}}."""
    bolumler = bolum_numaralari(alan)
    temiz = re.sub(r"\d{4}-\d{2}-\d{2}|\b20\d\d\b|CoI\s*\d+|\d+\.\s*Aşama", " ", alan)
    out, simdiki = {}, None
    for m in _PARAGRAF.finditer(temiz):
        if m[3]:
            n = int(m[3])
            simdiki = n if n in bolumler else simdiki
            continue
        if simdiki is None:
            continue
        a = int(m[1])
        b = int(m[2]) if m[2] else a
        out.setdefault(simdiki, set()).update(range(a, b + 1) if 0 <= b - a <= 12 else {a, b})
    return out


# ------------------------------------------------------------------ dogrulama

@dataclass
class DizeSonucu:
    tr: str
    zh: str
    bolumler: list  # dizenin kapsadigi kurulum bolumleri
    yayimda: list  # bunlardan yayimlanmis olanlar
    tr_yerler: list  # [(bolum, ¶)]
    zh_durum: str  # dogru / komsu / hizasiz / yok / bos / -

    @property
    def durum(self) -> str:
        if not self.bolumler:
            return "kapsam-dışı"
        if not self.yayimda:
            return "bekliyor"
        return "tr-var" if self.tr_yerler else "tr-yok"


def dize_dogrula(g: Giris, d: Dize) -> DizeSonucu:
    bolumler = [n for n in g.kurulum_bolumleri() if d.kapsar(n)]
    yayimda = [n for n in bolumler if n in yayimlanmis()]
    yerler = [(n, k) for n in yayimda for k, grup in gruplar(n).items() if tr_gecer(d.tr, grup["TR"])]
    zh = zh_norm(d.zh)
    if not yerler and "başlık" in lotm.tr_kucult(g.kurulum):
        baslik_yerler = [(n, 0) for n in yayimda if tr_gecer(d.tr, basliklar_bolum(n)[1])]
        if baslik_yerler:
            if not zh:
                zh_durum = "boş"
            elif any(zh in zh_norm(basliklar_bolum(n)[0]) for n, _ in baslik_yerler):
                zh_durum = "doğru"
            else:
                zh_durum = "yok"
            return DizeSonucu(d.tr, d.zh, bolumler, yayimda, baslik_yerler, zh_durum)
    if not yerler:
        zh_durum = "-"
    elif not zh:
        zh_durum = "boş"
    elif any(zh in zh_norm(gruplar(n)[k]["ZH"]) for n, k in yerler):
        zh_durum = "doğru"
    elif any(zh in zh_norm(gruplar(n).get(k + i, {}).get("ZH", ""))
             for n, k in yerler for i in (-2, -1, 1, 2)):
        zh_durum = "komşu"
    elif any(zh in zh_norm(grup["ZH"]) for n in yayimda for grup in gruplar(n).values()):
        zh_durum = "hizasız"
    else:
        zh_durum = "yok"
    return DizeSonucu(d.tr, d.zh, bolumler, yayimda, yerler, zh_durum)


def hukum(sonuclar: list, denetlenemez: bool = False) -> str:
    """Giris icin tek kelime: geçti / kısmi / kaldı / bekliyor / denetlenemez."""
    if denetlenemez or not sonuclar:
        return "denetlenemez"
    bakilan = [s for s in sonuclar if s.durum in ("tr-var", "tr-yok")]
    if not bakilan:
        return "bekliyor"
    tam = [s for s in bakilan if s.durum == "tr-var" and s.zh_durum in ("doğru", "komşu")]
    if len(tam) == len(bakilan):
        return "geçti"
    return "kısmi" if any(s.durum == "tr-var" for s in bakilan) else "kaldı"


def dogrula(g: Giris, dizeler: list | None = None) -> list:
    dizeler = g.dizeler if dizeler is None else dizeler
    return [dize_dogrula(g, d) for d in dizeler or []]


# ------------------------------------------------------------------ sapma

def _zh_gruplari(gr: dict, zh: str) -> list:
    return [k for k, grup in gr.items() if zh in zh_norm(grup["ZH"])]


def _zh_disinda(metin: str, ustler: list) -> str:
    for u in sorted(ustler, key=len, reverse=True):
        metin = metin.replace(u, "|")
    return metin


def _komsu_tr(gr: dict, k: int) -> str:
    return " ".join(gr.get(k + i, {}).get("TR", "") for i in (-1, 0, 1))


def odeme_denetle(g: Giris, dizeler: list | None = None) -> list:
    """[(bolum, dize, geciyor_mu)] -- Odeme alanindaki yayimlanmis bolumler.

    Cince capasi olan dize yalniz o Cince odeme bolumunde gectiginde, gectigi
    grupta (ve komsularinda) aranir; Cince yoksa odeme oraya dusmemistir ve
    bulgu yazilmaz. Capasiz dizeler bolum metninde toplu aranir ve yalniz
    hicbiri gecmiyorsa bulgu olur: cok dizeli bir girisin her odemesi her
    dizeyi tekrar etmez.
    """
    dizeler = g.dizeler if dizeler is None else dizeler
    out = []
    ipucu = paragraf_ipuclari(g.odeme)
    for n in g.odeme_bolumleri():
        if n not in yayimlanmis():
            continue
        gr = gruplar(n)
        if ipucu.get(n):
            # Odeme alani bu bolum icin ¶ veriyorsa yalniz o gruplara (+-1) bakilir.
            yakin = {k + i for k in ipucu[n] for i in (-1, 0, 1)}
            gr = {k: v for k, v in gr.items() if k in yakin}
        metin = None
        capasiz = []
        ayni_capa = {}  # zh -> [(dize, geciyor)]: ayni Cinceye bagli dizeler secenektir
        for d in dizeler or []:
            if not d.kapsar(n):
                continue
            zh = zh_norm(d.zh)
            if not zh:
                capasiz.append(d)
                continue
            if len(zh) < ODEME_EN_AZ:
                continue
            ustler = [u for u in {zh_norm(x.zh) for x in dizeler} if zh in u and u != zh]
            yerler = _zh_gruplari(gr, zh)
            if ustler:
                # Alt capa ('掌握' < '魔药的关键不是掌握…'): yalniz ust capa bu
                # bolumde geciyorsa ve ust capanin disinda gectigi gruplarda.
                if not any(_zh_gruplari(gr, u) for u in ustler):
                    continue
                yerler = [k for k in yerler
                          if zh in _zh_disinda(zh_norm(gr[k]["ZH"]), ustler)]
            if yerler:
                ayni_capa.setdefault(zh, []).append(
                    (d.tr, any(tr_gecer(d.tr, _komsu_tr(gr, k)) for k in yerler)))
        for secenekler in ayni_capa.values():
            if any(gecti for _, gecti in secenekler):
                out += [(n, tr, True) for tr, gecti in secenekler if gecti]
            else:
                out += [(n, tr, False) for tr, _ in secenekler]
        if capasiz:
            metin = "\n".join(grup["TR"] for grup in gr.values())
            gecen = [d for d in capasiz if tr_gecer(d.tr, metin)]
            if gecen:
                out += [(n, d.tr, True) for d in gecen]
            else:
                out += [(n, d.tr, False) for d in capasiz]
    return out


IZLE_EN_AZ = 4  # daha kisa Cince karsiliklar her yerde gecer
ODEME_EN_AZ = 2  # tek karakterlik capa ('否', '捏') odeme bolumunde de genel
# Odeme disindaki bolumlerde yalniz bu uzunluktaki (fiilen cumleye ozgu)
# capalar izlenir; '年轻女士' gibi kisa genel ifadeler orada yanki degildir.
IZLE_SERBEST = 8


def izle(g: Giris, dizeler: list | None = None, bolumler=None) -> list:
    """[(bolum, ¶, dize, zh)] -- Cince tekrar ediyor, Turkce dize o grupta (ve komsularinda) yok.

    Kurulum ve odeme bolumleri atlanir (odeme_denetle bakar). Kalan
    yayimlanmis bolumlerde yalniz IZLE_SERBEST karakterlik capalar izlenir.
    """
    dizeler = g.dizeler if dizeler is None else dizeler
    atla = set(g.kurulum_bolumleri()) | set(g.odeme_bolumleri())
    out = []
    for d in dizeler or []:
        zh = zh_norm(d.zh)
        if len(zh) < max(IZLE_EN_AZ, IZLE_SERBEST):
            continue
        for n in sorted(bolumler or yayimlanmis()):
            if n in atla or not d.kapsar(n):
                continue
            gr = gruplar(n)
            # Ayni Cinceye bagli, bu bolumu kapsayan dizeler secenektir.
            secenekler = [x.tr for x in dizeler if zh_norm(x.zh) == zh and x.kapsar(n)]
            for k in _zh_gruplari(gr, zh):
                komsu = _komsu_tr(gr, k)
                if not any(tr_gecer(tr, komsu) for tr in secenekler):
                    out.append((n, k, d.tr, d.zh))
    return out


# ------------------------------------------------------------------ bolume dusen girisler (sablon girdisi)

# Bicim ve Gorunur ayrim girisleri roman boyunca suren adlandirma/hitap
# kararlaridir (Kaptan -> Kaptanım, Rol İfası): capalari genel olsa da secilir.
SUREKLI_TURLER = ("Biçim", "Görünür ayrım")
YAYGIN_ESIK = 0.05  # romanin bu oranindan fazla bolumunde gecen Cince capa geneldir


@lru_cache(maxsize=1)
def _zh_bolumler() -> dict:
    try:
        return {n: zh_norm(b.metin) for n, b in lotm.bolum_sozlugu(lotm.bolumler_zh()).items()}
    except (FileNotFoundError, OSError):
        return {}


@lru_cache(maxsize=None)
def yayginlik(zh: str) -> float:
    z = _zh_bolumler()
    return sum(zh in m for m in z.values()) / max(len(z), 1)


def bolum_secimi(defter: dict, no: int, zh_metin: str | None = None, ek: tuple = ()) -> list:
    """[(Giris, neden)] -- bolumu ilgilendiren girisler, numara sirasiyla.
    Sablon (yanki_bolum.md), sadakat ve okuma ayni secimi kullanir.

    1) Kurulum ya da Odeme alani bu bolumu aniyor.
    2) Girisin bu bolumu kapsayan bir dizesinin Cince capasi bolum kaynaginda
       geciyor; capa genel ise (romanin %5'inden fazlasinda) yalniz Bicim /
       Gorunur ayrim girislerinde.
    """
    z = zh_norm(zh_metin if zh_metin is not None else _zh_bolumler_ham(no))
    out = []
    for g in defter.values():
        if no in set(g.kurulum_bolumleri()) | set(g.odeme_bolumleri()):
            out.append((g, "bölüm numarası"))
            continue
        surekli = g.tur in SUREKLI_TURLER
        for d in g.dizeler or []:
            zh = zh_norm(d.zh)
            if (len(zh) >= ODEME_EN_AZ and d.kapsar(no) and zh in z
                    and (surekli or yayginlik(zh) <= YAYGIN_ESIK)):
                out.append((g, f"Çince «{d.zh}»"))
                break
    secilen = {g.no for g, _ in out}
    out += [(defter[n], "elle eklendi") for n in ek if n in defter and n not in secilen]
    return sorted(out, key=lambda x: x[0].no)


def defter_blogu(defter: dict, no: int, ek: tuple = (), not_: str = "",
                 zh_metin: str | None = None) -> str:
    """Model girdisine <yanki_defteri> (sadakat, okuma); secim bos ise bos dize."""
    secilen = bolum_secimi(defter, no, zh_metin, ek)
    if not secilen:
        return ""
    return ("<yanki_defteri>\n" + (f"{not_}\n\n" if not_ else "")
            + "\n\n".join(g.blok for g, _ in secilen) + "\n</yanki_defteri>")


def _zh_bolumler_ham(no: int) -> str:
    try:
        b = lotm.bolum_sozlugu(lotm.bolumler_zh()).get(no)
    except (FileNotFoundError, OSError):
        return ""
    return b.metin if b else ""


def bolum_defteri(defter: dict, no: int, zh_metin: str | None = None) -> str:
    secilen = bolum_secimi(defter, no, zh_metin)
    satirlar = [f"# Yankı Defteri — {no}. bölümü ilgilendiren girişler", "",
                f"{len(secilen)} / {len(defter)} giriş. Seçim: Kurulum/Ödeme bu bölümü anıyor ya da girişin "
                "Çince çapası bölüm kaynağında geçiyor (genel çapalar yalnız Biçim / Görünür ayrım girişlerinde). "
                "Tam defter `Tools/Voice_Maps/Echo_Notes.md`: yeni giriş önermeden önce orada ara.", ""]
    for g, neden in secilen:
        satirlar += [f"<!-- seçim: {neden} -->", g.blok, ""]
    return "\n".join(satirlar).rstrip() + "\n"


# ------------------------------------------------------------------ yeniden yazma

def donmus_blogu(dizeler: list, not_: str = "") -> list:
    satirlar = ["- **Donmuş:**" if dizeler else "- **Donmuş:** —"]
    satirlar += [d.satir() for d in dizeler]
    if not_.strip():
        satirlar.append(f"- **Donmuş notu:** {not_.strip()}")
    return satirlar


def blogu_yaz(blok: str, dizeler: list, not_: str = "") -> str:
    """Girisin Donmus (+ alt maddeleri) ve Donmus notu satirlarini yenisiyle degistirir."""
    satirlar, out, i, yazildi = blok.split("\n"), [], 0, False
    while i < len(satirlar):
        a = ALAN.match(satirlar[i])
        if a and a[1].strip() in ("Donmuş", "Donmuş notu"):
            i += 1
            while i < len(satirlar) and ALT_MADDE.match(satirlar[i]):
                i += 1
            if not yazildi:
                out += donmus_blogu(dizeler, not_)
                yazildi = True
            continue
        out.append(satirlar[i])
        i += 1
    return "\n".join(out)


def kesinlestir(giris: str) -> str:
    """Serbest Donmus'u (yalniz tirnakli dizeler) kesin bicime cevirir; kesin ya
    da cevrilemeyen giris aynen doner (sonra `yanki.py tam`). Numarasiz
    ('### # ·') sablon G girisi de olur."""
    g = next(iter(girisler(re.sub(r"^### #?\d*\s*·", "### #0 ·", giris, count=1)).values()), None)
    m = mekanik(g) if g else None
    if not m:
        return giris
    dizeler, not_ = m
    return blogu_yaz(giris, dizeler, not_)


def defteri_yaz(metin: str, degisiklikler: dict) -> str:
    """{no: (dizeler, not)} -> yeni defter metni (yalniz o girislerin blogu degisir)."""
    eski = girisler(metin)
    for no, (dizeler, not_) in degisiklikler.items():
        if no in eski:
            metin = metin.replace(eski[no].blok, blogu_yaz(eski[no].blok, dizeler, not_), 1)
    return metin


# ------------------------------------------------------------------ model icin baglam

BAGLAM_SINIRI = 12
BAGLAM_BOLUM = 4


def baglam(g: Giris) -> list:
    """[(bolum, ¶, ZH, TR)] -- adayi iceren ya da ¶ ipucuyla gosterilen kurulum gruplari."""
    ham_adaylar = tirnakli(g.donmus_ham) or [d.tr for d in g.dizeler or []]
    adaylar = []
    for a in ham_adaylar:
        adaylar.append(a)
        if " / " in a:
            adaylar.extend(p.strip() for p in a.split(" / ") if p.strip())
    ipucu = paragraf_ipuclari(g.kurulum)
    for n, p_set in paragraf_ipuclari(g.donmus_ham).items():
        ipucu.setdefault(n, set()).update(p_set)
    eslesen, gosterilen = [], []
    for n in [n for n in g.kurulum_bolumleri() if n in yayimlanmis()][:BAGLAM_BOLUM]:
        yakin = {k + i for k in ipucu.get(n, ()) for i in (-1, 0, 1)}
        for k, grup in gruplar(n).items():
            kayit = (n, k, grup["ZH"], grup["TR"])
            if any(tr_gecer(a, grup["TR"]) for a in adaylar):
                eslesen.append(kayit)
            elif k in yakin:
                gosterilen.append(kayit)
    secilen = (eslesen + gosterilen)[:BAGLAM_SINIRI]
    return sorted(secilen, key=lambda x: (x[0], x[1]))


ISTEM = """\
Görev: Yankı Defteri'ndeki tek bir girişin **Donmuş** alanını, bir betiğin denetleyebileceği kesin biçime çevir.

Yankı Defteri, bir çeviri kararının yüzlerce bölüm sonra geri döneceği yerleri kaydeder. **Donmuş** alanı, çevirinin değişmemesi gereken Türkçe sözcükleri söyler. Betik her dizeyi yayımlanmış Türkçe metinde, Çince karşılığını da aynı ¶ grubunun Çincesinde arayacak.

Kurallar:
1. Bir dize, Donmuş alanında açıkça dondurulan (çoğunlukla tırnak içinde verilen) Türkçe sözcük öbeğidir. Açıklama, gerekçe, sahne tarifi, başka girişe gönderme dize değildir; bunlar `not` alanına girer.
2. `tr`: Donmuş'taki dize. Aşağıdaki Türkçe metinde bu biçimiyle geçmiyorsa, metinde gerçekten geçen biçimi kullan (harfi harfine kopyala). Ek alarak çekimlenen bir fiil ya da ad için sonuna `-` koyarak gövde verebilirsin (`yakalan-`). Uzun bir dizeyi kısaltma; Donmuş'ta `...` varsa koru.
3. `bas` / `son`: yalnızca Donmuş alanı bir dizeyi açıkça bir bölüm aralığına bağlıyorsa doldur ("19'a kadar" → son 19, "25'ten itibaren" → bas 25). Yoksa null.
4. `zh`: Türkçe dizenin geçtiği ¶ grubunun Çincesinden, ona karşılık gelen en kısa kesintisiz parça. Çince metinden harfi harfine kopyala. Uygun grup verilmemişse ya da karşılık yoksa "".
5. Giriş belirli sözcükleri değil bir biçimi, kalıbı ya da hitap değişimini tarif ediyorsa ve tırnaklı bir sözcük bile çıkarılamıyorsa `dizeler: []` ve `denetlenemez: true` ver. Tarif içinde denetlenebilir sözcükler varsa (ör. "Kaptan" 134'e kadar, "Kaptanım" 135'ten itibaren) onları dize yap.
6. `not`: Donmuş alanında olup dizelere girmeyen her bilgi (kapsam, gerekçe, kullanıcı kararı, tarih), kısa ve eksiksiz, Türkçe. Bilgi uydurma, bilgi atma.
{oneri}
Dosya okuma ya da araç kullanma; gereken her şey bu mesajda. Yanıt yalnızca tek bir JSON nesnesi olsun, başka hiçbir şey yazma:
{{"dizeler": [{{"tr": "...", "bas": null, "son": null, "zh": "..."}}], "not": "...", "denetlenemez": false}}

<giris>
{blok}
</giris>

<kurulum_metni>
{baglam}
</kurulum_metni>
"""

ONERI = """7. Betik bu girişten şu dizeleri ayıkladı: {dizeler}. Bunları koru; her birine `zh` bul. Bir dize metinde başka biçimde geçiyorsa `tr`'yi metindeki biçime uydur.
"""


def istem_kur(g: Giris, gruplar_: list | None = None) -> str:
    gruplar_ = baglam(g) if gruplar_ is None else gruplar_
    if gruplar_:
        govde = "\n\n".join(f"[{n} ¶{k}]\nZH: {zh}\nTR: {tr}" for n, k, zh, tr in gruplar_)
    else:
        govde = "(Kurulum bölümü yayımlanmamış ya da ilgili paragraf bulunamadı; zh alanlarını boş bırak.)"
    m = mekanik(g)
    oneri = ONERI.format(dizeler=json.dumps([d.tr for d in m[0]], ensure_ascii=False)) if m else ""
    return ISTEM.format(oneri=oneri, blok=g.blok, baglam=govde)


def cevap_coz(metin: str) -> dict:
    """Model cevabindaki JSON -> {"dizeler": [Dize], "not": str, "denetlenemez": bool}."""
    bas, son = metin.find("{"), metin.rfind("}")
    if bas < 0 or son < bas:
        raise ValueError("JSON yok")
    v = json.loads(metin[bas:son + 1])
    dizeler = []
    for d in v.get("dizeler") or []:
        tr = str(d.get("tr") or "").strip().strip("«»\"'“”").strip()
        if not tr:
            continue

        def sayi(x):
            return int(x) if isinstance(x, (int, float)) or (isinstance(x, str) and x.isdigit()) else None
        dizeler.append(Dize(tr, sayi(d.get("bas")), sayi(d.get("son")), str(d.get("zh") or "").strip()))
    return {"dizeler": dizeler, "not": str(v.get("not") or "").strip(),
            "denetlenemez": bool(v.get("denetlenemez"))}


# ------------------------------------------------------------------ model cagrisi

def model_cagir(istem: str, model: str, efor: str | None, sure: int = 600, motor: str = "claude") -> dict:
    """claude (-p --output-format json) ya da antigravity/codex (motorlar.calistir)."""
    import motorlar
    t = time.time()
    if motor != "claude":
        with tempfile.TemporaryDirectory(prefix="yanki-") as bos:
            s = motorlar.calistir(istem, motor=motor, sure=sure, cwd=Path(bos),
                                  motor_model=model or None)
        return {"metin": s.metin, "maliyet": 0.0, "sure": time.time() - t,
                "hata": "" if s.ok else s.hata}
    komut = motorlar._komut_bol("LOTM_CLAUDE", "claude -p")
    komut += ["--output-format", "json", "--model", model]
    if efor:
        komut += ["--effort", efor]
    with tempfile.TemporaryDirectory(prefix="yanki-") as bos:
        try:
            p = motorlar.claude_calistir(komut, istem, sure, Path(bos))
        except Exception as e:  # zaman asimi, komut yok
            return {"metin": "", "maliyet": 0.0, "sure": time.time() - t, "hata": str(e)[:300]}
    try:
        v = json.loads(p.stdout)
    except json.JSONDecodeError:
        return {"metin": p.stdout, "maliyet": 0.0, "sure": time.time() - t,
                "hata": "" if p.returncode == 0 else (p.stderr or p.stdout)[-300:]}
    return {"metin": v.get("result") or "", "maliyet": float(v.get("total_cost_usd") or 0.0),
            "sure": time.time() - t, "hata": (v.get("result") or "")[-300:] if v.get("is_error") else ""}


def donustur_bir(g: Giris, model: str, efor: str | None, motor: str = "claude") -> dict:
    gruplar_ = baglam(g)
    cagri = model_cagir(istem_kur(g, gruplar_), model, efor, motor=motor)
    kayit = {"no": g.no, "baslik": g.baslik, "tur": g.tur, "oncelik": g.oncelik,
             "mekanik": mekanik(g) is not None, "baglam": len(gruplar_),
             "maliyet": cagri["maliyet"], "sure": round(cagri["sure"], 1),
             "hata": cagri["hata"], "ham": cagri["metin"]}
    if cagri["hata"] or re.search(r"hit your .*limit|out of usage credits|rate limit", cagri["metin"][:300], re.I):
        kayit["hukum"] = "hata"
        kayit["hata"] = kayit["hata"] or cagri["metin"][:300]
        return kayit
    try:
        c = cevap_coz(cagri["metin"])
    except (ValueError, json.JSONDecodeError) as e:
        kayit.update(hukum="json-bozuk", hata=str(e))
        return kayit
    sonuclar = dogrula(g, c["dizeler"])
    kayit.update(
        dizeler=[asdict(d) for d in c["dizeler"]], not_=c["not"], denetlenemez=c["denetlenemez"],
        sonuclar=[dict(tr=s.tr, zh=s.zh, durum=s.durum, zh_durum=s.zh_durum,
                       yerler=s.tr_yerler[:5]) for s in sonuclar],
        hukum=hukum(sonuclar, c["denetlenemez"] and not c["dizeler"]),
    )
    return kayit


def donustur(nolar: list, model: str, efor: str | None, klasor: Path,
             paralel: int = 4, motor: str = "claude") -> list:
    defter = defter_oku()
    secilen = [defter[n] for n in nolar if n in defter]
    klasor.mkdir(parents=True, exist_ok=True)

    def is_(g):
        yol = klasor / f"{g.no}.json"
        if yol.exists():  # yeniden calistirma tamamlanmis isi tekrar odemesin
            return json.loads(yol.read_text(encoding="utf-8"))
        k = donustur_bir(g, model, efor, motor=motor)
        if k["hukum"] != "hata":
            lotm.atomik_yaz(yol, json.dumps(k, ensure_ascii=False, indent=1))
        print(f"  #{g.no:<4} {k['hukum']:<12} {k.get('sure', 0):>5}s  ${k.get('maliyet', 0):.4f}", flush=True)
        return k

    # Hizalamalar iplikler arasinda paylasilsin diye once seri olarak isit.
    for g in secilen:
        baglam(g)
    with ThreadPoolExecutor(max_workers=paralel) as ex:
        return list(ex.map(is_, secilen))


# ------------------------------------------------------------------ pilot

YAPILANDIRMALAR = {
    "haiku-high": ("claude", "haiku", "high"),
    "sonnet-low": ("claude", "sonnet", "low"),
    "sonnet-medium": ("claude", "sonnet", "medium"),
    "agy-sonnet-low": ("antigravity", "claude-sonnet-5-5-low", None),
    "agy-sonnet-medium": ("antigravity", "claude-sonnet-5-5-medium", None),
    "agy-hydrogen-low": ("antigravity", "gemini-4-hydrogen-low", None),
    "agy-hydrogen-high": ("antigravity", "gemini-4-hydrogen-high", None),
    "agy-carbon-low": ("antigravity", "gemini-4-carbon-low", None),
}
VARSAYILAN_PILOT = ("haiku-high", "sonnet-low", "sonnet-medium")


def sinif(g: Giris) -> str:
    if g.kesin:
        return "kesin"
    if not any(n in yayimlanmis() for n in g.kurulum_bolumleri()):
        return "bekliyor"
    return "mekanik" if mekanik(g) else "serbest"


def ornek_sec(defter: dict, n: int) -> list:
    """Siniflara orantili, defter boyunca esit aralikli (tekrarlanabilir) ornek."""
    gruplu = {}
    for g in defter.values():
        gruplu.setdefault(sinif(g), []).append(g.no)
    gruplu.pop("kesin", None)
    # Serbest girisler zor olan; ornegin yarisi onlardan.
    paylar = {"serbest": n // 2, "mekanik": n * 3 // 10}
    paylar["bekliyor"] = n - sum(paylar.values())
    out = []
    for ad, pay in paylar.items():
        liste = sorted(gruplu.get(ad, []))
        if not liste:
            continue
        adim = max(1, len(liste) / max(pay, 1))
        out += [liste[int(i * adim)] for i in range(min(pay, len(liste)))]
    return sorted(set(out))


def pilot_ozeti(sonuclar: dict) -> str:
    satirlar = ["# Yankı pilotu", "",
                "| yapılandırma | giriş | geçti | kısmi | kaldı | bekliyor | denetlenemez | json/hata "
                "| TR bulundu | ZH doğru | maliyet $ | ort. sn |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for ad, kayitlar in sonuclar.items():
        say = {}
        for k in kayitlar:
            say[k["hukum"]] = say.get(k["hukum"], 0) + 1
        dz = [s for k in kayitlar for s in k.get("sonuclar", []) if s["durum"] in ("tr-var", "tr-yok")]
        tr_var = sum(s["durum"] == "tr-var" for s in dz)
        zh_ok = sum(s["zh_durum"] in ("doğru", "komşu") for s in dz if s["durum"] == "tr-var")
        maliyet = sum(k.get("maliyet", 0) for k in kayitlar)
        sure = sum(k.get("sure", 0) for k in kayitlar) / max(len(kayitlar), 1)
        satirlar.append(
            f"| {ad} | {len(kayitlar)} | {say.get('geçti', 0)} | {say.get('kısmi', 0)} | {say.get('kaldı', 0)} "
            f"| {say.get('bekliyor', 0)} | {say.get('denetlenemez', 0)} "
            f"| {say.get('json-bozuk', 0) + say.get('hata', 0)} | {tr_var}/{len(dz)} | {zh_ok}/{tr_var} "
            f"| {maliyet:.3f} | {sure:.0f} |")
    satirlar += ["", "## Giriş giriş", ""]
    adlar = list(sonuclar)
    satirlar.append("| # | sınıf | tür | " + " | ".join(adlar) + " |")
    satirlar.append("|---|---|---|" + "---|" * len(adlar))
    nolar = sorted({k["no"] for v in sonuclar.values() for k in v})
    dizin = {ad: {k["no"]: k for k in v} for ad, v in sonuclar.items()}
    for no in nolar:
        ilk = next(dizin[a][no] for a in adlar if no in dizin[a])
        sinif_ = "mekanik" if ilk["mekanik"] else ("bekliyor" if not ilk["baglam"] else "serbest")
        hucreler = []
        for a in adlar:
            k = dizin[a].get(no)
            if not k:
                hucreler.append("")
                continue
            d = "; ".join(
                f"«{x['tr']}»" + (f" `{x['bas'] or ''}–{x['son'] or ''}`" if x['bas'] or x['son'] else "")
                + (f" ← {x['zh']}" if x['zh'] else "") for x in k.get("dizeler", []))
            hucreler.append(f"**{k['hukum']}** {d}".replace("|", "\\|"))
        satirlar.append(f"| {no} | {sinif_} | {ilk['tur']} | " + " | ".join(hucreler) + " |")
    return "\n".join(satirlar) + "\n"


def pilot(nolar: list, yapilandirmalar: list, paralel: int) -> Path:
    klasor = RAPOR / "pilot"
    sonuclar = {}
    for ad in yapilandirmalar:
        motor, model, efor = YAPILANDIRMALAR[ad]
        print(f"== {ad} ({len(nolar)} giriş)", flush=True)
        sonuclar[ad] = donustur(nolar, model, efor, klasor / ad, paralel, motor=motor)
    yol = klasor / "OZET.md"
    lotm.atomik_yaz(yol, pilot_ozeti(sonuclar))
    return yol


def oneri(yapilandirma: str, yalniz_gecen: bool = True) -> tuple:
    """Pilot ciktisindan onerilen defter + fark; gercek deftere yazmaz."""
    klasor = RAPOR / "pilot" / yapilandirma
    metin = DEFTER.read_text(encoding="utf-8")
    degisiklik = {}
    for yol in sorted(klasor.glob("*.json")):
        k = json.loads(yol.read_text(encoding="utf-8"))
        if "dizeler" not in k or (yalniz_gecen and k["hukum"] not in ("geçti", "denetlenemez", "bekliyor")):
            continue
        degisiklik[k["no"]] = ([Dize(**d) for d in k["dizeler"]], k.get("not_", ""))
    yeni = defteri_yaz(metin, degisiklik)
    cikti = RAPOR / f"Echo_Notes.{yapilandirma}.md"
    fark = RAPOR / f"Echo_Notes.{yapilandirma}.diff"
    lotm.atomik_yaz(cikti, yeni)
    lotm.atomik_yaz(fark, "".join(difflib.unified_diff(
        metin.splitlines(True), yeni.splitlines(True), "Echo_Notes.md", cikti.name)))
    return cikti, fark, len(degisiklik)


def tam(yapilandirma: str, paralel: int) -> tuple:
    """Kesin olmayan butun girisleri donusturur (pilot klasorunu onbellek olarak
    kullanir), ozet + onerilen defter + fark + inceleme listesi yazar."""
    defter = defter_oku()
    nolar = sorted(n for n, g in defter.items() if not g.kesin)
    motor, model, efor = YAPILANDIRMALAR[yapilandirma]
    kayitlar = donustur(nolar, model, efor, RAPOR / "pilot" / yapilandirma, paralel, motor=motor)
    ozet = RAPOR / f"TAM_{yapilandirma}.md"
    lotm.atomik_yaz(ozet, pilot_ozeti({yapilandirma: kayitlar}))
    cikti, fark, n = oneri(yapilandirma)
    incele = [k for k in kayitlar if k["hukum"] not in ("geçti", "denetlenemez", "bekliyor")]
    satirlar = [f"# Elle bakılacak girişler ({yapilandirma})", "",
                "Önerilen deftere girmediler (kısmi / kaldı / json-bozuk / hata). "
                "Her biri için ya Donmuş'u elle kesin biçime çevir ya da `yanki.py donustur N` ile yeniden dene.", ""]
    for k in incele:
        satirlar.append(f"## #{k['no']} · {k['baslik']} · {k['hukum']}")
        for x in k.get("sonuclar", []):
            if x["durum"] == "tr-yok" or x["zh_durum"] not in ("doğru", "komşu", "-"):
                satirlar.append(f"- «{x['tr']}» ← {x['zh'] or '—'}: {x['durum']}, zh {x['zh_durum']}")
        if k.get("hata"):
            satirlar.append(f"- hata: {k['hata'][:200]}")
        satirlar.append("")
    liste = RAPOR / f"INCELE_{yapilandirma}.md"
    lotm.atomik_yaz(liste, "\n".join(satirlar))
    return ozet, cikti, fark, liste, n, len(incele)


def denetle(defter: dict, bolum: int | None = None) -> int:
    """Bulgulu giris sayisi; bulgular '✗' ile basilir (sonra'nin zincir ozeti onlari alir).

    bolum verilirse yalniz o bolume ait bulgular: bolum girisin kurulumundaysa
    kurulum dogrulamasi (Turkce bulunamayan dize), odemesindeyse o bolumdeki
    odeme denetimi, ikisi de degilse izle. Yalniz Cince capasi eksik giris
    (defter verisi, bolumun sorunu degil) bolum kipinde bildirilmez.
    """
    sorun = 0
    for g in defter.values():
        if not g.kesin:
            if not bolum:
                sorun += 1
                print(f"#{g.no} · {g.baslik} · serbest biçim")
                print("    ✗ Donmuş kesin biçimde değil (yanki.py tam / donustur)")
            continue
        kurulum, odeme = set(g.kurulum_bolumleri()), set(g.odeme_bolumleri())
        satirlar = []
        if not bolum or bolum in kurulum:
            for x in dogrula(g):
                if x.durum == "tr-yok":
                    satirlar.append(f"    ✗ kurulum «{x.tr}»: Türkçe bulunamadı")
                elif not bolum and x.zh_durum in ("hizasız", "yok"):
                    satirlar.append(f"    ✗ kurulum «{x.tr}»: zh {x.zh_durum}")
        if not bolum or bolum in odeme:
            for n, tr, gecti in odeme_denetle(g):
                if not gecti and (not bolum or n == bolum):
                    satirlar.append(f"    ✗ ödeme {n}: «{tr}» geçmiyor")
        for n, k, tr, zh in izle(g, bolumler=[bolum] if bolum else None):
            satirlar.append(f"    ✗ sapma {n} ¶{k}: {zh} var, «{tr}» yok")
        if not satirlar:
            continue
        sorun += 1
        print(f"#{g.no} · {g.baslik} · {g.tur} · {g.oncelik}")
        print("\n".join(satirlar))
    return sorun


# ------------------------------------------------------------------ cli

def _nolar(s: str) -> list:
    out = []
    for a, b in re.findall(r"(\d+)(?:-(\d+))?", s):
        out += list(range(int(a), int(b or a) + 1))
    return out


def ana(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = ap.add_subparsers(dest="komut", required=True)
    alt.add_parser("ozet")
    p = alt.add_parser("goster")
    p.add_argument("no", type=int)
    p = alt.add_parser("denetle")
    p.add_argument("--bolum", type=int)
    p = alt.add_parser("donustur")
    p.add_argument("nolar")
    p.add_argument("--motor", default="claude")
    p.add_argument("--model", default="sonnet")
    p.add_argument("--efor", default="low")
    p.add_argument("--paralel", type=int, default=4)
    p = alt.add_parser("pilot")
    p.add_argument("--ornek", type=int, default=30)
    p.add_argument("--nolar", default="")
    p.add_argument("--yapilandirma", default=",".join(VARSAYILAN_PILOT))
    p.add_argument("--paralel", type=int, default=4)
    p = alt.add_parser("tam")
    p.add_argument("--yapilandirma", default="agy-hydrogen-high")
    p.add_argument("--paralel", type=int, default=6)
    p = alt.add_parser("oneri")
    p.add_argument("yapilandirma")
    p.add_argument("--hepsi", action="store_true", help="dogrulamadan gecmeyenleri de yaz")
    a = ap.parse_args(argv)

    if not DEFTER.exists():
        print(f"Yankı Defteri yok, denetim yapılmadı: {DEFTER}")
        return 0 if a.komut == "denetle" else 2
    defter = defter_oku()
    if a.komut == "ozet":
        say = {}
        for g in defter.values():
            say[sinif(g)] = say.get(sinif(g), 0) + 1
        print(f"{len(defter)} giriş · yayımlanmış bölüm: {len(yayimlanmis())}")
        for ad in ("kesin", "mekanik", "serbest", "bekliyor"):
            print(f"  {ad:<9} {say.get(ad, 0)}")
        return 0
    if a.komut == "goster":
        g = defter[a.no]
        print(f"#{g.no} · {g.baslik} · {g.tur} · {g.oncelik} · {g.durum} · sınıf: {sinif(g)}")
        print(f"  kurulum: {g.kurulum_bolumleri()}  ipucu: {paragraf_ipuclari(g.kurulum)}")
        print(f"  ödeme:   {g.odeme_bolumleri()}")
        print(f"  tırnaklı: {tirnakli(g.donmus_ham)}")
        print(f"  mekanik: {mekanik(g)}")
        for n, k, zh, tr in baglam(g):
            print(f"  [{n} ¶{k}] ZH: {zh[:80]}\n             TR: {tr[:80]}")
        return 0
    if a.komut == "denetle":
        sorun = denetle(defter, a.bolum)
        print(f"{sorun} girişte bulgu" + (f" (bölüm {a.bolum})" if a.bolum else ""))
        return 1 if sorun else 0
    if a.komut == "donustur":
        klasor = RAPOR / "donustur" / f"{a.motor}-{a.model}-{a.efor or 'yok'}"
        donustur(_nolar(a.nolar), a.model, a.efor or None, klasor, a.paralel, motor=a.motor)
        print(f"-> {klasor}")
        return 0
    if a.komut == "pilot":
        nolar = _nolar(a.nolar) if a.nolar else ornek_sec(defter, a.ornek)
        print(f"örnek: {','.join(map(str, nolar))}")
        print(f"-> {pilot(nolar, [y for y in a.yapilandirma.split(',') if y], a.paralel)}")
        return 0
    if a.komut == "tam":
        ozet, cikti, fark, liste, n, k = tam(a.yapilandirma, a.paralel)
        print(f"özet: {ozet}\n{n} giriş önerilen deftere -> {cikti}\n  fark: {fark}\n"
              f"{k} giriş elle bakılacak -> {liste}")
        return 0
    if a.komut == "oneri":
        cikti, fark, n = oneri(a.yapilandirma, not a.hepsi)
        print(f"{n} giriş -> {cikti}\n  fark: {fark}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(ana())
