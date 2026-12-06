#!/usr/bin/env python3
"""Çince dua ve tazim sözlerini bul, Türkçesini denetle veya şablona çıkar."""

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import yaml

import bolum
import lotm


KURALLAR = Path(__file__).with_name("dua-kaliplari.yml")
KELIMELER = lotm.KELIMELER


@dataclass(frozen=True)
class Kalip:
    ad: str
    desen: re.Pattern
    satirlar: dict
    satir_sayisi: int
    ara_paragraf: int


@dataclass(frozen=True)
class Gecis:
    paragraflar: tuple
    satirlar: tuple


def cince_duz(metin):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", metin))


def turkce_duz(metin):
    metin = unicodedata.normalize("NFC", metin).replace("’", "'")
    sozler = re.findall(r"[^\W_]+(?:'[^\W_]+)*", metin)
    return " " + " ".join(sozler) + " "


def kaliplari_oku(kurallar=KURALLAR, kelimeler=KELIMELER):
    bolum_xii = re.search(
        r"^# XII\. Frozen Lines[^\n]*\n(.*?)(?=^# |\Z)", kelimeler.read_text(encoding="utf-8"), re.M | re.S
    )
    if bolum_xii is None:
        raise ValueError("words.md XII bulunamadı")
    dondurulanlar = {}
    for kayit in re.split(r"(?=^- \*\*)", bolum_xii[1], flags=re.M):
        ilk_satir, _, devam = kayit.partition("\n")
        giris = re.fullmatch(r"- \*\*(.+?)\*\* — (.*)", ilk_satir)
        if not giris:
            continue
        baslik, aciklama = giris.groups()
        parantez = re.search(r"\(([^()]*)\)", aciklama)
        if parantez:
            for anahtar in parantez[1].split("/"):
                dondurulanlar.setdefault(cince_duz(anahtar), []).append((baslik, aciklama, devam))
    for kural in yaml.safe_load(kurallar.read_text(encoding="utf-8")):
        anahtar = kural["donmus"]
        kayitlar = dondurulanlar.get(cince_duz(anahtar), [])
        if len(kayitlar) != 1:
            raise ValueError(f"words.md XII içinde tek bir kayıt olmalı: {anahtar}")
        (baslik, aciklama, devam), = kayitlar
        satirlar = [baslik]
        if kural.get("ayir") == "virgül":
            satirlar = baslik.split(", ")
        elif kural.get("ayir") == "alıntı":
            dizi = re.search(r'"[^"]+"(?:\s*/\s*"[^"]+")+', aciklama)
            satirlar = re.findall(r'"([^"]+)"', dizi[0]) if dizi else []
        elif kural.get("ayir") == "numaralı":
            satirlar = re.findall(r"^ +\d+\. \*\*(.+?)\*\* — ", devam, re.M)
        if len(satirlar) != len(kural["satirlar"]):
            raise ValueError(f"Kaynak ve Türkçe satır sayıları farklı: {baslik}")
        adaylar = {}
        desenler = {}
        for i, (satir, bicimler) in enumerate(zip(satirlar, kural["satirlar"])):
            kucuk = lotm.tr_kucult(satir[0]) + satir[1:]
            for bicim in bicimler:
                zh = cince_duz(bicim["zh"])
                if not zh or zh in adaylar:
                    raise ValueError(f"Boş veya yinelenen kaynak anahtarı: {bicim['zh']}")
                tr = tuple(t.format(satır=satir, küçük=kucuk) for t in bicim.get("tr", ["{satır}"]))
                adaylar[zh] = i, tr
                desenler[zh] = re.escape(zh)
                if bicim.get("sonrası_hariç"):
                    desenler[zh] += f"(?!{re.escape(cince_duz(bicim['sonrası_hariç']))})"
        desen = re.compile("|".join(desenler[a] for a in sorted(adaylar, key=len, reverse=True)))
        yield Kalip(kural["ad"], desen, adaylar, len(satirlar), kural.get("ara_paragraf", 0))


def gecisleri_bul(kalip, paragraflar):
    """Ardışık sözleri ve varsa araya anlatı giren sıralı satırları birlikte tut."""
    konumlar = []
    satirlar = []
    ara = 0
    for i, paragraf in enumerate(paragraflar):
        duz = cince_duz(paragraf)
        eslesmeler = [kalip.satirlar[m[0]] for m in kalip.desen.finditer(duz)]
        if not eslesmeler:
            ara += bool(duz)
            continue
        if satirlar and ara and (ara > kalip.ara_paragraf or eslesmeler[0][0] != satirlar[-1][0] + 1):
            yield Gecis(tuple(konumlar), tuple(satirlar))
            konumlar.clear()
            satirlar.clear()
        konumlar.append(i)
        satirlar.extend(eslesmeler)
        ara = 0
    if satirlar:
        yield Gecis(tuple(konumlar), tuple(satirlar))


def sirali_mi(metin, satirlar):
    """Her kaynak satırı için ayrı, sıradaki bir Türkçe karşılık ara."""
    metin = turkce_duz(metin)
    konum = 0
    for _, secenekler in satirlar:
        bulunan = []
        for secenek in secenekler:
            aranan = turkce_duz(secenek)
            bas = metin.find(aranan, konum)
            if bas >= 0:
                bulunan.append(bas + len(aranan) - 1)
        if not bulunan:
            return False
        konum = min(bulunan)
    return True


def ceviriyi_karsilastir(kaynak, hedef, gruplar, kalip, gecis):
    secim = range(gecis.paragraflar[0], gecis.paragraflar[-1] + 1)
    bagli = [g for g, (zs, _) in enumerate(gruplar) if any(i in secim for i in zs)]
    ilgili = [hedef[j] for g in bagli for j in gruplar[g][1]]
    if sirali_mi(" ".join(ilgili), gecis.satirlar):
        return "UYUMLU", bagli, ilgili
    if not bagli:
        return "İNCELE", bagli, ilgili
    # Komşu grupta aynı kalıbın başka bir kaynak geçişi varsa Türkçesini ödünç alma.
    for komsu in (bagli[0] - 1, bagli[-1] + 1):
        if not 0 <= komsu < len(gruplar):
            continue
        zs, ts = gruplar[komsu]
        if any(kalip.desen.search(cince_duz(kaynak[i])) for i in zs):
            continue
        ek = [hedef[j] for j in ts]
        genis = ek + ilgili if komsu < bagli[0] else ilgili + ek
        if sirali_mi(" ".join(genis), gecis.satirlar):
            return "HİZALAMA", sorted(bagli + [komsu]), genis
    return "İNCELE", bagli, ilgili


def rapor(numaralar, zh, tr, kaliplar, *, sablon=False):
    sayim = Counter()
    for no in numaralar:
        kaynak = bolum.paragraflar(zh[no].metin, lotm.ZH_BASLIK)
        adaylar = [(k, g) for k in kaliplar for g in gecisleri_bul(k, kaynak)]
        if not adaylar:
            continue
        gruplar = []
        hedef = []
        if not sablon and no in tr:
            hedef = bolum.paragraflar(tr[no].metin, lotm.TR_BASLIK)
            gruplar = bolum.capali_hizala(kaynak, hedef)
        for kalip, gecis in sorted(adaylar, key=lambda a: a[1].paragraflar):
            tam = len({i for i, _ in gecis.satirlar}) == kalip.satir_sayisi
            beklenen = " / ".join(" veya ".join(s) for _, s in gecis.satirlar)
            paragraflar = ", ".join(str(i + 1) for i in gecis.paragraflar)
            if sablon:
                durum = "ŞABLON"
            elif no not in tr:
                durum = "ÇEVİRİ BEKLİYOR"
            else:
                durum, bagli, ilgili = ceviriyi_karsilastir(kaynak, hedef, gruplar, kalip, gecis)
            sayim[durum, tam] += 1
            print(f"- {no} ZH ¶{paragraflar} · {kalip.ad} · {'tam' if tam else 'kısmî'} · {durum}")
            if durum != "UYUMLU":
                print(f"  - Beklenen — {beklenen}")
            if durum in {"HİZALAMA", "İNCELE"}:
                konum = ", ".join(str(g + 1) for g in bagli)
                print(f"  - ZH/TR ¶{konum} — {' / '.join(ilgili) or 'Türkçe paragraf eşleşmedi.'}")
    print()
    for (durum, tam), adet in sorted(sayim.items()):
        print(f"- {durum}, {'tam' if tam else 'kısmî'} · {adet}")
    if not sayim:
        print("Kaynakta kayıtlı kalıp saptanmadı.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bolum", nargs="*", type=int, help="Bölüm numaraları. Varsayılan, mevcut Türkçe bölümler.")
    parser.add_argument("--sablon", action="store_true", help="Çince geçişler için beklenen Türkçe sözleri çıkarır.")
    args = parser.parse_args()
    zh = bolum.kaynagi_getir("zh")
    tr = bolum.kaynagi_getir("tr")
    numaralar = sorted(set(args.bolum or tr))
    eksik = sorted(set(numaralar) - zh.keys())
    if eksik:
        parser.error(f"Çince bölüm yok: {eksik}")
    print(f"# Dua kalıpları · {len(numaralar)} bölüm\n")
    rapor(numaralar, zh, tr, tuple(kaliplari_oku()), sablon=args.sablon)


if __name__ == "__main__":
    main()
