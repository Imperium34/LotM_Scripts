"""Elle okuma kaydı: işaretleme, kaldığın yer, yayıma yaklaşan okunmamışlar."""

import io
import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

import durum
import okundu as O
import telefon_okur as T


@pytest.fixture
def bolumler(tmp_path):
    klasor = tmp_path / "_chapters"
    klasor.mkdir()
    for no, tarih in ((1, "2026-12-01"), (2, "2026-12-09"), (3, "2026-12-15"), (4, "2027-02-01")):
        (klasor / f"{no:04d}.md").write_text(
            f'---\ntitle: "Bölüm {no}"\ndate: {tarih} 20:00:00 +0300\n---\n\nMetin.\n', encoding="utf-8")
    return klasor


def test_isaretle_geri_al_ve_okuma_yeri(tmp_path):
    yol = tmp_path / "okundu.json"
    assert O.oku(yol) == {}
    kayit = O.isaretle([1, 2, 4], yol=yol, gun=date(2026, 12, 7))
    assert kayit == {1: "2026-12-07", 2: "2026-12-07", 4: "2026-12-07"}
    assert O.isaretle([2], yol=yol, gun=date(2026, 12, 8))[2] == "2026-12-07"  # ilk tarih korunur
    assert O.okuma_yeri(O.oku(yol), [1, 2, 3, 4]) == 3
    assert O.isaretle([2], False, yol=yol) == {1: "2026-12-07", 4: "2026-12-07"}
    assert json.loads(yol.read_text(encoding="utf-8")) == {"bolumler": {"1": "2026-12-07", "4": "2026-12-07"}}


def test_yayimi_yaklasan_okunmamislar(tmp_path, bolumler):
    yol = tmp_path / "okundu.json"
    O.isaretle([1], yol=yol)
    simdi = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
    assert [no for no, _ in O.yaklasan_okunmamislar(10, simdi=simdi, yol=yol, klasor=bolumler)] == [2, 3]
    satirlar = O.ozet_satirlari(10, simdi=simdi, yol=yol, klasor=bolumler)
    assert satirlar[0] == "Elle okuma: kaldığın yer 2"
    assert satirlar[1] == "UYARI: yayımına 10 günden az kalan okunmamış bölüm: 2 (09.12), 3 (15.12)"
    simdi = datetime(2026, 12, 10, tzinfo=timezone.utc)
    assert "2 (yayımlandı)" in O.ozet_satirlari(10, simdi=simdi, yol=yol, klasor=bolumler)[1]
    # Kayıt yoksa durum çıktısı değişmez.
    assert O.ozet_satirlari(yol=tmp_path / "yok.json", klasor=bolumler) == []


def test_cli_aralik_ve_geri(tmp_path, monkeypatch, capsys):
    yol = tmp_path / "okundu.json"
    monkeypatch.setattr(O, "YOL", yol)
    monkeypatch.setattr(O, "ozet_satirlari", lambda gun: ["Elle okuma: kaldığın yer 4"])
    assert O.main(["1-3,5"]) == 0
    assert sorted(O.oku(yol)) == [1, 2, 3, 5]
    assert O.main(["2", "--geri"]) == 0
    assert sorted(O.oku(yol)) == [1, 3, 5]
    with pytest.raises(SystemExit):
        O.main(["0-2"])
    assert "kaldığın yer 4" in capsys.readouterr().out


def test_durum_okuma_ozetini_gosterir(monkeypatch, capsys):
    monkeypatch.setattr(durum.okundu, "ozet_satirlari", lambda: ["Elle okuma: kaldığın yer 100"])
    monkeypatch.setattr(durum, "bekleyenleri_yaz", lambda: print("İşlem bekleyen bölüm yok."))
    assert durum.main(["--bekleyen"]) == 0
    assert capsys.readouterr().out.endswith("\nElle okuma: kaldığın yer 100\n")


def test_telefon_okundu_api(tmp_path, bolumler):
    sunucu = SimpleNamespace(netloc="127.0.0.1:8765", kok="http://127.0.0.1:8765", kod="k",
                             oturum="o", klasor=bolumler, okundu=tmp_path / "okundu.json")

    class Baglanti:
        def __init__(self, istek):
            self.istek, self.yanit = istek, bytearray()

        def settimeout(self, sure):
            pass

        def makefile(self, *args):
            return io.BytesIO(self.istek)

        def sendall(self, veri):
            self.yanit.extend(veri)

    def istek(yol, veri=None):
        govde = json.dumps(veri).encode() if veri is not None else b""
        baslik = [f"{'POST' if govde else 'GET'} {yol} HTTP/1.1", f"Host: {sunucu.netloc}", "Cookie: lotm_telefon=o"]
        if govde:
            baslik += [f"Origin: {sunucu.kok}", "Content-Type: application/json", f"Content-Length: {len(govde)}"]
        b = Baglanti("\r\n".join(baslik).encode() + b"\r\n\r\n" + govde)
        T.OkurIstegi(b, ("127.0.0.1", 1), sunucu)
        ust, icerik = bytes(b.yanit).split(b"\r\n\r\n", 1)
        return int(ust.split(b" ", 2)[1]), json.loads(icerik)

    assert istek("/api/okundu") == (200, {"okundu": [], "yer": 1})
    assert istek("/api/okundu/1", {"okundu": True}) == (200, {"okundu": [1], "yer": 2})
    assert istek("/api/okundu/2", {"okundu": True}) == (200, {"okundu": [1, 2], "yer": 3})
    assert istek("/api/okundu/1", {"okundu": False}) == (200, {"okundu": [2], "yer": 1})
    assert istek("/api/okundu/2", {"okundu": "evet"})[0] == 400
    assert istek("/api/okundu/9", {"okundu": True})[0] == 404
    assert sorted(O.oku(sunucu.okundu)) == [2]
