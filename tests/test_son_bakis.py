"""son_bakis.py: geri alma, düzeltme, görüş ve eşleşme koruması."""

import pytest

import sonra as S
import son_bakis as B

METIN = "---\ntitle: x\n---\n\nAli kapıyı usulca açtı.\n\nVeli güldü geçti.\n\nAyşe sustu.\n"


def _inceleme():
    u = [{"p": 1, "kural": "okuma 1.6 tekrar", "kaynak": ["okuma"], "varsayilan": True, "eski": "yavaşça açtı", "yeni": "usulca açtı"}]
    k = [{"p": 3, "sinif": "KARAR", "kural": "sadakat Ş kayma", "kaynak": ["sadakat"], "eski": "Ayşe sustu", "yeni": "Ayşe durdu", "neden": "n"}]
    return S.inceleme_katmanla(S.inceleme_yaz(7, u, k, [], False))


def _kos(**c):
    return B.uygula(METIN, _inceleme(), {"geri_al": [], "duzelt": [], "bak": [], **c})


def test_geri_al_uygulananlarda_ters_doner():
    m, i, g = _kos(geri_al=[{"id": "U1", "neden": "derece (azaldı)"}, {"id": "U9"}])
    assert "yavaşça açtı" in m and len(g["geri_al"]) == 1 and len(g["atlanan"]) == 1
    (u,) = S.uygulanan_oku(i)
    assert (u["eski"], u["yeni"], u["geri"]) == ("usulca açtı", "yavaşça açtı", False) and "son bakış" in u["kural"]


def test_duzelt_eklenir_ve_bekleyeni_bozan_atlanir():
    m, i, g = _kos(duzelt=[{"eski": "güldü geçti", "yeni": "güldü", "neden": "n"}, {"eski": "Ayşe sustu", "yeni": "Ayşe sindi"},
                           {"eski": "yok", "yeni": "var"}])
    assert "Veli güldü." in m and "Ayşe sustu" in m and len(g["atlanan"]) == 2
    u = S.uygulanan_oku(i)
    assert len(u) == 2 and u[1]["p"] == "2" and u[1]["geri"] is False and "## Uygulananlar (2)" in i
    assert len(S.inceleme_oku(i)) == 1


def test_duzelt_yazilmis_maddenin_icinde():
    m, i, g = _kos(duzelt=[{"eski": "usulca", "yeni": "sessizce"}])
    (u,) = S.uygulanan_oku(i)
    assert "sessizce açtı" in m and u["yeni"] == "sessizce açtı" and u["eski"] == "yavaşça açtı" and g["duzelt"][0]["madde"] == "U1"


def test_bak_notu_maddeye_yazilir_ve_isaret_koymaz():
    _, i, g = _kos(bak=[{"id": "K1", "gorus": "kendi", "yeni": "Ayşe ses etmedi", "neden": "n"}, {"id": "K1", "gorus": "belki"}])
    assert "Son bakış: «Ayşe ses etmedi» — n\n[ ] kabul" in i and len(g["bak"]) == 1
    (k,) = S.inceleme_oku(i)
    assert not (k["kabul"] or k["ret"]) and k["yeni"] == "Ayşe durdu"


def test_ayristir_her_maddeye_hukum_ister():
    c = '```json\n{"yazilanlar": [{"id": "U1", "hukum": "kal"}, {"id": "U2", "hukum": "geri"}]}\n```'
    assert B.ayristir(c, ["U1", "U2"]) == {"geri_al": [{"id": "U2", "hukum": "geri"}], "duzelt": [], "bak": []}
    with pytest.raises(ValueError):
        B.ayristir(c, ["U1", "U2", "U3"])


def test_sonra_icinde_yazar_ve_anlik_farki_tutar(tmp_path, monkeypatch):
    klasor = tmp_path / "Ch_7"
    klasor.mkdir()
    dosya = tmp_path / "0007.md"
    dosya.write_text(METIN, encoding="utf-8")
    (klasor / "5_inceleme.md").write_text(_inceleme(), encoding="utf-8")
    b = S.Bolum.__new__(S.Bolum)
    b.no, b.klasor, b.dosya = 7, klasor, dosya
    monkeypatch.setattr(B, "bolum", lambda no, m, i: B.uygula(m, i, {"geri_al": [{"id": "U1", "neden": "n"}], "duzelt": [], "bak": []}))
    assert b.son_bakis(METIN.replace("usulca", "yavaşça").encode()) == "son bakış: 1 geri alındı, 0 düzeltme, 0 görüş"
    assert "yavaşça açtı" in dosya.read_text(encoding="utf-8") and "geri alındı" in (klasor / "5_inceleme.md").read_text(encoding="utf-8")
    assert (klasor / B.CIKTI).exists() and not S.SON_BAKIS


def test_kutuphane_sonraki_bolumu_icermez(tmp_path, monkeypatch):
    bol, rap = tmp_path / "b", tmp_path / "r"
    bol.mkdir()
    for n in (1, 2):
        (bol / f"000{n}.md").write_text(METIN, encoding="utf-8")
        (rap / f"Ch_{n}").mkdir(parents=True)
        (rap / f"Ch_{n}" / "5_inceleme.md").write_text(_inceleme().replace("[ ] kabul", "[x] kabul"), encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bol)
    monkeypatch.setattr(S, "RAPOR", rap)
    monkeypatch.setattr(B.O, "_zh_gruplari", lambda n: {1: "门"})
    k = B.kutuphane_kur(tmp_path / "k", 1)
    assert [y.name for y in (k / "bolumler").iterdir()] == ["0001.tsv"]
    assert (k / "bolumler" / "0001.tsv").read_text(encoding="utf-8").startswith("¶1\t门\tAli kapıyı")
    (_, satir) = (k / "gecmis_kararlar.tsv").read_text(encoding="utf-8").splitlines()
    assert satir.startswith("1\tkabul\tsadakat")


def test_sakla_sonucu_basmaz_ve_ustune_yazmaz(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(B, "bolum", lambda *a, **k: (None, None, {"geri_al": ["GİZLİ"]}))
    assert B.sakla(7, METIN, _inceleme(), tmp_path / "y") == 0
    assert "GİZLİ" not in capsys.readouterr().out and "GİZLİ" in (tmp_path / "y" / "son_bakis_aramali.json").read_text(encoding="utf-8")
    assert B.sakla(7, METIN, _inceleme(), tmp_path / "y") == 1
