import pytest

import ceza_tara
import lotm


@pytest.fixture(autouse=True)
def ortak_bolumler(monkeypatch):
    bolumler = [lotm.Bolum(no, "Örnek metin.", "test") for no in (38, 39, 40)]
    monkeypatch.setattr(lotm, "bolumler_zh", lambda: bolumler)
    monkeypatch.setattr(lotm, "bolumler_tr", lambda: bolumler)
    monkeypatch.setattr(ceza_tara._capa, "TERIM_CAPALARI", False)
    monkeypatch.setattr(ceza_tara._capa, "sozluk_yukle", dict)
    monkeypatch.setattr(ceza_tara, "capa_yer_degistirme", lambda *_: {1: [("克莱恩", "", "")]})


@pytest.mark.parametrize(("secim", "ozet"), [("39", "1/3"), ("38", "—")])
def test_ceza_tara_dogrulanmis_vakalari_secime_gore_sayar(secim, ozet, capsys):
    ceza_tara.main(["--bolumler", secim, "--cezalar", "400"])
    satir, = (s for s in capsys.readouterr().out.splitlines() if s.strip().startswith("400"))
    assert satir.split()[-1] == ozet


def test_ceza_tara_ortak_bolum_yoksa_hata_verir(capsys):
    with pytest.raises(SystemExit) as hata:
        ceza_tara.main(["--bolumler", "50-52"])
    assert hata.value.code == 2
    assert "ortak ZH/TR bölümü yok" in capsys.readouterr().err
