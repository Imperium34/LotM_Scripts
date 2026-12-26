# -*- coding: utf-8 -*-
"""İnceleme sayfasının telefondaki alt düğmeleri, gerçek tarayıcıda (telefon ekranı, dokunuş)."""
import shutil
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import inceleme_sunucu as I  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")
UZUN = " ".join(["Uzun gerekçe."] * 150)


def _madde(k, on="", kabul=" ", ret=" "):
    return (f"### K{k} · ¶{k} · USLUP · kural {k}\n✗ eski {k}\n✓ yeni {k}\nNeden: {UZUN}\nKaynak: okuma\n"
            + (f"Ön: {on}\n" if on else "") + f"[{kabul}] kabul   [{ret}] ret   [ ] hep\n\n")


@pytest.fixture(scope="module")
def tarayici():
    yol = shutil.which("chromium")
    if not yol:
        pytest.skip("chromium yok")
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=yol)
        yield b
        b.close()


@pytest.fixture
def sayfa(tarayici, tmp_path):
    dosya = tmp_path / "inceleme.md"
    dosya.write_text("# İnceleme\n\n## 1. Üslup (4)\n\n" + _madde(1) + _madde(2) + _madde(3, "ret önerildi", ret="x")
                     + _madde(4, "kabul önerildi", kabul="x"), encoding="utf-8")
    s = ThreadingHTTPServer(("127.0.0.1", 0), I.uygulama(dosya))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    c = tarayici.new_context(viewport={"width": 375, "height": 812}, has_touch=True, is_mobile=True)
    p = c.new_page()
    p.set_default_timeout(4000)
    p.goto(f"http://127.0.0.1:{s.server_address[1]}/")
    p.wait_for_selector("#kart .kural")
    p.maddeler = lambda: {m["k"]: m for m in I.maddeler(dosya.read_text(encoding="utf-8"))[0]}
    p.dosya = dosya
    yield p
    c.close()
    s.shutdown()
    s.server_close()


def _bas(p, secici):
    """Playwright'ın tap() denetimi kaymış sayfadaki sabit çubukta yanılıyor: ekrandaki yerine dokun."""
    x, y = p.evaluate("""s=>{const e=document.querySelector(s); if(!e.closest("nav")) e.scrollIntoView({block:"center"});
        const r=e.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]}""", secici)
    p.touchscreen.tap(x, y)


def _dokun(p, ad):
    _bas(p, f'[data-g="{ad}"]')
    p.wait_for_timeout(50)
    p.wait_for_function("!isleniyor")
    p.wait_for_timeout(80)


def _acik(p):
    return p.inner_text("#kart .kural")


def test_onayla_isaretsizi_kabul_eder_on_isareti_onaylar(sayfa):
    assert sayfa.inner_text('[data-g="onay"]') == "Kabul et"
    _dokun(sayfa, "onay")
    assert sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 2"
    _dokun(sayfa, "ileri")
    assert not sayfa.maddeler()[2]["kabul"]  # Sonraki karar vermez
    assert sayfa.inner_text('[data-g="onay"]') == "Reddi onayla"
    _dokun(sayfa, "onay")
    m = sayfa.maddeler()[3]
    assert m["ret"] and not m["kabul"] and m["onay"]
    assert sayfa.inner_text('[data-g="onay"]') == "Kabulü onayla"
    _dokun(sayfa, "onay")
    assert sayfa.maddeler()[4]["kabul"] and sayfa.maddeler()[4]["onay"]


def test_onayla_verilmis_karari_bozmaz(sayfa):
    _dokun(sayfa, "onay")
    _dokun(sayfa, "geri")
    assert _acik(sayfa) == "kural 1" and sayfa.inner_text('[data-g="onay"]') == "Devam"
    _dokun(sayfa, "onay")
    assert sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 2"


def test_geri_al_o_maddeye_doner(sayfa):
    _dokun(sayfa, "onay")
    _dokun(sayfa, "geriAl")
    assert not sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 1"
    _dokun(sayfa, "geriAl")
    assert "Geri alınacak karar yok" in sayfa.inner_text("#hata")


def test_madde_degisince_basa_kayar(sayfa):
    sayfa.evaluate("window.scrollTo(0,900)")
    _dokun(sayfa, "ileri")
    assert _acik(sayfa) == "kural 2" and sayfa.evaluate("scrollY") == 0


def test_isaretsiz_kalmayinca_soyler(sayfa):
    _dokun(sayfa, "bos")
    assert _acik(sayfa) == "kural 2"
    _dokun(sayfa, "onay")
    _dokun(sayfa, "geri")
    _dokun(sayfa, "geri")
    _dokun(sayfa, "onay")
    _dokun(sayfa, "bos")
    assert "İşaretsiz madde kalmadı" in sayfa.inner_text("#hata")


def test_duzenlerken_alt_dugmeler_metni_silmez(sayfa):
    _bas(sayfa, '[data-a="e"]')
    sayfa.wait_for_selector("#duz")
    sayfa.fill("#duz", "elle yazılan")
    assert sayfa.is_disabled('[data-g="ileri"]') and sayfa.is_disabled('[data-g="onay"]')
    assert sayfa.is_disabled('[data-a="k"]')
    _bas(sayfa, '[data-d="kaydet"]')
    sayfa.wait_for_selector("#duz", state="detached")
    assert sayfa.maddeler()[1]["yeni"] == "elle yazılan" and sayfa.is_enabled('[data-g="onay"]')


def test_kayit_hatasi_ekranda_gorunur_ve_duzenleme_kalir(sayfa):
    _bas(sayfa, '[data-a="e"]')
    sayfa.wait_for_selector("#duz")
    sayfa.fill("#duz", "elle yazılan")
    sayfa.dosya.write_text(sayfa.dosya.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    _bas(sayfa, '[data-d="kaydet"]')
    sayfa.wait_for_function("document.getElementById('hata').textContent!==''")
    assert sayfa.input_value("#duz") == "elle yazılan"
    kutu = sayfa.locator("#hata").bounding_box()
    assert 0 <= kutu["y"] < 700
