#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
widget_kopru.py -- telefondaki widget ile calistir.sh arasındaki köprü.

Yalnız 127.0.0.1'i dinler. Dışarıya 'tailscale serve' açar (HTTPS, yalnız
tailnet) ve her isteğe Tailscale-User-Login başlığını kendisi ekler; dışarıdan
gelen aynı adlı başlığı siler. Köprü bu başlığın bilgisayarın sahibi olmasını
ister, bu yüzden widget'ta anahtar ya da parola yoktur. Funnel ve etiketli
cihaz isteklerinde başlık olmaz: reddedilir.

Komutlar 'lotm-widget' tmux oturumunda, her iş kendi penceresinde çalışır.
Termius'tan: tmux attach -t lotm-widget

    GET  /durum           widget'ın okuduğu JSON
    POST /calistir        {"is": "hat", "no": N} | {"is": "dur", "hedef": "hat"|"incele"|"telefon"}
                          | {"is": "yanit", "no": N, "yanit": "e"|"h"}  hat'ın [e/H] sorusuna
                          | {"is": "onayar", "ad": "claude"|"codex"|"antigravity"|"varsayilan"}
    GET  /gunluk          hat penceresinin son satırları (hatanın nedeni, soru)
    GET  /ac/incele?no=N  sunucu kapalıysa başlatır, hazır olunca sayfasına yönlendirir
    GET  /ac/telefon?no=N aynısı, telefon okuru için
    GET  /                aynı bilgi ve düğmeler, kotalar ve motor ön ayarı, tarayıcıda

İzinli komut listesi KOMUTLAR'dır; istek gövdesinden komut satırı alınmaz.
Kurulum: widget/kur.sh
"""

from __future__ import annotations

import argparse
import html
import json
import os
import pwd
import re
import shlex
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BETIKLER = Path(__file__).resolve().parent
OTURUM = os.environ.get("LOTM_WIDGET_OTURUM", "lotm-widget")
PORT = 8767
ONBELLEK_SN = 15
KOTA_SN = 600  # kota sorgusu üç CLI'yı açar (~7 sn): 10 dakikada birden sık sorulmaz
KOTA_AZ = 15  # %; altındaysa hat başlamadan uyarılır
MOTOR_ADI = {"claude": "Claude", "codex": "Codex", "antigravity": "Gemini"}
BOSTA = ["--bosta-kapan", "30"]  # dk; sonraki dokunuş sunucuyu yeniden açar (bosta.py)
KOMUTLAR = {
    "hat": lambda no: ["hat", str(no)],
    "incele": lambda no: ["incele", str(no), "--tailscale", *BOSTA],
    "telefon": lambda no: ["telefon", str(no), "--tailscale", *BOSTA],
}
# tmux çok kısa süren süreçlerin çıkış kodunu bazen kaydetmez (pane_dead_status
# boş kalır); kodu süreç kendisi pencereye yazar. ':' tuzağı Ctrl-C'de sarmalayıcıyı ayakta tutar.
SARMAL = """trap : INT; "$@"; kod=$?; tmux set-option -w -t "$TMUX_PANE" @lotm_kod "$kod"; exit "$kod\""""
ADIM = re.compile(r"^=== (\d+)/(\d+) · \./calistir\.sh (\w+)", re.M)
SORU = re.compile(r"\[e/H\]\s*$")
ADRES = re.compile(r"http://(100\.\d+\.\d+\.\d+:\d+)/\S*[?&]k=([\w-]+)")


# ---------------------------------------------------------------- korpus durumu

def korpus() -> dict:
    """durum.py'nin bilgisi, widget'ın gösterdiği alanlarla. Ayrı süreçte
    çalışır (--korpus): betikler değişince köprüyü yeniden başlatmak gerekmez."""
    import durum
    import inceleme_sunucu
    import lotm
    import motorlar
    import okundu
    import sonra
    import telefon_okur

    def _baslik(no: int) -> str:
        metin = (lotm.BOLUMLER_TR / f"{no:04d}.md").read_text(encoding="utf-8")
        return re.sub(r"^Bölüm\s+\d+\s*[:.–-]\s*", "", telefon_okur.baslik_ve_govde(metin, no)[0])

    bolumler = okundu.mevcut_bolumler()
    asama = {ad: no for adlar, no in durum.son_asamalar() for ad in adlar}
    son = asama.get("çeviri") or (bolumler[-1] if bolumler else None)
    veri = {"son": None, "sablon": asama.get("şablon"), "ceviri": son, "rapor": asama.get("inceleme raporu")}
    if son:
        tarih = okundu.yayim_tarihi(son)
        veri["son"] = {"no": son, "baslik": _baslik(son),
                       "yayim": tarih.date().isoformat() if tarih else None}

    kayit = okundu.oku()
    veri["okunan"] = max(kayit, key=lambda n: (kayit[n], n), default=None)
    veri["okunacak"] = okundu.okuma_yeri(kayit, bolumler)
    veri["yakin"] = [n for n, _ in okundu.yaklasan_okunmamislar()] if kayit else []

    kip = inceleme_sunucu.Kip("sonra")
    islenen = [n for n in bolumler if kip.islenmis(n)]
    veri["incelenen"] = max(islenen, default=None)
    # Eski, incelemesiz yayımlanmış bölümler sayılmaz: yalnız son işlenenden sonrası.
    sonrakiler = [n for n in bolumler if n > (veri["incelenen"] or 0)]
    hazir = [n for n in sonrakiler if durum._inceleme_hazir(n)]
    veri["incelenecek"] = hazir[0] if hazir else None
    veri["bekleyen"] = len(hazir)
    veri["kuyruk"] = [{"no": n, "baslik": _baslik(n),
                       "madde": inceleme_sunucu.isaretsiz(durum._oku(kip.yol(n)))} for n in hazir[:60]]

    # hat: yarım kalan bölüm varsa o, yoksa çevrilmemiş ilk bölüm.
    yarim = next((n for n in sonrakiler
                  if durum.inceleme(sonra.Bolum(n, parti_boyu=6000))[1] == f"sonra {n} --otomatik"), None)
    var = set(bolumler)
    veri["hat"] = yarim or next((n for n in range(1, lotm.SON_BOLUM + 1) if n not in var), None)

    veri["motor"] = motorlar.ozet()
    b = durum.ilk_bekleyen()
    if b is not None:
        _, komut, adim = durum.bolum_adimi(b)
        veri["siradaki"] = {"no": b.no, "komut": komut, "adim": adim}
    return veri


class Korpus:
    def __init__(self):
        self.kilit = threading.Lock()
        self.veri, self.an, self.hata = None, 0.0, None

    def al(self, taze: bool = False) -> dict:
        with self.kilit:
            if taze or self.veri is None or time.monotonic() - self.an > ONBELLEK_SN:
                try:
                    c = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--korpus"],
                                       cwd=BETIKLER, capture_output=True, text=True, timeout=60)
                    if c.returncode:
                        raise ValueError((c.stderr.strip().splitlines() or ["durum okunamadı"])[-1])
                    self.veri, self.hata = json.loads(c.stdout), None
                except (OSError, ValueError, subprocess.SubprocessError) as hata:
                    # Betikler o an düzenleniyor olabilir: son iyi bilgiyle sürer.
                    self.hata = str(hata)
                    print(f"durum okunamadı: {hata}", file=sys.stderr, flush=True)
                self.an = time.monotonic()
            if self.veri is None:
                raise RuntimeError(self.hata or "durum okunamadı")
            return {**self.veri, "bayat": self.hata is not None}


class Kota:
    """Motor başına en dar kota ve iki pencerenin ayrı kalanı:
    {"claude": {"kalan": 32, "yenilenme": ms, "ad": ..., "saat5": {"kalan", "yenilenme"}, "hafta": {...}}}.
    Aynı süreli birden çok pencere varsa en darı alınır; bildirilmeyen pencere None'dır.
    Sorgu arka planda koşar; okunamayan motor sözlükte yer almaz."""

    def __init__(self):
        self.kilit = threading.Lock()
        self.veri, self.an, self.is_ = {}, None, None

    def _sorgula(self) -> None:
        veri = {}
        try:
            c = subprocess.run([sys.executable, "-B", str(BETIKLER / "kullanim.py"), "--json"], cwd=BETIKLER,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
            for motor, m in json.loads(c.stdout).items():
                if genel := [k for k in m.get("kotalar", ()) if k["genel"]]:
                    k = min(genel, key=lambda k: k["kalan"])
                    veri[motor] = {"kalan": round(k["kalan"]), "yenilenme": k["yenilenme"], "ad": k["ad"]}
                    for ad, sure in (("saat5", 5 * 3600), ("hafta", 7 * 24 * 3600)):
                        p = min((x for x in genel if x["pencere"] == sure), key=lambda x: x["kalan"], default=None)
                        veri[motor][ad] = p and {"kalan": round(p["kalan"]), "yenilenme": p["yenilenme"]}
        except (OSError, ValueError, AttributeError, KeyError, subprocess.SubprocessError) as hata:
            print(f"kota okunamadı: {hata}", file=sys.stderr, flush=True)
        self.veri, self.an = veri, time.monotonic()

    def al(self, bekle: float = 0) -> dict:
        with self.kilit:
            eski = self.an is None or time.monotonic() - self.an > KOTA_SN
            if eski and not (self.is_ and self.is_.is_alive()):
                self.is_ = threading.Thread(target=self._sorgula, daemon=True)
                self.is_.start()
            is_ = self.is_
        if bekle and eski:
            is_.join(bekle)
        return self.veri


def kota_uyarisi(kota: dict, motor: dict | None) -> str | None:
    """Etkin düzenin kullandığı motorlardan kotası azalanlar."""
    kullanilan = {x["motor"] for x in (motor or {}).get("adimlar", ())}
    az = [f"{MOTOR_ADI[m]} %{k['kalan']}" for m, k in kota.items() if m in kullanilan and k["kalan"] < KOTA_AZ]
    return "Kota az: " + ", ".join(az) if az else None


# ------------------------------------------------------------------------- tmux

def tmux(*arg: str, denetle: bool = False) -> subprocess.CompletedProcess:
    c = subprocess.run(["tmux", *arg], capture_output=True, text=True, timeout=10)
    if denetle and c.returncode:
        raise RuntimeError(f"tmux: {c.stderr.strip()}")
    return c


def ekran(ad: str) -> str:
    return tmux("capture-pane", "-p", "-J", "-S", "-", "-t", f"={OTURUM}:={ad}").stdout.rstrip()


def isler() -> dict[str, dict]:
    c = tmux("list-windows", "-t", f"={OTURUM}", "-F",
             "#{window_name}|#{pane_dead}|#{pane_dead_status}|#{@lotm_no}|#{@lotm_bas}|#{@lotm_kod}")
    sonuc = {}
    for satir in c.stdout.splitlines() if c.returncode == 0 else []:
        ad, olu, tmux_kod, no, bas, kod = satir.split("|")
        if ad not in KOMUTLAR:
            continue
        i = {"no": int(no or 0), "bas": int(bas or 0), "adim": None}
        metin = ekran(ad)
        adimlar = ADIM.findall(metin)
        if adimlar:
            i["adim"] = {"i": int(adimlar[-1][0]), "n": int(adimlar[-1][1]), "ad": adimlar[-1][2]}
        if olu == "1":
            i["kod"] = int(kod or tmux_kod or 1)  # kod yoksa süreç dışarıdan öldürülmüştür: hata say
            i["durum"] = "bitti" if i["kod"] == 0 else "durdu" if i["kod"] in (130, 143) else "hata"
        else:
            i["durum"] = "soru" if SORU.search(metin) else "calisiyor"
            if i["durum"] == "soru":
                i["soru"] = SORU.sub("", metin.splitlines()[-1]).strip()
        sonuc[ad] = i
    return sonuc


_BASLAT = threading.Lock()


def baslat(ad: str, no: int) -> None:
    """Çalışıyorsa dokunmaz: çift dokunma ikinci bir koşu açmaz."""
    with _BASLAT:
        i = isler().get(ad)
        if i and i["durum"] in ("calisiyor", "soru"):
            return
        # Etkileşimli kabuk: PATH ve LOTM_NTFY_TOPIC kabuk ayarlarından gelir.
        kabuk = ["/usr/bin/env", "bash", "-c", SARMAL, "lotm", pwd.getpwuid(os.getuid()).pw_shell or "/bin/bash", "-ic",
                 shlex.join(["./calistir.sh", *KOMUTLAR[ad](no)])]
        hedef = f"={OTURUM}:={ad}"
        if tmux("has-session", "-t", f"={OTURUM}").returncode:
            ac = ["new-session", "-d", "-s", OTURUM, "-x", "160", "-y", "50"]
        else:
            ac = ["new-window", "-d", "-t", f"={OTURUM}:"]
        if i:  # biten pencereyi yenisi açıldıktan sonra kapatmak oturumu ayakta tutar
            tmux("rename-window", "-t", hedef, f"{ad}-eski")
        # Tek tmux çağrısı: süreç hemen bitse bile remain-on-exit ondan önce kurulur.
        tmux(*ac, "-n", ad, "-c", str(BETIKLER), *kabuk,
             ";", "set-option", "-w", "-t", hedef, "remain-on-exit", "on",
             ";", "set-option", "-w", "-t", hedef, "@lotm_no", str(no),
             ";", "set-option", "-w", "-t", hedef, "@lotm_bas", str(int(time.time() * 1000)), denetle=True)
        if i:
            tmux("kill-window", "-t", f"={OTURUM}:={ad}-eski")


def yanitla(no: int, yanit: str) -> bool:
    """hat hâlâ aynı bölüm için soruyorsa yanıtı yazar. Çift dokunuş ikinci kez yazmaz."""
    with _BASLAT:
        i = isler().get("hat")
        if not i or i["durum"] != "soru" or i["no"] != no:
            return False
        tmux("send-keys", "-t", f"={OTURUM}:=hat", yanit, "Enter", denetle=True)
        time.sleep(0.4)  # yanıt ekrana düşsün: sıradaki istek aynı soruyu görmesin
        return True


def kota_hucresi(k: dict | None) -> str:
    if not k:
        return "<td class='s'>-"
    yeni = time.strftime(" · %d.%m %H:%M", time.localtime(k["yenilenme"] / 1000)) if k["yenilenme"] else ""
    return f"<td>%{k['kalan']}<span class='s'>{yeni}</span>"


def onayar_sec(ad: str) -> None:
    c = subprocess.run([sys.executable, "-B", str(BETIKLER / "motorlar.py"), ad], cwd=BETIKLER,
                       capture_output=True, text=True, timeout=20)
    if c.returncode:
        raise RuntimeError((c.stderr.strip().splitlines() or ["ön ayar yazılamadı"])[-1])


def durdur(ad: str) -> None:
    if isler().get(ad, {}).get("durum") in ("calisiyor", "soru"):
        tmux("send-keys", "-t", f"={OTURUM}:={ad}", "C-c", denetle=True)


# ------------------------------------------------------------------------- HTTP

def sahip() -> str:
    """Bu bilgisayarın Tailscale hesabı."""
    c = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=10, check=True)
    v = json.loads(c.stdout)
    return v["User"][str(v["Self"]["UserID"])]["LoginName"]


STIL = """<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>LotM</title><style>
body{background:#000;color:#ece3d0;font:17px/1.45 system-ui,sans-serif;margin:0;padding:24px 20px;max-width:34rem}
h1{font-size:22px;color:#e3b95b;margin:0 0 4px}p{margin:4px 0}.s{color:#a89c84}
a.d,button{display:block;box-sizing:border-box;width:100%;text-align:center;font:600 17px system-ui;margin:12px 0 0;
padding:14px;border-radius:14px;border:1px solid #7d6430;background:#000;color:#e3b95b;text-decoration:none}
.a{background:#a3182f!important;border-color:#a3182f!important;color:#fff!important}
h2{font-size:17px;margin:28px 0 4px}td{padding:3px 14px 3px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}
.g{display:grid;grid-template-columns:1fr 1fr;gap:0 10px}</style>"""
YAP = """<script>async function yap(v){const r=await fetch('/lotm/calistir',{method:'POST',headers:
{'Content-Type':'application/json','X-LotM':'1'},body:JSON.stringify(v)});
if(!r.ok)alert((await r.json()).hata);location.reload()}</script>"""


def dugme(yazi: str, istek: dict, sinif: str = "") -> str:
    return (f"<button class='{sinif}' onclick='yap({html.escape(json.dumps(istek), quote=True)})'>"
            f"{html.escape(yazi)}</button>")


def soru_dugmeleri(i: dict) -> str:
    return (f"<p>{html.escape(i.get('soru', ''))}</p><div class='g'>"
            + dugme("Evet", {"is": "yanit", "no": i["no"], "yanit": "e"}, "a")
            + dugme("Hayır", {"is": "yanit", "no": i["no"], "yanit": "h"}) + "</div>")


class Isleyici(BaseHTTPRequestHandler):
    sahip: str | None = None
    korpus = Korpus()
    kota = Kota()

    def log_message(self, bicim, *arg):  # sorgu dizgisi günlüğe yazılmaz
        print(f"{self.command} {urlsplit(self.path).path} {arg[1] if len(arg) > 1 else ''}", flush=True)

    def yanit(self, kod: int, govde: str, tur: str = "text/html", **baslik) -> None:
        ham = govde.encode("utf-8")
        self.send_response(kod)
        for ad, deger in {"Content-Type": f"{tur}; charset=utf-8", "Content-Length": str(len(ham)),
                          "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                          "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", **baslik}.items():
            self.send_header(ad, deger)
        self.end_headers()
        self.wfile.write(ham)

    def json(self, kod: int, veri: dict) -> None:
        self.yanit(kod, json.dumps(veri, ensure_ascii=False), "application/json")

    def izinli(self) -> bool:
        try:
            if type(self).sahip is None:
                type(self).sahip = sahip()
        except (OSError, KeyError, ValueError, subprocess.SubprocessError) as hata:
            print(f"Tailscale hesabı okunamadı: {hata}", file=sys.stderr, flush=True)
            self.json(503, {"hata": "Tailscale hesabı okunamadı"})
            return False
        if self.headers.get_all("Tailscale-User-Login") != [type(self).sahip]:
            self.json(403, {"hata": "izin yok"})
            return False
        return True

    def tam_durum(self, taze: bool = False, bekle: float = 0) -> dict:
        kota, veri = self.kota.al(bekle), self.korpus.al(taze)
        return {"surum": 1, "an": int(time.time() * 1000), **veri, "isler": isler(),
                "kota": kota, "uyari": kota_uyarisi(kota, veri.get("motor"))}

    def do_GET(self):
        if not self.izinli():
            return
        u = urlsplit(self.path)
        yol = u.path.removeprefix("/lotm") or "/"
        try:
            if yol == "/durum":
                # Widget 15 sn bekler; kota yetişmezse sonraki okumada gelir.
                return self.json(200, self.tam_durum(bekle=9))
            if yol == "/gunluk":
                return self.yanit(200, self.gunluk())
            if yol == "/":
                return self.yanit(200, self.konsol())
            if yol in ("/ac/incele", "/ac/telefon"):
                return self.ac(yol.rsplit("/", 1)[1], parse_qs(u.query))
        except (RuntimeError, OSError, subprocess.SubprocessError) as hata:
            return self.json(500, {"hata": str(hata)})
        self.json(404, {"hata": "yok"})

    def do_POST(self):
        if not self.izinli():
            return
        # Özel başlık tarayıcıda ön denetim ister, köprü ona izin vermez:
        # başka bir site bu isteği kullanıcının adına gönderemez.
        if (self.headers.get("X-LotM") != "1"
                or self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json"):
            return self.json(403, {"hata": "başlık eksik"})
        if (urlsplit(self.path).path.removeprefix("/lotm")) != "/calistir":
            return self.json(404, {"hata": "yok"})
        try:
            uzunluk = int(self.headers.get("Content-Length", "0"))
            if not 0 < uzunluk <= 1000:
                raise ValueError
            v = json.loads(self.rfile.read(uzunluk))
            is_, no, hedef = v.get("is"), v.get("no"), v.get("hedef")
        except (ValueError, AttributeError):
            return self.json(400, {"hata": "istek okunamadı"})
        try:
            if is_ == "dur" and hedef in KOMUTLAR:
                durdur(hedef)
            elif is_ == "hat" and type(no) is int:
                # Widget eski bir ekran gösteriyor olabilir: yalnız sıradaki bölüm başlar.
                if no != self.korpus.al(taze=True).get("hat"):
                    return self.json(409, {**self.tam_durum(), "hata": "sıra değişmiş"})
                baslat("hat", no)
            elif is_ == "yanit" and type(no) is int and v.get("yanit") in ("e", "h"):
                if not yanitla(no, v["yanit"]):
                    return self.json(409, {**self.tam_durum(), "hata": "hat artık soru sormuyor"})
            elif is_ == "onayar" and v.get("ad") in (*MOTOR_ADI, "varsayilan"):
                onayar_sec(v["ad"])
                self.korpus.al(taze=True)
            else:
                return self.json(400, {"hata": "bilinmeyen iş"})
            time.sleep(0.4)
            self.json(200, self.tam_durum())
        except (RuntimeError, OSError, subprocess.SubprocessError) as hata:
            self.json(500, {"hata": str(hata)})

    def ac(self, ad: str, sorgu: dict) -> None:
        ham = (sorgu.get("no") or [""])[0]
        no = int(ham) if re.fullmatch(r"[1-9]\d{0,3}", ham) else None
        if no is None or not (BETIKLER / "calistir.sh").is_file():
            return self.json(400, {"hata": "bölüm numarası gerekli"})
        baslik = f"{'İnceleme' if ad == 'incele' else 'Okuma'} · Bölüm {no}"
        adres = f"?no={no}&sur=1"
        # Başka bir sitenin bağlantısı sunucu başlatmasın: önce bir dokunuş ister.
        if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return self.yanit(200, f"{STIL}<h1>{baslik}</h1><a class='d a' href='?no={no}'>Aç</a>")
        i = isler().get(ad)
        if "sur" not in sorgu or i is None:
            baslat(ad, no)
            i = isler().get(ad) or {"durum": "calisiyor"}
        metin = ekran(ad)
        if i["durum"] == "calisiyor":
            m = ADRES.search(metin)
            if m:
                bolum = f"bolum={no}&" if ad == "telefon" else ""
                return self.yanit(303, "", Location=f"http://{m[1]}/?{bolum}k={m[2]}")
            return self.yanit(200, f"{STIL}<meta http-equiv='refresh' content='1;url={adres}'>"
                                   f"<h1>{baslik}</h1><p class='s'>Hazırlanıyor…</p>")
        kuyruk = html.escape("\n".join(metin.splitlines()[-8:]))
        self.yanit(200, f"{STIL}<h1>{baslik}</h1><p>Açılamadı.</p><pre class='s' style='white-space:pre-wrap'>"
                        f"{kuyruk}</pre><a class='d a' href='?no={no}'>Yeniden dene</a>")

    def konsol(self) -> str:
        d = self.tam_durum()
        son, hat = d["son"] or {}, d["isler"].get("hat")
        surer = hat and hat["durum"] in ("calisiyor", "soru")
        p = [STIL, f"<h1>Esrarın Hükümdarı</h1><p>Bölüm {son.get('no', '-')} · {html.escape(son.get('baslik', ''))}</p>",
             f"<p class='s'>Son okunan {d['okunan'] or '-'} · Son incelenen {d['incelenen'] or '-'}"
             f" · {d['bekleyen']} inceleme bekliyor</p>"]
        if hat:
            a = hat["adim"]
            p.append(f"<p><a style='color:inherit' href='/lotm/gunluk'>hat {hat['no']}: {hat['durum']}"
                     + (f" · {a['i']}/{a['n']} {a['ad']}" if a else "") + "</a></p>")
            if hat["durum"] == "soru":
                p.append(soru_dugmeleri(hat))
        if d["uyari"]:
            p.append(f"<p style='color:#e3b95b'>{html.escape(d['uyari'])}</p>")
        if d["incelenecek"]:
            p.append(f"<a class='d a' href='/lotm/ac/incele?no={d['incelenecek']}'>İncele {d['incelenecek']}</a>")
        if d["okunacak"]:
            p.append(f"<a class='d' href='/lotm/ac/telefon?no={d['okunacak']}'>Oku {d['okunacak']}</a>")
        if surer:
            p.append(dugme("hat'ı durdur", {"is": "dur", "hedef": "hat"}))
        elif d["hat"]:
            p.append(dugme(f"hat {d['hat']}", {"is": "hat", "no": d["hat"]}))
        if d["kota"]:
            p.append("<h2>Kalan kota</h2><table><tr class='s'><td><td>5 saat<td>Hafta" + "".join(
                f"<tr><td>{MOTOR_ADI[m]}" + "".join(kota_hucresi(k.get(ad)) for ad in ("saat5", "hafta"))
                for m, k in d["kota"].items()) + "</table>")
        if motor := d.get("motor"):
            p.append("<h2>Motorlar</h2><p class='s'>Seçilen motor şablonu, çeviriyi, okumayı ve birleştirmeyi yapar; "
                     "denetim ötekilerde kalır. Süren hat başladığı düzenle biter.</p><div class='g'>"
                     + "".join(dugme(ad, {"is": "onayar", "ad": m}, "a" if motor["onayar"] == m else "")
                               for m, ad in (*MOTOR_ADI.items(), ("varsayilan", "Karma")))
                     + "</div><table style='margin-top:12px'>" + "".join(
                         f"<tr><td>{html.escape(x['ad'])}<td>{MOTOR_ADI[x['motor']]}<td class='s'>{html.escape(x['model'])}"
                         for x in motor["adimlar"]) + "</table>")
        return "".join(p) + YAP

    def gunluk(self) -> str:
        i = isler().get("hat")
        if not i:
            return f"{STIL}<h1>Hat</h1><p>Bu oturumda hat çalışmadı.</p><a class='d' href='/lotm/'>Geri</a>"
        kuyruk = html.escape("\n".join(ekran("hat").splitlines()[-80:]))
        yenile = "<meta http-equiv='refresh' content='10'>" if i["durum"] == "calisiyor" else ""
        soru = soru_dugmeleri(i) if i["durum"] == "soru" else ""
        return (f"{STIL}{yenile}<h1>Hat {i['no']} · {i['durum']}</h1>{soru}<pre class='s'>{kuyruk}</pre>"
                f"<a class='d' href='/lotm/'>Geri</a>{YAP}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--korpus", action="store_true", help="korpus durumunu JSON olarak yaz ve çık")
    a = ap.parse_args()
    if a.korpus:
        print(json.dumps(korpus(), ensure_ascii=False))
        return 0
    with ThreadingHTTPServer(("127.0.0.1", a.port), Isleyici) as s:
        s.daemon_threads = True
        print(f"köprü: 127.0.0.1:{a.port}", flush=True)
        try:
            s.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
