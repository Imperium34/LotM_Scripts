#!/usr/bin/env bash
# ============================================================
#  calistir.sh -- bakim zinciri
#
#  Betiklerin arasinda gercek bagimliliklar var ve sirasi onemli:
#
#     lotm.py          (numaralandirma dogrulamasi -- hepsinin temeli)
#     kapi_denetle.py  Source/LotM_Volumes  ->  Reports/rapor.tsv
#     etiketle.py      rapor.tsv            ->  _data/sozluk.yml
#     yayim_denetle.py sozluk.yml + _chapters -> Reports/denetim.txt
#     lint/sozluk_lint.py  sozluk.yml + kurallar + _chapters -> ekrana
#     bicim_denetle.py _chapters (+ sozluk.yml, taban) -> Reports/bicim.txt
#                      (dizgi: tirnak, italik, atif, para; normdan sapan bolumler)
#     toplu_denetle.py sozluk.yml + words.md + _chapters -> Reports/toplu.txt
#                      (her terimin yayimlanmis karsiliklari tutarli mi)
#
#  Normal zincir denetim raporlarını ve etiketlemeyi çalıştırır. --otomatik
#  kipi denetimler tamamlandıktan sonra kesin düzeltmeleri ve okumayı başlatır.
#
#  Bolum zinciri ayridir: yukaridaki korpus genelinde ve seyrek calisir,
#  asagidaki tek bir bolum icin, ceviri elden gecerken. Sirasi onemli:
#  Önce takvim, sonra hizalamayı paylaşan dört rapor (bolum_analiz.py).
#  Biçim, kesin düzeltme önizlemesi ve kapanış denetimi bunlardan bağımsızdır.
#
#      ./calistir.sh          tam zincir
#      ./calistir.sh hepsi --otomatik [--kuru] [--model M] [--motor MOTOR] [--sure S]
#                             tam zincir + kesin duzeltmeler (duzelt.py: sapka, lint, bicim, belgeler,
#                             ciltler) + claude -p okumasi -> Reports/haftalik/
#                             (bkz. zincir_oku.py; haftalik zamanlayici bunu cagirir)
#      ./calistir.sh hepsi --kuru  rapor üretir; sözlüğe ve bulgu geçmişine yazmaz
#      ./calistir.sh bolum 44 tek bolum denetimi (ceviri elden gecerken)
#      ./calistir.sh bolum    numarasiz: _chapters'taki en son bolum
#      ./calistir.sh durum [N]  hazırlık, çeviri ve inceleme durumu, sıradaki komut
#                               numarasız kullanımda işlem bekleyen ilk bölüm
#      ./calistir.sh kullanim  Claude Code, Codex ve Antigravity kotaları
#      ./calistir.sh isaretle N | --okuma ETİKET [--kuru] [--motor MOTOR]
#                             incelemeyi model önceden işaretler (isaretle.py; bölüme yazmaz);
#                             sonra ve koku_ritim kendiliğinden çağırır, LOTM_ISARETLE=0 kapatır
#      ./calistir.sh motor [AD]  motor ön ayarı (motorlar.ONAYARLAR), kayıt Tools/motor.json
#      ./calistir.sh test [pytest seçenekleri]  testleri çalıştır
#      ./calistir.sh kontrol  sadece numaralandirma dogrulamasi
#      ./calistir.sh denetim  sadece yayim denetimi (hizli, gunluk)
#      ./calistir.sh lint     tutarlilik denetimi (bulgu varsa cikis 1)
#      ./calistir.sh bicim    dizgi denetimi, tabandakiler bastirilir (HATA varsa cikis 1)
#      ./calistir.sh bicim-taban  simdiki bicim bulgularini kabul edilmis
#                             gecmis olarak tabana yazar (bilerek, elle calistirilir)
#      ./calistir.sh sapka    sapka taramasi, KURU (yazmak: ./calistir.sh duzelt sapka --uygula)
#      ./calistir.sh sapka-taban  sapka'nin simdiki ELLE gecislerini (kayit /
#                             nisbet / esadli) okunmus sayar: sonra yalniz
#                             YENILER gorunur (lint/sapka-taban.tsv)
#      ./calistir.sh duzelt [adim...] [--bolum N|A-B] [--uygula [--evet]]
#                             denetleyicilerin KESIN duzeltmeleri (sapka, lint,
#                             bicim, belgeler, takvim, ciltler): once fark, sonra
#                             --uygula ile soru + yedek (LotM/yedek/<tarih>/) +
#                             yazma. Yargi isteyen bulgular rapor kalir.
#                             Geri almak: ./calistir.sh duzelt --geri-al <yedek>
#                             (bkz. duzelt.py)
#      ./calistir.sh toplu    terim tutarliligi (sozluk + words.md), tablo
#      ./calistir.sh dua [N ...]    dua ve tazim kaliplari, bilgi ve inceleme
#      ./calistir.sh belgeler ses haritalari + istemler: yazim, orneklerde eski
#                             kelime, yalniz-Klein isaretleri, K/N kimlikleri
#      ./calistir.sh takvim   bolum adlari tekrarlaniyor mu, tarihler carsamba/
#                             cumartesi takvimine uyuyor mu
#      ./calistir.sh tarama   sadece Ingilizce tarama (nadiren gerekir)
#      ./calistir.sh hazirla 54  ceviriden ONCE: sablon uretecek modele
#                             sozluk yerine verilecekler, Reports/hazirlik/:
#                             Ch_54_terimler.md (terim dokumu, notlarla) ve
#                             ayrilmis_dizin.md (ayrilmis sozcuk dizini);
#                             onceki bolumun sablonunun yolunu da yazar
#      ./calistir.sh ciltler  _data/ciltler.yml lotm.CILTLER ile uyusuyor mu
#                             (--yaz: yeniden uret; ciltler_yaz.py)
#      ./calistir.sh dogrula [A-B]  terim dokumunu yayimlanmis bolumlere karsi
#                             sinar (hazirla_dogrula.py; varsayilan son 10 bolum)
#      ./calistir.sh kanca    sitenin pre-commit kancasini kur (bir kez;
#                             bkz. kancalar/pre-commit)
#      ./calistir.sh once 61  ceviriden once: hazirlik (gerekirse yeniden) ve
#                             Ch_61.md kaydedilince sablon_denetle; durum
#                             Reports/once/Ch_61/ (bkz. once.py)
#      ./calistir.sh sablon 61 sablonu lotm-chapter-template ile claude -p'de
#                             uretir (girdiler yerelden), Tools/Schemas'a koyar,
#                             denetler; oturum kimligini basar: claude --resume
#                             <id> ile sohbet olarak surer (bkz. sablon.py)
#      ./calistir.sh cevir 61 sablon denetlenir (once), bolum claude -p ile
#                             cevrilir, _chapters/0061.md yazilir (DURUM NOTU
#                             Reports/ceviri/Ch_61/'a, yeni tikler Tools/tikler.md'ye).
#                             --sonra: ardindan sonra --otomatik. --hazirla: yalniz
#                             girdi. --kuru, --yeniden, --uzerine-yaz (bkz. cevir.py)
#      ./calistir.sh sonra 61 ceviri bittikten sonra butun hat: 'bolum'
#                             zinciri + model gecislerinin (okuma, sadakat,
#                             duzeltme, triyaj) hazir girdileri ve durum,
#                             Reports/sonra/Ch_61/. --otomatik [adim]: eksik
#                             gecisleri claude -p ile yurutur (bkz. sonra.py)
#      ./calistir.sh hat 61   sablon + cevir + sonra --otomatik tek komutta;
#                             biten adimlari atlar, ilk hatada durur (bkz. hat.py)
#      ./calistir.sh incele 61 5_inceleme.md icin yerel inceleme sayfasi: kararlar
#                             tarayicida kutulara isaretlenir, dosyaya geri yazilir;
#                             uygulaninca bolumun sablon onerileri acilir
#                             (bkz. inceleme_sunucu.py)
#      ./calistir.sh telefon [N] [--tailscale | --adres IP]
#                             tarayıcıda bölüm oku ve paragraf düzenle
#      ./calistir.sh okundu [N|A-B ...] [--geri]
#                             elle okunan bölümleri işaretle; kaldığın yer ve
#                             yayımı yaklaşan okunmamış bölümler (bkz. okundu.py)
#      ./calistir.sh bildirim-dene  LOTM_NTFY_TOPIC ayarliysa telefona deneme
#                             bildirimi gonderir (bkz. asagida BILDIRIM)
#      ./calistir.sh kiyas    gercek korpusta ~30 salt-okunur komutun ciktisini
#                             tabanla bayt bayt karsilastirir: betikleri degistirmeden
#                             ONCE --taban-yaz, sonra kiyas (bkz. kiyas.py)
#      ./calistir.sh sayi 61  Cince kaynaktaki sayilardan Turkcede olmayanlar
#                             (N | A-B | N,M; rapor adimi, bkz. sayi_denetle.py)
#      ./calistir.sh kaynak [A-B] [--esik X] [--hepsi]  Cince ve Ingilizce kaynagin
#                             birbirine uymadigi bolumler (bkz. kaynak_denetle.py;
#                             zincirde YOK: kaynaklar sabit, istenince calisir)
#      ./calistir.sh yanki denetle [--bolum N]  Yanki Defteri: Donmus dizeler yayimlanmis
#                             metinde mi, kaynak tekrar edince ceviri de mi (bkz. yanki.py;
#                             'bolum N' zincirinde 9. adim)
#
#  FARK: denetim, lint, bicim, toplu, takvim ve belgeler adimlari tam
#  korpusta calisinca bulgularini Reports/bulgular/'a yazar ve sonunda
#  yalnizca son calistirmadan beri DEGISENI gosterir (fark.py):
#      fark [bicim]: +2 yeni, -1 giden (280 -> 281 bulgu)
#  Bir onceki calistirma Reports/son/'da durur. 'bolum' zinciri kismi
#  tarama yaptigi icin fark yazmaz.
#
#  ADIM OZETI: 'hepsi' sonunda her adim icin bir satir yazar (durum: tamam /
#  bulgu / ATLANDI / HATA, cikis kodu, sure, bulgu sayisi). Zincirin cikisi
#  normalde 0'dır. --kati, --otomatik veya LOTM_HEPSI_KATI=1 ile HATA varsa
#  çıkış 1 olur. LOTM_TEST_ATLA=1 test adimini pytest calistirmadan ATLANDI yapar
#  (testlerin kendisi zinciri calistirirken ozyineleme olmasin diye).
#
#  BILDIRIM: LOTM_NTFY_TOPIC ayarliysa once, sablon, duzelt, cevir, sonra,
#  okuma, tanitim ve hepsi --otomatik bitince (ya da coktugunde) ntfy ile
#  telefona komut, bolum, cikis kodu ve sure gider (bildirim.py). Ayarli
#  degilse hicbir sey gonderilmez ve komut eskisi gibi exec ile calisir.
#  LOTM_NTFY_KOMUTLAR listeyi, LOTM_NTFY_MIN_SURE (sn, varsayilan 30) kisa
#  basarili calismalarin sessiz kalma esigini degistirir. Gonderim hatasi
#  cikis kodunu degistirmez.
#
#  LOTM_KOK ayarliysa ona uyar; yoksa betigin konumundan turetir.
#  Eskiden yalnizca ikincisi vardi, yani lotm.py LOTM_KOK'a bakarken bu
#  betik bakmiyordu ve ikisi farkli koke isaret edebiliyordu.
# ============================================================

set -euo pipefail

BETIK=$(readlink -f -- "${BASH_SOURCE[0]}")
TOOLS="${BETIK%/*}"
# Alt süreçler çalışma dizinini değiştirse de aynı veri kökünü kullansın.
KOK=$(realpath -m -- "${LOTM_KOK:-${TOOLS%/*}}")
export LOTM_KOK="$KOK"

SITE="$KOK/Imperium34.github.io"
KAYNAK="$KOK/Source/LotM_Volumes"
RAPOR="$TOOLS/Reports"
# Bolum acilis sablonlari (Ch_NN.md) $KOK/Tools/Schemas altinda; betiklerin
# kendi Reports/'u (sozluk yedekleri, denetim.txt) ile karistirilmaz.
# sablon_denetle.py da ayni klasore bakar. Eskiden burada var olmayan
# $KOK/Tools/Reports yaziyordu; 'bolum' zincirinin kapanis adimi sablonu
# bulamayip ATLANDI diyordu.
SABLONLAR="${LOTM_SABLONLAR:-$KOK/Tools/Schemas}"
SOZLUK="$SITE/_data/sozluk.yml"
# words.md: betik klasorunde varsa o, yoksa veri klasoru ($KOK/Tools, Reports/
# ile ayni yer). lotm.py ayni sirayla bakar; disa aktarilir ki Python betikleri
# de ayni dosyayi okusun.
if [[ -n "${LOTM_KELIMELER:-}" ]]; then
  KELIMELER="$LOTM_KELIMELER"
elif [[ -f "$TOOLS/words.md" ]]; then
  KELIMELER="$TOOLS/words.md"
else KELIMELER="$KOK/Tools/words.md"; fi
export LOTM_KELIMELER="$KELIMELER"
BOLUMLER="$SITE/_chapters"
# bicim_denetle tabani: yayimlanmis bolumlerin KABUL EDILMIS bicim farklari
# (cekirdek, yayimlanmis bolumde bicimin geriye donuk duzeltilmeyecegini
# soyler). Reports/ degil lint/ altinda: bu bir rapor degil bir karar, ve
# lint-kurallari.yml gibi surum denetiminde tutulmali.
BICIM_TABAN="${LOTM_BICIM_TABAN:-$TOOLS/lint/bicim-taban.tsv}"
export LOTM_BICIM_TABAN="$BICIM_TABAN"
# sapka ELLE tabani: KAYIT / NISBET / ESADLI gecislerinden okunup "kalsin"
# denmisler. bicim tabani gibi bir karar; lint/ altinda, surum denetiminde.
SAPKA_TABAN="${LOTM_SAPKA_TABAN:-$TOOLS/lint/sapka-taban.tsv}"
export LOTM_SAPKA_TABAN="$SAPKA_TABAN"

# fark.py: her tam-korpus adimi bulgularini buraya yazar; Reports/son/ bir
# onceki calistirmanin kopyasidir. Adim sonunda yalnizca FARK gosterilir
# (+ yeni / - giden). 'bolum' zinciri yazmaz: kismi bir tarama "onceki"yi
# bozar ve bir sonraki tam calistirma yuzlerce sahte "giden" gosterirdi.
BULGULAR="$RAPOR/bulgular"

HEPSI_KURU=0
HEPSI_KATI=0
ETIKET_KATI=0

renkli_yaz() {
  local renk="$1"
  shift
  if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
    printf '\033[%sm%s\033[0m\n' "$renk" "$*"
  else
    printf '%s\n' "$*"
  fi
}
kirmizi() { renkli_yaz 31 "$@"; }
yesil() { renkli_yaz 32 "$@"; }
mavi() { renkli_yaz 34 "$@"; }

# ADIM OZETI: hepsi zincirindeki her adim kos() ile calisir; ad, cikis kodu,
# sure ve bulgu sayisi dizilerde birikir, zincir sonunda ozet_yaz yazar.
# ADIM_ATLANDI: adim ATLANDI deyip 1 donerken 1 yapar. Cikis 1'in "bulgu mu,
# atlandi mi, coktu mu" anlami koddan cikarilamaz; adimin kendisi bilir.
OZ_AD=()
OZ_DURUM=()
OZ_KOD=()
OZ_SURE=()
OZ_BULGU=()
ADIM_ATLANDI=0
ADIM_BULGU="-"
# Cikis 1'in "bulgu raporladi" demek oldugu adimlar (betiklerin belgesine gore).
# Digerlerinde (test, tarama, etiket, sapka, toplu, dogrula) 1 gercek bir hata
# ya da ATLANDI'dir; ikincisini adim kendisi bildirir.
OZ_BULGU_ADIMLARI=" kontrol takvim denetim lint bicim belgeler ciltler "

# NOT: "||"nin solundaki fonksiyonda set -e kapali oldugu icin, sonunda baska
# komut calisan adimlarda (tarama, sapka, belgeler, dogrula) coken bir Python
# betigi gizlenir, adim 0 doner ve ozet "tamam" derdi. Bu yuzden o cagrilar
# "|| return $?" tasir: tek basina calisirken set -e'nin yapacagi seyin aynisi.
#
# kos <ad> <fonksiyon> [arg...]: adimi calistirir, cikis kodunu AYNEN dondurur.
# Cagiranlar "kos ... || mesaj" biciminde kalir; "||"nin solunda oldugu icin
# set -e adimin icinde zaten bastirilir (eskiden de boyleydi), kod elle alinir.
kos() {
  local ad="$1" fn="$2" kod=0 bas="$SECONDS" durum
  shift 2
  ADIM_ATLANDI=0
  ADIM_BULGU="-"
  "$fn" "$@" || kod=$?
  if ((kod == 0)); then
    durum=tamam
  elif ((ADIM_ATLANDI)); then
    durum=ATLANDI
  elif ((kod == 1)) && [[ "$OZ_BULGU_ADIMLARI" == *" $ad "* ]]; then
    durum=bulgu
  else
    durum=HATA # 1 ama bulgu adimi degil, ya da >1 (sinyal, komut yok, ...)
    kirmizi "  ($ad basarisiz, cikis $kod, zincire devam)"
  fi
  OZ_AD+=("$ad")
  OZ_DURUM+=("$durum")
  OZ_KOD+=("$kod")
  OZ_SURE+=("$((SECONDS - bas))s")
  OZ_BULGU+=("$ADIM_BULGU")
  return "$kod"
}

denetim_komutu() {
  python3 "$TOOLS/denetim_cli.py" "$@"
}

# Başarılı bir tarama kendi TSV'sini üretir. Yarım kalan tarama önceki
# raporun veya sonraki karşılaştırmanın yerini almaz.
bulgulu_adim() {
  local ad="$1" rapor="$2" gecici tsv kod=0 n
  local -a kodlar fark_arg=()
  shift 2
  mkdir -p "$BULGULAR" || return 2
  gecici=$(mktemp -d "$RAPOR/.bulgu.XXXXXX") || return 2
  tsv="$gecici/$ad.tsv"
  if [[ -n "$rapor" ]]; then
    denetim_komutu "$@" --bulgular "$tsv" | tee "$gecici/rapor.txt" &&
      kodlar=("${PIPESTATUS[@]}") || kodlar=("${PIPESTATUS[@]}")
    kod=${kodlar[0]}
    ((kodlar[1] == 0)) || kod=2
  else
    denetim_komutu "$@" --bulgular "$tsv" || kod=$?
  fi
  if ((kod <= 1)); then
    if [[ ! -f "$tsv" ]]; then
      kirmizi "  HATA: $ad bu çalıştırmanın bulgularını yazmadı."
      kod=2
    elif n=$(wc -l <"$tsv") && cp -- "$tsv" "$gecici/bulgu.yayin" &&
         { [[ -z "$rapor" ]] || mv -fT -- "$gecici/rapor.txt" "$rapor"; } &&
         mv -fT -- "$gecici/bulgu.yayin" "$BULGULAR/$ad.tsv"; then
      ADIM_BULGU=$((n))
      if [[ -n "$rapor" ]]; then yesil "  -> Reports/${rapor##*/}"; fi
      if ((HEPSI_KURU)); then fark_arg+=(--kaydetme); fi
      python3 "$TOOLS/fark.py" "$tsv" --son-dizini "$RAPOR/son" "${fark_arg[@]}" || kod=2
    else
      kod=2
    fi
  fi
  rm -rf -- "$gecici" || kod=2
  return "$kod"
}

# Satirlarda renk kodu yok: tablo grep'lenebilsin, --otomatik cikti dosyasinda
# da ayni gorunsun. Yalniz baslik renkli.
ozet_yaz() {
  local i
  mavi "--- ADIM OZETI ---"
  printf '  %-9s %-8s %5s %6s %7s\n' adim durum cikis sure bulgu
  for i in "${!OZ_AD[@]}"; do
    printf '  %-9s %-8s %5s %6s %7s\n' "${OZ_AD[$i]}" "${OZ_DURUM[$i]}" "${OZ_KOD[$i]}" "${OZ_SURE[$i]}" "${OZ_BULGU[$i]}"
  done
}

depo_dogrula() {
  local eksik=0
  [[ -f "$SOZLUK" ]] || {
    kirmizi "YOK: $SOZLUK"
    eksik=1
  }
  [[ -d "$BOLUMLER" ]] || {
    kirmizi "YOK: $BOLUMLER"
    eksik=1
  }
  ((eksik == 0))
}

bolum_numarasi() {
  local LC_ALL=C
  [[ "$1" =~ ^0*([1-9][0-9]*)$ ]] || return 1
  local no="${BASH_REMATCH[1]}"
  # Başındaki sıfırları at ve Bash tamsayı taşmasını ele.
  [[ ${#no} -le 19 && "$((10#$no))" == "$no" ]] || return 1
  printf '%s\n' "$no"
}

son_bolum_numarasi() {
  local dosya no son=0
  for dosya in "$BOLUMLER"/*.md; do
    [[ -f "$dosya" ]] || continue
    dosya=${dosya##*/}
    no=$(bolum_numarasi "${dosya%.md}") || continue
    if ((no > son)); then son=$no; fi
  done
  ((son > 0)) || return 1
  printf '%s\n' "$son"
}

yedekle() {
  # etiketle.py --yerinde yazacagi icin once yedek. Git zaten gecmisi
  # tutuyor ama commit edilmemis duzenlemeler kaybolabilir.
  local damga yedek
  damga=$(date +%Y%m%d-%H%M%S) || return 2
  yedek=$(mktemp --suffix=.yedek.yml "$RAPOR/sozluk-$damga-XXXXXX") || return 2
  if ! cp -- "$1" "$yedek"; then
    rm -f -- "$yedek"
    return 2
  fi
  mavi "  yedek: Reports/${yedek##*/}"
  # 10'dan eskilerini at; yoksa Reports/ suresiz buyur.
  ls -1t "$RAPOR"/sozluk-*.yedek.yml 2>/dev/null | tail -n +11 | xargs -d '\n' -r rm --
}

adim_test() {
  mavi "[T] Testler calistiriliyor..."
  # Testler zinciri kendileri calistirabilir (tests/test_calistir.py); pytest'i
  # tekrar baslatmak ozyineleme olur. Anahtar acikca ATLANDI der.
  if [[ -n "${LOTM_TEST_ATLA:-}" ]]; then
    kirmizi "  ATLANDI: LOTM_TEST_ATLA ayarli."
    ADIM_ATLANDI=1
    return 1
  fi
  # Testler tmp_path uzerinde sentetik veriyle calisir; gercek depoya
  # dokunmaz, Source/ ya da _chapters/ olmadan da gecer.
  local kod=0
  (cd "$TOOLS" && python3 -c 'from importlib.util import find_spec; raise SystemExit(0 if find_spec("pytest") else 3)') || kod=$?
  if ((kod == 3)); then
    kirmizi "  ATLANDI: pytest yok.  pip install pytest"
    ADIM_ATLANDI=1
    return 1
  fi
  ((kod == 0)) || return "$kod"
  # Yol ACIKCA verilir. Argumansiz cagrida pytest kok dizini cwd'den
  # YUKARI dogru arar, yani tests/pytest.ini -- cwd'nin ALTINDA oldugu
  # icin -- hic bulunmaz ve icindeki ayarlar sessizce uygulanmaz.
  # Ustelik toplama $KOK'ten basladigi icin Imperium34.github.io da
  # taranir.
  (cd "$TOOLS" && python3 -m pytest tests "$@")
}

adim_kontrol() {
  mavi "[0/10] Bolum numaralandirmasi dogrulaniyor..."
  # Zincirin geri kalani bolum numaralarinin uc kaynakta ayni seyi
  # gostermesine guveniyor. Bir kayma varsa "ceviri hatasi" gibi gorunur;
  # burada gorulmesi cok daha ucuz.
  local kod=0
  denetim_komutu "$TOOLS/lotm.py" kontrol || kod=$?
  if ((kod == 1)); then
    kirmizi "  Numaralandirma tutarsiz. Devam etmeden once bakin:"
    kirmizi "    python3 lotm.py ciltler"
    kirmizi "    python3 lotm.py anomali"
  fi
  ((kod == 0)) || return "$kod"
  yesil "  numaralandirma tutarli"
}

adim_takvim() {
  # Baslik tekrari ve carsamba/cumartesi takvimi. Ucuz ve yayin oncesi
  # yakalanmasi gereken tek tur hata: tarih yanlissa bolum yanlis gun cikar.
  # "$@": bolum zinciri --bolum N verir (beklenen tarihi yazdirmak icin).
  # Eskiden argumanlar iletilmiyordu; tek bolum kipi hic calismiyordu.
  # Fark yalnizca argumansiz (tam) calismada.
  if (($#)); then
    denetim_komutu "$TOOLS/takvim_denetle.py" "$@"
    return
  fi
  bulgulu_adim takvim "" "$TOOLS/takvim_denetle.py"
}

tarama_hazirla() {
  mkdir -p "$RAPOR" || return 2
  # Aynı Reports dizinini kullanan iki tarama/etiketleme iç içe geçmesin.
  exec {TARAMA_KILIDI}>>"$RAPOR/.tarama.lock" || return 2
  if ! flock -n "$TARAMA_KILIDI"; then
    kirmizi "  HATA: tarama kilidi alınamadı. Başka bir tarama veya hepsi çalışıyor olabilir." >&2
    return 2
  fi
  TARAMA=$(mktemp -d "$RAPOR/.tarama.XXXXXX") || return 2
  trap 'rm -rf -- "$TARAMA"' EXIT
}

tarama_izi() (
  export LC_ALL=C
  shopt -s nullglob
  sha256sum -- "$SOZLUK" "$KAYNAK"/*.txt "$TOOLS/kapi_denetle.py" "$TOOLS/lotm.py" || return 2
  if (($#)); then sha256sum <"$1"; fi
)

adim_tarama() {
  local rapor="$TARAMA/rapor.tsv" sozluk="$TARAMA/sozluk.yml" iz="$TARAMA/rapor.girdi"
  local hedef="$RAPOR"
  mavi "[1/10] Ingilizce ciltler taraniyor (metinde / bolum tespiti)..."
  if ((HEPSI_KURU)); then
    hedef="$RAPOR/kuru"
  else
    # Başarısız bir taramanın ardından eski rapor okunabilir, uygulanamaz.
    rm -f -- "$RAPOR/rapor.girdi" || return 2
  fi
  if [[ ! -d "$KAYNAK" ]]; then
    kirmizi "  ATLANDI: $KAYNAK yok. Ciltler depoda tutulmuyor;"
    kirmizi "           Source/ klasorunu yerel olarak olusturmaniz gerekir."
    ADIM_ATLANDI=1
    return 1
  fi
  cp -- "$SOZLUK" "$sozluk" && tarama_izi >"$iz" || return 2
  python3 "$TOOLS/kapi_denetle.py" \
    --sozluk "$sozluk" \
    --kaynak "$KAYNAK" \
    --rapor "$rapor" --tam-kaynak || return $?
  [[ -s "$rapor" ]] || { kirmizi "  HATA: tarama raporu üretilmedi."; return 2; }
  if ! cmp -s -- "$SOZLUK" "$sozluk" || ! tarama_izi | cmp -s -- "$iz" -; then
    kirmizi "  HATA: tarama sırasında girdiler değişti. Yeniden tarayın."
    return 2
  fi
  mkdir -p "$hedef" && cp -- "$rapor" "$TARAMA/rapor.yayin" &&
    mv -fT -- "$TARAMA/rapor.yayin" "$hedef/rapor.tsv" || return 2
  if ((HEPSI_KURU)); then
    yesil "  -> Reports/kuru/rapor.tsv"
  else
    sha256sum <"$rapor" >>"$iz" && mv -fT -- "$iz" "$RAPOR/rapor.girdi" || return 2
    yesil "  -> Reports/rapor.tsv"
  fi
}

adim_etiket() {
  local rapor="$TARAMA/rapor.tsv" engel="${1:-}" anlik="$TARAMA/sozluk.yml"
  local -a etiket_sec=()
  mavi "[2/10] sozluk.yml etiketleniyor (kaynak / mudahale / metinde)..."
  if [[ -n "$engel" ]]; then
    mavi "  ATLANDI: $engel"
    ADIM_ATLANDI=1
    return 1
  fi
  if [[ "$komut" == etiket ]]; then
    if [[ ! -s "$RAPOR/rapor.tsv" || ! -s "$RAPOR/rapor.girdi" ]]; then
      kirmizi "  Geçerli tarama raporu yok. Önce './calistir.sh tarama' çalıştırın."
      return 1
    fi
    cp -- "$SOZLUK" "$anlik" && cp -- "$RAPOR/rapor.tsv" "$rapor" || return 2
    if ! tarama_izi "$rapor" | cmp -s -- "$RAPOR/rapor.girdi" -; then
      kirmizi "  HATA: girdiler veya rapor değişti. Önce './calistir.sh tarama' çalıştırın."
      return 2
    fi
  fi
  if ! cmp -s -- "$SOZLUK" "$anlik"; then
    kirmizi "  HATA: sözlük taramadan sonra değişti. Önce yeniden tarayın."
    return 2
  fi
  yedekle "$anlik" || return 2
  local kod=0
  if ((ETIKET_KATI)); then etiket_sec+=(--kati); fi
  python3 "$TOOLS/etiketle.py" \
    --sozluk "$SOZLUK" \
    --rapor "$rapor" \
    --yerinde --sozluk-anlik "$anlik" "${etiket_sec[@]}" || kod=$?
  if ((kod != 0)); then
    # Eskiden cokse de "guncellendi" yaziyordu (26 Eki: sozluk.yml'de cift
    # 'aciklama' anahtari, DuplicateKeyError). Cagiran '|| ...' ile sardigi
    # icin set -e burada islemez; cikis kodu elle denetlenir.
    kirmizi "  HATA: etiketleme tamamlanamadı (çıkış $kod). Yedek yukarıda."
    return "$kod"
  fi
  yesil "  -> _data/sozluk.yml guncellendi"
  mavi "  DIFF'I OKUYUN: git -C \"$SITE\" diff _data/sozluk.yml"
}

adim_denetim() {
  mavi "[3/10] Bolumler sozluge karsi denetleniyor..."
  # --kurallar: lint'in bagLAMIYLA bildirdigi eskimis bicimler burada tek
  # satira iner. Ayni karar iki dosyada duruyor (sozluk.yml veriyi tutar,
  # lint-kurallari.yml baglami); rapor bir kez okunsun diye.
  bulgulu_adim denetim "$RAPOR/denetim.txt" "$TOOLS/yayim_denetle.py" \
    --sozluk "$SOZLUK" \
    --bolumler "$BOLUMLER" \
    --kurallar "$TOOLS/lint/lint-kurallari.yml" \
    --envanter
}

adim_lint() {
  mavi "[4/10] Tutarlilik denetimi (varyant / yasakli / ek-uyumu)..."
  # Cikis 1 = BULGU VAR demek, "calismadi" degil. Kanca ya da CI bunu
  # dogrudan kullanabilir; zincirin icinde uyari olarak gecilir.
  # --kaynak: anakronizm denetimi Cince metne de bakar. Kaynakta karsiligi
  # olan birim (公里, 米, 克 ...) bulgu sayilmaz -- o dunyanin kendi
  # kelimesidir. Cince metin okunamazsa uyarip kaynaksiz calisir.
  local kod=0
  bulgulu_adim lint "" "$TOOLS/lint/sozluk_lint.py" \
    --sozluk "$SOZLUK" \
    --kurallar "$TOOLS/lint/lint-kurallari.yml" \
    --kaynak \
    "$BOLUMLER"/*.md || kod=$?
  mavi "  kesin olanlari duzeltmek: ./calistir.sh duzelt lint   (KURU; --uygula ile yazar)"
  return "$kod"
}

bicim_argumanlari() {
  # Ortak argumanlar. Taban yoksa uyarir ama calisir: ilk kurulumda butun
  # gecmis bulgular gorunur, 'bicim-taban' ile kabul edilir.
  BICIM_ARG=(--bolumler "$BOLUMLER")
  [[ -f "$SOZLUK" ]] && BICIM_ARG+=(--sozluk "$SOZLUK")
  if [[ -f "$BICIM_TABAN" ]]; then
    BICIM_ARG+=(--taban "$BICIM_TABAN")
  else
    mavi "  taban yok ($BICIM_TABAN): yayimlanmis bolumlerin eski bulgulari da gorunecek."
    mavi "  kabul etmek icin: ./calistir.sh bicim-taban"
  fi
}

adim_bicim() {
  mavi "[5/10] Bicim denetimi (tirnak / italik / atif / para; normdan sapan bolumler)..."
  # Cikis 1 = tabanda olmayan bir HATA var. Zincirde uyari olarak gecilir;
  # tek bolum zincirinde yayin oncesi kirmizi uyaridir.
  bicim_argumanlari
  local kod=0
  bulgulu_adim bicim "$RAPOR/bicim.txt" "$TOOLS/bicim_denetle.py" "${BICIM_ARG[@]}" || kod=$?
  # sapka gibi: duzeltme zincirde yalniz KURU onerilir; yazmak elle.
  mavi "  otomatik duzeltme (KURU): ./calistir.sh duzelt bicim"
  mavi "  yazmak icin:              ./calistir.sh duzelt bicim --uygula   (fark + yedek)"
  return "$kod"
}

adim_bicim_taban() {
  mavi "Bicim tabani yaziliyor: $BICIM_TABAN"
  # Bilerek ayri bir komut: taban, simdiki her bulguyu "kabul edilmis
  # gecmis" yapar. Uzerinde calisilan bir taslak varken yazilirsa o
  # taslagin hatalari da sessizce kabul edilir. Bu yuzden once soruluyor.
  local son
  son=$(son_bolum_numarasi || true)
  mavi "  en son bolum: ${son:-?} -- bu bolum hala taslaksa once onu bitirin."
  read -r -p "  Devam edilsin mi? [e/H] " cevap
  [[ "$cevap" == "e" || "$cevap" == "E" ]] || {
    mavi "  iptal edildi"
    return 1
  }
  local arg=(--bolumler "$BOLUMLER")
  [[ -f "$SOZLUK" ]] && arg+=(--sozluk "$SOZLUK")
  python3 "$TOOLS/bicim_denetle.py" "${arg[@]}" --taban-yaz "$BICIM_TABAN"
  mavi "  surum denetimine eklemeyi unutmayin: git add \"$BICIM_TABAN\""
}

adim_sapka_taban() {
  mavi "sapka ELLE tabani yaziliyor: $SAPKA_TABAN"
  # bicim-taban gibi: simdiki her KAYIT / NISBET / ESADLI gecisi "okundu,
  # kalsin" sayilir. Once listeyi okuyun (./calistir.sh sapka ve belgeler);
  # duzeltilecek bir gecis varsa once onu duzeltin.
  read -r -p "  Simdiki butun ELLE gecisleri kabul edilsin mi? [e/H] " cevap
  [[ "$cevap" == "e" || "$cevap" == "E" ]] || {
    mavi "  iptal edildi"
    return 1
  }
  local belgeler=() d eski_nullglob
  eski_nullglob=$(shopt -p nullglob || true)
  shopt -s nullglob
  for d in "$KOK/Tools/Voice_Maps" "$KOK/Tools/Prompts"; do
    [[ -d "$d" ]] && belgeler+=("$d"/*.md)
  done
  local bolum_md=("$BOLUMLER"/*.md)
  eval "$eski_nullglob"
  [[ ${#bolum_md[@]} -gt 0 || ${#belgeler[@]} -gt 0 ]] || {
    mavi "  taranacak dosya yok"
    return 0
  }
  python3 "$TOOLS/lint/sapka.py" --taban-yaz "$SAPKA_TABAN" ${bolum_md[@]+"${bolum_md[@]}"} ${belgeler[@]+"${belgeler[@]}"}
  mavi "  surum denetimine eklemeyi unutmayin: git add \"$SAPKA_TABAN\""
}

adim_sapka() {
  mavi "[6/10] Sapka taramasi (KURU -- hicbir dosya degismez)..."
  # --sozluk / --kelimeler: sozlukte (ya da words.md'de) gecen bir kelimenin
  # yazimini sozluk belirler, liste degil ("Ebedi Gece" -> "ebedi" kalir,
  # "Semavî Muazzez" -> "Semavi Muazzez" olur). Yazimi degistirmek icin
  # sozlugu degistirin.
  local kel=()
  [[ -f "$KELIMELER" ]] && kel=(--kelimeler "$KELIMELER")
  [[ -f "$SAPKA_TABAN" ]] && kel+=(--taban "$SAPKA_TABAN")
  python3 "$TOOLS/lint/sapka.py" --sozluk "$SOZLUK" ${kel[@]+"${kel[@]}"} "$BOLUMLER"/*.md || return $?
  [[ -f "$SAPKA_TABAN" ]] || mavi "  ELLE tabani yok: okuyup kabul ettiklerinizi gizlemek icin ./calistir.sh sapka-taban"
  mavi "  yazmak icin:  ./calistir.sh duzelt sapka --uygula   (fark + yedek)"
  mavi "  listeye aday: python3 lint/sapka.py --kesif \"$BOLUMLER\"/*.md"
}

adim_toplu() {
  mavi "[7/10] Terim tutarliligi (sözlük + words.md, yerel bölüm dosyaları)..."
  # --kaynak ikisi: Cincesi girilmis terim Cince anahtarla (kesin), girilmemis
  # olan Ingilizceyle taranir; tek tablo. Tablonun basi duzeltme sirasidir.
  local kod=0
  bulgulu_adim toplu "$RAPOR/toplu.txt" "$TOOLS/toplu_denetle.py" --kaynak ikisi || kod=$?
  mavi "  tek terim:  python3 toplu_denetle.py --kaynak ikisi --ayrinti \"<terim>\""
  return "$kod"
}

adim_dua() {
  local gecici kod
  mavi "Dua ve tazim kalıpları (bilgi ve inceleme)..."
  mkdir -p "$RAPOR" || return 2
  gecici=$(mktemp "$RAPOR/.dua.XXXXXX") || return 2
  if python3 "$TOOLS/dua_denetle.py" "$@" > "$gecici" &&
     mv -fT -- "$gecici" "$RAPOR/dua.txt"; then
    cat "$RAPOR/dua.txt" || return 2
    yesil "  -> Reports/dua.txt"
  else
    kod=$?
    rm -f -- "$gecici"
    return "$kod"
  fi
}

adim_belgeler() {
  mavi "[8/10] Ses haritalari ve istemler..."
  # Taslak ureten model bu belgeleri okur ve ORNEKLERI taklit eder; bolumlere
  # uygulanan yazim ve terim kurallari burada da gecerli olmali.
  local belgeler=()
  # nullglob: bos bir klasor duz "*.md" dizesini dosya adi diye vermesin.
  local eski_nullglob
  eski_nullglob=$(shopt -p nullglob || true)
  shopt -s nullglob
  for d in "$KOK/Tools/Voice_Maps" "$KOK/Tools/Prompts"; do
    [[ -d "$d" ]] && belgeler+=("$d"/*.md)
  done
  eval "$eski_nullglob"
  [[ ${#belgeler[@]} -gt 0 ]] || {
    mavi "  belge bulunamadi"
    return 0
  }
  local kel=()
  [[ -f "$KELIMELER" ]] && kel=(--kelimeler "$KELIMELER")
  [[ -f "$SAPKA_TABAN" ]] && kel+=(--taban "$SAPKA_TABAN")
  denetim_komutu "$TOOLS/lint/sapka.py" --sozluk "$SOZLUK" ${kel[@]+"${kel[@]}"} "${belgeler[@]}" || return 2
  bulgulu_adim belgeler "" "$TOOLS/belge_denetle.py" --sozluk "$SOZLUK" "${belgeler[@]}"
}

bolum_adimi() {
  local kod=0
  "$@" || kod=$?
  if ((kod > 1)); then kod=2; fi
  if ((kod > bolum_kodu)); then bolum_kodu=$kod; fi
  return "$kod"
}

adim_bolum() {
  local no="$1"
  local sablon="$SABLONLAR/Ch_$no.md"
  local bolum_kodu=0

  mavi "[1/9] Baslik ve yayin tarihi..."
  # Beklenen tarihi de yazar: yeni bolumun on maddesine oradan kopyalayin.
  bolum_adimi adim_takvim --bolum "$no" || kirmizi "  BASLIK/TARIH HATASI -- yayinlamadan once duzeltin"

  if ! python3 "$TOOLS/bolum_analiz.py" "$no"; then
    kirmizi "  HATA: bölümün hizalama denetimleri çalışmadı."
    bolum_kodu=2
  fi

  mavi "[6/9] Bicim: dizgi kurallari ve bolumun oteki bolumlere gore sapmasi..."
  # Tek dosya kipinde bolum, yayimlanmis butun bolumlerle karsilastirilir
  # (NORMDAN SAPAN BOLUMLER). Tabandakiler bastirilir; taslak bolumun kendi
  # hatalari tabanda olmadigi icin hepsi gorunur.
  if [[ -d "$BOLUMLER" ]]; then
    bicim_argumanlari
    bolum_adimi denetim_komutu "$TOOLS/bicim_denetle.py" "$no" "${BICIM_ARG[@]}" ||
      kirmizi "  BICIM HATASI -- yayinlamadan once duzeltin"
  else
    kirmizi "  ATLANDI: $BOLUMLER yok."
  fi

  mavi "[7/9] Bekleyen kesin duzeltme var mi? (sapka, lint, bicim; KURU)"
  # Haftalik zincirin yazacagi seyleri yayindan ONCE gosterir: Alger'in,
  # Firaseti, layık boyle 67-68'e kadar geldi. Hicbir dosya degismez.
  local dkod=0
  python3 "$TOOLS/duzelt.py" sapka lint bicim --bolum "$no" || dkod=$?
  if ((dkod == 3)); then
    if ((bolum_kodu == 0)); then bolum_kodu=1; fi
    kirmizi "  KESIN DUZELTME BEKLIYOR -- yazmak: ./calistir.sh duzelt sapka lint bicim --bolum $no --uygula"
  elif ((dkod != 0)); then
    kirmizi "  duzelt calismadi (cikis $dkod)"
    bolum_kodu=2
  fi

  mavi "[8/9] Kapanis denetimi (hizalamadan bagimsiz)..."
  if [[ ! -f "$sablon" ]]; then
    kirmizi "  ATLANDI: $sablon yok."
  else
    bolum_adimi denetim_komutu "$TOOLS/kapanis_denetle.py" "$sablon" --bolum "$no" || true
  fi

  mavi "[9/9] Yanki Defteri: bu bolumun kurulum/odeme dizeleri ve sapma..."
  bolum_adimi python3 "$TOOLS/yanki.py" denetle --bolum "$no" ||
    kirmizi "  YANKI BULGUSU -- Donmus dizeyi ya da bolumu karsilastirin (Tools/Voice_Maps/Echo_Notes.md)"
  # Yalniz rapor: basligin sozu metinde geciyorsa Turkce basligi onun yaninda gosterir.
  python3 "$TOOLS/baslik_yanki.py" denetle --bolum "$no" || true
  return "$bolum_kodu"
}

bolum_raporla() {
  local no="$1" dizin="${LOTM_BOLUM_RAPOR:-$RAPOR/bolum}" gecici kod=0
  local -a kodlar
  mkdir -p "$dizin" || return 2
  gecici=$(mktemp "$dizin/.Ch_$no.XXXXXX") || return 2
  adim_bolum "$no" 2>&1 | tee "$gecici" &&
    kodlar=("${PIPESTATUS[@]}") || kodlar=("${PIPESTATUS[@]}")
  kod=${kodlar[0]}
  if ((kodlar[1] != 0)) || ! printf '\n[bolum cikis=%s]\n' "$kod" >>"$gecici" ||
     ! mv -fT -- "$gecici" "$dizin/Ch_$no.txt"; then
    rm -f -- "$gecici"
    return 2
  fi
  printf '\n[bolum cikis=%s]\n' "$kod"
  return "$kod"
}

adim_ciltler() {
  # Arsiv sayfasi _data/ciltler.yml'i okur; dosya lotm.CILTLER'den uretilir.
  # Zincirde yalniz denetlenir (yazmak dosya degistirir): --yaz ile yazilir.
  if [[ "${1:-}" == "--yaz" ]]; then
    python3 "$TOOLS/ciltler_yaz.py"
  else
    denetim_komutu "$TOOLS/ciltler_yaz.py" --denetle
  fi
}

adim_dogrula() {
  # hazirla.py'nin terim dokumunu yayimlanmis bolumlere karsi sinar: dokum
  # cevirmenin kullandigi terimleri hala buluyor mu. Bolum basina ~4 sn;
  # aralik verilmezse son 10 bolum.
  local aralik="${1:-}"
  if [[ -z "$aralik" ]]; then
    local son
    if ! son=$(son_bolum_numarasi); then
      kirmizi "  ATLANDI: $BOLUMLER icinde numarali bolum yok."
      ADIM_ATLANDI=1
      return 1
    fi
    aralik="$((son > 10 ? son - 9 : 1))-$son"
  fi
  mkdir -p "$RAPOR/hazirlik" || return 2
  python3 "$TOOLS/hazirla_dogrula.py" "$aralik" --cikti "$RAPOR/hazirlik/dogrulama.md" || return $?
  # Ozet tablo ve 'arama hatasi' sayisi; ayrinti dosyada.
  awk '/^\| [0-9]/ { print "  " $0 } /^## Kaçan — anahtar bu bölümde geçiyor/ { print "  " $0 }' \
    "$RAPOR/hazirlik/dogrulama.md" || return 2
  yesil "  -> Reports/hazirlik/dogrulama.md"
}

adim_kanca() {
  # Sitenin .git/hooks/pre-commit'i -> kancalar/pre-commit (sembolik baglanti).
  # Kopya degil baglanti: kanca betiklerle birlikte guncellenir. Baska bir
  # kanca zaten varsa USTUNE YAZILMAZ.
  local hedef="$SITE/.git/hooks/pre-commit" kaynak="$TOOLS/kancalar/pre-commit"
  [[ -d "$SITE/.git" ]] || {
    kirmizi "  $SITE bir git deposu degil"
    return 1
  }
  if [[ -n "$(git -C "$SITE" config --get core.hooksPath || true)" ]]; then
    kirmizi "  core.hooksPath ayarli; kanca .git/hooks'a kurulursa calismaz. Elle baglayin."
    return 1
  fi
  if [[ -L "$hedef" && "$(readlink -f "$hedef")" == "$(readlink -f "$kaynak")" ]]; then
    yesil "  kanca zaten kurulu: $hedef"
    return 0
  fi
  if [[ -e "$hedef" || -L "$hedef" ]]; then
    kirmizi "  $hedef zaten var (baska bir kanca); ustune yazilmadi."
    kirmizi "  Bilerek degistirmek icin once onu tasiyin ya da silin."
    return 1
  fi
  ln -s "$kaynak" "$hedef"
  yesil "  kuruldu: $hedef -> $kaynak"
  mavi "  bolum ya da takvim iceren her commit'te calisir; atlamak icin: git commit --no-verify"
}

adim_hazirla() {
  local no="$1"
  local klasor="$RAPOR/hazirlik"
  local dokum="$klasor/Ch_${no}_terimler.md"
  local dizin="$klasor/ayrilmis_dizin.md"
  local onceki="$SABLONLAR/Ch_$((no - 1)).md"
  mkdir -p "$klasor"

  mavi "[1/2] Terim dokumu..."
  # --notlar: words.md'nin kullanim notlari (tirnaksiz, ilk gecis bicimi,
  # yasak) dokume yalniz bununla girer; sablon becerisi notlu dokum ister.
  python3 "$TOOLS/hazirla.py" "$no" --notlar --cikti "$dokum"
  # Makbuz, basligin altindaki ilk dolu satir. Eskiden 'tail -n 2 | head -n 1'
  # idi; dokum makbuzla bittigi icin bos satiri basiyordu.
  awk '/^## Tarama makbuzu/ { m = 1; next } m && NF { print "  " $0; exit }' "$dokum"

  mavi "[2/2] Ayrilmis sozcuk dizini..."
  # Bolume degil sozluge bagli; her hazirlikta yeniden uretilir ki
  # sozluge ve words.md'ye son eklenen yasaklar da girsin.
  python3 "$TOOLS/ayrilmis.py" --cikti "$dizin"

  yesil "  sablon modeline verilecekler:"
  yesil "    $dokum"
  yesil "    $dizin"
  if [[ -f "$onceki" ]]; then
    yesil "    $onceki (onceki bolumun sablonu)"
  else
    mavi "    onceki sablon yok: $onceki"
  fi
}

adim_hepsi() {
  local etiket_engeli="" durum
  kos test adim_test || true
  kos kontrol adim_kontrol || true
  mavi "  basliklar ve yayin tarihleri..."
  kos takvim adim_takvim || true
  if ! kos tarama adim_tarama; then
    etiket_engeli="bu çalıştırmanın geçerli tarama raporu yok."
  fi
  if ((HEPSI_KURU)); then etiket_engeli="--kuru: sözlüğe yazılmadı."; fi
  kos etiket adim_etiket "$etiket_engeli" || true
  # Her adim "|| ..." ile: set -e altinda bulgu bildiren (cikis 1) tek bir
  # adim zincirin GERI KALANINI sessizce keserdi. adim_denetim eskiden
  # boyle cagriliyordu; yayim_denetle bir sey buldugu anda lint, bicim,
  # sapka, toplu ve belgeler hic calismiyordu.
  kos denetim adim_denetim || true
  kos lint adim_lint || true
  kos bicim adim_bicim || true
  kos sapka adim_sapka || true
  kos toplu adim_toplu || true
  kos dua adim_dua || true
  kos belgeler adim_belgeler || true
  mavi "[9/10] Arsivin cilt tablosu guncel mi..."
  kos ciltler adim_ciltler || true
  mavi "[10/10] Terim dokumu son bolumlerde dogru mu (hazirla_dogrula)..."
  kos dogrula adim_dogrula || true
  ozet_yaz
  # Normal zincir bulguları raporlar. Katı kipte çalışamayan adım çıkışı değiştirir.
  if ((HEPSI_KATI)) || [[ "${LOTM_HEPSI_KATI:-}" == 1 ]]; then
    for durum in "${OZ_DURUM[@]}"; do
      if [[ "$durum" == HATA ]]; then
        kirmizi "Katı kip: HATA veren adım var, çıkış 1."
        return 1
      fi
    done
  fi
}

kullanim() {
  cat <<'EOF'
Kullanım: ./calistir.sh [komut] [seçenekler]

Bakım
  ./calistir.sh hepsi [--kuru] [--kati]    Tüm denetimler (komutsuz çağrı da hepsi)
  ./calistir.sh hepsi --otomatik [--kuru] [--model M] [--motor MOTOR] [--sure S]
  ./calistir.sh test [pytest seçenekleri]  Örnek: test -k test_calistir
  ./calistir.sh kontrol | denetim | lint | bicim | sapka | toplu | belgeler
  ./calistir.sh dua [N ...]               Dua ve tazim kalıpları, bilgi ve inceleme
  ./calistir.sh tarama | etiket            İngilizceyi tara, ardından sözlük etiketlerini yaz
  ./calistir.sh bicim-taban | sapka-taban
  ./calistir.sh takvim [--bolum N]
  ./calistir.sh ciltler [--yaz] | dogrula [A-B] | kanca
  ./calistir.sh duzelt [adım...] [--bolum N|A-B] [--uygula [--evet]]
  ./calistir.sh kiyas [adım...] [--liste] [--taban-yaz]

Bölüm ve çeviri
  ./calistir.sh durum [N]                 Durum ve sıradaki komut
  ./calistir.sh durum --bekleyen          İşlem bekleyen bölümler ve komutları
  ./calistir.sh bolum [N]                 Tek bölümü denetle (varsayılan: son bölüm)
  ./calistir.sh hat N [--tarot-tamam] [--sablon-motor M] [--kuru]
      Şablon, çeviri ve sonra tek komutta. Biten adımları atlar, ilk hatada durur
  ./calistir.sh hazirla N | once N | sablon N
  ./calistir.sh sablon A-B [--motor claude] [--kuru|--kontrol]   Şablonları sırayla üret, yeni terimleri karşılaştır
  ./calistir.sh cevir N [--sonra] [--hazirla|--kuru] [--model M]
  ./calistir.sh sonra N|A-B|N,M [--otomatik [adım...]]
  ./calistir.sh okuma N|A-B|N,M [--otomatik] [--koku] [--kararlar]
      --koku: yalnız çeviri kokusu okuması; ardından incele --okuma koku-A-B
      --koku --hafif: yalnız güçlü (P3) bulgular (41 sonrası yayımlanmış bölümler)
  ./calistir.sh incele N|--okuma A-B|--dosya YOL [--tailscale] [--sablonsuz] [--bosta-kapan DK]
      Kararlar, ardından bölümün şablon önerileri. --tailscale: telefondan aç
  ./calistir.sh sayi N|A-B|N,M
  ./calistir.sh kaynak [A-B] [--esik X] [--hepsi]
  ./calistir.sh yanki denetle [--bolum N] | ozet | goster N | tam   Yankı Defteri denetimi ve dönüşümü
  ./calistir.sh ses-okuma kavis "Audrey" 1-147 [--calistir] [--motor M]   Bir karakterin ses kavisi (aşamalar, geçişler)

  ./calistir.sh telefon [N] [--tailscale | --adres IP] [--bosta-kapan DK]   Bölümü tarayıcıda oku ve düzenle
  ./calistir.sh okundu [N|A-B ...] [--geri]             Elle okunan bölümleri işaretle, kaldığın yer
  ./calistir.sh kullanim [--json]        Model abonelik kotaları
  ./calistir.sh motor [claude|codex|antigravity|varsayilan]   Motor ön ayarı: göster ya da seç
  ./calistir.sh bildirim-dene            Telefona deneme bildirimi (LOTM_NTFY_TOPIC)

Tanıtım
  ./calistir.sh tanitim fikir [--bolum A-B] [--terim TERİM] [--konu KONU] [--dizi DİZİ]
      [--sayi N] [--arastirma-eforu EFOR] [--yapim-eforu EFOR] [--yeniden-oku PARTİ|DOSYA]
      [--motor MOTOR] [--model M]
  ./calistir.sh tanitim incele [KİMLİK]
  ./calistir.sh tanitim onayla KİMLİK [KİMLİK ...] --son-yayim N
  ./calistir.sh tanitim uret KİMLİK [KİMLİK ...] [--kadraj ortak|instagram|tiktok]
      [--tarayici auto|chromium|firefox] [--sahne [KİMLİK=]YOL]
  ./calistir.sh tanitim ciktilar [KİMLİK ...] | tanitim arsiv

--kuru rapor üretir ve kaynak dosyalarına yazmayı atlar.
--kati denetim adımı çalışamadığında çıkış 1 verir. --otomatik kipi zaten katıdır.
hepsi --etiket-kati, eşleşmeyen elle etiket kararı varsa sözlüğe yazmayı engeller.
LOTM_NTFY_TOPIC ayarlıysa uzun komutlar (once, sablon, cevir, sonra, okuma, duzelt,
tanitim, hepsi --otomatik) bitince telefona ntfy bildirimi gider.
Bir komutun seçenekleri için: ./calistir.sh komut --help
EOF
}

# BILDIRIM (bkz. bildirim.py): konu ayarli ve komut listedeyse exec yerine alt
# surec olarak calistirir, bitince bildirir ve alt surecin cikis koduyla cikar.
# Ctrl-C: ':' tuzagi bash'i ayakta tutar (alt surec SIGINT'i varsayilan haliyle
# alir); 130 "durduruldu" olarak bildirilir. Python betigi stdin'i (tty)
# devralir, yani e/H sorulari eskisi gibi calisir.
BILDIRIMLI_KOMUTLAR=" ${LOTM_NTFY_KOMUTLAR:-once sablon duzelt cevir sonra okuma tanitim hepsi} "
KOMUT_ARGUMANLARI=()
bildirimli_calistir() {
  if [[ -z "${LOTM_NTFY_TOPIC:-}" || "$BILDIRIMLI_KOMUTLAR" != *" $komut "* ]]; then
    exec "$@"
  fi
  local bas=$SECONDS kod=0
  trap ':' INT
  "$@" || kod=$?
  trap - INT
  python3 -B "$TOOLS/bildirim.py" bitti "$komut" "$kod" "$((SECONDS - bas))" \
    ${KOMUT_ARGUMANLARI[@]+"${KOMUT_ARGUMANLARI[@]}"} || true
  exit "$kod"
}

kullanim_hatasi() {
  printf 'HATA: %s\n' "$1" >&2
  kullanim >&2
  exit 1
}

komut="${1-hepsi}"
if (($#)); then shift; fi
KOMUT_ARGUMANLARI=("$@")

# Python komutları kendi seçeneklerini ve çalışma yollarını denetler.
case "$komut" in
  -h | --help | help) kullanim; exit 0 ;;
  durum) exec python3 -B "$TOOLS/durum.py" "$@" ;;
  telefon) exec python3 -B "$TOOLS/telefon_okur.py" "$@" ;;
  okundu) exec python3 "$TOOLS/okundu.py" "$@" ;;
  kullanim) exec python3 -B "$TOOLS/kullanim.py" "$@" ;;
  motor) exec python3 -B "$TOOLS/motorlar.py" "$@" ;;
  once | sablon | duzelt | cevir | sonra | okuma | kiyas | tanitim) bildirimli_calistir python3 "$TOOLS/$komut.py" "$@" ;;
  bildirim-dene) exec python3 -B "$TOOLS/bildirim.py" dene ;;
  hat) exec python3 -B "$TOOLS/hat.py" "$@" ;;  # bildirimini kendi gönderir (hangi adım durdu)
  incele) exec python3 "$TOOLS/inceleme_sunucu.py" "$@" ;;
  isaretle) exec python3 "$TOOLS/isaretle.py" "$@" ;;
  sayi | kaynak) exec python3 "$TOOLS/${komut}_denetle.py" "$@" ;;
  yanki) exec python3 "$TOOLS/yanki.py" "$@" ;;
  ses-okuma) exec python3 "$TOOLS/ses_okuma.py" "$@" ;;
esac

# Dizine veya dosyalara dokunmadan önce kullanımı doğrula.
case "$komut" in
  hepsi)
    for secenek in "$@"; do
      if [[ "$secenek" == --otomatik ]]; then
        bildirimli_calistir python3 "$TOOLS/zincir_oku.py" "$@"
      fi
    done
    for secenek in "$@"; do
      case "$secenek" in
        -h | --help) kullanim; exit 0 ;;
        --kuru) HEPSI_KURU=1 ;;
        --kati) HEPSI_KATI=1 ;;
        --etiket-kati) ETIKET_KATI=1 ;;
        *) kullanim_hatasi "hepsi: bilinmeyen seçenek: $secenek" ;;
      esac
    done
    ;;
  takvim | test) ;;  # Alt komuta seçenek iletir.
  dua)
    if [[ "${1:-}" == -h || "${1:-}" == --help ]]; then kullanim; exit 0; fi
    for no in "$@"; do
      bolum_numarasi "$no" >/dev/null || kullanim_hatasi "dua: geçersiz bölüm numarası: $no"
    done
    ;;
  bolum | hazirla | ciltler | dogrula | kontrol | denetim | lint | bicim | bicim-taban | sapka | sapka-taban | toplu | belgeler | kanca | tarama | etiket)
    if [[ "${1:-}" == -h || "${1:-}" == --help ]]; then kullanim; exit 0; fi
    case "$komut" in
      bolum | dogrula) (($# <= 1)) || kullanim_hatasi "$komut: tek argüman bekleniyor." ;;
      hazirla) (($# == 1)) || kullanim_hatasi "hazirla: bölüm numarası gerekli." ;;
      ciltler) (($# == 0)) || { (($# == 1)) && [[ "$1" == --yaz ]]; } ||
        kullanim_hatasi "ciltler: yalnızca --yaz seçeneği kullanılabilir." ;;
      *) (($# == 0)) || kullanim_hatasi "$komut: beklenmeyen argüman: $1" ;;
    esac
    ;;
  *) kullanim_hatasi "Bilinmeyen komut: $komut" ;;
esac

case "$komut" in
  bolum)
    if (($# == 0)); then
      if ! no=$(son_bolum_numarasi); then
        kirmizi "HATA: $BOLUMLER içinde numaralı bölüm dosyası yok." >&2
        exit 1
      fi
      mavi "numara verilmedi -- en son bolum: $no"
    else
      no=$(bolum_numarasi "$1") || kullanim_hatasi "bolum: geçersiz bölüm numarası: $1"
    fi
    bolum_raporla "$no"
    ;;
  test) adim_test "$@" ;;
  takvim) adim_takvim "$@" ;;
  dua) adim_dua "$@" ;;
  hazirla)
    no=$(bolum_numarasi "$1") || kullanim_hatasi "hazirla: geçersiz bölüm numarası: $1"
    depo_dogrula
    adim_hazirla "$no"
    ;;
  hepsi)
    depo_dogrula
    tarama_hazirla
    adim_hepsi
    ;;
  tarama | etiket)
    tarama_hazirla
    "adim_$komut"
    ;;
  *)
    depo_dogrula
    # Yalnızca yukarıda tanınan bakım adımları buraya gelir.
    "adim_${komut//-/_}" "$@"
    ;;
esac

yesil "bitti."
