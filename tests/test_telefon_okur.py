import errno
import io
import json
import stat
import subprocess
from types import SimpleNamespace

import pytest

import telefon_okur as T


@pytest.mark.parametrize(("secenekler", "beklenen", "tailscale"), [
    ([], "127.0.0.1", False),
    (["--adres", "192.168.1.22"], "192.168.1.22", False),
    (["--tailscale"], "100.101.102.103", True),
])
def test_dinleme_adresi(monkeypatch, tmp_path, secenekler, beklenen, tailscale):
    monkeypatch.setenv("LOTM_TELEFON_JETON", str(tmp_path / "jeton"))

    def komut(argv, **kwargs):
        assert tailscale and argv == ["tailscale", "ip", "-4"]
        return subprocess.CompletedProcess(argv, 0, stdout="100.101.102.103\n")

    def sunucu(adres, klasor, jeton=None):
        assert adres == (beklenen, 8765)
        assert (jeton is not None) == (beklenen != "127.0.0.1")
        raise KeyboardInterrupt

    monkeypatch.setattr("sys.argv", ["telefon_okur.py", *secenekler])
    monkeypatch.setattr(T.subprocess, "run", komut)
    monkeypatch.setattr(T, "OkurSunucusu", sunucu)
    with pytest.raises(KeyboardInterrupt):
        T.main()


@pytest.mark.parametrize(("secenekler", "portlar"), [
    (["--adres", "192.168.1.22"], [8765, 0]),
    (["--adres", "192.168.1.22", "--port", "8765"], [8765]),
    ([], [8765]),
])
def test_dolu_port_yalniz_telefon_kipinde_bos_porta_gecer(monkeypatch, tmp_path, secenekler, portlar):
    monkeypatch.setenv("LOTM_TELEFON_JETON", str(tmp_path / "jeton"))
    denenen = []

    def sunucu(adres, klasor, jeton=None):
        denenen.append(adres[1])
        if adres[1] == 0:
            raise KeyboardInterrupt
        raise OSError(errno.EADDRINUSE, "Address already in use")

    monkeypatch.setattr("sys.argv", ["telefon_okur.py", *secenekler])
    monkeypatch.setattr(T, "OkurSunucusu", sunucu)
    with pytest.raises(KeyboardInterrupt if portlar[-1] == 0 else SystemExit):
        T.main()
    assert denenen == portlar


def test_tailscale_aginda_olmayan_adres_reddedilir(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["telefon_okur.py", "--tailscale"])
    monkeypatch.setattr(T.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout="192.168.1.22\n"))
    with pytest.raises(SystemExit) as hata:
        T.main()
    assert hata.value.code == 2
    assert "geçerli bir Tailscale IPv4 adresi" in capsys.readouterr().err


@pytest.fixture
def bolum_dosyasi(tmp_path, monkeypatch):
    klasor = tmp_path / "_chapters"
    klasor.mkdir()
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    dosya = klasor / "0068.md"
    dosya.write_bytes((
        '\ufeff---\r\nlayout: post\r\ntitle: "Bölüm 68: Örnek"\r\n'
        'date: 2026-12-02 20:00:00 +0300\r\n---\r\n\r\n'
        '_İlk cümle._\r\n\r\n \t\r\nİkinci paragraf.\r\nDevamı.  \r\n\r\nSon paragraf.\r\n'
    ).encode("utf-8"))
    return dosya


def test_paragraf_degisiminde_ust_bilgi_ve_satir_sonlari_korunur(bolum_dosyasi, tmp_path):
    dosya = bolum_dosyasi
    ham = dosya.read_bytes()
    bolum = T.Bolum(68, ham)
    veri = bolum.veri()
    assert veri["baslik"] == "Bölüm 68: Örnek"
    assert veri["paragraflar"] == ["_İlk cümle._", "İkinci paragraf.\nDevamı.  ", "Son paragraf."]
    assert bolum.duzenle(dosya, {"surum": veri["surum"], "sira": 0, "metin": "_İlk cümle._"}) is bolum
    assert not (tmp_path / "yedek").exists()

    sonuc = bolum.duzenle(dosya, {"surum": veri["surum"], "sira": 1, "metin": "Daha kısa.\n\nYeni paragraf."})
    assert sonuc.veri()["paragraflar"] == ["_İlk cümle._", "Daha kısa.", "Yeni paragraf.", "Son paragraf."]
    assert dosya.read_bytes() == ham.replace("İkinci paragraf.\r\nDevamı.  ".encode(),
                                             "Daha kısa.\r\n\r\nYeni paragraf.".encode())
    yedek, = (tmp_path / "yedek").glob("*/*/0068.md")
    assert yedek.read_bytes() == ham


def test_diger_yazar_kayit_yaptiysa_dosya_degismez(bolum_dosyasi, tmp_path):
    dosya = bolum_dosyasi
    bolum = T.Bolum(68, dosya.read_bytes())
    guncel = bolum.ham.replace("_İlk cümle._".encode(), "Bilgisayarda yazılan cümle.".encode())
    dosya.write_bytes(guncel)
    with pytest.raises(T.OkurHatasi) as hatali:
        bolum.duzenle(dosya, {"surum": bolum.surum, "sira": 1, "metin": "Telefondaki taslak."})
    assert hatali.value.durum == 409
    assert not (tmp_path / "yedek").exists()
    assert dosya.read_bytes() == guncel


def test_erisim_ve_kayit_http_yolu(bolum_dosyasi):
    sunucu = SimpleNamespace(netloc="127.0.0.1:8765", kok="http://127.0.0.1:8765",
                             kod="test-kodu", oturum="test-oturumu", klasor=bolum_dosyasi.parent)

    class Baglanti:
        def __init__(self, istek):
            self.istek = istek
            self.yanit = bytearray()

        def settimeout(self, sure):
            pass

        def makefile(self, *args):
            return io.BytesIO(self.istek)

        def sendall(self, veri):
            self.yanit.extend(veri)

    def istek(yol, veri=None, cerez="", origin=None, host=None):
        govde = json.dumps(veri).encode() if veri is not None else b""
        kip = "POST" if govde else "GET"
        baslik = [f"{kip} {yol} HTTP/1.1", f"Host: {host or sunucu.netloc}"]
        if cerez:
            baslik.append(f"Cookie: {cerez}")
        if govde:
            baslik.extend([f"Origin: {origin or sunucu.kok}", "Content-Type: application/json",
                           f"Content-Length: {len(govde)}"])
        baglanti = Baglanti("\r\n".join(baslik).encode() + b"\r\n\r\n" + govde)
        T.OkurIstegi(baglanti, ("127.0.0.1", 12345), sunucu)
        yanit, govde = bytes(baglanti.yanit).split(b"\r\n\r\n", 1)
        durum = int(yanit.split(b" ", 2)[1])
        return durum, yanit, govde

    assert istek("/?bolum=68")[0] == 200
    assert istek("/api/bolum/68")[0] == 401
    assert istek("/api/oturum", {"kod": "yanlış"})[0] == 403
    durum, baslik, _ = istek("/api/oturum", {"kod": sunucu.kod})
    assert durum == 200 and b"Set-Cookie: lotm_telefon=test-oturumu; HttpOnly; SameSite=Strict" in baslik
    cerez = f"lotm_telefon={sunucu.oturum}"
    assert json.loads(istek("/api/bolumler", cerez=cerez)[2]) == [{"no": 68, "baslik": "Bölüm 68: Örnek"}]
    assert istek("/api/bolum/68", cerez=cerez, host="farkli.test")[0] == 403
    assert istek("/api/bolum/../../0068.md", cerez=cerez)[0] == 404
    onceki = bolum_dosyasi.read_bytes()
    okunan = json.loads(istek("/api/bolum/68", cerez=cerez)[2])
    veri = {"sira": 0, "metin": "Daha akıcı bir cümle.", "surum": okunan["surum"]}
    assert istek("/api/bolum/68", veri, cerez=cerez, origin="http://farkli.test")[0] == 403
    assert bolum_dosyasi.read_bytes() == onceki
    assert istek("/api/bolum/68", veri, cerez=cerez)[0] == 200
    assert "Daha akıcı bir cümle." in bolum_dosyasi.read_text()
    assert istek("/api/bolum/68", veri, cerez=cerez)[0] == 409


def test_jeton_kalici_ve_yalniz_sahibine_acik(tmp_path, monkeypatch):
    yol = tmp_path / "jeton"
    monkeypatch.setenv("LOTM_TELEFON_JETON", str(yol))
    j1 = T.jeton_al()
    assert T.jeton_al() == j1 and len(j1) >= 20
    assert stat.S_IMODE(yol.stat().st_mode) == 0o600
    assert T.jeton_al(yeni=True) != j1


def test_jeton_baglantisi_cerez_olur_ve_bolumu_korur(bolum_dosyasi):
    jeton = "j" * 32
    sunucu = SimpleNamespace(netloc="100.101.102.103:8765", kok="http://100.101.102.103:8765",
                             kod="test-kodu", oturum=jeton, jeton=jeton,
                             klasor=bolum_dosyasi.parent)

    class Baglanti:
        def __init__(self, istek):
            self.istek = istek
            self.yanit = bytearray()

        def settimeout(self, sure):
            pass

        def makefile(self, *args):
            return io.BytesIO(self.istek)

        def sendall(self, veri):
            self.yanit.extend(veri)

    def istek(yol, cerez="", host=None):
        baslik = [f"GET {yol} HTTP/1.1", f"Host: {host or sunucu.netloc}"]
        if cerez:
            baslik.append(f"Cookie: {cerez}")
        baglanti = Baglanti("\r\n".join(baslik).encode() + b"\r\n\r\n")
        T.OkurIstegi(baglanti, ("100.64.0.2", 12345), sunucu)
        yanit, govde = bytes(baglanti.yanit).split(b"\r\n\r\n", 1)
        durum = int(yanit.split(b" ", 2)[1])
        return durum, yanit, govde

    assert istek("/?k=yanlis")[0] == 403
    assert istek(f"/?k={jeton}", host="evil.example:8765")[0] == 403
    durum, baslik, _ = istek(f"/?k={jeton}")
    assert durum == 303
    assert b"Location: /\r\n" in baslik
    assert f"Set-Cookie: lotm_telefon={jeton}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000".encode() in baslik
    durum, baslik, _ = istek(f"/?bolum=68&k={jeton}")
    assert durum == 303
    assert b"Location: /?bolum=68\r\n" in baslik
    durum, baslik, _ = istek(f"/?bolum=evil&k={jeton}")
    assert durum == 303
    assert b"Location: /\r\n" in baslik
    assert istek("/api/bolumler", cerez=f"lotm_telefon={jeton}")[0] == 200
    assert istek("/api/acik", cerez=f"lotm_telefon={jeton}")[0] == 200 and istek("/api/acik")[0] == 401
