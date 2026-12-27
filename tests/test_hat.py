# -*- coding: utf-8 -*-
"""hat.py -- şablon, çeviri ve sonra tek komutta: atlama, durma, bildirim."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hat as H  # noqa: E402


@pytest.fixture
def hat(tmp_path, monkeypatch):
    """Sahte adımlar: her betik kendi çıktısını yazar; 'bozuk' olan 3 döner."""
    b = SimpleNamespace(no=181, dosya=tmp_path / "0181.md", sablon=tmp_path / "Ch_181.md")
    inceleme = tmp_path / "5_inceleme.md"
    o = SimpleNamespace(b=b, inceleme=inceleme, cagrilar=[], bildirimler=[], bozuk=None, yazmaz=None)
    ciktilar = {"sablon": b.sablon, "cevir": b.dosya, "sonra": inceleme}

    def run(komut, cwd=None):
        ad = Path(komut[1]).stem
        o.cagrilar.append([ad, *komut[2:]])
        if ad == o.bozuk:
            return SimpleNamespace(returncode=3)
        if ad != o.yazmaz:
            ciktilar[ad].write_text("x", encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(H.subprocess, "run", run)
    monkeypatch.setattr(H.sonra, "Bolum", lambda no, parti_boyu: b)
    monkeypatch.setattr(H.durum, "inceleme", lambda _b: (
        ("rapor hazır", "incele 181") if inceleme.exists() else ("eksik", "sonra 181 --otomatik")))
    monkeypatch.setattr(H.bildirim, "gonder", lambda baslik, mesaj, *a: o.bildirimler.append((baslik, mesaj)))
    return o


def test_uc_adimi_sirayla_kosar(hat, capsys):
    assert H.main(["181", "--tarot-tamam", "--sablon-motor", "claude"]) == 0
    assert hat.cagrilar == [["sablon", "181", "--tarot-tamam", "--motor", "claude"],
                            ["cevir", "181"], ["sonra", "181", "--otomatik"]]
    assert "./calistir.sh incele 181 --tek" in capsys.readouterr().out
    assert hat.bildirimler == []  # kısa başarılı koşu


def test_hatada_durur_ve_ayni_komut_kaldigi_yerden_surer(hat, capsys):
    hat.bozuk = "cevir"
    assert H.main(["181"]) == 3
    assert [c[0] for c in hat.cagrilar] == ["sablon", "cevir"]
    assert "cevir adımı başarısız" in capsys.readouterr().out
    (baslik, mesaj), = hat.bildirimler
    assert baslik == "✗ hat 181 durdu" and "cevir" in mesaj

    hat.bozuk, hat.cagrilar[:] = None, []
    assert H.main(["181"]) == 0
    assert [c[0] for c in hat.cagrilar] == ["cevir", "sonra"]
    hat.cagrilar.clear()
    assert H.main(["181"]) == 0 and hat.cagrilar == []


def test_eksik_inceleme_basari_sayilmaz(hat):
    hat.yazmaz = "sonra"  # çıkış 0, ama inceleme dosyası yok
    assert H.main(["181"]) == 1


def test_cevrilmis_bolume_sablon_uretmez_ve_kuru_calistirmaz(hat, capsys):
    hat.b.dosya.write_text("x", encoding="utf-8")
    assert H.main(["181", "--kuru"]) == 0
    assert "hat 181: sonra\n" in capsys.readouterr().out and hat.cagrilar == []


def test_baslangictaki_onayar_alt_adimlara_sabitlenir(hat, monkeypatch, tmp_path):
    yol = tmp_path / "motor.json"
    yol.write_text('{"onayar": "codex"}', encoding="utf-8")
    monkeypatch.setattr(H.M, "ONAYAR_YOLU", yol)
    monkeypatch.setenv("LOTM_ONAYAR", "")  # koşunun yazdığı değer test sonunda geri alınır
    gorulen, asil = [], H.subprocess.run

    def run(komut, cwd=None):
        gorulen.append(H.M.onayar())
        yol.write_text('{"onayar": "claude"}', encoding="utf-8")
        return asil(komut, cwd=cwd)

    monkeypatch.setattr(H.subprocess, "run", run)
    assert H.main(["181"]) == 0
    assert gorulen == ["codex"] * 3
