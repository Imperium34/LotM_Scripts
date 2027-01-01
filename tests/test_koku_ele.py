"""koku_ele.py: ayıklama cevabının okunması ve kısa incelemenin kuruluşu."""

import json

import pytest

import inceleme_sunucu as I
import koku_cila as C
import koku_ele as E
import sonra as S


def blok(k, isaret="[ ] kabul   [ ] ret   [ ] hep"):
    return (f"### K{k} · Ch_5 · ¶{k} · KARAR · koku çeviri kokusu\n✗ eski {k}\n✓ yeni {k}\n"
            f"Neden: gerekçe {k}\nKaynak: koku\n{isaret}\n")


def test_cevap_eksik_ya_da_gecersizse_durur():
    c = '```json\n{"eleme": [{"id": "E1", "karar": "KESİN", "takil": "YOK", "bozuk": false, "not": "n"}]}\n```'
    assert E.ayristir(c, ["E1"])["E1"]["karar"] == "KESIN"
    assert E.ayristir(c.replace("false", "true"), ["E1"])["E1"]["karar"] == "SOR"
    assert E.ayristir(c.replace("YOK", "SES"), ["E1"])["E1"] == {"karar": "SOR", "takil": "SES", "bozuk": False, "not": "n"}
    for bozuk, idler in ((c.replace("YOK", "X"), ["E1"]), (c, ["E1", "E2"]), (c, []), (c.replace("KESİN", "OLUR"), ["E1"]), ("yok", ["E1"])):
        with pytest.raises(ValueError):
            E.ayristir(bozuk, idler)


def test_yer_kurali():
    def y(karar, takil="YOK", bozuk=False):
        return E.yer({"karar": karar, "takil": takil, "bozuk": bozuk})
    assert [y("AT"), y("AT", "SES")] == ["at", "at"]
    assert [y("KESIN"), y("SOR")] == ["on", "on"]
    assert [y("SOR", "SES"), y("SOR", "ANLAM"), y("SOR", "CUMLE"), y("SOR", bozuk=True)] == ["sor"] * 4


def test_kisa_inceleme():
    kaynak = ("# x\n\n## 1. Anlam (3)\n\n" + blok(4) + "\n" + blok(1) + "\n" + blok(2, "[ ] kabul   [x] ret   [ ] hep")
              + "\n## 2. Hızlı (2)\n\n" + blok(3) + "\n" + blok(5) + "\n## Bilgi (1)\n\n- not\n")
    e = {k: {"karar": v, "takil": "SES" if k == 1 else "YOK", "bozuk": False, "not": f"not {k}"}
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


def test_cila():
    maddeler = [{"k": 1, "eski": "eski 1", "yeni": "yeni 1"}, {"k": 2, "eski": "eski 2", "yeni": "yeni 2"}]
    kayit = lambda i, karar, yeni=None: {"id": f"E{i}", "karar": karar, "yeni": yeni, "not": "n"}  # noqa: E731
    oku = lambda *k, koru=(): C.ayristir(json.dumps({"cila": list(k)}, ensure_ascii=False), maddeler, list(koru))  # noqa: E731
    r = oku(kayit(1, "DEĞİŞTİR", "daha iyi 1"), kayit(2, "DÜŞÜR"))
    assert [r[1]["karar"], r[1]["once"], r[1]["yeni"], r[2]["karar"]] == ["DEGISTIR", "yeni 1", "daha iyi 1", "DUSUR"]
    assert oku(kayit(1, "DEGISTIR", "eski 1"), kayit(2, "KAL"))[1]["karar"] == "DUSUR"
    assert oku(kayit(1, "DEGISTIR", "daha iyi 1"), kayit(2, "KAL"), koru=["eski 1"])[1]["karar"] == "DUSUR"
    for bozuk in ((kayit(1, "KAL"),), (kayit(1, "DEGISTIR"), kayit(2, "KAL")), (kayit(1, "KAL"), kayit(3, "KAL"))):
        with pytest.raises(ValueError):
            oku(*bozuk)
    kaynak = "# x\n\n## 1. Anlam (3)\n\n" + blok(1) + "\n" + blok(2) + "\n" + blok(3, "[x] kabul   [ ] ret   [ ] hep")
    r[3] = {"karar": "DEGISTIR", "once": "yeni 3", "yeni": "başka 3", "not": "n"}
    metin, dusen = E.cila_isle(kaynak, r, {5: "Önce eski 1 sonra. eski 2. eski 3."})
    assert dusen == {2: "n"}
    assert [d["yeni"] for d in S.inceleme_oku(metin)] == ["daha iyi 1", "yeni 2", "yeni 3"]
    assert "önceki öneri: «yeni 1»" in metin and "Bütün cümle: «Önce daha iyi 1 sonra.»" in metin
