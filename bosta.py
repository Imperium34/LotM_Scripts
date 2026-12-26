# -*- coding: utf-8 -*-
"""bosta.py -- inceleme ve okur sunucularını boşta kalınca kapatır (--bosta-kapan DK).

Widget köprüsü bu seçenekle başlatır. Açık ve görünen sayfa 5 dakikada bir
/api/acik ister, bu yüzden okunan sayfanın sunucusu kapanmaz. Süren istek
(ör. karar uygulama) bitmeden de kapanmaz.
"""
from __future__ import annotations

import argparse
import threading
import time


def dakika(ham: str) -> float:
    try:
        dk = float(ham)
    except ValueError:
        dk = 0
    if not 0 < dk <= 1440:
        raise argparse.ArgumentTypeError("0 ile 1440 arasında dakika gir")
    return dk


class Bosta:
    def __init__(self, sunucu, saniye: float):
        self.sunucu, self.saniye = sunucu, saniye
        self.kilit = threading.Lock()
        self.son, self.aktif, self.kapandi = time.monotonic(), 0, False
        # Bağlantı değil istek sayılır: tarayıcının boş ön bağlantısı sunucuyu açık tutmasın.
        sunucu.RequestHandlerClass = self._sar(sunucu.RequestHandlerClass)
        threading.Thread(target=self._izle, daemon=True).start()

    def _sar(self, temel):
        bosta = self

        class Sayan(temel):
            timeout = getattr(temel, "timeout", None) or 60  # yarım kalan istek sonsuza dek beklemesin

            def do_GET(self):
                bosta._say(super().do_GET)

            def do_POST(self):
                bosta._say(super().do_POST)
        return Sayan

    def _say(self, istek) -> None:
        with self.kilit:
            self.aktif += 1
        try:
            istek()
        finally:
            with self.kilit:
                self.aktif -= 1
                self.son = time.monotonic()

    def _izle(self) -> None:
        while True:
            time.sleep(min(5, self.saniye / 4))
            with self.kilit:
                if self.aktif or time.monotonic() - self.son < self.saniye:
                    continue
                self.kapandi = True
            self.sunucu.shutdown()
            return

    def bekle(self) -> None:
        """Kapanırken gelmiş son istek varsa bitmesini bekler."""
        while self.aktif:
            time.sleep(0.05)
