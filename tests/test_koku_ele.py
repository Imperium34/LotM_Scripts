"""koku_ele.py: ayıklama cevabının okunması ve kısa incelemenin kuruluşu."""

import pytest

import inceleme_sunucu as I
import koku_ele as E
import sonra as S


def blok(k, isaret="[ ] kabul   [ ] ret   [ ] hep"):
    return (f"### K{k} · Ch_5 · ¶{k} · KARAR · koku çeviri kokusu\n✗ eski {k}\n✓ yeni {k}\n"
            f"Neden: gerekçe {k}\nKaynak: koku\n{isaret}\n")


def test_cevap_eksik_ya_da_gecersizse_durur():
    c = '```json\n{"eleme": [{"id": "E1", "karar": "KESİN", "bozuk": false, "not": "n"}]}\n```'
    assert E.ayristir(c, ["E1"])["E1"]["karar"] == "KESIN"
    assert E.ayristir(c.replace("false", "true"), ["E1"])["E1"]["karar"] == "SOR"
    for bozuk, idler in ((c, ["E1", "E2"]), (c, []), (c.replace("KESİN", "OLUR"), ["E1"]), ("yok", ["E1"])):
        with pytest.raises(ValueError):
            E.ayristir(bozuk, idler)


def test_yer_kurali():
    def y(p, karar, bozuk=False):
        return E.yer(p, {"karar": karar, "bozuk": bozuk})
    assert [y(3, "AT"), y(2, "AT")] == ["at", "at"]
    assert [y(3, "KESIN"), y(3, "SOR")] == ["on", "sor"]
    assert [y(2, "KESIN"), y(2, "SOR"), y(2, "SOR", True)] == ["on", "on", "sor"]


def test_kisa_inceleme():
    kaynak = ("# x\n\n## 1. Anlam (3)\n\n" + blok(4) + "\n" + blok(1) + "\n" + blok(2, "[ ] kabul   [x] ret   [ ] hep")
              + "\n## 2. Hızlı (2)\n\n" + blok(3) + "\n" + blok(5) + "\n## Bilgi (1)\n\n- not\n")
    e = {k: {"karar": v, "bozuk": False, "not": f"not {k}"}
         for k, v in {1: "SOR", 2: "KESIN", 3: "KESIN", 4: "AT", 5: "SOR"}.items()}
    metin, at, yerler = E.kisa_kur(kaynak, e, {1: 3, 2: 3, 3: 3, 4: 2, 5: 2}, "x-kisa")
    assert yerler == {1: "sor", 2: "sor", 3: "on", 4: "at", 5: "on"}
    s = S.inceleme_oku(metin)
    assert [(d["k"], d["kabul"], d["ret"], d["on"]) for d in s] == [
        (1, False, False, False), (2, False, True, False), (3, True, False, True), (5, True, False, True)]
    assert [(d["eski"], d["yeni"]) for d in s] == [(f"eski {k}", f"yeni {k}") for k in (1, 2, 3, 5)]
    assert "K4 " in at and "K4 " not in metin
    ms, _, _ = I.maddeler(metin)
    assert [m["k"] for m in ms if m["on"] and not m["onay"]] == [3, 5]
    ret = I.madde_yaz(metin, 3, False, True, False, None, True)
    assert [d["ret"] for d in S.inceleme_oku(ret) if d["k"] == 3] == [True]
