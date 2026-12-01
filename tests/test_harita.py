import bolum
import lotm
from harita import dogrula, replik


def test_dogrula_bos_ve_bozuk_satirlardan_sonra_devam_eder(tmp_path, monkeypatch, capsys):
    yol = tmp_path / "alintilar.txt"
    yol.write_text("# Alıntılar\n8|1| \nbozuk\n8|1|克莱恩\n", encoding="utf-8-sig")
    monkeypatch.setattr(dogrula, "gruplar", lambda no, ikinci: {1: {"ZH": "克莱恩"}})

    assert dogrula.main([str(yol)]) == 1
    out, err = capsys.readouterr()
    assert f"{yol}:2:" in err and f"{yol}:3:" in err
    assert out == "OK  8 ¶1 克莱恩\n"


def test_dogrula_genis_aramada_kaynagi_bir_kez_okur(monkeypatch):
    okunanlar = []

    def oku():
        okunanlar.append("zh")
        return [lotm.Bolum(8, "克莱恩，伦纳德。", "zh")]

    monkeypatch.setattr(bolum, "_onbellek", {})
    monkeypatch.setitem(bolum.KAYNAKLAR, "zh", ("ZH", oku, lotm.ZH_BASLIK))
    monkeypatch.setattr(dogrula, "gruplar", lambda no, ikinci: {2: {"ZH": "克莱恩，伦纳德。"}})
    assert dogrula.genis_bul("克莱恩", "en") == (8, 2)
    assert dogrula.genis_bul("伦纳德", "en") == (8, 2)
    assert okunanlar == ["zh"]


def test_replik_adi_onceki_grupta_oldugunda_bulunur(monkeypatch):
    gruplar = {1: {"ZH": "克莱恩说："}, 2: {"ZH": "“你好。”"}, 3: {"ZH": "“再见。”"}}
    monkeypatch.setattr(replik, "gruplar", lambda no, ikinci: gruplar)

    assert replik.replikler("克莱恩", [8]) == {8: [(2, "“你好。”")]}
    assert replik.replikler("克莱恩", [8], k=0) == {8: []}
