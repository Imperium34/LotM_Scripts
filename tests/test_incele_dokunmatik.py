# -*- coding: utf-8 -*-
"""İnceleme sayfasının telefondaki üst/alt çubukları ve dokunmatik düğmeleri, gerçek tarayıcıda."""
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
    oturum = I.Oturum.__new__(I.Oturum)
    oturum.kip, oturum.kuyruk, oturum.no, oturum.yol = None, list(range(164, 201)), 163, dosya
    oturum.ana_kip, oturum.sablonlu = None, False
    oturum.baglam, oturum.bitti, oturum.uygulananlar, oturum._baglam = I.Baglam(None), False, [], {}
    oturum._baglam_kilit = threading.Lock()
    s = ThreadingHTTPServer(("127.0.0.1", 0), I.uygulama(oturum))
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
    x, y = p.evaluate("""s=>{const e=document.querySelector(s); if(!e.closest("nav,header")) e.scrollIntoView({block:"center"});
        const r=e.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]}""", secici)
    p.touchscreen.tap(x, y)


def _dokun(p, ad):
    _bas(p, f'[data-g="{ad}"]')
    p.wait_for_timeout(50)
    p.wait_for_function("!isleniyor")
    p.wait_for_timeout(80)


def _acik(p):
    return p.inner_text("#kart .kural")


def test_ust_ve_alt_cubuk_tek_satir_ve_kuyruk_ozetli(sayfa):
    ust = sayfa.locator("header").bounding_box()
    alt = sayfa.locator("nav.dokunmatik").bounding_box()
    assert ust["height"] <= 60, ust
    assert alt["height"] <= 65, alt
    assert not sayfa.locator("#panel").is_visible()
    assert not sayfa.locator('[data-g="uygGeri"]').is_visible()
    _bas(sayfa, "#panelAc")
    sayfa.wait_for_selector("#panel", state="visible")
    assert sayfa.inner_text("#kuyruk") == "sırada: 164–200 (37)"
    _bas(sayfa, "#panelAc")
    assert not sayfa.locator("#panel").is_visible()


def test_alt_kabul_ve_ret_dugmeleri_on_isareti_onaylar_veya_degistirir(sayfa):
    assert sayfa.inner_text('[data-g="kabul"]') == "✓ Kabul"
    assert sayfa.inner_text('[data-g="ret"]') == "✕ Ret"
    _dokun(sayfa, "kabul")
    assert sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 2"
    _dokun(sayfa, "ileri")
    assert not sayfa.maddeler()[2]["kabul"] and not sayfa.maddeler()[2]["ret"]  # Sonraki karar vermez
    assert sayfa.inner_text('[data-g="ret"]') == "✕ Onayla"
    assert sayfa.inner_text('[data-g="kabul"]') == "✓ Kabul"
    _dokun(sayfa, "ret")
    m3 = sayfa.maddeler()[3]
    assert m3["ret"] and not m3["kabul"] and m3["onay"]
    assert sayfa.inner_text('[data-g="kabul"]') == "✓ Onayla"
    assert sayfa.inner_text('[data-g="ret"]') == "✕ Ret"
    # Ön işaretli kabulü alttaki Ret ile tek dokunuşta reddet
    _dokun(sayfa, "ret")
    m4 = sayfa.maddeler()[4]
    assert m4["ret"] and not m4["kabul"] and m4["onay"]


def test_karar_verilmis_maddede_ileri_bozmaz_ve_ayni_dugme_kaldirir(sayfa):
    _dokun(sayfa, "kabul")
    _dokun(sayfa, "geri")
    assert _acik(sayfa) == "kural 1"
    _dokun(sayfa, "ileri")
    assert sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 2"
    _dokun(sayfa, "geri")
    _dokun(sayfa, "kabul")
    assert not sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 1"


def test_geri_al_o_maddeye_doner(sayfa):
    _dokun(sayfa, "kabul")
    _dokun(sayfa, "geriAl")
    assert not sayfa.maddeler()[1]["kabul"] and _acik(sayfa) == "kural 1"
    _dokun(sayfa, "geriAl")
    assert "Geri alınacak karar yok" in sayfa.inner_text("#hata")


def test_madde_degisince_basa_kayar(sayfa):
    sayfa.evaluate("window.scrollTo(0,900)")
    _dokun(sayfa, "ileri")
    assert _acik(sayfa) == "kural 2" and sayfa.evaluate("scrollY") == 0


def test_isaretsiz_kalmayinca_soyler(sayfa):
    _bas(sayfa, "#panelAc")
    _dokun(sayfa, "bos")
    assert _acik(sayfa) == "kural 2" and not sayfa.locator("#panel").is_visible()
    _dokun(sayfa, "kabul")
    _dokun(sayfa, "geri")
    _dokun(sayfa, "geri")
    _dokun(sayfa, "kabul")
    _bas(sayfa, "#panelAc")
    _dokun(sayfa, "bos")
    assert "İşaretsiz madde kalmadı" in sayfa.inner_text("#hata")


def test_duzenlerken_alt_dugmeler_metni_silmez(sayfa):
    _bas(sayfa, '[data-a="e"]')
    sayfa.wait_for_selector("#duz")
    sayfa.fill("#duz", "elle yazılan")
    assert sayfa.is_disabled('[data-g="ileri"]') and sayfa.is_disabled('[data-g="kabul"]')
    assert sayfa.is_disabled('[data-g="ret"]') and sayfa.is_disabled('[data-g="geriAl"]')
    assert sayfa.is_disabled('[data-a="k"]')
    _bas(sayfa, '[data-d="kaydet"]')
    sayfa.wait_for_selector("#duz", state="detached")
    assert sayfa.maddeler()[1]["yeni"] == "elle yazılan" and sayfa.is_enabled('[data-g="kabul"]')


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
