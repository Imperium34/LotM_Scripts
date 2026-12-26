"""bildirim.py ve calistir.sh'nin ntfy bildirimi: yerel sahte sunucuya karsi."""
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

BETIKLER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BETIKLER))
import bildirim  # noqa: E402


@pytest.fixture
def sunucu():
    gelenler = []

    class Isleyici(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            uzunluk = int(self.headers.get("Content-Length", 0))
            gelenler.append(json.loads(self.rfile.read(uzunluk)))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    s = http.server.HTTPServer(("127.0.0.1", 0), Isleyici)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", gelenler
    s.shutdown()


def _calistir(*arg, ortam=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LOTM_NTFY_")}
    env.update(ortam or {})
    return subprocess.run(["bash", str(BETIKLER / "calistir.sh"), *arg],
                          capture_output=True, text=True, env=env, timeout=60)


def test_konu_yoksa_gonderilmez(sunucu, monkeypatch):
    adres, gelenler = sunucu
    monkeypatch.delenv("LOTM_NTFY_TOPIC", raising=False)
    monkeypatch.setenv("LOTM_NTFY_SUNUCU", adres)
    assert bildirim.bitti("sonra", 1, 999, ["121"]) is False
    assert bildirim.girdi_bekliyor("sablon 121", "e/H") is False
    assert gelenler == []


def test_mesaj_icerigi():
    baslik, mesaj, oncelik, _ = bildirim.bitti_mesaji("sonra", 1, 3725, ["121", "--otomatik"])
    assert baslik == "✗ sonra 121 başarısız" and oncelik == 4
    assert "./calistir.sh sonra 121 --otomatik" in mesaj
    assert "çıkış 1" in mesaj and "1 sa 2 dk" in mesaj
    baslik, *_ = bildirim.bitti_mesaji("okuma", 0, 90, ["41-87"])
    assert baslik == "✓ okuma 41-87 bitti"
    baslik, *_ = bildirim.bitti_mesaji("cevir", 130, 5, ["122"])
    assert "durduruldu" in baslik


def test_kisa_basarili_calisma_sessiz_hata_her_zaman(sunucu, monkeypatch):
    adres, gelenler = sunucu
    monkeypatch.setenv("LOTM_NTFY_TOPIC", "deneme-konu")
    monkeypatch.setenv("LOTM_NTFY_SUNUCU", adres)
    monkeypatch.delenv("LOTM_NTFY_MIN_SURE", raising=False)
    assert bildirim.bitti("sablon", 0, 5, ["121"]) is False
    assert bildirim.bitti("sablon", 2, 5, ["121"]) is True
    assert gelenler[0]["topic"] == "deneme-konu" and "başarısız" in gelenler[0]["title"]


def test_calistir_basari_ve_hata_bildirir(sunucu):
    adres, gelenler = sunucu
    ortam = {"LOTM_NTFY_TOPIC": "deneme-konu", "LOTM_NTFY_SUNUCU": adres, "LOTM_NTFY_MIN_SURE": "0"}
    s = _calistir("once", "--help", ortam=ortam)
    assert s.returncode == 0
    s = _calistir("sablon", "--bilinmeyen-secenek", ortam=ortam)
    assert s.returncode == 2
    assert [g["title"].split()[0] for g in gelenler] == ["✓", "✗"]
    assert "çıkış 2" in gelenler[1]["message"]


def test_calistir_konu_yoksa_ve_sunucu_yoksa_cikis_kodu_ayni(sunucu):
    adres, gelenler = sunucu
    assert _calistir("sablon", "--bilinmeyen-secenek").returncode == 2
    kapali = {"LOTM_NTFY_TOPIC": "x", "LOTM_NTFY_SUNUCU": "http://127.0.0.1:9"}
    s = _calistir("sablon", "--bilinmeyen-secenek", ortam=kapali)
    assert s.returncode == 2 and "bildirim gönderilemedi" in s.stderr
    s = _calistir("once", "--help", ortam={**kapali, "LOTM_NTFY_MIN_SURE": "0"})
    assert s.returncode == 0
    assert gelenler == []


def test_listede_olmayan_komut_bildirmez(sunucu):
    adres, gelenler = sunucu
    ortam = {"LOTM_NTFY_TOPIC": "x", "LOTM_NTFY_SUNUCU": adres, "LOTM_NTFY_MIN_SURE": "0"}
    assert _calistir("kiyas", "--help", ortam=ortam).returncode == 0
    assert gelenler == []


def test_inceleme_hazir_acik_bolumu_soyler_ve_dokununca_acilir(sunucu, monkeypatch, tmp_path):
    import inceleme_sunucu as I
    adres, gelenler = sunucu
    monkeypatch.setenv("LOTM_NTFY_TOPIC", "deneme-konu")
    monkeypatch.setenv("LOTM_NTFY_SUNUCU", adres)
    monkeypatch.setattr(I, "Baglam", lambda no: None)
    sayfa = "http://100.64.0.1:8766/"
    oturum = I.Oturum(I.Kip("sonra"), [161, 162])
    assert I.hazir_bildirimi(oturum, oturum.yol, sayfa) is True
    oturum.kip = I.Kip("sablon")
    assert I.hazir_bildirimi(oturum, oturum.yol, sayfa) is True
    assert [g["title"] for g in gelenler] == ["İnceleme hazır: 161", "İnceleme hazır: 161 şablon önerileri"]
    assert gelenler[0]["click"] == sayfa and "Sırada: 162" in gelenler[0]["message"]
    assert "?k=" not in json.dumps(gelenler)
    assert bildirim.gonder("x", "y") is True and "click" not in gelenler[-1]
