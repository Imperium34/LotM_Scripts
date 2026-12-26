#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bildirim.py -- uzun komutlar bitince ya da girdi beklerken telefona ntfy bildirimi.

Isteğe bağlı: LOTM_NTFY_TOPIC ayarlı değilse hiçbir şey göndermez. Gönderim
hatası (ağ yok, sunucu kapalı, yanlış konu) yalnız stderr'e bir satır yazar,
çalıştırmayı asla bozmaz ve çıkış kodunu değiştirmez.

Ortam değişkenleri:
    LOTM_NTFY_TOPIC     ntfy konusu (ntfy.sh'de konular herkese açıktır: tahmin
                        edilemeyen rastgele bir ad seçin)
    LOTM_NTFY_SUNUCU    varsayılan https://ntfy.sh (kendi sunucunuz için)
    LOTM_NTFY_TOKEN     isteğe bağlı erişim jetonu (Authorization: Bearer)
    LOTM_NTFY_MIN_SURE  başarılı bitişte bundan kısa süren komutlar için bildirim
                        yok (saniye, varsayılan 30). Hata her zaman bildirilir.

calistir.sh kullanımı (bkz. bildirimli_calistir):
    bildirim.py bitti KOMUT KOD SURE [komut argümanları...]

Python'dan:
    import bildirim; bildirim.girdi_bekliyor("sablon 121", "Tarot uyarısı: e/H")
"""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import urllib.request

ZAMAN_ASIMI = 8  # saniye; bildirim hiçbir zaman çalıştırmayı uzun süre bekletmez
BOLUM_RE = re.compile(r"^\d{1,4}([-,]\d{1,4})*$")


def konu() -> str:
    return os.environ.get("LOTM_NTFY_TOPIC", "").strip()


def gonder(baslik: str, mesaj: str, oncelik: int = 3, etiketler: tuple = (),
           tiklama: str | None = None) -> bool:
    """ntfy'ye JSON ile yayımlar. Konu yoksa False; hata olursa False (sessiz değil, tek satır).
    tiklama: bildirime dokununca açılacak adres."""
    k = konu()
    if not k:
        return False
    sunucu = os.environ.get("LOTM_NTFY_SUNUCU", "https://ntfy.sh").rstrip("/")
    veri = {"topic": k, "title": baslik, "message": mesaj, "priority": oncelik, "tags": list(etiketler)}
    if tiklama:
        veri["click"] = tiklama
    govde = json.dumps(veri).encode("utf-8")
    istek = urllib.request.Request(sunucu + "/", data=govde, method="POST",
                                   headers={"Content-Type": "application/json"})
    jeton = os.environ.get("LOTM_NTFY_TOKEN", "").strip()
    if jeton:
        istek.add_header("Authorization", f"Bearer {jeton}")
    try:
        with urllib.request.urlopen(istek, timeout=ZAMAN_ASIMI) as yanit:
            yanit.read()
        return True
    except Exception as hata:  # noqa: BLE001 -- bildirim asla çalıştırmayı bozmaz
        print(f"(bildirim gönderilemedi: {hata.__class__.__name__}: {hata})", file=sys.stderr)
        return False


def sure_yazi(saniye: int) -> str:
    saniye = max(0, int(saniye))
    sa, kalan = divmod(saniye, 3600)
    dk, sn = divmod(kalan, 60)
    if sa:
        return f"{sa} sa {dk} dk"
    if dk:
        return f"{dk} dk {sn} sn"
    return f"{sn} sn"


def bolumler(argumanlar: list[str]) -> list[str]:
    """Argümanlardan bölüm numaraları ve aralıkları (121, 41-87, 82,83)."""
    return [a for a in argumanlar if BOLUM_RE.match(a)]


def bitti_mesaji(komut: str, kod: int, saniye: int, argumanlar: list[str]) -> tuple:
    """(baslik, mesaj, oncelik, etiketler)"""
    bol = bolumler(argumanlar)
    ad = f"{komut} {' '.join(bol)}".strip()
    if kod == 0:
        baslik, oncelik, etiket = f"✓ {ad} bitti", 3, "white_check_mark"
        durum = "başarılı (çıkış 0)"
    elif kod in (130, 143):
        baslik, oncelik, etiket = f"■ {ad} durduruldu", 3, "stop_sign"
        durum = f"durduruldu (çıkış {kod})"
    else:
        baslik, oncelik, etiket = f"✗ {ad} başarısız", 4, "x"
        durum = f"başarısız (çıkış {kod})"
    satirlar = [
        f"Komut: ./calistir.sh {' '.join([komut, *argumanlar])}".rstrip(),
        f"Bölüm: {', '.join(bol) if bol else '-'}",
        f"Durum: {durum}",
        f"Süre: {sure_yazi(saniye)}",
        f"Makine: {socket.gethostname()}",
    ]
    return baslik, "\n".join(satirlar), oncelik, (etiket,)


def bitti(komut: str, kod: int, saniye: int, argumanlar: list[str]) -> bool:
    if not konu():
        return False
    try:
        en_az = int(os.environ.get("LOTM_NTFY_MIN_SURE", "30"))
    except ValueError:
        en_az = 30
    if kod == 0 and saniye < en_az:
        return False
    baslik, mesaj, oncelik, etiketler = bitti_mesaji(komut, kod, saniye, argumanlar)
    return gonder(baslik, mesaj, oncelik, etiketler)


def girdi_bekliyor(ad: str, soru: str) -> bool:
    """Bir komut terminalde yanıt beklerken (ör. sablon Tarot e/H sorusu)."""
    if not konu():
        return False
    return gonder(f"? {ad} yanıt bekliyor", f"{soru}\nTermius'ta tmux oturumuna dönüp yanıtla.",
                  4, ("question",))


def main(argv: list[str]) -> int:
    # Ne olursa olsun 0 döner: çağıran betiğin çıkış kodu bildirimden etkilenmez.
    try:
        if len(argv) >= 4 and argv[0] == "bitti":
            bitti(argv[1], int(argv[2]), int(argv[3]), argv[4:])
        elif len(argv) >= 1 and argv[0] == "dene":
            if not konu():
                print("LOTM_NTFY_TOPIC ayarlı değil: bildirim kapalı.")
            elif gonder("LotM deneme bildirimi", "Bildirimler çalışıyor.", 3, ("bell",)):
                print(f"Gönderildi: konu {konu()}")
        else:
            print(__doc__.strip(), file=sys.stderr)
    except Exception as hata:  # noqa: BLE001
        print(f"(bildirim atlandı: {hata})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
