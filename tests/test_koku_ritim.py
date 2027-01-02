"""koku_ritim.py: işaretli metin, cevabın okunması ve yeniden kurulan inceleme."""

import json

import pytest

import koku_ritim as R
import sonra as S

BOS = "[ ] kabul   [ ] ret   [ ] hep"


def blok(k, isaret=BOS, on=False):
    return (f"### K{k} · Ch_5 · ¶{k} · KARAR · koku çeviri kokusu\n✗ eski {k}\n✓ yeni {k}\nNeden: gerekçe {k}\n"
            + ("Ön: kabul (P2, eleme KESIN)\n" if on else "") + isaret + "\n")


def test_ritim():
    metin = "eski 2. Önce eski 1 sonra."
    maddeler = [{"k": 1, "eski": "eski 1", "yeni": "eski 2 gibi"}, {"k": 2, "eski": "eski 2", "yeni": "yeni 2"}]
    assert R.uygulanmis(metin, maddeler) == "yeni 2. Önce eski 2 gibi sonra."
    assert R.uygulanmis(metin, maddeler, True).startswith("〔E2: yeni 2〕. Önce 〔E1: ")
    kayit = lambda i, karar, yeni=None: {"id": f"E{i}", "karar": karar, "yeni": yeni, "not": "n"}  # noqa: E731
    oku = lambda *k: R.ayristir(json.dumps({"ritim": list(k)}), maddeler, [])  # noqa: E731
    r = oku(kayit(1, "YENİDEN", "eski 1"), kayit(2, "YENIDEN", "akan 2"))
    assert [r[1]["karar"], r[2]["karar"], r[2]["yeni"]] == ["ESKI", "YENIDEN", "akan 2"]
    for bozuk in ((kayit(1, "BIRAK"),), (kayit(1, "YENIDEN"), kayit(2, "BIRAK")),
                  (kayit(1, "YENIDEN", "〔E1: a〕"), kayit(2, "BIRAK"))):
        with pytest.raises(ValueError):
            oku(*bozuk)


def test_inceleme_ve_kullanici_isareti():
    kaynak = ("# x\n\n## 1. Karar bekleyenler (3)\n\n" + blok(1) + "\n" + blok(2, "[x] kabul   [ ] ret   [ ] hep") + "\n" + blok(3)
              + "\n## 2. Ön işaretli kabul (2)\n\n" + blok(4, "[x] kabul   [ ] ret   [ ] hep", True) + "\n"
              + blok(5, "[x] kabul   [ ] ret   [ ] hep", True)).replace("✓ yeni 2", "✓ Bir. İki.").replace("✓ yeni 4", "✓ Üç. Dört.")
    kayit = lambda once, yeni, karar="YENIDEN": {"karar": karar, "once": once, "yeni": yeni, "not": "n"}  # noqa: E731
    r = {1: kayit("yeni 1", "akan 1"), 2: kayit("Bir. İki.", "Bir, iki."), 3: kayit("yeni 3", "yeni 3", "ESKI"),
         4: kayit("Üç. Dört.", "Üç, dört."), 5: kayit("yeni 5", "yeni 5", "BIRAK")}
    metin = R.ritim_kur(kaynak, r, {5: "eski 1. eski 2. eski 3. Önce eski 4 sonra. eski 5."}, "x-ritim")
    s = {d["k"]: d for d in S.inceleme_oku(metin)}
    assert [(k, d["yeni"], d["kabul"], d["on"]) for k, d in s.items()] == [
        (1, "yeni 1", False, False), (2, "Bir. İki.", True, False), (3, "yeni 3", False, False),
        (4, "Üç, dört.", True, True), (5, "yeni 5", True, True)]
    assert "«Bir, iki.»" in metin and "Bütün cümle: «Önce Üç, dört. sonra.»" in metin


@pytest.mark.parametrize("acik", [True, False])
def test_isaretleme_anahtari(tmp_path, monkeypatch, capsys, acik):
    import isaretle
    import okuma
    kaynak = tmp_path / "x-kisa" / "inceleme.md"
    kaynak.parent.mkdir()
    kaynak.write_text("# x\n\n## 1. Karar bekleyenler (1)\n\n" + blok(1), encoding="utf-8")
    (tmp_path / "0005.md").write_text("eski 1.", encoding="utf-8")
    monkeypatch.setattr(okuma, "RAPOR", tmp_path)
    monkeypatch.setattr(S, "BOLUMLER", tmp_path)
    monkeypatch.setattr(S, "ISARETLE", acik)
    monkeypatch.setattr(R, "oku", lambda *a, **k: {1: {"karar": "BIRAK", "once": "yeni 1", "yeni": "yeni 1", "not": "n"}})
    cagri = []
    monkeypatch.setattr(isaretle, "calistir", lambda yol, nolar, koku, **k: cagri.append((yol.parent.name, nolar, koku)) or "tamam")
    assert R.main(["x-kisa"]) == 0
    assert cagri == ([("x-ritim", [5], True)] if acik else [])
    assert ("işaretleme: açık" in capsys.readouterr().out) is acik
