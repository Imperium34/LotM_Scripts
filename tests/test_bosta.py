# -*- coding: utf-8 -*-
"""bosta.py: boşta kapanma, süren istek ve boş bağlantı; iki sunucunun /api/acik yolu."""
import argparse
import socket
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bosta  # noqa: E402
import widget_kopru as W  # noqa: E402


@pytest.fixture
def sunucu():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/uzun":
                time.sleep(1.2)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    b = bosta.Bosta(s, 0.6)
    t = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    t.start()
    yield s, b, t
    s.shutdown()
    s.server_close()


def _al(s, yol="/"):
    with urllib.request.urlopen(f"http://127.0.0.1:{s.server_address[1]}{yol}", timeout=5) as y:
        return y.read()


def test_istek_gelmezse_kapanir_bos_baglanti_acik_tutmaz(sunucu):
    s, b, t = sunucu
    with socket.create_connection(s.server_address):
        t.join(3)
    assert not t.is_alive() and b.kapandi


def test_istek_sureyi_yeniler(sunucu):
    s, _, t = sunucu
    for _ in range(5):
        time.sleep(0.3)
        assert _al(s) == b"ok"
    assert t.is_alive()
    t.join(3)
    assert not t.is_alive()


def test_suren_istek_kesilmez(sunucu):
    s, _, t = sunucu
    assert _al(s, "/uzun") == b"ok"
    assert t.is_alive()


def test_dakika_siniri():
    assert bosta.dakika("30") == 30
    for ham in ("0", "-1", "x", "nan", "9999"):
        with pytest.raises(argparse.ArgumentTypeError):
            bosta.dakika(ham)


def test_kopru_yalniz_sunuculari_sureli_baslatir():
    assert W.KOMUTLAR["incele"](4)[-2:] == ["--bosta-kapan", "30"]
    assert W.KOMUTLAR["telefon"](4)[-2:] == ["--bosta-kapan", "30"]
    assert W.KOMUTLAR["hat"](4) == ["hat", "4"]
