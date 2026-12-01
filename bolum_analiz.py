"""Tek bölümün hizalama kullanan denetimlerini aynı süreçte çalıştır."""

import argparse
import sys
import traceback

import hizalama_denetle
import o_denetle
import sayi_denetle
import toplu_denetle


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("no", type=int)
    no = str(ap.parse_args(argv).no)
    adimlar = (
        ("Hizalama güvenilir mi?", hizalama_denetle.ana, [no], {"paylas": True}),
        ("Bu bölümdeki terimler sözlükle tutarlı mı?", toplu_denetle.main,
         ["--kaynak", "ikisi", "--bolum", no], {"paylas": True}),
        ("'o' tanımlık gibi mi? (TR'de 'o + sözcük', ZH'de 那 yok)", o_denetle.main, [no], {}),
        ("Sayılar: Çincedeki sayı/para/tarih Türkçede var mı? (rapor)", sayi_denetle.main, [no], {"kati": True}),
    )
    hata = False
    for sira, (baslik, calistir, arg, ek) in enumerate(adimlar, 2):
        print(f"\033[34m[{sira}/8] {baslik}\033[0m", flush=True)
        try:
            if calistir(arg, **ek):
                print(f"  HATA: {baslik}", file=sys.stderr)
                hata = True
        except SystemExit as e:
            print(f"  HATA: {e}", file=sys.stderr)
            hata = True
        except Exception:
            traceback.print_exc()
            hata = True
    return 2 if hata else 0


if __name__ == "__main__":
    sys.exit(main())
