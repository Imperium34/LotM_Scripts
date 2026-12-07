"""Yerel tanıtım kadrajı, önizleme ve video kodlaması."""

import html
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Error as TarayiciHatasi
from playwright.sync_api import sync_playwright

DIZIN = Path(__file__).resolve().parent
FPS = 24
KAPANIS_SURE = 4
KAPANIS_KARE = KAPANIS_SURE * FPS
# Kenar boşlukları sırasıyla üst, sağ, alt, sol.
KADRAJ_PROFILLERI = {
    "video": {
        "ortak": {"boyut": [1080, 1920], "kenarlar": [280, 240, 700, 120]},
    },
    "karusel": {
        "ortak": {"boyut": [1080, 1080], "kenarlar": [120, 240, 280, 156]},
        "instagram": {"boyut": [1080, 1080], "kenarlar": [120, 144, 120, 144]},
        "tiktok": {"boyut": [1080, 1080], "kenarlar": [120, 240, 280, 120]},
    },
}
# Geriye uyumluluk: varsayılan (ortak) profiller.
KADRAJLAR = {bicim: profiller["ortak"] for bicim, profiller in KADRAJ_PROFILLERI.items()}
KADRAJ_DENETIMI = (DIZIN / "kadraj.js").read_text(encoding="utf-8")
TARAYICILAR = ("auto", "chromium", "firefox")


def _sablon_doldur(metin, degerler):
    def degistir(eslesme):
        anahtar = eslesme[1]
        if anahtar not in degerler:
            raise KeyError(anahtar)
        return str(degerler[anahtar])

    return re.sub(r"\{\{([a-zA-Z0-9_]+)\}\}", degistir, metin)


def kadraj_sec(bicim, profil=None):
    profiller = KADRAJ_PROFILLERI.get(bicim)
    if profiller is None:
        raise ValueError(f"Geçersiz biçim: {bicim}")
    ad = profil or "ortak"
    if ad not in profiller:
        secenekler = ", ".join(profiller)
        raise ValueError(f"{bicim} için geçersiz kadraj profili: {ad} ({secenekler})")
    return ad, profiller[ad]


def guvenli_alan(bicim, profil=None):
    _, kadraj = kadraj_sec(bicim, profil)
    w, h = kadraj["boyut"]
    ust, sag, alt, sol = kadraj["kenarlar"]
    return [sol, ust, w - sag, h - alt]


def optik_merkez_bandi(bicim, profil=None):
    """Gerçek yatay tuval eksenine (w/2) simetrik, güvenli alan içi bant [x1, x2]."""
    _, kadraj = kadraj_sec(bicim, profil)
    w, _ = kadraj["boyut"]
    _, sag, _, sol = kadraj["kenarlar"]
    yan = max(sol, sag)
    return [yan, w - yan]


def kadraj_css_metni(bicim, profil=None):
    _, kadraj = kadraj_sec(bicim, profil)
    w, h = kadraj["boyut"]
    ust, sag, alt, sol = kadraj["kenarlar"]
    css = {
        "guvenli-ust": ust / h,
        "guvenli-sag": sag / w,
        "guvenli-alt": alt / h,
        "guvenli-sol": sol / w,
        "merkez-yan": max(sol, sag) / w,
    }
    return ":root {\n" + "".join(f"  --{k}: {v:.8%};\n" for k, v in css.items()) + "}\n"


def onizleme_hazirla(paket, sayfalar, bicim, profil=None):
    profil_adi, kadraj = kadraj_sec(bicim, profil)
    w, h = kadraj["boyut"]
    (paket / "kadraj.css").write_text(kadraj_css_metni(bicim, profil_adi), encoding="utf-8")
    kapanis_ham = (DIZIN / "kapanis.html").read_text(encoding="utf-8")
    (paket / "kapanis.html").write_text(
        _sablon_doldur(kapanis_ham, {"bicim": bicim, "sure": KAPANIS_SURE}),
        encoding="utf-8",
    )
    if bicim == "video":
        secimler = [(sayfalar[0].name, "Sahne"), ("kapanis.html?t=1.5", "Kapanış")]
    else:
        secimler = [(yol.name, f"Slayt {i:02}") for i, yol in enumerate(sayfalar, 1)]
        secimler.append(("kapanis.html", "Kapanış"))
    secenekler = "\n".join(f'<option value="{html.escape(yol)}">{ad}</option>' for yol, ad in secimler)
    x1, y1, x2, y2 = guvenli_alan(bicim, profil_adi)
    onizleme_ham = (DIZIN / "onizleme.html").read_text(encoding="utf-8")
    (paket / "onizleme.html").write_text(
        _sablon_doldur(onizleme_ham, {
            "w": w, "h": h, "oran": w / h, "ilk": html.escape(secimler[0][0]),
            "secenekler": secenekler, "alan": f"x {x1}–{x2} · y {y1}–{y2}",
            "profil": f"{bicim} · {profil_adi}",
        }),
        encoding="utf-8",
    )


def yerlesimi_denetle(sayfa, kadraj, konum):
    hatalar = sayfa.evaluate(KADRAJ_DENETIMI, kadraj)
    if hatalar:
        raise ValueError(f"{konum}: {' | '.join(hatalar)}")


def alinti_boyut_uyarla(sayfa):
    """[data-otomatik-alinti] kutusunu okunaklı alt sınırın altına düşmeden sığdır."""
    sayfa.evaluate("""() => {
      for (const el of document.querySelectorAll('[data-otomatik-alinti]')) {
        const minPx = Number(el.dataset.minBoyut) || 30;
        const maxPx = Number(el.dataset.maxBoyut) || 38;
        let boyut = Number.parseFloat(getComputedStyle(el).fontSize) || maxPx;
        boyut = Math.min(maxPx, Math.max(minPx, Math.round(boyut)));
        el.style.fontSize = boyut + 'px';
        while (boyut > minPx && (el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1)) {
          boyut = Math.max(minPx, boyut - 1);
          el.style.fontSize = boyut + 'px';
        }
      }
    }""")


def kodlama_komutu(girdi, mp4, govde_kare, ses=None):
    komut = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *girdi]
    if ses is not None:
        govde = govde_kare / FPS
        son = govde + KAPANIS_SURE
        solma = min(.35, govde)
        komut += [
            "-i", str(ses), "-map", "0:v:0", "-map", "1:a:0",
            "-af", f"apad,atrim=duration={govde:.9f},afade=t=out:st={govde-solma:.9f}:d={solma:.9f},"
                   f"apad,atrim=duration={son:.9f}",
            "-c:a", "aac", "-ar", "48000", "-b:a", "128k",
        ]
    return komut + ["-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(mp4)]


def _video_sure_oku(sayfa, yol, sure=None):
    sayfa.goto(yol.as_uri() + "?t=0")
    sayfa.evaluate("document.fonts.ready")
    if sure is None:
        sure = float(sayfa.locator("main").get_attribute("data-sure") or 0)
        if not math.isfinite(sure) or sure < 1 / FPS:
            raise ValueError("Video sahnesinde data-sure geçerli bir saniye değeri olmalı")
    return round(sure * FPS)


def video_on_denetim(sayfa, yol, kadraj, sure=None):
    """Kare görüntüsü almadan bütün zaman adımlarında hızlı kadraj denetimi."""
    adet = _video_sure_oku(sayfa, yol, sure)
    for kare in range(adet):
        t = kare / FPS
        sayfa.evaluate("t => window.kareyeGit(t)", t)
        yerlesimi_denetle(sayfa, kadraj, f"{yol.name} {t:.3f} sn")
    return adet


def video_kareleri_akis(sayfa, yol, adet, akis, *, sabit_son=None):
    """Ön denetimden geçmiş sahnenin PNG karelerini doğrudan FFmpeg borusuna akıt."""
    sayfa.goto(yol.as_uri() + "?t=0")
    sayfa.evaluate("document.fonts.ready")
    son_kare = None
    for kare in range(adet):
        t = kare / FPS
        if sabit_son is not None and t >= sabit_son and son_kare is not None:
            akis.write(son_kare)
            continue
        sayfa.evaluate("t => window.kareyeGit(t)", t)
        son_kare = sayfa.screenshot(type="png")
        akis.write(son_kare)


def _tarayici_ac(p, chromium, xdg, tarayici="auto"):
    if tarayici not in TARAYICILAR:
        raise ValueError(f"Geçersiz tarayıcı: {tarayici} ({', '.join(TARAYICILAR)})")
    ortam = {**os.environ, "XDG_CONFIG_HOME": xdg, "XDG_CACHE_HOME": xdg, "XDG_DATA_HOME": xdg}
    aday_chromium = chromium or shutil.which("chromium")
    denemeler = []
    if tarayici in ("auto", "chromium"):
        denemeler.append(("Chromium", lambda: p.chromium.launch(executable_path=aday_chromium, env=ortam)))
    if tarayici in ("auto", "firefox"):
        denemeler.append(("Firefox", lambda: p.firefox.launch(env=ortam)))
    son_hata = None
    for ad, ac in denemeler:
        try:
            b = ac()
            return b, f"{ad} {b.version}"
        except TarayiciHatasi as hata:
            son_hata = hata
            if tarayici != "auto":
                raise
    raise son_hata


def render(paket, sayfalar, bicim, chromium, *, profil=None, tarayici="auto"):
    profil_adi, kadraj = kadraj_sec(bicim, profil)
    w, h = kadraj["boyut"]
    with TemporaryDirectory(prefix="lotm-xdg-") as xdg, sync_playwright() as p:
        b, tarayici_adi = _tarayici_ac(p, chromium, xdg, tarayici=tarayici)
        sayfa = b.new_page(viewport={"width": w, "height": h})
        sayfa.route(re.compile(r"^https?://"), lambda istek: istek.abort())
        hatalar = []
        sayfa.on("pageerror", lambda hata: hatalar.append(str(hata)))
        sayfa.on("requestfailed", lambda istek: hatalar.append(f"{istek.url}: {istek.failure}"))
        bilgi = {
            "tarayici": tarayici_adi,
            "boyut": [w, h],
            "kadraj_profili": profil_adi,
            "guvenli_alan": guvenli_alan(bicim, profil_adi),
            "kadraj_denetimi": "Her çıktı karesi (ön denetim)",
        }
        try:
            if bicim == "video":
                kapanis_yolu = paket / "kapanis.html"
                govde = video_on_denetim(sayfa, sayfalar[0], kadraj)
                video_on_denetim(sayfa, kapanis_yolu, kadraj, KAPANIS_SURE)
                if hatalar:
                    raise ValueError(f"Tarayıcı hatası: {hatalar[0]}")
                ses = paket / "ses.wav"
                komut = kodlama_komutu(
                    ["-f", "image2pipe", "-vcodec", "png", "-framerate", str(FPS), "-i", "pipe:0"],
                    paket / "video.mp4",
                    govde,
                    ses if ses.is_file() else None,
                )
                with subprocess.Popen(komut, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as kodlayici:
                    try:
                        video_kareleri_akis(sayfa, sayfalar[0], govde, kodlayici.stdin)
                        video_kareleri_akis(sayfa, kapanis_yolu, KAPANIS_KARE, kodlayici.stdin, sabit_son=0.55)
                    finally:
                        if kodlayici.stdin:
                            kodlayici.stdin.close()
                    stderr_cikti = kodlayici.stderr.read().decode("utf-8", errors="replace").strip() if kodlayici.stderr else ""
                    if kodlayici.wait() != 0:
                        raise ValueError(f"FFmpeg hatası: {stderr_cikti or kodlayici.returncode}")
                bilgi.update(
                    fps=FPS, kare=govde + KAPANIS_KARE, sahne_kare=govde, kapanis_kare=KAPANIS_KARE,
                    ses=ses.name if ses.is_file() else None,
                )
            else:
                kapanis_yolu = paket / "kapanis.html"
                kapanis_png = paket / f"slayt-{len(sayfalar) + 1:02}.png"
                hedefler = [(yol, yol.with_suffix(".png")) for yol in sayfalar]
                if kapanis_yolu.is_file():
                    hedefler.append((kapanis_yolu, kapanis_png))
                for yol, _ in hedefler:
                    sayfa.goto(yol.as_uri())
                    sayfa.evaluate("document.fonts.ready")
                    alinti_boyut_uyarla(sayfa)
                    yerlesimi_denetle(sayfa, kadraj, yol.name)
                if hatalar:
                    raise ValueError(f"Tarayıcı hatası: {hatalar[0]}")
                for yol, png in hedefler:
                    sayfa.goto(yol.as_uri())
                    sayfa.evaluate("document.fonts.ready")
                    alinti_boyut_uyarla(sayfa)
                    sayfa.screenshot(path=png)
                bilgi.update(
                    slayt_sayisi=len(sayfalar),
                    kapanis=kapanis_png.name if kapanis_yolu.is_file() else None,
                )
            if hatalar:
                raise ValueError(f"Tarayıcı hatası: {hatalar[0]}")
        finally:
            b.close()
    return bilgi
