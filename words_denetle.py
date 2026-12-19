#!/usr/bin/env python3
"""
words.md yapisal ve bicimsel denetleyicisi (pre-commit + elle calistirma).

HATA (cikis 1, commit'i durdurur):
  - Bilinmeyen/bozuk {etiket} (lotm.denetim_etiketi hatasi)
  - Dengesiz parantez (), suslu parantez {}, tek sayida ** isareti
  - Kalinti yama notu (DEĞİŞTİRME:) ya da satir sonu "" artigi
  - Ayni satirda iki ayri **terim** (Çince) paketlenmis (ikincisi duser)
  - Ayni madde icinde yinelenen Çince anahtar (tirnak atildiktan sonra)
  - {geniş} veya 「」 olmadan tek karakterlik Çince anahtar
  - Birebir ayni (TR + Çince) cift madde
  - Tirnak disi acik kullanimda yasakli/hatali bicim (gözbebeği, akılalmaz,
    Bay Gawain, gizemli)

UYARI (cikis 0, bilgi olarak yazdirir):
  - sozluk.yml ile Tek kayıt cakismasi (TR veya Çince)
  - Farkli Çinceli ayni TR madde (bilgi)
  - Çince anahtarsiz madde (bilgi)

Kullanim:
  python3 Scripts/words_denetle.py [Tools/words.md] [--sozluk _data/sozluk.yml] [--uyari]
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lotm  # noqa: E402

_CJK = re.compile(r"[\u4e00-\u9fff]")
_PACKED_BOLD_ZH = re.compile(r"\*\*[^*]+\*\*\s*\([^)]*[\u4e00-\u9fff][^)]*\)")
_QUOTED_SEG = re.compile(r'["“”\'][^"“”\']*["“”\']')
_STRAY_DQUOTE_END = re.compile(r'_\d+_\s*""\s*$')
_BANNED_PATTERNS = [
    (re.compile(r"\bgözbebeği\b", re.I), "gözbebeği → göz bebeği"),
    (re.compile(r"\bakılalmaz\b", re.I), "akılalmaz → akıl almaz"),
    (re.compile(r"\bsilüet\b", re.I), "silüet → siluet"),
    (re.compile(r"\bmutad\b", re.I), "mutad → mutat"),
    (re.compile(r"\bgizemli\b", re.I), "gizemli → esrarengiz"),
    (re.compile(r"Bay Gawain\b"), "Bay Gawain → Gawain Bey"),
]


def _norm_tr(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower().replace("İ", "i").replace("I", "ı"))


def _strip_quotes(s: str) -> str:
    return _QUOTED_SEG.sub("", s)


def _strip_zh_quotes(z: str) -> str:
    return z.replace("“", "").replace("”", "").replace("‘", "").replace("’", "").strip()


def denetle(
    words_yol: Path,
    sozluk_yol: Path | None = None,
) -> tuple[list[str], list[str]]:
    hatalar: list[str] = []
    uyarilar: list[str] = []

    if not words_yol.exists():
        return [f"dosya bulunamadı: {words_yol}"], []

    satirlar = words_yol.read_text(encoding="utf-8").splitlines()
    bolum = ""
    gorulen_cift: dict[tuple[str, str], int] = {}
    tr_kayit: dict[str, list[tuple[int, str, str]]] = defaultdict(list)

    for no, satir in enumerate(satirlar, 1):
        h = lotm._MD_BASLIK.match(satir)
        if h:
            bolum = h.group(2)
            continue

        donmus_mu = bolum.startswith("XII.") or "Frozen Lines" in bolum

        # 1. Dengesiz isaretler
        if satir.count("(") != satir.count(")"):
            hatalar.append(f"L{no}: dengesiz parantez ({satir.count('(')}/{satir.count(')')})")
        if satir.count("{") != satir.count("}"):
            hatalar.append(f"L{no}: dengesiz süslü parantez")
        if satir.count("**") % 2 != 0:
            hatalar.append(f"L{no}: tek sayıda ** kalın işareti")

        # 2. Kalinti yama notu / satir sonu artigi
        if "DEĞİŞTİRME:" in satir:
            hatalar.append(f"L{no}: kalıntı 'DEĞİŞTİRME:' yama notu")
        if _STRAY_DQUOTE_END.search(satir):
            hatalar.append(f"L{no}: satır sonunda artık '\"\"'")

        # 3. Yasakli / hatali bicim (yalnizca tirnak disi acik kullanim)
        if satir.lstrip().startswith("- "):
            temiz_tirnak = _strip_quotes(satir)
            for desen, aciklama in _BANNED_PATTERNS:
                if desen.search(temiz_tirnak):
                    hatalar.append(f"L{no}: {aciklama}")

        # 4. Madde ayristirma denetimi
        m = lotm._KELIME_MADDE.match(satir)
        if not m:
            continue

        kalin, kalan = m.group(1).replace("**", "").strip(), m.group(2)
        try:
            kalan_clean, genis, _haric = lotm.denetim_etiketi(kalan)
        except ValueError as exc:
            hatalar.append(f"L{no}: {exc}")
            continue

        if not kalan_clean or kalin.endswith(":") or kalan_clean.rstrip().endswith(":"):
            continue

        # 5. Ayni madde satirinda ikinci paketlenmis **terim** (Çince)
        if not donmus_mu and _PACKED_BOLD_ZH.search(kalan_clean):
            hatalar.append(
                f"L{no}: satırda birden fazla **terim** (Çince) paketlenmiş — ayrıştırıcı sonrakileri düşürür"
            )

        tr_list = lotm._parcala(lotm._PARANTEZ_BLOK.sub("", kalin))
        if not tr_list:
            continue
        en_list = lotm._madde_en(kalan_clean)
        zh_list = lotm._madde_zh(kalan_clean)

        # 6. Ayni satirda yinelenen Çince anahtar
        if not donmus_mu:
            seen_zh: set[str] = set()
            for z, _kesin in zh_list:
                nz = _strip_zh_quotes(z)
                if nz in seen_zh:
                    hatalar.append(f"L{no}: aynı maddede yinelenen Çince anahtar '{nz}'")
                seen_zh.add(nz)

        # 7. {geniş} veya 「」 olmadan tek karakterlik Çince anahtar
        if not donmus_mu and not genis:
            for z, kesin in zh_list:
                if len(z) == 1 and not kesin and _CJK.match(z):
                    hatalar.append(
                        f"L{no}: tek karakterlik Çince anahtar '{z}' — {{geniş}} ekleyin veya 「{z}」 yapın"
                    )

        # 8. Cift (TR + ZH) madde kontrolu
        if not donmus_mu:
            ayri = (
                len(tr_list) > 1
                and len(en_list) == len(tr_list)
                and len(zh_list) in (0, len(tr_list))
            )
            if ayri:
                for idx, tr in enumerate(tr_list):
                    z = zh_list[idx][0] if zh_list else ""
                    nt = _norm_tr(tr)
                    tr_kayit[nt].append((no, tr, z))
                    if z:
                        if (nt, z) in gorulen_cift:
                            hatalar.append(
                                f"L{no}: '{tr}' ({z}) L{gorulen_cift[(nt, z)]} ile birebir çift"
                            )
                        else:
                            gorulen_cift[(nt, z)] = no
            else:
                z_all = "/".join(z for z, _ in zh_list)
                for tr in tr_list:
                    nt = _norm_tr(tr)
                    tr_kayit[nt].append((no, tr, z_all))
                if zh_list:
                    for z, _ in zh_list:
                        nt = _norm_tr(tr_list[0])
                        if (nt, z) in gorulen_cift and gorulen_cift[(nt, z)] != no:
                            hatalar.append(
                                f"L{no}: '{tr_list[0]}' ({z}) L{gorulen_cift[(nt, z)]} ile birebir çift"
                            )
                        else:
                            gorulen_cift[(nt, z)] = no
                else:
                    uyarilar.append(f"L{no}: Çince anahtar yok — {tr_list[0]}")

    # 9. Farkli Çinceli ayni TR (bilgi)
    for nt, kayitlar in sorted(tr_kayit.items()):
        if len(kayitlar) > 1:
            ozet = ", ".join(f"L{n}({z or '-'})" for n, _t, z in kayitlar)
            uyarilar.append(f"yinelenen TR '{nt}': {ozet}")

    # 10. sozluk.yml Tek kayıt uyarisi (bilgi)
    if sozluk_yol and sozluk_yol.exists():
        sozluk = lotm.sozluk_yukle(sozluk_yol)
        soz_map: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for t in sozluk.terimler:
            if (t.kategori or "").startswith(lotm.KELIME_KATEGORI):
                continue
            soz_map[_norm_tr(t.tr)].append((t.tr, t.zh or ""))
        for nt, wlist in sorted(tr_kayit.items()):
            if nt in soz_map:
                w_info = ", ".join(f"L{n}({z})" for n, _t, z in wlist)
                s_info = ", ".join(f"{tr}({zh})" for tr, zh in soz_map[nt])
                uyarilar.append(f"sozluk.yml çakışması '{nt}': words={w_info} || sozluk={s_info}")

    # Son olarak tam yukleyici duman testi
    try:
        lotm.kelimeler_yukle(words_yol)
    except Exception as exc:
        hatalar.append(f"kelimeler_yukle hatası: {exc}")

    return hatalar, uyarilar


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="words.md yapısal denetleyicisi")
    ap.add_argument("yol", nargs="?", default=str(lotm.KELIMELER))
    ap.add_argument("--sozluk", default=None, help="sozluk.yml yolu (uyarı için)")
    ap.add_argument("--uyari", action="store_true", help="uyarıları da yazdır")
    a = ap.parse_args(argv)

    sozluk_yol = Path(a.sozluk) if a.sozluk else None
    hatalar, uyarilar = denetle(Path(a.yol), sozluk_yol)

    if a.uyari and uyarilar:
        print(f"UYARI ({len(uyarilar)}):")
        for u in uyarilar:
            print(f"  ! {u}")
    if hatalar:
        print(f"HATA ({len(hatalar)}):")
        for h in hatalar:
            print(f"  ✗ {h}")
        return 1
    if a.uyari:
        print(f"Tamam: 0 hata, {len(uyarilar)} uyarı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
