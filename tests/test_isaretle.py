"""isaretle.py: doğrulama, kullanıcının işaretini koruma, yazma."""

import json

import pytest

import isaretle as I
import sonra as S

METIN = "---\ntitle: x\n---\n\nAli kapıyı usulca açtı.\n\nVeli güldü, sonra da hiç konuşmadan geçti.\n\nAyşe sustu.\n"


@pytest.fixture(autouse=True)
def _koru(monkeypatch):
    monkeypatch.setattr(I.koku, "korunanlar", lambda no: [])


def _inc():
    k = [{"p": p, "sinif": "KARAR", "kural": "sadakat Ş kayma", "kaynak": ["sadakat"], "eski": e, "yeni": y, "neden": "n"}
         for p, e, y in ((2, "güldü", "gülümsedi"), (3, "Ayşe sustu", "Ayşe durdu"))]
    u = [{"p": 1, "kural": "okuma 1.6 tekrar", "kaynak": ["okuma"], "varsayilan": True, "eski": "yavaşça açtı", "yeni": "usulca açtı"}]
    return S.inceleme_katmanla(S.inceleme_yaz(7, u, k, [], False))


def _cevap(k1=None, k2=None, **ek):
    k1 = {"id": "K1", "karar": "kabul", "yeni": None, "neden": "", **(k1 or {})}
    k2 = {"id": "K2", "karar": "ret", "yeni": None, "neden": "yerinde", **(k2 or {})}
    return json.dumps({"maddeler": [k1, k2], "yazilanlar": [{"id": "U1", "hukum": "geri", "neden": "n"}], "ekle": [], "bak": ["K1"], **ek})


def _coz(cevap, inc=None):
    return I.ayristir(cevap, METIN, inc or _inc(), 7, False)


def test_isaretler_yazar_ve_bolume_dokunmaz():
    inc = _inc()
    r, hata = _coz(_cevap({"yeni": "gülüverdi", "neden": "derece"}), inc)
    assert not hata
    yeni, atlanan = I.isaretle(inc, r, inc, 7, METIN, False)
    k = {s["k"]: s for s in S.inceleme_oku(yeni)}
    assert k[1]["kabul"] and k[1]["yeni"] == "gülüverdi" and k[2]["ret"] and not atlanan
    assert S.uygulanan_oku(yeni)[0]["geri"] and "önceki öneri: «gülümsedi»" in yeni
    assert not I.bekleyenler(yeni) or all(not I.kullanicinin(s, I.bloklar(yeni)[s["k"]]) for s in S.inceleme_oku(yeni))


def test_acik_isaretsiz_kalir():
    inc = _inc()
    r, _ = _coz(_cevap(k2={"karar": "acik", "yeni": "Ayşe ses etmedi"}), inc)
    yeni, _ = I.isaretle(inc, r, inc, 7, METIN, False)
    k2 = S.inceleme_oku(yeni)[1]
    assert not (k2["kabul"] or k2["ret"]) and k2["yeni"] == "Ayşe ses etmedi" and "size kaldı" in yeni


@pytest.mark.parametrize("cevap,parca", [
    (_cevap({"karar": "belki"}), "geçersiz karar"),
    (_cevap({"id": "K9"}), "eksik ['K1']"),
    (_cevap({"yeni": "Veli güldü, sonra da hiç konuşmadan geçti."}), "dışındaki metni"),
    (_cevap(yazilanlar=[]), "yazilanlar"),
    (_cevap(ekle=[{"eski": "yok", "yeni": "var"}]), "tam bir kez"),
    (_cevap(ekle=[{"eski": "Veli güldü", "yeni": "Veli sırıttı"}]), "aynı yere"),
])
def test_bozuk_cevap_gecmez(cevap, parca):
    assert any(parca in h for h in _coz(cevap)[1])


def test_kullanicinin_isareti_kalir():
    inc = _inc().replace("[ ] kabul   [ ] ret   [ ] hep", "[x] kabul   [ ] ret   [ ] hep", 1)
    assert [s["k"] for s in I.bekleyenler(inc)] == [2]
    on = inc.replace("[x] kabul", "Ön: kabul (P3)\n[x] kabul", 1)
    assert [s["k"] for s in I.bekleyenler(on)] == [1, 2]
    assert [s["k"] for s in I.bekleyenler(on.replace("(P3)", "(P3) · onaylandı"))] == [2]
    # model çalışırken işaretlenen madde
    temiz = _inc()
    r, _ = _coz(_cevap(), temiz)
    yeni, atlanan = I.isaretle(inc, r, temiz, 7, METIN, False)
    assert atlanan and "Ön: " not in I.bloklar(yeni)[1]


def test_yeni_madde_eklenir():
    inc = _inc()
    r, hata = _coz(_cevap(ekle=[{"eski": "hiç konuşmadan", "yeni": "tek söz etmeden", "neden": "n"}]), inc)
    assert not hata
    yeni, _ = I.isaretle(inc, r, inc, 7, METIN, False)
    k3 = next(s for s in S.inceleme_oku(yeni) if s["k"] == 3)
    assert k3["kabul"] and k3["p"] == "2" and "1 yeni madde" in I.rapor(7, r, yeni, [], [])
