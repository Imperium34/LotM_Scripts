"""koku.py: çeviri kokusu geçişinin ayrıştırması ve hatta bağlanışı."""

import koku
import okuma as O
import okuma_onerisi
import sonra as S

BOLUM = ("---\ntitle: x\n---\n\nKlein kapıyı açtı.\n\nBu feryat son derece şiddetli bir dehşet barındırıyordu.\n\n"
         "Dunn sustu. Dunn sustu.\n")
CIKTI = ("✗ Bu feryat son derece şiddetli bir dehşet barındırıyordu.\n✓ Feryatta müthiş bir dehşet vardı.\n"
         "G: Dehşet barındırmak kimsenin ağzından çıkmaz.\nP: 3\n\n"
         "✗ Dunn sustu.\n✓ Dunn bir şey demedi.\nG: iki kez geçiyor\nP: 1\n")


def test_ayristir():
    bulgular, sorular, bilgi = koku.ayristir(CIKTI, BOLUM, 7, "codex")
    assert [(d["p"], d["yeni"], d["kural"], d["puan"], d["okuma_motor"]) for d in bulgular] == [
        (2, "Feryatta müthiş bir dehşet vardı.", koku.KURAL, 3, ["codex"])]
    assert sorular == [] and len(bilgi) == 1 and "2 kez" in bilgi[0]["not"]


def test_bicim():
    assert koku.gecerli(CIKTI)
    assert koku.gecerli("Bulgu yok.\n")
    assert not koku.gecerli("Bölümü okudum, güzel olmuş.")
    assert not koku.gecerli(CIKTI + "\n✗ yarım kalan")


def test_sadakat_onerilerine_girer(tmp_path):
    yol = tmp_path / "1d_koku_cikti.md"
    yol.write_text(CIKTI, encoding="utf-8")
    o = okuma_onerisi.oneriler([], BOLUM, 7, yol)
    assert [(x["id"], x["no"], x["kural"]) for x in o] == [("O1", 2, f"{koku.KURAL} P3")]
    assert okuma_onerisi.oneriler([], BOLUM, 7) == []


def test_aile_ayri():
    assert S.aileler(koku.KURAL) == {"koku"}


def test_okuma_kipi_ayri_klasor(monkeypatch):
    assert O.bolum_klasoru(5).name == "Ch_5" and O.okuma_adimi() == "okuma"
    monkeypatch.setattr(O, "KOKU", True)
    assert O.bolum_klasoru(5).name == "Koku_5" and O.okuma_adimi() == "koku"
    assert O.bicim_gecerli("Bulgu yok.")


def test_hatta_sadakatten_once_kosar_ve_bicimsizse_durur(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from test_sonra_paralel import SahteBolum

    for ad, cevap, beklenen in (("iyi", CIKTI, 0), ("kotu", "Bölüm güzel.", 1)):
        klasor = tmp_path / ad
        klasor.mkdir()
        b, sira = SahteBolum(klasor), []
        asil_sadakat, asil_birlestir = b.sadakat, b.birlestir
        b.koku = lambda b=b: b._cift("1d_koku")
        b.sadakat = lambda okumalar, koku_cikti=None, f=asil_sadakat, s=sira: (s.append(koku_cikti), f(okumalar))[1]
        monkeypatch.setattr(S, "Bolum", lambda no, boy, ek=(), b=b: b)
        monkeypatch.setattr(S, "motor_sec", lambda adim, sec=None: "claude")

        def yurut(girdi, cikti, *_, adim=None, cevap=cevap, **__):
            cikti.write_text(cevap if adim == "koku" else "tamam", encoding="utf-8")
            return True

        monkeypatch.setattr(S, "yurut", yurut)
        a = SimpleNamespace(parti_boyu=6000, yanki="", kararlar=False, bastan=False, kuru=False, kesin_yok=False,
                            zincir_yeniden=False, motor=[], model=None, sure=30, ic_paralel=4)
        k, _ = S.bolum_isle(99, a, list(S.MODEL_ADIMLARI) + ["koku"], {}, cift=False, donem=False, koku_acik=True)
        assert k == beklenen
        assert sira == [klasor / "1d_koku_cikti.md" if beklenen == 0 else None]
        assert (klasor / "5_birlestir_cikti.md").exists() == (beklenen == 0)
