#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inceleme_sunucu.py -- 5_inceleme.md icin yerel inceleme sayfasi.

Tek kaynak .md dosyasidir: sayfa her tusta kutulari ve ✓ satirini dosyaya
geri yazar; 'sonra.py N --kararlar' eskisi gibi calisir, dosya elle de
duzenlenebilir (sayfa her istekte dosyayi yeniden okur).

Sayfa: bir seferde bir madde; ✗/✓ satirlari degisen sozcukler isaretli,
Neden, metni cakisan oneriler, butun TR paragrafi ve hizali ZH
paragrafi; katman suzgeci, ilerleme.
Tuslar: k kabul · r ret · h hep · e ✓'yi duzenle · → / ← gezin · u geri al ·
A (Shift+a) uygula ve sonraki bolum.

Uygulananlar (7 Kas): hattin kendisi yazdigi KESIN ve otomatik (okuma 1.6)
duzeltmeler de listenin sonunda, "0. Uygulananlar" suzgecinde gorunur;
sayaca girmez. g o duzeltmeyi geri alinacak diye isaretler (dosyada
'[x] geri al'), Uygula ✓'yi ✗'ye dondurur. Otomatik olanlarin kabul/geri
alma orani istatistige yazilir.

Uygula (7 Kas): sayfadaki dugme ya da A, o bolumun kararlarini komut
satirindaki gibi uygular ('sonra.py N --kararlar'; ses_ayari dosyasinda
'ses_ayari.py N --kararlar'), sonra kuyruktaki bir sonraki bolumu ayni
sekmede acar. Kuyruk bittiyse sunucu kapanir (sekme kapatilmaya calisilir;
tarayici izin vermezse "bitti" yazar). Isaretsiz madde varsa once sorulur.

Şablon önerileri (27 Ara): bir bölümün kararları uygulanınca, sonraki bölüme
geçmeden 'sablon N oneriler' çalışır ve önerileri aynı sekmede açılır; A onları
da uygular ('sablon.py N --kararlar'). Öneri yoksa doğrudan sonraki bölüme
geçilir. Önerileri yarım kalan bölüm 'incele N' ile önerilerden sürer.
--sablonsuz bu aşamayı atlar.

Kuyruk: tek numara verilince o bolum + ondan sonraki, incelemesi hazir
(5_inceleme.md var) ve kararlari henuz islenmemis (5_kararlar.json yok ya da
inceleme ondan yeni) bolumler. Aralik/liste verilince yalniz onlar; islenmis
olanlar atlanir. --tek: kuyruk yok, yalniz o bolum.

Varsayilan olarak yalniz 127.0.0.1'e baglanir; harici bagimlilik yok (http.server).

Telefon (8 Ara): --tailscale (ya da LOTM_INCELE_TAILSCALE=1) bilgisayarin
Tailscale IPv4 adresine, --adres IP yerel ag adresine baglanir; port
varsayilani 8766. Bu kipte her istek Host basligi ve erisim anahtari ister:
anahtar Reports/.incele_jeton'da kalicidir (--yeni-jeton yeniler), ilk
acilista ?k=ANAHTAR cerez olarak 30 gun saklanir, sonra duz adres yeter.
Tarayici acilmaz; LOTM_NTFY_TOPIC ayarliysa sayfa hazir bildirimi gider.
Sayfanin altinda dokunmatik ekranlar icin gezinme/onay/geri al dugmeleri var.

Kullanim:
    ./calistir.sh incele 9                       9 ve sonraki hazir bolumler
    ./calistir.sh incele 20-25                   yalniz 20-25 (islenmisler atlanir)
    ./calistir.sh incele 9 --tek                 yalniz 9
    ./calistir.sh incele --dosya Reports/ses_ayari/Ch_72/inceleme.md --bolum 72
    ./calistir.sh incele 121 --tailscale         telefondan (Tailscale), port 8766
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import CookieError, SimpleCookie
from itertools import combinations
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))
sys.path.insert(0, str(BETIKLER / "harita"))

import bosta  # noqa: E402
from karar_yazimi import inceleme_kilidi, otomatik_gunluk  # noqa: E402
import sonra as S  # noqa: E402

KUTU = re.compile(r"\[(.)\] kabul(\s+)\[(.)\] ret(\s+)\[(.)\] hep")
ISARET = ("x", "X", "✓", "✔")
KILIT = threading.Lock()


# ------------------------------------------------------------------ dosya

def maddeler(metin: str) -> tuple:
    """([madde], toplu_kutu_var_mi, toplu_isaretli). Madde: k, katman, alanlar, kutular."""
    out, toplu_var, toplu = [], False, False
    for bolum in re.split(r"\n(?=## )", metin):
        baslik = bolum.split("\n", 1)[0][3:].strip()
        bas = bolum.split("\n### ", 1)[0]
        if "Bu bölümdeki işaretsiz" in bas:
            toplu_var = True
            toplu = bool(re.search(r"\[[xX✓✔]\] Bu bölümdeki işaretsiz", bas))
        for blok in re.split(r"\n(?=### K\d+ )", bolum)[1:]:
            h = re.match(r"### K(\d+) · (?:Ch_(\d+) · )?¶(\S+) · (\S+) · (.*)", blok)
            kutu = KUTU.search(blok)
            if not (h and kutu):
                continue

            def satir(on):
                m = re.search(rf"^{on} (.*)$", blok, re.M)
                return m.group(1) if m else ""
            out.append({"k": int(h.group(1)), "bolum": int(h.group(2)) if h.group(2) else None,
                        "p": h.group(3), "sinif": h.group(4), "kural": h.group(5).strip(),
                        "katman": re.sub(r"\s*\(\d+\)$", "", baslik),
                        "eski": satir("✗").replace(" ⏎ ", "\n"), "yeni": satir("✓").replace(" ⏎ ", "\n"),
                        "neden": satir("Neden:"), "kaynak": satir("Kaynak:"),
                        "ekler": [s for s in blok.splitlines()[1:]
                                  if s.startswith(("Dikkat:", "Ön:", "Sadakat:", "Okuma:", "Grup:", "Aynı değişiklik:", "Son bakış:"))],
                        "grup": int(g.group(1)) if (g := re.search(r"^Grup: K(\d+)", blok, re.M)) else None,
                        "on": satir("Ön:"), "onay": bool(re.search(r"^Ön: .*· onaylandı$", blok, re.M)),
                        "kabul": kutu.group(1) in ISARET, "ret": kutu.group(3) in ISARET,
                        "hep": kutu.group(5) in ISARET})
    return out, toplu_var, toplu


def madde_yaz(metin: str, k: int, kabul: bool, ret: bool, hep: bool, yeni: str | None,
              onay: bool | None = None) -> str:
    """K maddesinin kutularini (ve verildiyse ✓ satirini) degistirir; baska yere dokunmaz.
    onay: True/False, on-isaretli maddenin 'Ön:' satirina ' · onaylandı' ekler/kaldirir; None dokunmaz."""
    m = re.search(rf"(^### K{k} · .*?)(?=^### K\d+ |^## |\Z)", metin, re.M | re.S)
    if not m:
        raise KeyError(f"K{k} bulunamadi")
    blok = m.group(1)
    c = lambda b: "x" if b else " "  # noqa: E731
    blok = KUTU.sub(lambda x: f"[{c(kabul)}] kabul{x.group(2)}[{c(ret)}] ret{x.group(4)}[{c(hep)}] hep", blok, 1)
    if onay is not None:
        blok = re.sub(r"^(Ön: .*?)(?: · onaylandı)?$", lambda x: x.group(1) + (" · onaylandı" if onay else ""),
                      blok, count=1, flags=re.M)
    if yeni is not None:
        yeni_satir = "✓ " + S.tek_satir(yeni.strip())
        blok = re.sub(r"^✓ ?.*$", lambda _: yeni_satir, blok, count=1, flags=re.M)
        x = re.search(r"^✗ (.*)$", blok, re.M)
        if x and re.search(r"^Fark: ", blok, re.M):
            fark = "Fark: " + S.kelime_farki(x.group(1), S.tek_satir(yeni.strip()))
            blok = re.sub(r"^Fark: .*$", lambda _: fark, blok, count=1, flags=re.M)
    return metin[:m.start()] + blok + metin[m.end():]


def toplu_yaz(metin: str, isaret: bool) -> str:
    return re.sub(r"\[.\] Bu bölümdeki işaretsiz", f"[{'x' if isaret else ' '}] Bu bölümdeki işaretsiz", metin, count=1)


class IncelemeBayat(ValueError):
    pass


def surum(ham: bytes) -> str:
    return hashlib.sha256(ham).hexdigest()


def metni_coz(ham: bytes) -> str:
    return ham.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


# ------------------------------------------------------------------ baglam

def farklar(a: str, b: str) -> tuple:
    """Sozcuk duzeyi isaret: ([(tur, metin)] eski icin, ... yeni icin)."""
    x, y = re.findall(r"\S+|\s+", a), re.findall(r"\S+|\s+", b)
    sx, sy = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if op == "equal":
            sx.append(("=", "".join(x[i1:i2])))
            sy.append(("=", "".join(y[j1:j2])))
        else:
            if i2 > i1:
                sx.append(("-", "".join(x[i1:i2])))
            if j2 > j1:
                sy.append(("+", "".join(y[j1:j2])))
    return sx, sy


class Baglam:
    """Bolumun TR paragraflari ve hizali ZH gruplari (bir kez kurulur)."""

    def __init__(self, no: int | None):
        self.metin, self.bloklar, self.gruplar = "", [], {}
        if no is None:
            return
        yol = S.BOLUMLER / f"{no:04d}.md"
        if yol.exists():
            metin = yol.read_text(encoding="utf-8")
            self.metin = S.front_matter_ayir(metin)
            self.bloklar = S.tr_bloklari(metin)
        try:
            from gruplar import gruplar
            self.gruplar = gruplar(no, "tr")
        except Exception:  # hizalama yoksa yalniz TR gosterilir
            self.gruplar = {}

    def bul(self, madde: dict) -> dict:
        tr, zh, grup, vurgu = "", "", None, ""
        if madde.get("sinif") in ("EKLE", "DEGISTIR", "AD", "YANKI", "HARITA"):
            tr, vurgu = self._sablon_bul(madde)
        else:
            parca = S.bosluk(madde["eski"])[:40]
            if madde["p"].isdigit() and 1 <= int(madde["p"]) <= len(self.bloklar):
                tr = self.bloklar[int(madde["p"]) - 1]
            if parca and parca not in S.bosluk(tr):
                tr = next((b for b in self.bloklar if parca in S.bosluk(b)), tr)
        ara = S.bosluk(madde["eski"])[:40] if madde.get("sinif") not in ("EKLE", "DEGISTIR", "AD", "YANKI", "HARITA") else ""
        ara = ara if len(ara) >= 8 else S.bosluk(tr)[:40]
        if len(ara) >= 8:
            for k, g in self.gruplar.items():
                if ara in S.bosluk(g["TR"]):
                    grup, zh = k, g["ZH"]
                    break
        sonuc = {"tr": tr, "zh": zh, "hizalama_grup": grup}
        if vurgu:
            sonuc["vurgu"] = vurgu
        return sonuc

    def _sablon_bul(self, madde: dict) -> tuple[str, str]:
        """Sablon onerisi icin bolumde eslesen ilk paragrafi ve vurgulanacak sozu bulur."""
        if not self.bloklar:
            return "", ""
        sinif, yeni = madde.get("sinif"), madde.get("yeni", "")
        if sinif in ("EKLE", "DEGISTIR", "AD"):
            import sablon_oneri as O
            tr_ad = O.kalin(yeni)
            if tr_ad:
                for b in self.bloklar:
                    if O.metinde_mi(yeni, b):
                        return b, tr_ad.split("/")[0].strip().rstrip("-")
        elif sinif == "YANKI":
            m_donmus = re.search(r"^- \*\*Donmuş:\*\*(.*)((?:\n[ \t]+- .*)*)", yeni, re.M)
            if m_donmus:
                for d in re.findall(r'"([^"]+)"|“([^”]+)”|«([^»]+)»', m_donmus.group(1) + m_donmus.group(2)):
                    k = (d[0] or d[1] or d[2]).strip().rstrip("-").rstrip(".")
                    if not k:
                        continue
                    k_kucuk = S.lotm.tr_kucult(k)
                    for b in self.bloklar:
                        i = S.lotm.tr_kucult(b).find(k_kucuk)
                        if i >= 0:
                            return b, b[i:i + len(k)]
        elif sinif == "HARITA":
            # Ayar satirindaki ¶N oncelikli; yoksa metindeki ilk ¶N.
            m = re.search(r"Ayar:.*?¶(\d+)", yeni) or re.search(r"¶(\d+)", yeni)
            if m and 1 <= int(m.group(1)) <= len(self.bloklar):
                return self.bloklar[int(m.group(1)) - 1], ""
        return "", ""

    def cakisan_oneriler(self, maddeler: list) -> None:
        """Uygulamanin birebir aradigi eski metin araliklarini karsilastir."""
        konumlar = []
        for m in maddeler:
            eski = m["eski"]
            if not eski or eski == m["yeni"]:
                continue
            bas = self.metin.find(eski)
            aralik = None
            if bas >= 0 and self.metin.find(eski, bas + 1) == -1:
                aralik = bas, bas + len(eski)
            konumlar.append((m, aralik))

        for (m, a), (n, b) in combinations(konumlar, 2):
            if a is not None and b is not None:
                cakisma = max(a[0], b[0]) < min(a[1], b[1])
            else:
                # Eski raporlarda ayni paragraftaki birebir ayni ifadeyi bagli tut.
                cakisma = m["p"].isdecimal() and m["p"] == n["p"] and m["eski"] == n["eski"]
            if cakisma:
                m.setdefault("cakisanlar", []).append(n["k"])
                n.setdefault("cakisanlar", []).append(m["k"])


# ------------------------------------------------------------------ sunucu

# ------------------------------------------------------------------ kuyruk

class Kip:
    """Hangi inceleme dosyasi, nasil uygulanir, ne zaman 'islenmis' sayilir."""

    def __init__(self, ad: str, dosya_yolu: Path | None = None):
        self.ad = ad
        self.dosya_yolu = dosya_yolu
        if ad == "ses_ayari":
            import ses_ayari as A
            self.kok, self.dosya, self.betik, self.isaret = A.RAPOR, "inceleme.md", "ses_ayari.py", "uygulandi.json"
        elif ad == "sablon":  # sablon onerileri (sablon_oneri.py)
            import sablon as SB
            self.kok, self.dosya, self.betik, self.isaret = SB.RAPOR, "oneriler.md", "sablon.py", "oneriler_uygulandi.json"
        elif ad == "okuma":  # coklu okuma (okuma.py): tek inceleme.md
            import okuma as O
            self.kok, self.dosya, self.betik, self.isaret = O.RAPOR, "inceleme.md", "okuma.py", O.KARARLAR_ISLENDI
        else:
            self.kok, self.dosya, self.betik, self.isaret = S.RAPOR, "5_inceleme.md", "sonra.py", S.KARARLAR_ISLENDI

    def yol(self, no) -> Path:
        if self.ad == "okuma":
            if self.dosya_yolu is not None:
                return self.dosya_yolu
            return self.kok / str(no) / self.dosya
        return self.kok / f"Ch_{no}" / self.dosya

    def islenmis(self, no) -> bool:
        inc = self.yol(no)
        isaret = inc.parent / self.isaret
        if not inc.exists():
            return False
        if not isaret.exists():
            # 7 Kas'tan once islenenlerin isareti yok: karar istatistiginde satiri
            # varsa ve inceleme hem oturum basindaki istatistikten hem de ilk
            # 5_kararlar.json'dan (paylasilan TSV'nin baska bolumle guncellenmesi
            # yeni incelemeyi islenmis saymasin diye) eskiyse islenmis.
            if self.ad != "sonra" or no not in self.istatistikte() or self._ist_mtime is None:
                return False
            en_eski = self._en_eski_isaret()
            sinir = min(self._ist_mtime, en_eski) if en_eski is not None else self._ist_mtime
            return sinir >= inc.stat().st_mtime
        # sonra / okuma: inceleme sonradan yeniden isaretlendiyse yine bekliyor say.
        return isaret.stat().st_mtime_ns >= inc.stat().st_mtime_ns

    def _en_eski_isaret(self) -> float | None:
        if not hasattr(self, "_en_eski"):
            zamanlar = [p.stat().st_mtime for p in self.kok.glob(f"Ch_*/{self.isaret}") if p.is_file()]
            self._en_eski = min(zamanlar) if zamanlar else None
        return self._en_eski

    def istatistikte(self) -> set:
        if not hasattr(self, "_ist"):
            self._ist = set()
            self._ist_mtime = None
            if S.ISTATISTIK.exists():
                self._ist_mtime = S.ISTATISTIK.stat().st_mtime
                self._ist = {int(p[0]) for p in S.guncel_istatistik(S.ISTATISTIK)
                             if p[-2] in ("", "sonra")}
        return self._ist

    def hazirlar(self, sonra_: int) -> list:
        """sonra_'dan buyuk, incelemesi hazir ve islenmemis bolumler (sirali)."""
        if self.ad == "okuma":
            return []
        out = []
        for k in self.kok.glob("Ch_*"):
            m = re.fullmatch(r"Ch_(\d+)", k.name)
            if m and int(m.group(1)) > sonra_ and self.yol(int(m.group(1))).exists() \
                    and not self.islenmis(int(m.group(1))):
                out.append(int(m.group(1)))
        return sorted(out)

    def uygula(self, no) -> tuple:
        """(basarili mi, cikti) -- komut satirindaki --kararlar."""
        if self.ad == "okuma":
            cmd = [sys.executable, str(BETIKLER / self.betik), str(no), "--kararlar",
                   "--dosya", str(self.yol(no))]
        else:
            cmd = [sys.executable, str(BETIKLER / self.betik), str(no), "--kararlar"]
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=BETIKLER, timeout=600)
        cikti = (p.stdout.strip().splitlines() or [""])[-1] if p.returncode == 0 else \
            (p.stderr or p.stdout).strip()[-600:]
        return p.returncode == 0, cikti


def sablon_hazirla(no: int) -> tuple[bool, str]:
    """(bölümün karar bekleyen şablon önerisi var mı, hata notu).

    Gerekirse 'sablon.py N oneriler' çalıştırır. İşaretli ya da kararlardan
    sonra kurulmuş oneriler.md yeniden kurulmaz: elle düzenlenen ✓ kaybolmasın."""
    kip = Kip("sablon")
    yol = kip.yol(no)
    islendi = S.RAPOR / f"Ch_{no}" / S.KARARLAR_ISLENDI
    if not (yol.parent / "sohbet.md").is_file() or not islendi.is_file() or kip.islenmis(no):
        return False, ""
    import sablon_oneri as O
    try:
        maddeler_ = O.maddeleri_oku(yol.read_text(encoding="utf-8")) if yol.is_file() else []
        if not yol.is_file() or (not any(m["kabul"] or m["ret"] for m in maddeler_)
                                 and yol.stat().st_mtime_ns < islendi.stat().st_mtime_ns):
            p = subprocess.run([sys.executable, str(BETIKLER / kip.betik), str(no), "oneriler", "--yeniden"],
                               capture_output=True, text=True, cwd=BETIKLER, timeout=600)
            if p.returncode:
                return False, f"şablon önerileri hazırlanamadı: {(p.stderr or p.stdout).strip()[-400:]}"
            maddeler_ = O.maddeleri_oku(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return False, f"şablon önerileri hazırlanamadı: {type(e).__name__}: {e}"
    return any(m["sinif"] != "BILGI" for m in maddeler_), ""


class Oturum:
    """Sunucunun o an gosterdigi bolum ve kuyrugun geri kalani. Baglam
    (hizalama) bir sonraki bolum icin arka planda onceden kurulur.
    sablonlu: her bolumun kararlarindan sonra sablon onerileri de acilir."""

    sablonlu = False

    def __init__(self, kip: Kip | None, kuyruk: list, yol: Path | None = None, sablonlu: bool = False):
        self.kip, self.kuyruk = kip, list(kuyruk)
        self.ana_kip, self.sablonlu = kip, sablonlu
        self.no = self.kuyruk.pop(0) if self.kuyruk else None
        self.yol = yol or (kip.yol(self.no) if kip and self.no is not None else None)
        self._baglam, self._baglam_kilit = {}, threading.Lock()
        self.bitti, self.uygulananlar = False, []
        if sablonlu and self.no is not None and kip.islenmis(self.no):
            self.sablona_gec(self.no)  # yarım kalan öneriler
        self.baglam = self.baglam_al(self.no if isinstance(self.no, int) else None)
        self.onden_kur()

    def baglam_al(self, no):
        if not isinstance(no, int):
            no = None
        with self._baglam_kilit:
            if no not in self._baglam:
                self._baglam[no] = Baglam(no)
            return self._baglam[no]

    def onden_kur(self):
        if self.kuyruk and isinstance(self.kuyruk[0], int):
            sonraki = self.kuyruk[0]
            threading.Thread(target=self.baglam_al, args=(sonraki,), daemon=True).start()

    def sablon_sirada(self) -> bool:
        """Uygula'dan sonra bu bölümün şablon önerilerine mi bakılacak?"""
        return (self.sablonlu and self.kip is self.ana_kip and self.no is not None
                and (Kip("sablon").yol(self.no).parent / "sohbet.md").is_file())

    def sablona_gec(self, no: int) -> bool:
        """Aynı bölümün şablon önerilerini aç. Öneri yoksa False."""
        var, hata = sablon_hazirla(no)
        if hata:
            self.uygulananlar.append(f"{no}: {hata}")
            print(f"  UYARI {no}: {hata}", flush=True)
        if not var:
            return False
        self.no, self.kip = no, Kip("sablon")
        self.yol = self.kip.yol(no)
        return True

    def baglam_yenile(self, no: int) -> None:
        """Kararlar bölüm metnini değiştirdi: TR ve hizalama yeniden okunur."""
        with self._baglam_kilit:
            self._baglam.pop(no, None)
        try:
            from gruplar import gruplar
            gruplar.cache_clear()
        except ImportError:
            pass
        self.baglam = self.baglam_al(no)

    def ilerle(self) -> bool:
        if self.sablon_sirada() and self.sablona_gec(self.no):
            self.baglam_yenile(self.no)
            return True
        self.kip = self.ana_kip
        while self.kuyruk:
            no = self.kuyruk.pop(0)
            if not self.kip.yol(no).exists():
                continue
            if self.kip.islenmis(no):
                acildi = self.sablonlu and self.sablona_gec(no)
            else:
                self.no, self.yol, acildi = no, self.kip.yol(no), True
            if acildi:
                self.baglam = self.baglam_al(no if isinstance(no, int) else None)
                self.onden_kur()
                return True
        self.no = None
        self.bitti = True
        return False


def sablon_notlari(metin: str) -> list[dict]:
    """oneriler.md'deki kutusuz sozluk.yml ve Notlar bolumlerini dondurur."""
    out = []
    for bolum in re.split(r"\n(?=## )", metin):
        if not bolum.startswith("## "):
            continue
        baslik = re.sub(r"\s*\(\d+\)$", "", bolum.split("\n", 1)[0][3:].strip())
        if not (baslik.startswith("sozluk.yml") or baslik == "Notlar"):
            continue
        satirlar = [s[2:].strip() for s in bolum.splitlines()[1:] if s.startswith("- ")]
        if satirlar:
            out.append({"baslik": baslik, "sozluk": baslik.startswith("sozluk.yml"), "satirlar": satirlar})
    return out


def yazilanlar(metin: str) -> list:
    """Hattin bolume zaten yazdigi duzeltmeler, sayfa icin madde bicimiyle."""
    out = []
    for u in S.uygulanan_oku(metin):
        out.append({"k": f"U{u['i']}", "i": u["i"], "tur": "uyg", "bolum": u.get("bolum"),
                    "p": u["p"], "sinif": "UYGULANDI",
                    "kural": u["kural"], "katman": "0. Uygulananlar", "kaynak": u["kaynak"],
                    "otomatik": u["otomatik"], "varsayilan": u["varsayilan"], "geri": bool(u["geri"]), "geri_var": u["geri"] is not None,
                    "eski": u["eski"], "yeni": u["yeni"], "neden": "", "ekler": [],
                    "kabul": False, "ret": False, "hep": False})
    return out


def isaretsiz(metin: str) -> int:
    """--kararlar'da hicbir sey olmayacak maddeler (4. katman toplu ret isaretliyse o katman haric)."""
    ms, _, toplu = maddeler(metin)
    karar = {m["k"]: m for m in ms}

    def bos(m):
        o = karar.get(m.get("grup"))
        return not (m["kabul"] or m["ret"]) and not (o and (o["kabul"] or o["ret"]))
    # Elenenler (ELE) bos kalabilir: --kararlar onlari 'ele' diye sayar, metne dokunmaz.
    return sum(1 for m in ms if bos(m) and m["sinif"] != "ELE"
               and not (toplu and m["katman"].startswith("4.")))


def grup_yaz(metin: str, k: int, kabul: bool, ret: bool, hep: bool, yeni: str | None,
             onay: bool | None = None) -> str:
    """K'yi yazar; K bir grubun onderiyse, onderin onceki kararini tasiyan (ya da bos)
    izleyenler de ayni kabul/ret'i alir. Elle farkli isaretlenen izleyene dokunulmaz."""
    ms, _, _ = maddeler(metin)
    onceki = next((m for m in ms if m["k"] == k), None)
    metin = madde_yaz(metin, k, kabul, ret, hep, yeni, onay)
    if onceki is None:
        return metin
    for m in ms:
        if m.get("grup") == k and (m["kabul"], m["ret"]) in ((False, False), (onceki["kabul"], onceki["ret"])):
            metin = madde_yaz(metin, m["k"], kabul, ret, m["hep"], None)
    return metin


TELEFON_PORT = 8766
CEREZ = "lotm_incele"


def jeton_al(yeni: bool = False) -> str:
    """Telefon kipinin kalici erisim anahtari (Reports/.incele_jeton, 0600)."""
    yol = Path(os.environ.get("LOTM_INCELE_JETON") or BETIKLER / "Reports" / ".incele_jeton")
    if not yeni and yol.exists():
        jeton = yol.read_text(encoding="utf-8").strip()
        if len(jeton) >= 20:
            return jeton
    yol.parent.mkdir(parents=True, exist_ok=True)
    jeton = secrets.token_urlsafe(24)
    fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(jeton + "\n")
    return jeton


def uygulama(oturum, baglam: Baglam | None = None, kapat=None, uzak: dict | None = None):
    """oturum: Oturum ya da (eski cagri) inceleme dosyasinin yolu.
    uzak: telefon kipi {"netloc", "kok", "jeton"}; None ise eskisi gibi yalniz yerel."""
    if not isinstance(oturum, Oturum):
        yol = oturum
        oturum = Oturum.__new__(Oturum)
        oturum.kip, oturum.kuyruk, oturum.no, oturum.yol = None, [], None, Path(yol)
        oturum.baglam, oturum.bitti, oturum.uygulananlar, oturum._baglam = baglam or Baglam(None), False, [], {}
        oturum._baglam_kilit = threading.Lock()

    class Isleyici(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def gonder(self, kod: int, govde: bytes, tur: str):
            self.send_response(kod)
            self.send_header("Content-Type", tur)
            self.send_header("Content-Length", str(len(govde)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(govde)

        def json_gonder(self, veri, kod=200):
            self.gonder(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def durum(self):
            yol, baglam = oturum.yol, oturum.baglam
            ham = yol.read_bytes()
            metin = metni_coz(ham)
            ms, toplu_var, toplu = maddeler(metin)
            bolum_maddeleri = {}
            for m in ms:
                m["fark_eski"], m["fark_yeni"] = farklar(m["eski"], m["yeni"])
                b = oturum.baglam_al(m["bolum"]) if m.get("bolum") is not None else baglam
                m.update(b.bul(m))
                bolum_maddeleri.setdefault(b, []).append(m)
            for b, bolumdeki in bolum_maddeleri.items():
                b.cakisan_oneriler(bolumdeki)
            for u in yazilanlar(metin):
                u["fark_eski"], u["fark_yeni"] = farklar(u["eski"], u["yeni"])
                b = oturum.baglam_al(u["bolum"]) if u.get("bolum") is not None else baglam
                u.update(b.bul(dict(u, eski=u["yeni"])))  # bolumde artik ✓ duruyor
                ms.append(u)
            asama = "sablon" if oturum.kip is not None and oturum.kip.ad == "sablon" else ""
            return {"dosya": str(yol), "surum": surum(ham),
                    "maddeler": ms, "toplu_var": toplu_var, "toplu": toplu,
                    "bolum": oturum.no, "kuyruk": list(oturum.kuyruk), "isaretsiz": isaretsiz(metin),
                    "asama": asama,
                    "notlar": sablon_notlari(metin) if asama == "sablon" else [],
                    "sablon_sirada": oturum.sablon_sirada(),
                    "uygulanabilir": oturum.kip is not None and oturum.no is not None,
                    "uygulananlar": list(oturum.uygulananlar)}

        def erisim(self) -> bool:
            """Telefon kipinde Host ve erisim anahtari. False: yanit gonderildi, dur."""
            if uzak is None:
                return True
            if self.headers.get_all("Host") != [uzak["netloc"]]:
                self.gonder(421, b"yanlis adres", "text/plain; charset=utf-8")
                return False
            try:
                cerez = SimpleCookie(self.headers.get("Cookie", "")).get(CEREZ)
            except CookieError:
                cerez = None
            if cerez is not None and hmac.compare_digest(cerez.value.encode(), uzak["jeton"].encode()):
                return True
            parca = urlsplit(self.path)
            k = parse_qs(parca.query).get("k", [""])[0]
            if self.command == "GET" and parca.path == "/" and k and hmac.compare_digest(
                    k.encode(), uzak["jeton"].encode()):
                self.send_response(303)
                self.send_header("Location", "/")
                # Lax: widget köprüsü (ts.net) buraya yönlendirir; Strict çerez o zincirde gönderilmez, "/" 403 verirdi.
                # Yazma istekleri ayrıca Origin denetiminden geçer.
                self.send_header("Set-Cookie", f"{CEREZ}={uzak['jeton']}; HttpOnly; SameSite=Lax; "
                                               f"Path=/; Max-Age=2592000")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            self.gonder(403, "Erişim anahtarı gerekli: terminalde yazan ?k=… bağlantısını bir kez aç.".encode(),
                        "text/plain; charset=utf-8")
            return False

        def do_GET(self):
            if not self.erisim():
                return
            yol = urlsplit(self.path).path
            if yol == "/":
                self.gonder(200, SAYFA.encode("utf-8"), "text/html; charset=utf-8")
            elif yol == "/api/acik":  # sayfa açık: bosta.py süreyi yeniler
                self.gonder(200, b"", "text/plain")
            elif yol == "/api/maddeler":
                with KILIT:
                    veri = self.durum()
                self.json_gonder(veri)
            else:
                self.gonder(404, b"yok", "text/plain")

        def do_POST(self):
            # Yalniz ayni kokenden: baska bir sitenin sayfasi bu porta yazamasin.
            if not self.erisim():
                return
            koken = self.headers.get("Origin", "")
            if uzak is not None:
                if koken != uzak["kok"]:
                    return self.json_gonder({"hata": "koken reddedildi"}, 403)
            elif koken and not re.match(r"^http://(127\.0\.0\.1|localhost):\d+$", koken):
                return self.json_gonder({"hata": "koken reddedildi"}, 403)
            uzunluk = int(self.headers.get("Content-Length") or 0)
            try:
                veri = json.loads(self.rfile.read(uzunluk) or b"{}")
                if self.path == "/api/uygula":
                    return self.uygula(veri)
                with KILIT:
                    yol = oturum.yol
                    with inceleme_kilidi(yol.resolve()):
                        metin = metni_coz(self.guncel_dosya(veri))
                        if self.path == "/api/madde":
                            kabul, ret = bool(veri["kabul"]), bool(veri["ret"])
                            if kabul and ret:
                                return self.json_gonder({"hata": "kabul ve ret aynı anda seçilemez"}, 400)
                            metin = grup_yaz(metin, int(veri["k"]), kabul, ret,
                                             bool(veri["hep"]), veri.get("yeni"), veri.get("onay"))
                        elif self.path == "/api/geri":
                            metin = S.geri_yaz(metin, int(veri["i"]), bool(veri["geri"]))
                        elif self.path == "/api/toplu":
                            metin = toplu_yaz(metin, bool(veri["isaret"]))
                        else:
                            return self.json_gonder({"hata": "yok"}, 404)
                        S.lotm.atomik_yaz(yol, metin, degistirmeden_once=lambda: self.guncel_dosya(veri))
                        yanit = self.durum()
            except IncelemeBayat:
                return self.json_gonder(
                    {"hata": "İnceleme değişti. Sayfayı yenileyip kararınızı tekrar verin."}, 409)
            except Exception as e:  # noqa: BLE001
                return self.json_gonder({"hata": f"{type(e).__name__}: {e}"}, 400)
            self.json_gonder(yanit)

        def guncel_dosya(self, veri):
            if oturum.bitti or veri.get("dosya") != str(oturum.yol):
                raise IncelemeBayat
            if otomatik_gunluk(oturum.yol.resolve()).exists():
                raise ValueError("Yarım kalan otomatik yazımı önce incelemeyi üreten komutla tamamlayın.")
            ham = S.lotm.dosya_anlik(oturum.yol)
            if ham is None or veri.get("surum") != surum(ham):
                raise IncelemeBayat
            return ham

        def uygula(self, veri):
            with KILIT:
                if oturum.bitti:
                    return self.json_gonder({"bitti": True, "uygulananlar": list(oturum.uygulananlar)})
                if oturum.kip is None or oturum.no is None:
                    return self.json_gonder({"hata": "bu dosya buradan uygulanamaz (komut satirindan --kararlar)"}, 400)
                self.guncel_dosya(veri)
                no = oturum.no
                no_ad = f"{no}. bölüm" if isinstance(no, int) else str(no)
                if oturum.kip.ad == "sablon":
                    no_ad += " şablon önerileri"
                tamam, cikti = oturum.kip.uygula(no)
                if not tamam:
                    return self.json_gonder({"hata": f"{no_ad} uygulanamadı: {cikti}"}, 500)
                oturum.uygulananlar.append(f"{no}: {cikti}")
                print(f"  uygulandı {no}: {cikti}", flush=True)
                if oturum.ilerle():
                    veri = self.durum()
                    veri["sonuc"] = f"{no_ad}: {cikti}"
                    return self.json_gonder(veri)
                son_uyg = list(oturum.uygulananlar)
            self.json_gonder({"bitti": True, "sonuc": f"{no_ad}: {cikti}",
                              "uygulananlar": son_uyg})
            if kapat:
                threading.Timer(1.0, kapat).start()
    return Isleyici


SAYFA = r"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>İnceleme</title>
<style>
:root{--bg:#f7f5f0;--fg:#1f1d1a;--soluk:#6b665e;--kart:#fff;--cizgi:#ddd6c8;--eski:#f6d5d0;--yeni:#d3ecd2;
--kabul:#2f7d32;--ret:#b23a2e;--hep:#6a4fb3;--vurgu:#8a5a00}
@media (prefers-color-scheme:dark){:root{--bg:#1b1a18;--fg:#ece8e0;--soluk:#a39d92;--kart:#25231f;--cizgi:#3a3630;
--eski:#5a2a24;--yeni:#21452a;--kabul:#6cc070;--ret:#ec7b6d;--hep:#a68cf0;--vurgu:#e0b050}}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;min-height:100dvh;display:flex;flex-direction:column;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,sans-serif}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--cizgi);padding:10px 16px;display:flex;
gap:8px 12px;align-items:center;flex-wrap:wrap;z-index:5}
.ust-cubuk,.panel,.suzgecler,.panel-satir{display:contents}
.sayac-kisa,.uygula-kisa,.panel-ac,.panel-bos,.dok-ipucu,.liste-kutu>summary{display:none}
header .ilerleme{flex:1;min-width:160px;height:8px;background:var(--cizgi);border-radius:4px;overflow:hidden}
header .ilerleme div{height:100%;background:var(--kabul);transition:width .2s}
select,button{font:inherit;color:inherit;background:var(--kart);border:1px solid var(--cizgi);border-radius:6px;padding:4px 10px;cursor:pointer}
main{flex:1;width:100%;max-width:1100px;margin:0 auto;padding:16px}
.kart{background:var(--kart);border:1px solid var(--cizgi);border-radius:10px;padding:16px 18px}
.ust{color:var(--soluk);font-size:14px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.ust-ana{display:flex;gap:8px;align-items:center;flex-wrap:wrap;width:100%}
.ust-ana .sira-no{margin-left:auto;font-variant-numeric:tabular-nums}
.ust-alt{font-size:12.5px;color:var(--soluk);width:100%}
.k-rozet{font-weight:600;color:var(--fg)}
.durum-rozet{font-size:12px;font-weight:600;padding:1px 7px;border-radius:999px;border:1px solid var(--cizgi)}
.durum-rozet.k{background:var(--kabul);color:#fff;border-color:var(--kabul)}
.durum-rozet.r{background:var(--ret);color:#fff;border-color:var(--ret)}
.durum-rozet.on{color:var(--vurgu);border-color:var(--vurgu);border-style:dashed}
.kural{font-weight:600;margin:6px 0 12px}
.satir{display:grid;grid-template-columns:1.3em 1fr;gap:2px;padding:8px 10px;border-radius:6px;margin:6px 0;white-space:pre-wrap;border-left:3px solid transparent}
.satir.sx{border-left-color:var(--ret);background:color-mix(in srgb,var(--eski) 18%,transparent)}
.satir.sy{border-left-color:var(--kabul);background:color-mix(in srgb,var(--yeni) 18%,transparent)}
.satir b{font-weight:400}.sx .d{background:var(--eski);text-decoration:line-through}.sy .d{background:var(--yeni)}
.etiket{color:var(--soluk);font-weight:600}
.neden{margin:12px 0;padding:10px;border-left:3px solid var(--vurgu)}
.ek{color:var(--vurgu);font-size:14px}
.baglam{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
@media (max-width:760px){.baglam{grid-template-columns:1fr}}
.baglam div{font-size:15px;color:var(--soluk);border-top:1px solid var(--cizgi);padding-top:8px;white-space:pre-wrap}
.baglam mark{background:var(--eski);color:var(--fg)}
.kutular{display:flex;gap:10px;margin-top:14px;flex-wrap:wrap}
.kutular button.acik.kabul{background:var(--kabul);color:#fff;border-color:var(--kabul)}
.kutular button.acik.ret{background:var(--ret);color:#fff;border-color:var(--ret)}
.kutular button.acik.hep{background:var(--hep);color:#fff;border-color:var(--hep)}
.kutular button.acik.geri{background:var(--ret);color:#fff;border-color:var(--ret)}
textarea{width:100%;min-height:90px;font:inherit;background:var(--bg);color:var(--fg);border:1px solid var(--cizgi);border-radius:6px;padding:8px}
.tuslar{color:var(--soluk);font-size:13px;margin-top:14px}
.liste-kutu{margin-top:16px}
.liste{display:flex;flex-wrap:wrap;gap:4px}
.liste span{font-size:12px;padding:2px 6px;border-radius:4px;border:1px solid var(--cizgi);cursor:pointer}
.liste .k{background:var(--kabul);color:#fff}.liste .r{background:var(--ret);color:#fff}.liste .su{outline:2px solid var(--vurgu)}
.uyari{color:var(--ret)}
#hata{flex-basis:100%;margin:0;font-size:14px}#hata:empty{display:none}
button:disabled{opacity:.4;cursor:default}
.liste .u{border-style:dashed}.liste .u.o{border-color:var(--vurgu)}.liste .u.g{background:var(--ret);color:#fff}
.rozet{font-size:13px;color:var(--vurgu);cursor:pointer;text-decoration:underline dotted;background:none;border:none;padding:0}
.asamarozet{font-size:12px;padding:1px 7px;border-radius:999px;border:1px solid var(--vurgu);color:var(--vurgu);font-weight:600;white-space:nowrap}
.hedefrozet{font-weight:600;color:var(--fg)}
.notlar{margin-top:16px;border:1px solid var(--cizgi);border-radius:8px;background:var(--kart);padding:8px 12px}
.notlar summary{cursor:pointer;font-weight:600;font-size:14px}
.notlar summary.sozluk{color:var(--vurgu)}
.notlar h3{margin:10px 0 4px;font-size:14px}
.notlar ul{margin:4px 0 8px;padding-left:20px;font-size:14px}
.notlar li{margin:4px 0}
.onrozet{display:inline-block;margin:0 0 10px;padding:3px 10px;border-radius:6px;border:1px dashed var(--vurgu);color:var(--vurgu);font-size:14px}
.onrozet.tamam{border-style:solid;opacity:.7}
.liste .on{outline:2px dashed var(--vurgu);outline-offset:-2px}.liste .on.su{outline:2px solid var(--vurgu)}
.satir-onerileri{margin-top:16px;border:1px solid var(--cizgi);border-radius:6px;background:var(--bg);padding:10px 12px}
.satir-onerileri h2{margin:0;font-size:1rem}
.satir-onerisi{margin-top:8px;padding-top:8px;border-top:1px solid var(--cizgi)}
.satir-onerisi .ust{align-items:center}.satir-onerisi .ust button{padding:1px 8px}
.satir-onerisi p{margin:4px 0;font-size:14px}
#uygula.hazir,.uygula-kisa.hazir{background:var(--kabul);color:#fff;border-color:var(--kabul)}
#kuyruk{font-size:13px;color:var(--soluk)}
.dokunmatik{position:sticky;bottom:0;display:flex;flex-wrap:nowrap;align-items:center;gap:6px;
padding:6px 8px calc(6px + env(safe-area-inset-bottom,0px));background:var(--bg);border-top:1px solid var(--cizgi);z-index:4}
.dokunmatik button{min-height:44px;padding:0 8px;border-radius:8px;font-weight:600;white-space:nowrap;
display:inline-flex;align-items:center;justify-content:center}
.dokunmatik .ikon{flex:0 0 42px;font-size:20px;padding:0;line-height:1}
.dokunmatik .ikon.pasif{opacity:.42}
.dokunmatik .karar{flex:1;font-size:15px}
.dokunmatik .karar.ret{border-color:color-mix(in srgb,var(--ret) 55%,var(--cizgi));color:var(--ret)}
.dokunmatik .karar.kabul{border-color:color-mix(in srgb,var(--kabul) 55%,var(--cizgi));color:var(--kabul)}
.dokunmatik .karar.ret.acik,.dokunmatik .karar.ret.onay-bek{background:var(--ret);color:#fff;border-color:var(--ret)}
.dokunmatik .karar.kabul.acik,.dokunmatik .karar.kabul.onay-bek{background:var(--kabul);color:#fff;border-color:var(--kabul)}
.dokunmatik .karar.onay-bek{outline:2px dashed var(--vurgu);outline-offset:-3px}
.dokunmatik .karar.geri-uyg{flex:2}
.dokunmatik .karar.geri-uyg.acik{background:var(--ret);color:#fff;border-color:var(--ret)}
@media (hover:hover) and (pointer:fine){.dokunmatik{display:none}}
@media (max-width:760px),(pointer:coarse){
 header{display:block;padding:0}
 .ust-cubuk{display:flex;align-items:center;gap:6px;padding:6px 10px;min-height:44px}
 #baslik{font-size:15px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .sayac-kisa{display:inline-block;font-size:13px;color:var(--soluk);font-variant-numeric:tabular-nums;white-space:nowrap;flex-shrink:0}
 .uygula-kisa{display:inline-flex;align-items:center;margin-left:auto;flex-shrink:0;min-height:34px;padding:0 10px;font-size:13px;font-weight:600;border-radius:7px}
 .panel-ac{display:inline-flex;align-items:center;gap:4px;flex-shrink:0;min-height:34px;padding:0 10px;font-size:13px;border-radius:7px}
 .uygula-kisa[hidden]+.panel-ac{margin-left:auto}
 .panel-ac.aktif{border-color:var(--vurgu);color:var(--vurgu);font-weight:600}
 header .ilerleme{min-width:0;width:100%;height:3px;border-radius:0}
 .panel{display:none;flex-direction:column;gap:10px;padding:10px 12px 12px;border-top:1px solid var(--cizgi);background:var(--kart);max-height:70vh;overflow-y:auto}
 header.acik .panel{display:flex}
 .suzgecler{display:grid;grid-template-columns:1fr 1fr;gap:8px}
 .suzgecler select{min-height:40px;width:100%;font-size:14px;padding:6px 8px}
 .suzgecler #suzgec,.suzgecler #bolumSuzgec[hidden]+#durumSuzgec{grid-column:1 / -1}
 .panel-satir{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
 .panel #sayac{font-size:13px;color:var(--soluk)}
 .panel .rozet{border:1px solid var(--cizgi);border-radius:6px;padding:6px 10px;text-decoration:none;background:var(--bg);font-weight:500}
 .panel-bos{display:inline-flex;align-items:center;min-height:36px;padding:4px 10px;font-size:13px;background:var(--bg)}
 .panel #topluK{font-size:14px;display:flex;align-items:center;gap:6px}
 .panel #topluK[hidden]{display:none}
 .panel #uygula{min-height:42px;width:100%;font-weight:600;font-size:14px}
 .panel #uygula[hidden]{display:none}
 .panel #kuyruk{font-size:13px;color:var(--soluk)}
 #hata{padding:6px 12px;font-size:13px;border-top:1px solid var(--cizgi);background:color-mix(in srgb,var(--eski) 35%,var(--bg))}
 main{padding:10px 10px 14px}
 .kart{padding:12px}
 .kural{font-size:15px;margin:4px 0 8px}
 .neden{margin:10px 0;padding:8px 10px;font-size:14.5px}
 .baglam{gap:10px;margin-top:10px}
 .baglam div{font-size:14.5px}
 .liste-kutu{border:1px solid var(--cizgi);border-radius:8px;background:var(--kart);padding:8px 10px}
 .liste-kutu>summary{display:flex;align-items:center;justify-content:space-between;cursor:pointer;font-size:13.5px;font-weight:600;color:var(--soluk);list-style:none}
 .liste-kutu>summary::after{content:"▾"}
 .liste-kutu[open]>summary::after{content:"▴"}
 .liste-kutu>summary::-webkit-details-marker{display:none}
 .liste-kutu[open]>summary{margin-bottom:8px}
 .liste span{font-size:13px;padding:5px 7px}
}
@media (pointer:coarse){
 .tuslar,.kisayol{display:none}
 .dok-ipucu{display:inline}
 .kutular{margin-top:10px;gap:8px}
 .kutular button{flex:1;min-height:40px;font-size:14px}
 .kutular button.kabul,.kutular button.ret,.kutular button.geri{display:none}
 .kutular:not(:has(button:not(.kabul):not(.ret):not(.geri))):not(:has(.ek)){display:none}
}
</style></head><body>
<header>
<div class="ust-cubuk"><strong id="baslik">İnceleme</strong><span id="asamaRozet" class="asamarozet" hidden></span><span id="sayacKisa" class="sayac-kisa"></span><button id="uygulaKisa" class="uygula-kisa" type="button" hidden>Uygula</button><button id="panelAc" class="panel-ac" type="button" aria-expanded="false" aria-controls="panel">Süzgeç</button></div>
<div id="panel" class="panel"><div class="suzgecler"><select id="suzgec" aria-label="Katman"></select><select id="bolumSuzgec" aria-label="Bölüm" hidden></select><select id="durumSuzgec" aria-label="Durum"><option value="">Tüm durumlar</option><option value="bekleyen">Ön işaretli: onay bekleyen</option><option value="on">Ön işaretli: hepsi</option><option value="bos">İşaretsiz</option></select></div><div class="panel-satir"><span id="sayac"></span><button id="uygRozet" class="rozet" type="button" hidden></button><button id="bosGit" class="panel-bos" type="button" data-g="bos" title="n">Sıradaki işaretsiz</button></div><label id="topluK" hidden><input type="checkbox" id="toplu"> 4. katmanda işaretsizlerin hepsi: ret</label><button id="uygula" type="button" hidden title="Shift+A">Uygula ve sonraki bölüm (A)</button><span id="kuyruk"></span></div>
<div class="ilerleme"><div id="cubuk" style="width:0"></div></div>
<p id="hata" class="uyari" role="status"></p>
</header>
<main><div id="kart" class="kart">Yükleniyor…</div><details id="listeKutu" class="liste-kutu" open><summary id="listeOzet">Maddeler</summary><div class="liste" id="liste"></div></details>
<details id="notlar" class="notlar" hidden></details>
<p class="tuslar">k kabul · r ret (ön işaretli maddede k/r kararı onaylar ve geçer; ters tuş kararı değiştirir) · Boşluk ön işareti onayla, sonraki · h hep · e ✓ satırını düzenle (Ctrl+Enter kaydet, Esc vazgeç) · → / ← sonraki / önceki ·
n sıradaki işaretsiz · u geri al · g uygulanmış düzeltmeyi geri alınacak diye işaretle · A (Shift+a) kararları uygula, önce bölümün şablon önerilerini, sonra sıradaki bölümü aç. Her tuş dosyaya hemen yazılır.</p>
<p id="sonuc" class="ek"></p></main>
<nav class="dokunmatik" aria-label="Dokunmatik gezinme"><button class="ikon" data-g="geriAl" title="Geri al (u)" aria-label="Geri al">↶</button><button class="ikon" data-g="geri" title="Önceki" aria-label="Önceki">‹</button><button class="karar ret" data-g="ret" title="Ret (r)">✕ Ret</button><button class="karar kabul" data-g="kabul" title="Kabul (k)">✓ Kabul</button><button class="karar geri-uyg" data-g="uygGeri" hidden>Geri al</button><button class="ikon" data-g="ileri" title="Sonraki" aria-label="Sonraki">›</button></nav>
<script>
let veri=null, sirali=[], sira=0, listeDisi=null, gecmis=[], duzenle=false, isleniyor=false, uyguluyor=false;
const $=id=>document.getElementById(id);
const esc=s=>(s||"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const mobilMi=()=>matchMedia("(max-width:760px),(pointer:coarse)").matches;
if(mobilMi()) $("listeKutu").open=false;
const bekleyen=m=>karar(m)&&m.on&&!m.onay;
function durumUyar(m){const d=$("durumSuzgec").value;
 return !d||(d==="bekleyen"&&bekleyen(m))||(d==="on"&&karar(m)&&m.on)||(d==="bos"&&karar(m)&&!m.kabul&&!m.ret)}
function gorunen(){const f=$("suzgec").value, b=$("bolumSuzgec").value;return sirali.filter(m=>(f?m.katman===f:m.sinif!=="ELE")&&(!b||String(m.bolum)===b)&&durumUyar(m))}
function secili(g=gorunen()){
 return listeDisi===null?g[sira]:sirali.find(m=>m.k===listeDisi);
}
function kuyrukOzeti(kuyruk){
 if(!kuyruk||!kuyruk.length) return "";
 if(!kuyruk.every(x=>typeof x==="number")) return `sırada: ${kuyruk.join(", ")}`;
 const parcalar=[];
 for(let i=0;i<kuyruk.length;){
  let j=i;
  while(j+1<kuyruk.length&&kuyruk[j+1]===kuyruk[j]+1) j++;
  parcalar.push(j-i>=2?`${kuyruk[i]}–${kuyruk[j]}`:kuyruk.slice(i,j+1).join(", "));
  i=j+1;
 }
 return `sırada: ${parcalar.join(", ")}${kuyruk.length>3?` (${kuyruk.length})`:""}`;
}
function baslikMetni(v){
 if(typeof v.bolum==="number") return `Bölüm ${v.bolum}`;
 if(v.bolum) return String(v.bolum);
 const parca=v.dosya.split("/").slice(-2);
 return parca[0]&&parca[1]?.endsWith(".md")?parca[0]:parca.join("/");
}
function panelKapat(){const h=document.querySelector("header");h.classList.remove("acik");$("panelAc").setAttribute("aria-expanded","false")}
function panelDurum(){
 const aktif=Boolean($("suzgec").value||$("bolumSuzgec").value||$("durumSuzgec").value);
 const dugme=$("panelAc");
 dugme.classList.toggle("aktif",aktif);
 dugme.textContent=aktif?"Süzgeç •":"Süzgeç";
}
function satirSirasinaAl(maddeler){
 const kalan=new Map(maddeler.map(m=>[m.k,m])), sonuc=[];
 for(const m of maddeler){
  if(!kalan.has(m.k)) continue;
  const ayniYer=[m.k];
  for(const k of ayniYer){
   const x=kalan.get(k);
   if(!x) continue;
   kalan.delete(k);
   sonuc.push(x);
   for(const diger of x.cakisanlar||[]) if(kalan.has(diger)) ayniYer.push(diger);
  }
 }
 return sonuc;
}
const karar=m=>m.tur!=="uyg";
const HEDEF={EKLE:"words.md · EKLE",DEGISTIR:"words.md · DEĞİŞTİR",AD:"words.md · AD",YANKI:"Echo_Notes · YANKI",HARITA:"Harita kuyruğu · HARITA"};
async function al(){
 try{const r=await fetch("/api/maddeler");veri=await r.json();kur(undefined,true)}
 catch(e){$("hata").textContent=`Sunucuya erişilemedi: ${e}`}
}
function istekGovdesi(govde){
 return JSON.stringify({...govde,dosya:veri.dosya,surum:veri.surum});
}
async function gonder(yol,govde){
 if(!veri||isleniyor||uyguluyor) return false;
 isleniyor=true;
 try{
  const r=await fetch(yol,{method:"POST",headers:{"Content-Type":"application/json"},body:istekGovdesi(govde)});
  const j=await r.json(); if(j.hata){$("hata").textContent=j.hata;return false}
  const k=secili()?.k;
  $("hata").textContent="";veri=j;kur(k);return true;
 }catch(e){$("hata").textContent=`İstek başarısız: ${e}`;return false}
 finally{isleniyor=false}
}
function kur(k,ilkAcilis=false){
 sirali=satirSirasinaAl(veri.maddeler);
 const katmanlar=[...new Set(veri.maddeler.map(m=>m.katman))], s=$("suzgec"), eski=s.value;
 const bolumler=[...new Set(veri.maddeler.map(m=>m.bolum).filter(b=>b!==null&&b!==undefined))].sort((a,b)=>a-b);
 const bs=$("bolumSuzgec"), eskiB=bs.value;
 bs.hidden=bolumler.length<2;
 if(bolumler.length>=2){bs.innerHTML='<option value="">Tüm bölümler</option>'+bolumler.map(b=>`<option value="${b}" ${String(b)===eskiB?"selected":""}>Ch_${b}</option>`).join("")}
 else{bs.value=""}
 const uyg=veri.maddeler.filter(m=>!karar(m)), oto=uyg.filter(m=>m.otomatik).length, geri=uyg.filter(m=>m.geri).length;
 $("uygRozet").hidden=!uyg.length;
 $("uygRozet").textContent=`uygulanan ${uyg.length}${oto?` (${oto} otomatik)`:""}${geri?` · ${geri} geri alınacak`:""}`;
 const sablon=veri.asama==="sablon";
 $("asamaRozet").hidden=!sablon;
 $("asamaRozet").textContent=sablon?"Şablon":"";
 const onlar=veri.maddeler.filter(m=>karar(m)&&m.on), onBek=onlar.filter(m=>!m.onay).length;
 const ds=$("durumSuzgec");
 for(const opt of ds.options) if(opt.value==="bekleyen"||opt.value==="on") opt.hidden=!onlar.length;
 if(!onlar.length&&(ds.value==="bekleyen"||ds.value==="on")) ds.value="";
 s.innerHTML='<option value="">Hepsi</option>'+katmanlar.map(k=>`<option ${k===eski?"selected":""}>${esc(k)}</option>`).join("");
 $("baslik").textContent=baslikMetni(veri);
 $("baslik").title=veri.dosya.split("/").slice(-2).join("/");
 const hazir=!veri.isaretsiz;
 $("uygula").hidden=!veri.uygulanabilir;
 $("uygulaKisa").hidden=!veri.uygulanabilir;
 $("uygula").classList.toggle("hazir",hazir);
 $("uygulaKisa").classList.toggle("hazir",hazir);
 const uygYazi=veri.sablon_sirada?"Uygula ve şablon önerilerine geç":veri.kuyruk&&veri.kuyruk.length?`Uygula ve ${veri.kuyruk[0]}. bölüme geç`:"Uygula ve bitir";
 $("uygula").innerHTML=`${esc(uygYazi)}<span class="kisayol"> (A)</span>`;
 $("uygulaKisa").title=uygYazi;
 const kuyrukEl=$("kuyruk");
 kuyrukEl.textContent=kuyrukOzeti(veri.kuyruk);
 kuyrukEl.title=veri.kuyruk&&veri.kuyruk.length?veri.kuyruk.join(", "):"";
 $("topluK").hidden=!veri.toplu_var; $("toplu").checked=veri.toplu;
 const notEl=$("notlar"), notlar=veri.notlar||[];
 notEl.hidden=!notlar.length;
 if(notlar.length){
  const sozlukVar=notlar.some(n=>n.sozluk);
  const ozet=notlar.map(n=>`${n.sozluk?"sozluk.yml":n.baslik} (${n.satirlar.length})`).join(" · ");
  notEl.innerHTML=`<summary class="${sozlukVar?"sozluk":""}">${esc(ozet)}</summary>`+
   notlar.map(n=>`<h3>${esc(n.baslik)} (${n.satirlar.length})</h3><ul>${n.satirlar.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`).join("");
 }else{notEl.innerHTML=""}
 const gorunenler=gorunen();
 const g=gorunenler.filter(karar), bitti=g.filter(m=>(m.kabul||m.ret)&&!bekleyen(m)).length;  // onay bekleyen on-isaret bitmis sayilmaz
 $("sayac").textContent=g.length||!gorunenler.length?`${bitti}/${g.length}`+(onlar.length?` · ön işaretli ${onlar.length-onBek}/${onlar.length} onaylı`:""):`${gorunenler.length} uygulanan`;
 $("sayacKisa").textContent=g.length||!gorunenler.length?`${bitti}/${g.length}`:`${gorunenler.length} uyg.`;
 $("cubuk").style.width=(g.length?100*bitti/g.length:0)+"%";
 panelDurum();
 if(ilkAcilis){
  const bos=gorunenler.findIndex(m=>karar(m)&&((!m.kabul&&!m.ret)||bekleyen(m)));
  sira=bos>=0?bos:0; listeDisi=null;
 }else{
  const secilen=gorunenler.findIndex(m=>m.k===k);
  if(secilen>=0){sira=secilen;listeDisi=null}
 }
 if(sira>=gorunenler.length) sira=Math.max(0,gorunenler.length-1);
 goster();
}
function parcalar(p){return p.map(([t,s])=>t==="="?esc(s):`<b class="d">${esc(s)}</b>`).join("")}
function satirOnerileri(m){
 if(!m.cakisanlar?.length) return "";
 const oneriler=m.cakisanlar.map(k=>{
  const diger=sirali.find(x=>x.k===k);
  const durum=diger.kabul?"Kabul":diger.ret?"Ret":"İşaretsiz";
  const ciftKabul=m.kabul&&diger.kabul;
  return `<div class="satir-onerisi"><div class="ust">
   <button type="button" data-ilgili="${k}" aria-label="K${k} önerisini aç">K${k} · Aç</button>
   <span>${esc(diger.kaynak)}</span><span>${esc(diger.katman)}</span>
   <span>${durum}${bekleyen(diger)?" · onay bekliyor":""}</span>
   ${ciftKabul?'<span class="uyari">İkisi de kabul edildi</span>':""}
   </div>
   ${diger.eski===m.eski?"":`<div class="satir sx"><span class="etiket">✗</span><span>${parcalar(diger.fark_eski)}</span></div>`}
   <div class="satir sy"><span class="etiket">✓</span><span>${parcalar(diger.fark_yeni)}</span></div>
   ${diger.neden?`<p>${esc(diger.neden)}</p>`:""}</div>`;
 });
 return `<section class="satir-onerileri" aria-labelledby="satir-onerileri-baslik">
  <h2 id="satir-onerileri-baslik">Metni çakışan öneriler (${oneriler.length})</h2>${oneriler.join("")}</section>`;
}
function durumRozeti(m){
 if(!karar(m)) return m.geri?'<span class="durum-rozet r">Geri alınacak</span>':"";
 if(bekleyen(m)) return `<span class="durum-rozet on">Ön: ${m.ret?"Ret":"Kabul"}</span>`;
 if(m.kabul) return '<span class="durum-rozet k">Kabul</span>';
 if(m.ret) return '<span class="durum-rozet r">Ret</span>';
 return "";
}
function altDugmeler(g,m){
 const d=ad=>document.querySelector(`[data-g="${ad}"]`);
 const kBtn=d("kabul"), rBtn=d("ret"), uBtn=d("uygGeri");
 const kararlik=!m||karar(m);
 kBtn.hidden=!kararlik; rBtn.hidden=!kararlik; uBtn.hidden=kararlik;
 if(kararlik){
  const onK=Boolean(m&&bekleyen(m)&&m.kabul), onR=Boolean(m&&bekleyen(m)&&m.ret);
  kBtn.textContent=onK?"✓ Onayla":"✓ Kabul";
  rBtn.textContent=onR?"✕ Onayla":"✕ Ret";
  kBtn.classList.toggle("acik",Boolean(m&&m.kabul&&!onK));
  rBtn.classList.toggle("acik",Boolean(m&&m.ret&&!onR));
  kBtn.classList.toggle("onay-bek",onK);
  rBtn.classList.toggle("onay-bek",onR);
  kBtn.disabled=rBtn.disabled=duzenle||!m;
 }else{
  uBtn.textContent=m.geri_var?(m.geri?"Geri alınacak":"Geri al"):"Geri alınamaz";
  uBtn.classList.toggle("acik",Boolean(m.geri));
  uBtn.disabled=duzenle||!m.geri_var;
 }
 d("geri").disabled=duzenle||(listeDisi===null&&sira<=0);
 d("ileri").disabled=duzenle||(listeDisi===null&&sira>=g.length-1);
 d("geriAl").disabled=duzenle;
 d("geriAl").classList.toggle("pasif",!gecmis.length);
 d("bos").disabled=duzenle;  // düzenleme Kaydet ya da Vazgeç ile biter
}
function goster(){
 const g=gorunen(), m=secili(g);
 altDugmeler(g,m);
 const kararG=g.filter(karar), kararli=kararG.filter(x=>(x.kabul||x.ret)&&!bekleyen(x)).length;
 $("listeOzet").textContent=`Maddeler (${g.length})${kararG.length?` · ${kararli} karar`:""}`;
 $("liste").innerHTML=g.map((x,i)=>{
  const bt=x.bolum!=null?`Ch_${x.bolum} ¶${x.p}`:`¶${x.p}`;
  const secim=x===m?"su":"";
  return karar(x)?`<span class="${x.kabul?"k":x.ret?"r":""} ${bekleyen(x)?"on":""} ${secim}" data-i="${i}" title="${esc(bt)}">K${x.k}</span>`
   :`<span class="u ${x.otomatik?"o":""} ${x.geri?"g":""} ${secim}" data-i="${i}" title="${esc(bt)} · ${x.varsayilan?"sorulmadı":x.otomatik?"otomatik":"kesin"}">${x.k}</span>`;
 }).join("");
 if(!m){$("kart").textContent="Bu süzgeçte madde yok.";return}
 const sablon=veri.asama==="sablon", yeniEkle=sablon&&m.sinif!=="DEGISTIR";
 let tr=esc(m.tr);
 const ip=esc((sablon?(m.vurgu||""):((karar(m)?m.eski:m.yeni)||"").slice(0,60)));
 if(ip&&tr.includes(ip)) tr=tr.replace(ip,()=>`<mark>${ip}</mark>`);
 else if(sablon&&ip){const rx=new RegExp(ip.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"),"i"); tr=tr.replace(rx,x=>`<mark>${x}</mark>`)}
 const bRozet=m.bolum!=null?`<span><strong>Ch_${m.bolum}</strong></span>`:"";
 if(!karar(m)){$("kart").innerHTML=`<div class="ust"><div class="ust-ana"><span class="k-rozet">${m.k}</span>${bRozet}<span>¶${esc(m.p)}${m.hizalama_grup?` · hiz. ${m.hizalama_grup}`:""}</span>${durumRozeti(m)}<span class="sira-no">${sira+1}/${g.length}</span></div>
 <div class="ust-alt">${m.varsayilan?"sorulmadan uygulandı":m.otomatik?"otomatik uygulandı":"kesin, uygulandı"} · ${esc(m.kaynak)}</div></div>
 <div class="kural">${esc(m.kural)}</div>
 <div class="satir sx"><span class="etiket">✗</span><span>${parcalar(m.fark_eski)}</span></div>
 <div class="satir sy"><span class="etiket">✓</span><span>${parcalar(m.fark_yeni)}</span></div>
 <div class="kutular">${m.geri_var?`<button class="geri ${m.geri?"acik":""}" data-a="g">${m.geri?"geri alınacak":"geri al"}<span class="kisayol"> (g)</span></button>`
  :`<span class="ek">Bu dosya eski biçimde; geri almak için yedekten dönün.</span>`}</div>
 <div class="baglam"><div><strong>TR</strong>\n${tr||"(paragraf bulunamadı)"}</div><div><strong>ZH</strong>\n${esc(m.zh)||"(hizalama yok)"}</div></div>`;return}
 const konum=sablon?`<span class="hedefrozet">${esc(HEDEF[m.sinif]||m.sinif)}</span>`
  :`<span>¶${esc(m.p)}${m.hizalama_grup?` · hiz. ${m.hizalama_grup}`:""}</span>`;
 const baglamHtml=(sablon&&!m.tr&&!m.zh)?"":`<div class="baglam"><div><strong>TR</strong>\n${tr||"(paragraf bulunamadı)"}</div><div><strong>ZH</strong>\n${esc(m.zh)||"(hizalama yok)"}</div></div>`;
 $("kart").innerHTML=`<div class="ust"><div class="ust-ana"><span class="k-rozet">K${m.k}</span>${bRozet}${konum}${durumRozeti(m)}
 ${listeDisi===null?`<span class="sira-no">${sira+1}/${g.length}</span>`:`<button class="sira-no" type="button" data-i="${sira}">Listeye dön</button>`}</div>
 <div class="ust-alt">${esc(m.katman)}${m.kaynak?` · ${esc(m.kaynak)}`:""}</div></div>
 <div class="kural">${esc(m.kural)}</div>
 ${m.on?`<div class="onrozet ${m.onay?"tamam":""}">${esc(m.on.replace(/ · onaylandı$/,""))}${m.onay?" · onaylandı":'<span class="kisayol"> · Boşluk: onayla</span><span class="dok-ipucu"> · onay bekliyor</span>'}</div>`:""}
 ${yeniEkle?"":`<div class="satir sx"><span class="etiket">✗</span><span>${parcalar(m.fark_eski)}</span></div>`}
 ${duzenle?`<textarea id="duz">${esc(m.yeni)}</textarea><div class="kutular"><button data-d="kaydet">Kaydet<span class="kisayol"> (Ctrl+Enter)</span></button><button data-d="vazgec">Vazgeç<span class="kisayol"> (Esc)</span></button></div>`:`<div class="satir sy"><span class="etiket">✓</span><span>${yeniEkle?esc(m.yeni):parcalar(m.fark_yeni)}</span></div>`}
 ${m.neden?`<div class="neden">${esc(m.neden)}</div>`:""}${m.ekler.filter(e=>!e.startsWith("Ön:")||!m.on).map(e=>`<div class="ek">${esc(e)}</div>`).join("")}
 ${satirOnerileri(m)}
 <div class="kutular"><button class="kabul ${m.kabul?"acik":""}" data-a="k" ${duzenle?"disabled":""}>kabul<span class="kisayol"> (k)</span></button>
 <button class="ret ${m.ret?"acik":""}" data-a="r" ${duzenle?"disabled":""}>ret<span class="kisayol"> (r)</span></button>${sablon?"":`<button class="hep ${m.hep?"acik":""}" data-a="h" ${duzenle?"disabled":""}>hep<span class="kisayol"> (h)</span></button>`}
 <button data-a="e" ${duzenle?"disabled":""}>düzenle<span class="kisayol"> (e)</span></button></div>
 ${baglamHtml}`;
 if(duzenle){const t=$("duz");t.focus();t.setSelectionRange(t.value.length,t.value.length)}
}
async function isle(m,degisim){
 const onceki={k:m.k,kabul:m.kabul,ret:m.ret,hep:m.hep,yeni:m.yeni};
 if(m.on){onceki.onay=m.onay; if(!("onay" in degisim)) degisim=Object.assign({onay:true},degisim)}
 const yeni=Object.assign({k:m.k,kabul:m.kabul,ret:m.ret,hep:m.hep},degisim);
 if(await gonder("/api/madde",yeni)){gecmis.push({yol:"/api/madde",govde:onceki});return true}
 return false;
}
async function eylem(a){
 if(isleniyor) return;
 const m=secili(); if(!m) return;
 if(!karar(m)){
  if(a==="g"&&m.geri_var){
   const onceki={i:m.i,geri:m.geri};
   if(await gonder("/api/geri",{i:m.i,geri:!m.geri})) gecmis.push({yol:"/api/geri",govde:onceki});
  }
  return;
 }
 const d=$("durumSuzgec").value, dusecek=d==="bekleyen"||d==="bos";
 const gec=()=>gezin(dusecek?0:1);  // suzgecten dusen madde yerini sonrakine birakir
 if(m.on&&!m.onay&&((a==="k"&&m.kabul)||(a==="r"&&m.ret))){if(await isle(m,{onay:true})) gec()}
 else if(a==="k"){if(await isle(m,{kabul:!m.kabul,ret:false})&&!m.kabul) gec()}
 else if(a==="r"){if(await isle(m,{ret:!m.ret,kabul:false})&&!m.ret) gec()}
 else if(a===" "){ if(m.on&&!m.onay){if(await isle(m,{onay:true})) gec()} else gezin(1) }
 else if(a==="h"){if(veri.asama!=="sablon") await isle(m,{hep:!m.hep})}
 else if(a==="e"){duzenle=true;goster()}
}
async function uygula(){
 if(!veri||!veri.uygulanabilir||uyguluyor||isleniyor) return;
 panelKapat();
 const bas=typeof veri.bolum==="number"?`${veri.bolum}. bölümde`:`${veri.bolum} için`;
 if(veri.isaretsiz&&!confirm(`${bas} ${veri.isaretsiz} işaretsiz madde var; uygulanmayacaklar (kutusu boş kalır). Yine de uygulansın mı?`)) return;
 uyguluyor=true; $("uygula").disabled=$("uygulaKisa").disabled=true; $("sonuc").textContent=`${veri.bolum} uygulanıyor…`;
 try{
  const r=await fetch("/api/uygula",{method:"POST",headers:{"Content-Type":"application/json"},body:istekGovdesi({})});
  const j=await r.json();
  if(j.hata){$("hata").textContent=j.hata;$("sonuc").textContent="";return}
  $("hata").textContent=""; $("sonuc").textContent=j.sonuc||"";
  if(j.bitti){
   kapandi=true;
   document.querySelector("main").innerHTML=`<div class="kart"><strong>Bitti.</strong><p>${(j.uygulananlar||[]).map(esc).join("<br>")}</p><p class="tuslar">Sunucu kapandı; bu sekmeyi kapatabilirsiniz.</p></div>`;
   document.querySelector("header").hidden=true; document.querySelector(".dokunmatik").hidden=true; setTimeout(()=>window.close(),1500); return}
  veri=j; sira=0; listeDisi=null; gecmis=[]; duzenle=false; $("suzgec").value=""; $("bolumSuzgec").value=""; kur(undefined,true); window.scrollTo(0,0);
 }catch(e){$("hata").textContent=`Uygulama başarısız: ${e}`;$("sonuc").textContent=""}
 finally {uyguluyor=false; $("uygula").disabled=$("uygulaKisa").disabled=false}
}
$("uygula").addEventListener("click",uygula);
$("uygulaKisa").addEventListener("click",uygula);
$("panelAc").addEventListener("click",()=>{
 const h=document.querySelector("header"), acik=h.classList.toggle("acik");
 $("panelAc").setAttribute("aria-expanded",String(acik));
});
function gezin(adim){
 if(listeDisi===null) sira=Math.max(0,Math.min(sira+adim,gorunen().length-1));
 listeDisi=null;
 goster();
}
function ilgiliAc(k){
 const i=gorunen().findIndex(m=>m.k===k);
 listeDisi=i<0?k:null;
 if(i>=0) sira=i;
 duzenle=false;
 goster();
 window.scrollTo(0,0);
}
function sonrakiBos(){const g=gorunen(); listeDisi=null; for(let i=1;i<=g.length;i++){const j=(sira+i)%g.length; if(karar(g[j])&&!g[j].kabul&&!g[j].ret){sira=j;goster();return}} goster(); $("hata").textContent="İşaretsiz madde kalmadı."}
function suzgecDegisti(){sira=0;listeDisi=null;duzenle=false;kur()}
$("uygRozet").addEventListener("click",()=>{$("suzgec").value="0. Uygulananlar";suzgecDegisti();panelKapat()});
async function geriAl(){
 const o=gecmis.at(-1); if(!o){$("hata").textContent="Geri alınacak karar yok.";return}
 if(await gonder(o.yol,o.govde)){gecmis.pop();ilgiliAc(o.govde.k??`U${o.govde.i}`)}  // geri alınan madde görünsün
}
async function duzenlemeBitir(kaydet){
 const m=secili(); duzenle=false;
 if(!kaydet) goster();
 else if(!await isle(m,{yeni:$("duz").value})) duzenle=true;  // kaydedilemedi: yazılan metin ekranda kalır
}
async function dokun(is){  // kayıt sürerken gelen dokunuş madde atlatmasın; yeni madde baştan görünsün
 if(isleniyor||uyguluyor||duzenle) return;
 const onceki=secili()?.k; $("hata").textContent="";
 await is();
 if(secili()?.k!==onceki&&matchMedia("(pointer:coarse)").matches) window.scrollTo(0,0);
}
document.addEventListener("click",e=>{
 if(!e.target.closest("header")) panelKapat();
 const btn=e.target.closest("[data-a],[data-d],[data-g],[data-ilgili],[data-i]");
 if(!btn) return;
 const a=btn.dataset.a; if(a) dokun(()=>eylem(a));
 const d=btn.dataset.d; if(d) duzenlemeBitir(d==="kaydet");
 const gz=btn.dataset.g;
 if(gz==="geri") dokun(()=>gezin(-1)); else if(gz==="ileri") dokun(()=>gezin(1));
 else if(gz==="kabul") dokun(()=>eylem("k")); else if(gz==="ret") dokun(()=>eylem("r"));
 else if(gz==="uygGeri") dokun(()=>eylem("g"));
 else if(gz==="bos"){panelKapat();dokun(sonrakiBos)} else if(gz==="geriAl") dokun(geriAl);
 const k=btn.dataset.ilgili; if(k!==undefined) ilgiliAc(+k);
 const i=btn.dataset.i; if(i!==undefined){sira=+i;listeDisi=null;duzenle=false;if(mobilMi())$("listeKutu").open=false;goster();if(mobilMi())window.scrollTo(0,0)}});
$("suzgec").addEventListener("change",suzgecDegisti);
$("bolumSuzgec").addEventListener("change",suzgecDegisti);
$("durumSuzgec").addEventListener("change",suzgecDegisti);
$("toplu").addEventListener("change",e=>gonder("/api/toplu",{isaret:e.target.checked}));
document.addEventListener("keydown",async e=>{
 if(duzenle){ if(e.key==="Escape"){duzenle=false;goster()}
  else if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)) await duzenlemeBitir(true);
  return}
 if(e.ctrlKey||e.metaKey||e.altKey) return;
 if(e.target.tagName==="SELECT") return;
 const t=e.key;
 if(t===" "&&e.target.matches("button[data-ilgili],button[data-i]")) return;
 if(t==="k"||t==="r"||t==="h"||t==="e"||t==="g"||t===" "){e.preventDefault();eylem(t)}
 else if(t==="ArrowRight") gezin(1);
 else if(t==="ArrowLeft") gezin(-1);
 else if(t==="n") sonrakiBos();
 else if(t==="u") await geriAl();
 else if(t==="A"){e.preventDefault();uygula()}
});
let kapandi=false;
const ULASILMADI="Sunucuya ulaşılamıyor. Kapandıysa widget'tan ya da terminalden yeniden aç.";
async function acikBildir(){
 if(kapandi||document.hidden) return;
 try{await fetch("/api/acik");if($("hata").textContent===ULASILMADI) $("hata").textContent=""}
 catch{if(!kapandi&&$("hata")) $("hata").textContent=ULASILMADI}
}
setInterval(acikBildir,300000);
document.addEventListener("visibilitychange",acikBildir);
al();
</script></body></html>"""


def hazir_bildirimi(oturum, yol: Path, adres: str) -> bool:
    """Telefona 'sayfa hazır'. Erişim anahtarı gönderilmez: ntfy konusu herkese açık olabilir."""
    import bildirim
    ad, sira = yol.name, ""
    if isinstance(oturum, Oturum) and oturum.no is not None:
        ad = str(oturum.no) + (" şablon önerileri" if oturum.kip and oturum.kip.ad == "sablon" else "")
        if oturum.kuyruk:
            sira = f"Sırada: {', '.join(map(str, oturum.kuyruk))}\n"
    return bildirim.gonder(f"İnceleme hazır: {ad}", f"{sira}{adres}\nDokununca sayfa açılır.", 3, ("memo",),
                           tiklama=adres)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="5_inceleme.md için yerel inceleme sayfası.")
    ap.add_argument("no", nargs="?", help="bölüm, aralık ya da liste: 9, 20-25, 20,22,24")
    ap.add_argument("--okuma", metavar="ARALIK",
                    help="okuma.py'nin tek inceleme.md dosyasını aç (ör. 1-20 ya da etiket)")
    ap.add_argument("--dosya", type=Path, help="başka bir inceleme dosyası (ör. ses_ayari, okuma)")
    ap.add_argument("--bolum", type=int, help="--dosya ile: bağlam için bölüm numarası")
    ap.add_argument("--tek", action="store_true", help="kuyruk yok: yalnız bu bölüm")
    ap.add_argument("--sablonsuz", action="store_true",
                    help="bölüm kararlarından sonra şablon önerilerini açma")
    ap.add_argument("--port", type=int, default=None,
                    help=f"varsayılan: boş bir port (telefon kipinde {TELEFON_PORT})")
    ap.add_argument("--acma", action="store_true", help="tarayıcıyı açma")
    adres_secimi = ap.add_mutually_exclusive_group()
    adres_secimi.add_argument("--tailscale", action="store_true",
                              help="telefondan: Tailscale IPv4 adresine bağlan (LOTM_INCELE_TAILSCALE=1)")
    adres_secimi.add_argument("--adres", help="telefondan: yerel ağ ya da Tailscale IPv4 adresi")
    ap.add_argument("--yeni-jeton", action="store_true", help="telefon erişim anahtarını yenile")
    ap.add_argument("--bosta-kapan", type=bosta.dakika, metavar="DK",
                    help="bu kadar dakika istek gelmezse kapan (varsayılan: açık kalır)")
    a = ap.parse_args(argv)
    if not a.adres and os.environ.get("LOTM_INCELE_TAILSCALE", "") not in ("", "0"):
        a.tailscale = True
    ip = "127.0.0.1"
    if a.tailscale or a.adres:
        import telefon_okur as T
        try:
            ip = T.tailscale_adresi() if a.tailscale else ipaddress.IPv4Address(a.adres)
            if not any(ip in ag for ag in T.OZEL_AGLAR) or ip.is_loopback:
                raise ValueError("--adres için bilgisayarın yerel ağ veya Tailscale IPv4 adresini gir.")
        except ValueError as e:
            ap.error(str(e) if str(e).startswith(("--", "tailscale", "Tailscale")) else
                     "--adres için bilgisayarın yerel ağ veya Tailscale IPv4 adresini gir.")
        ip = str(ip)
    if a.dosya and a.dosya.resolve().name == S.INCELEME_ONIZLEME:
        ap.error("önizleme dosyasında karar işlenemez")
    if a.okuma:
        import okuma as O
        etiket = a.okuma
        yol = O.RAPOR / etiket / "inceleme.md"
        if not yol.exists():
            try:
                etiket = O.aralik_etiketi(S.lotm.bolum_listesi(a.okuma))
                yol = O.RAPOR / etiket / "inceleme.md"
            except ValueError:
                pass
        if not yol.exists():
            print(f"YOK: {yol}")
            return 1
        kip = Kip("okuma", dosya_yolu=yol.resolve())
        oturum = Oturum(kip, [etiket], yol=yol.resolve())
        no = None
    elif a.dosya:
        yol, no = a.dosya.resolve(), a.bolum
        if not yol.exists():
            print(f"YOK: {yol}")
            return 1
        if no is None:
            m = re.search(r"Ch_(\d+)", str(yol))
            no = int(m.group(1)) if m else None
        kip = None
        for ad in ("ses_ayari", "sonra", "sablon"):
            k = Kip(ad)
            if no is not None and k.yol(no).resolve() == yol:
                kip = k
        if kip is None:
            try:
                import okuma as O
                if O.RAPOR.resolve() in yol.parents and yol.name == "inceleme.md":
                    kip = Kip("okuma", dosya_yolu=yol)
            except Exception:
                pass
        if kip is not None and kip.ad == "okuma":
            oturum = Oturum(kip, [yol.parent.name], yol=yol)
        else:
            kuyruk = [no] + ([] if a.tek or kip is None else kip.hazirlar(no)) if no is not None else []
            oturum = Oturum(kip, kuyruk, yol=yol) if kuyruk else None
            if oturum is None:
                oturum = yol
    elif a.no is not None:
        try:
            nolar = S.lotm.bolum_listesi(a.no)
        except ValueError as e:
            ap.error(str(e))
        kip, sablonlu = Kip("sonra"), not a.sablonsuz
        if len(nolar) == 1:
            kuyruk = nolar + ([] if a.tek else kip.hazirlar(nolar[0]))
        else:
            kuyruk = [n for n in nolar if kip.yol(n).exists()
                      and (not kip.islenmis(n) or (sablonlu and sablon_hazirla(n)[0]))]
            atlanan = [n for n in nolar if n not in kuyruk]
            if atlanan:
                print(f"atlandı (inceleme yok ya da kararları işlenmiş): {', '.join(map(str, atlanan))}")
            if not kuyruk:
                print("incelenecek bölüm yok.")
                return 1
        if not kip.yol(kuyruk[0]).exists():
            print(f"YOK: {kip.yol(kuyruk[0])}")
            return 1
        print("bağlam kuruluyor (hizalama)...", flush=True)
        oturum = Oturum(kip, kuyruk, sablonlu=sablonlu)
        yol = oturum.yol
    else:
        ap.error("bölüm numarası ya da --dosya verin")
    if not Path(yol).exists():
        print(f"YOK: {yol}")
        return 1
    if not isinstance(oturum, Oturum):
        print("bağlam kuruluyor (hizalama)...", flush=True)
    telefon = ip != "127.0.0.1"
    port = a.port if a.port is not None else (TELEFON_PORT if telefon else 0)
    try:
        sunucu = ThreadingHTTPServer((ip, port), None)
    except OSError as e:
        if a.port is not None or not telefon:
            raise
        print(f"port {port} kullanımda ({e.strerror}); boş bir port seçiliyor", flush=True)
        sunucu = ThreadingHTTPServer((ip, 0), None)
    netloc = f"{ip}:{sunucu.server_address[1]}"
    uzak = {"netloc": netloc, "kok": f"http://{netloc}", "jeton": jeton_al(a.yeni_jeton)} if telefon else None
    sunucu.RequestHandlerClass = uygulama(oturum, Baglam(no) if not isinstance(oturum, Oturum) else None,
                                          kapat=sunucu.shutdown, uzak=uzak)
    adres = f"http://{netloc}/"
    sira = f"\n  sırada: {', '.join(map(str, oturum.kuyruk))}" if isinstance(oturum, Oturum) and oturum.kuyruk else ""
    print(f"İnceleme sayfası: {adres}\n  dosya: {yol}{sira}\n  kapatmak için Ctrl+C", flush=True)
    if telefon:
        print(f"  telefonda ilk kez: {adres}?k={uzak['jeton']}\n"
              f"  (anahtar 30 gün çerezde kalır; sonra düz adres yeter)", flush=True)
        try:
            hazir_bildirimi(oturum, Path(yol), adres)
        except Exception as e:  # noqa: BLE001 -- bildirim incelemeyi bozmaz
            print(f"(bildirim gönderilemedi: {type(e).__name__}: {e})", file=sys.stderr)
    elif not a.acma:
        threading.Timer(0.5, lambda: webbrowser.open(adres)).start()
    bos = bosta.Bosta(sunucu, a.bosta_kapan * 60) if a.bosta_kapan else None
    try:
        sunucu.serve_forever()
        if bos:
            bos.bekle()
    except KeyboardInterrupt:
        print("\nkapandı")
        return 0
    if isinstance(oturum, Oturum) and oturum.uygulananlar:
        print("uygulananlar:\n  " + "\n  ".join(oturum.uygulananlar))
    print(f"{a.bosta_kapan:g} dakika istek gelmedi, sunucu kapandı." if bos and bos.kapandi
          else "bitti, sunucu kapandı.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
