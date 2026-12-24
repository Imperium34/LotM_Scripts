"""sonra: model geçişlerinden önce duzelt.py kesin düzeltmeleri (24 Ara)."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sonra as S  # noqa: E402


def test_duzelt_acik(monkeypatch):
    monkeypatch.delenv("LOTM_SONRA_DUZELT", raising=False)
    assert S.duzelt_acik(SimpleNamespace(kuru=False, duzelt_yok=False))
    assert not S.duzelt_acik(SimpleNamespace(kuru=True, duzelt_yok=False))
    assert not S.duzelt_acik(SimpleNamespace(kuru=False, duzelt_yok=True))
    monkeypatch.setenv("LOTM_SONRA_DUZELT", "0")
    assert not S.duzelt_acik(SimpleNamespace(kuru=False, duzelt_yok=False))


def _bolum(tmp_path):
    b = S.Bolum.__new__(S.Bolum)
    b.no, b.klasor = 159, tmp_path / "Ch_159"
    return b


def test_kesin_duzelt_uygular_ve_gunluk_yazar(tmp_path, monkeypatch, capsys):
    cagri = {}

    def sahte_run(komut, **k):
        cagri["komut"] = komut
        return subprocess.CompletedProcess(
            komut, 0, "  lint          3 değişiklik, 1 dosya\n  sapka         1 değişiklik, 1 dosya\n\n1 dosya yazıldı.\n", "")

    monkeypatch.setattr(S.subprocess, "run", sahte_run)
    b = _bolum(tmp_path)
    assert b.kesin_duzelt() is True
    k = cagri["komut"]
    assert k[1].endswith("duzelt.py")
    assert k[2:5] == ["sapka", "lint", "bicim"]
    assert k[5:] == ["--bolum", "159", "--uygula", "--evet"]
    assert "1 dosya yazıldı" in (b.klasor / "0_duzelt.txt").read_text(encoding="utf-8")
    assert "4 kesin düzeltme yazıldı" in capsys.readouterr().out


def test_kesin_duzelt_hatada_hatti_durdurmaz(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(S.subprocess, "run",
                        lambda komut, **k: subprocess.CompletedProcess(komut, 1, "HATA\n", ""))
    assert _bolum(tmp_path).kesin_duzelt() is False
    assert "UYARI" in capsys.readouterr().out
