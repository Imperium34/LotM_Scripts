# -*- coding: utf-8 -*-
"""widget_kopru.py: kimlik, köken, izinli komutlar ve tmux'ta başlatma."""
import json
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import widget_kopru as W  # noqa: E402

BEN = {"Tailscale-User-Login": "ben@example.com"}
YAZ = {**BEN, "X-LotM": "1", "Content-Type": "application/json"}
KORPUS = {"son": {"no": 5, "baslik": "Deneme", "yayim": None}, "okunan": 2, "okunacak": 3, "incelenen": 3,
          "incelenecek": 4, "bekleyen": 2, "hat": 6}


class _Yonlendirme(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


@pytest.fixture
def kopru(tmp_path, monkeypatch):
    if not shutil.which("tmux"):
        pytest.skip("tmux yok")
    betik = tmp_path / "calistir.sh"
    betik.write_text("""#!/bin/bash
case "$1" in
  hat) echo "=== 2/3 · ./calistir.sh cevir $2"; [ "$2" = 6 ] && sleep 30; exit 3 ;;
  incele) sleep 0.5; echo "  telefonda ilk kez: http://100.64.0.9:8766/?k=anahtar_1-x"; sleep 30 ;;
  telefon) echo "  telefonda ilk kez: http://100.64.0.9:8765/?bolum=$2&k=anahtar2"; sleep 30 ;;
esac
""", encoding="utf-8")
    betik.chmod(0o755)
    soket = tempfile.mkdtemp(prefix="lw", dir="/tmp")  # Unix soket yolu 107 baytı aşamaz
    monkeypatch.setenv("TMUX_TMPDIR", soket)
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setattr(W, "BETIKLER", tmp_path)
    monkeypatch.setattr(W.pwd, "getpwuid", lambda _: type("P", (), {"pw_shell": "/bin/bash"}))
    monkeypatch.setattr(W.Isleyici, "sahip", "ben@example.com")
    monkeypatch.setattr(W.Isleyici, "korpus", type("K", (), {"al": lambda self, taze=False: dict(KORPUS)})())
    s = W.ThreadingHTTPServer(("127.0.0.1", 0), W.Isleyici)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    acici = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Yonlendirme)

    def iste(yol, veri=None, baslik=BEN):
        istek = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}{yol}", headers=baslik,
                                       data=None if veri is None else json.dumps(veri).encode())
        try:
            with acici.open(istek, timeout=20) as y:
                return y.status, y.headers, y.read().decode()
        except urllib.error.HTTPError as h:
            return h.code, h.headers, h.read().decode()

    yield iste
    W.tmux("kill-server")
    s.shutdown()
    shutil.rmtree(soket, ignore_errors=True)


def _bekle(kosul):
    for _ in range(50):
        if (d := kosul()):
            return d
        time.sleep(0.1)
    raise AssertionError("süre doldu")


def test_kimliksiz_ve_baska_hesap_reddedilir(kopru):
    assert kopru("/durum", baslik={})[0] == 403
    assert kopru("/durum", baslik={"Tailscale-User-Login": "baska@example.com"})[0] == 403
    assert kopru("/ac/incele?no=4", baslik={})[0] == 403
    assert kopru("/calistir", {"is": "hat", "no": 6}, {**YAZ, "Tailscale-User-Login": "x"})[0] == 403
    assert W.isler() == {}


def test_baska_site_yazamaz_ve_izinsiz_is_calismaz(kopru):
    assert kopru("/calistir", {"is": "hat", "no": 6}, {**BEN, "Content-Type": "text/plain"})[0] == 403
    for v in ({"is": "duzelt"}, {"is": "hat", "no": "6; id"}, {"is": "hat", "no": True}, {"is": "dur", "hedef": "x"}, []):
        assert kopru("/calistir", v, YAZ)[0] == 400
    assert kopru("/calistir", {"is": "hat", "no": 7}, YAZ)[0] == 409
    assert kopru("/ac/incele?no=4;id")[0] == 400
    kod, _, govde = kopru("/ac/incele?no=4", baslik={**BEN, "Sec-Fetch-Site": "cross-site"})
    assert kod == 200 and "Aç" in govde
    assert W.isler() == {}


def test_hat_baslar_ikinci_dokunus_yenisini_acmaz_ve_durur(kopru):
    assert kopru("/calistir", {"is": "hat", "no": 6}, YAZ)[0] == 200
    hat = _bekle(lambda: (i := W.isler()["hat"])["adim"] and i)
    assert hat["durum"] == "calisiyor" and hat["no"] == 6 and hat["adim"] == {"i": 2, "n": 3, "ad": "cevir"}
    assert json.loads(kopru("/calistir", {"is": "hat", "no": 6}, YAZ)[2])["isler"]["hat"]["bas"] == hat["bas"]
    assert kopru("/calistir", {"is": "dur", "hedef": "hat"}, YAZ)[0] == 200
    assert _bekle(lambda: W.isler()["hat"]["durum"] == "durdu")
    W.baslat("hat", 8)  # biten pencere yenilenir
    assert _bekle(lambda: W.isler()["hat"].get("kod") == 3)
    assert W.isler()["hat"]["no"] == 8 and list(W.isler()) == ["hat"]


def test_inceleme_ve_okur_hazir_olunca_yonlendirir(kopru):
    assert "Hazırlanıyor" in kopru("/ac/incele?no=4")[2]
    y = _bekle(lambda: (r := kopru("/ac/incele?no=4&sur=1"))[0] == 303 and r)
    assert y[1]["Location"] == "http://100.64.0.9:8766/?k=anahtar_1-x"
    y = _bekle(lambda: (r := kopru("/ac/telefon?no=3&sur=1"))[0] == 303 and r)
    assert y[1]["Location"] == "http://100.64.0.9:8765/?bolum=3&k=anahtar2"


def test_soru_ve_konsol(kopru):
    assert W.SORU.search("  Yine de Neon ile devam edilsin mi? [e/H]")
    kod, _, govde = kopru("/lotm/")
    assert kod == 200 and "Esrarın Hükümdarı" in govde and "hat 6" in govde
