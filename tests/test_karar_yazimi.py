import pytest

import karar_yazimi as KY
import okuma
import sonra


@pytest.mark.parametrize("akis", ["sonra", "okuma"])
@pytest.mark.parametrize("kesinti", [False, True])
def test_karar_tekrarinda_yeni_metin_eklenmez(tmp_path, monkeypatch, akis, kesinti):
    monkeypatch.setattr(sonra, "BOLUMLER", tmp_path)
    monkeypatch.setattr(sonra, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(sonra, "ISTATISTIK", tmp_path / "istatistik.tsv")
    monkeypatch.setattr(sonra, "MOTOR_IST", tmp_path / "motor.tsv")
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = sonra.Bolum(70, 6000)
    b.klasor.mkdir(parents=True)
    b.dosya.write_text("Klein usulca baktı. Sonra yürüdü.\n")
    ad = "5_inceleme.md" if akis == "sonra" else "inceleme.md"
    inceleme = b.klasor / ad
    md = (
        "# İnceleme\n\n### K1 · Ch_70 · ¶1 · KARAR · okuma 1.6\n"
        "✗ usulca baktı\n✓ usulca baktı ve sustu\n[x] kabul [ ] ret [ ] hep\n\n"
        "### K2 · Ch_70 · ¶1 · KARAR · okuma 1.6\n"
        "✗ Sonra yürüdü\n✓ Sonra yavaşça yürüdü\n[ ] kabul [ ] ret [ ] hep\n"
    )
    inceleme.write_text(md)

    def uygula():
        if akis == "sonra":
            return b.kararlari_isle(False)
        return okuma.kararlari_isle("test", [70], False, inceleme)

    if kesinti:
        kaydet = KY.KararYazimi._kaydet

        def yarim_kaydet(self, bekleyen):
            if not bekleyen:
                raise OSError("kesinti")
            kaydet(self, bekleyen)

        with monkeypatch.context() as m:
            m.setattr(KY.KararYazimi, "_kaydet", yarim_kaydet)
            assert uygula() == "HATA: kesinti"
    else:
        assert uygula().startswith("1 karar uygulandi")
    assert b.dosya.read_text() == "Klein usulca baktı ve sustu. Sonra yürüdü.\n"

    assert uygula().startswith("0 karar uygulandi")
    assert b.dosya.read_text() == "Klein usulca baktı ve sustu. Sonra yürüdü.\n"
    b.dosya.write_text("Klein usulca baktı ve gülümsedi. Sonra yürüdü.\n")
    inceleme.write_text(md.replace("[ ] kabul", "[x] kabul"))
    assert uygula().startswith("1 karar uygulandi")
    assert b.dosya.read_text() == "Klein usulca baktı ve gülümsedi. Sonra yavaşça yürüdü.\n"


def test_yarim_kalan_coklu_yazimda_yalniz_tamamlanan_bolum_kaydedilir(tmp_path, monkeypatch):
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    inceleme, ilk, ikinci = [tmp_path / ad for ad in ("inceleme.md", "0070.md", "0071.md")]
    for yol in (inceleme, ilk, ikinci):
        yol.write_text("önce")
    anlik = {yol: yol.read_bytes() for yol in (ilk, ikinci)}
    kaydet = KY.lotm.atomik_yaz

    def kesilen_yazim(yol, veri, **ayarlar):
        if yol == ikinci:
            raise OSError("kesinti")
        kaydet(yol, veri, **ayarlar)

    with monkeypatch.context() as m:
        m.setattr(KY.lotm, "atomik_yaz", kesilen_yazim)
        with KY.karar_yazimi(inceleme, False) as yazim, pytest.raises(OSError, match="kesinti"):
            yazim.yaz(tmp_path, anlik, {ilk: "sonra", ikinci: "sonra"},
                      {ilk: ["K1"], ikinci: ["K2"]}, etiket="test")

    with KY.karar_yazimi(inceleme, False) as yazim:
        assert yazim.uygulanan == {"K1"}
        assert ilk.read_text() == "sonra"
        assert ikinci.read_text() == "önce"
        yazim.yaz(tmp_path, {ikinci: anlik[ikinci]}, {ikinci: "sonra"}, {ikinci: ["K2"]}, etiket="test")
    assert KY.KararYazimi(inceleme).uygulanan == {"K1", "K2"}
