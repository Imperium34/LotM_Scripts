# -*- coding: utf-8 -*-
"""inceleme_sunucu.py telefon kipi: Host, erisim anahtari, cerez ve koken denetimi."""
import stat
import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import inceleme_sunucu as I  # noqa: E402

UZAK = {"netloc": "100.101.102.103:8766", "kok": "http://100.101.102.103:8766", "jeton": "a" * 32}


def _ham(isleyici, istek: str, govde: bytes = b""):
    girdi, cikti = BytesIO(istek.encode() + b"\r\n" + govde), BytesIO()
    isleyici(SimpleNamespace(makefile=lambda *a: girdi, sendall=cikti.write), ("100.64.0.2", 0), None)
    bas, _, icerik = cikti.getvalue().partition(b"\r\n\r\n")
    satirlar = bas.decode("latin-1").split("\r\n")
    basliklar = dict(s.split(": ", 1) for s in satirlar[1:] if ": " in s)
    return int(satirlar[0].split()[1]), basliklar, icerik


def _isleyici(tmp_path):
    dosya = tmp_path / "inceleme.md"
    dosya.write_text("# boş\n", encoding="utf-8")
    return I.uygulama(dosya, uzak=UZAK)


def _get(isleyici, yol, host=UZAK["netloc"], cerez=None):
    satir = f"GET {yol} HTTP/1.0\r\nHost: {host}\r\n"
    if cerez:
        satir += f"Cookie: {I.CEREZ}={cerez}\r\n"
    return _ham(isleyici, satir)


def test_anahtarsiz_ve_yanlis_anahtar_reddedilir(tmp_path):
    h = _isleyici(tmp_path)
    assert _get(h, "/")[0] == 403
    assert _get(h, "/?k=yanlis")[0] == 403
    assert _get(h, "/api/maddeler")[0] == 403
    assert _get(h, "/", cerez="b" * 32)[0] == 403


def test_anahtar_cerez_olur_sonra_duz_adres_acilir(tmp_path):
    h = _isleyici(tmp_path)
    kod, bas, _ = _get(h, f"/?k={UZAK['jeton']}")
    assert kod == 303 and bas["Location"] == "/"
    assert bas["Set-Cookie"].startswith(f"{I.CEREZ}={UZAK['jeton']};") and "HttpOnly" in bas["Set-Cookie"]
    assert "SameSite=Lax" in bas["Set-Cookie"]  # Strict, widget'ın ts.net yönlendirmesinde gönderilmez
    kod, _, icerik = _get(h, "/", cerez=UZAK["jeton"])
    assert kod == 200 and b'data-g="ileri"' in icerik
    assert _get(h, "/api/maddeler", cerez=UZAK["jeton"])[0] == 200
    assert _get(h, "/api/acik", cerez=UZAK["jeton"])[0] == 200 and _get(h, "/api/acik")[0] == 403


def test_yanlis_host_reddedilir(tmp_path):
    h = _isleyici(tmp_path)
    assert _get(h, f"/?k={UZAK['jeton']}", host="evil.example:8766")[0] == 421
    assert _get(h, "/", host="127.0.0.1:8766", cerez=UZAK["jeton"])[0] == 421


def test_post_koken_ister(tmp_path):
    h = _isleyici(tmp_path)
    govde = b"{}"
    ortak = (f"POST /api/toplu HTTP/1.0\r\nHost: {UZAK['netloc']}\r\nCookie: {I.CEREZ}={UZAK['jeton']}\r\n"
             f"Content-Type: application/json\r\nContent-Length: {len(govde)}\r\n")
    assert _ham(h, ortak, govde)[0] == 403  # Origin yok
    assert _ham(h, ortak + "Origin: http://127.0.0.1:8766\r\n", govde)[0] == 403
    kod, _, icerik = _ham(h, ortak + f"Origin: {UZAK['kok']}\r\n", govde)
    assert kod != 403, icerik  # denetimi gecti (gorunum eski oldugu icin 409/400 olabilir)


def test_yerel_kip_degismedi(tmp_path):
    dosya = tmp_path / "inceleme.md"
    dosya.write_text("# boş\n", encoding="utf-8")
    h = I.uygulama(dosya)
    assert _ham(h, "GET / HTTP/1.0\r\n")[0] == 200
    assert _ham(h, "GET /api/maddeler HTTP/1.0\r\n")[0] == 200


def test_jeton_kalici_ve_yalniz_sahibine_acik(tmp_path, monkeypatch):
    yol = tmp_path / "jeton"
    monkeypatch.setenv("LOTM_INCELE_JETON", str(yol))
    j1 = I.jeton_al()
    assert I.jeton_al() == j1 and len(j1) >= 20
    assert stat.S_IMODE(yol.stat().st_mode) == 0o600
    assert I.jeton_al(yeni=True) != j1
