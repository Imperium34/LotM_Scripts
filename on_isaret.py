"""sonra incelemesinde elle okunup güvenli bulunan maddeleri ön işaretler (inceleme sayfası: Boşluk onaylar).

  python3 on_isaret.py 205 2 5 9 --ret 4      K2, K5, K9 -> '[x] kabul', K4 -> '[x] ret'
                                              (+ 'Ön: … (elle, Çinceyle okundu)')

--ret, aynı yere dokunan öneriler içindir: biri kabul ön işareti alınca öteki açıkta kalmasın.

Çince kaynakla elle okumadan sonra kullanılır; hiçbir madde gizlenmez, bölüme yazılmaz.
Kararı verilmiş, 'Dikkat:' taşıyan ve K numarası olmayan maddede durur, hiçbir şey yazmaz.
Otomatiği yok: 201-204'te denenen model ayıklaması ve motor uzlaşısı ön işaretlerin 5'te 1'inde
kullanıcıyla ters düştü; koku-29-40'ta elle okunan 147 ön işaretin hiçbiri geri alınmadı (1 Oca 2027).
"""

import argparse
import re

import lotm
import sonra as S

ETIKET = "Ön: {} (elle, Çinceyle okundu)"


def isaretle(metin: str, maddeler: list, ret: tuple | list = ()) -> str:
    if set(maddeler) & set(ret):
        raise ValueError("aynı madde hem kabul hem ret")
    for k, karar in [(k, "kabul") for k in maddeler] + [(k, "ret") for k in ret]:
        m = re.search(rf"(?ms)^### K{k} · (?:(?!^### ).)*?^\[ \] kabul   \[ \] ret   \[ \] hep$", metin)
        if not m:
            raise ValueError(f"K{k}: işaretsiz madde bulunamadı")
        if re.search(r"(?m)^Dikkat: ", m[0]):
            raise ValueError(f"K{k}: 'Dikkat:' taşıyor, ön işaretlenmez")
        metin = metin[:m.start()] + m[0].replace(f"[ ] {karar}", f"[x] {karar}", 1).replace(
            "[x] kabul   " if karar == "kabul" else "[ ] kabul   [x]",
            ETIKET.format(karar) + "\n" + ("[x] kabul   " if karar == "kabul" else "[ ] kabul   [x]"), 1) + metin[m.end():]
    return metin


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("no", type=int)
    ap.add_argument("k", type=int, nargs="+")
    ap.add_argument("--ret", type=int, nargs="+", default=[])
    a = ap.parse_args(argv)
    yol = S.RAPOR / f"Ch_{a.no}" / "5_inceleme.md"
    try:
        metin = isaretle(yol.read_text(encoding="utf-8"), a.k, a.ret)
    except ValueError as e:
        print(f"HATA: {e}")
        return 1
    lotm.atomik_yaz(yol, metin)
    print(f"ön işaret: {len(a.k)} kabul, {len(a.ret)} ret")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
