# Tanıtım

Bir fikir dosyası, kullanıcıya ait bir onay kaydı ve sürümlü bir çıktı klasörü yeterli. [İlk 15 fikir ve karar dosyası](../../Reports/tanitim-fikirleri/2026-12-07/inceleme.md) · [Eski pilot örnekleri](ornek/fikirler.md)

## Depoda kullanılabilecek parçalar

| Kaynak | Tanıtımdaki yeri |
|---|---|
| [Bölümler](../../../Imperium34.github.io/_chapters/) · [hizalı okuma](../../bolum.py) | Alıntının kaynağı Türkçe bölüm gövdesi. Olay, konuşmacı ve kanonik ayrıntı için hizalı Çince metin. Paragraf grubu veya dosya ve satır numarasıyla atıf. |
| [Sözlük](../../../Imperium34.github.io/_data/sozluk.yml) · [words.md](../../../Tools/words.md) · [terim arama](../../sozluk_ara.py) | Güncel adlar, çevirmen notları, tazim isimleri ve Ayin dizeleri. Kararlaştırılmış terimleri iki kaynakta da ara. Bir alıntıda tarihî kullanım varsa metni koru, açıklamada güncel terimi kullan. |
| [Kabiliyetler](../../../Imperium34.github.io/_data/kabiliyetler.yml) · [salahiyetler](../../../Imperium34.github.io/_data/salahiyetler.yml) · [wiki dökümleri](../../../Source/wikis/) | 22 Yol, Mertebeler ve salahiyetler için seçili girdiler. Mertebe ve Yol açılma sınırlarını, `kaynak` / `dogrulama` etiketlerini ve metin dışı malumatı koru. Wiki kaydını öncelikle kaynak bulmak için kullan. |
| [Karusel betiği](../generate_carousel.py) · [mevcut görseller](../backgrounds_slide1/) | Eski duyuru betiği arka planları dönüşümlü seçiyor, ardından duyuru slaydını ekliyor. Pilot sabit bir arka planla Playwright, kare boyutu, italik işleme ve krem-altın renkleri yeniden kullanıyor. |
| [Model çalıştırıcıları](../../motorlar.py) | Fikir keşfi ve özel HTML sahnesi mevcut Claude, Codex ve Antigravity oturumlarını kullanır. Fikir değerlendirmesi Markdown ve YAML üzerinden yürür. |

`--son-yayim` için kullanıcının canlı sitede teyit ettiği son kesintisiz bölüm kullanılır. Dosya tarihleri ve yerel site çıktısı keşif sırasında hangi bölümlere bakılacağına yardımcı olur. [Entegrasyon biçimi](../../../Imperium34.github.io/entegrasyon/BICIM.md)

## Fikir, karar, yapım

1. **Fikir oturumu.** `tanitim fikir` keşif istemini çalıştırır, dayanakları tek tek denetler ve `Reports/tanitim-fikirleri/<grup>/` altında geçerli YAML kayıtlarıyla `inceleme.md` hazırlar. Çit etiketleri veya önsöz/sonsöz metinleri tolere edilir; tek bir aday doğrulamadan geçmezse geçerli fikirler korunur, reddedilenler nedenleriyle `reddedilenler.yml` içine yazılır. Düzeltilmiş `cevap.md` veya `reddedilenler.yml`, `--yeniden-oku` ile model çağırmadan tekrar işlenebilir. `fikir`, `ilgi` ve `kaynaklar` asıl öneriyi taşır. Seri ve özel görsel akış isteğe bağlıdır. Düşük eforlu bir pasaj kendi edebî, mizahi veya kavramsal değeriyle önerilebilir. [Fikir istemi](../../../Tools/Prompts/lotm_tanitim_fikir.md)
2. **Kullanıcı kararı.** `tanitim incele` bekleyen ve değişiklik istenen kayıtları listeler. Karar satırına `değiştir`, `ret` veya `beklet` yazılabilir. Değişiklikleri düzenlenebilir YAML'a geçir. Kullanıcı `onayla` ile seçtiği YAML'ı, teyit ettiği son yayımı ve kaynak izlerini dondurur. Kabul sonrası içerik değişirse yeni kimlikle tekrar onay al. İlk onay ve render arşivde saklanır.
3. **Yapım oturumu.** `tanitim uret` seçilen `onay.json` kayıtlarını yeniden denetler. Hazır alıntı karuseli (`arka_plan`), Roselle günlük kalıbı (`sablon: roselle`, hem `karusel` hem `video`) ve Şiraze video kalıbı (`sablon: siraze`) model oturumu açmadan yerelde hazırlanır; uzun alıntılar okunaklı alt sınırın (30 px) altına düşmeden otomatik olarak ek slaytlara bölünür. Özel sahnelerde betik izole bir `yapim-<surum>/sahne/` çalışma klasörü açar ve [yapım istemi](../../../Tools/Prompts/lotm_tanitim_yapim.md) ile ajanın çok dosyalı HTML/CSS/JS, üretilmiş görsel, prosedürel animasyon, `ses.wav` ve isteğe bağlı `paylasim.json` dosyalarını doğrudan klasöre yazmasına izin verir. Elden hazırlanan sahneler `--sahne` ile verilebilir.
4. **Son inceleme.** Her sürüm paketinde `onizleme.html` (kadraj ve yatay eksen kılavuzu), `kapanis.html` (video ve karusel için ortak kapanış), `paylasim.md` (etkileşim çağrısız açıklama, kaynak künyesi ve erişilebilirlik betimlemeleri), `onay.json` ve `render.json` birlikte saklanır. Paylaşımı kullanıcı kendi zamanında yapar.

## Efor seçimi

YAML'de `arastirma_eforu` kaynak bulma ve yorumlama işini, `yapim_eforu` görsel ve işitsel üretimi tahmin eder. İkisi ayrı ayrı `dusuk`, `orta` veya `yuksek` olabilir. Mevcut kayıtlar bu alanlar olmadan da okunur. `fikir` komutunda her efor seçeneği tek kod, `karisik` veya `dusuk,orta` gibi virgüllü liste alır. Efor tahmini kaynak planlamaya yarar. [Tanımlar ve keşif adımları](../../../Tools/Prompts/lotm_tanitim_fikir.md)

**Roselle'in Günlükleri** için YAML'a `sablon: roselle` (`bicim: karusel` veya `bicim: video`, `arka_plan` olmadan) ve `kaynaklar` altında birebir günlük alıntılarını (`rol: gunluk`, varsayılan) gir; Klein'ın tepkisi varsa ayrı bir kaynak olarak `rol: tepki` (isteğe bağlı `kisi: KLEIN`) ekle. Kalıp önceki Roselle denemesinin parşömen-bordo defter ve gri sis kimliğini korur, videoda sayfa dönüşüyle uyumlu `ses.wav` üretir. Genel edebî pasajlar için `bicim: karusel` + `arka_plan` (ör. `backgrounds_slide1/1.png`), uygun videoda `sablon: siraze` ve `ekran` girdilerini kullan. Üçü de onaydan sonra `uret` ile model oturumu açmadan hazırlanır. [Roselle örneği](ornek/roselle-23-eylul.yml) · [Şiraze videosu](ornek/sirazesini-yitirmek.yml)

## Çalıştırma

Komutları `Scripts/` içinden çalıştır. Model oturumları mevcut `motorlar.py` ayarlarını kullanır. Python'da PyYAML ve Playwright, sistemde Chromium ve video için `libx264` destekli FFmpeg kullanılır. Görsel kimlik yerel Liberation yazıtipleriyle hazırlanır.

```bash
./calistir.sh tanitim fikir --sayi 5
./calistir.sh tanitim fikir --bolum 21 --dizi "Roselle'in Günlükleri" \
  --sayi 2 --arastirma-eforu dusuk --yapim-eforu dusuk
./calistir.sh tanitim fikir --terim 'Seyirci' --konu 'gözlem ve müdahale' \
  --yapim-eforu karisik --motor codex --model MODEL
./calistir.sh tanitim fikir --yeniden-oku PARTI_VEYA_REDDEDILENLER
./calistir.sh tanitim incele
./calistir.sh tanitim incele KIMLIK
./calistir.sh tanitim onayla KIMLIK DIGER_KIMLIK --son-yayim N
./calistir.sh tanitim uret KIMLIK DIGER_KIMLIK --surum v1 [--kadraj ortak|instagram|tiktok]
./calistir.sh tanitim ciktilar KIMLIK
./calistir.sh tanitim arsiv
```

Kapsam verilmezse fikir oturumu depoda serbestçe keşfeder. `--bolum` bölüm, aralık veya virgüllü liste alır. `--bolum`, `--terim` ve `--konu` tekrarlanabilir. `--motor` ve `--model` hem fikirde hem özel yapımda kullanılabilir. Var olan ayarları oturum bazında seçmek için `LOTM_MOTOR_TANITIM_FIKIR` ve `LOTM_MOTOR_TANITIM_YAPIM` kullanılabilir. `fikir --kuru` yalnız istemi kaydeder.

`incele`, `arsiv` ve `onayla` için gerekirse `--parti GRUP` kullan. `onayla` düzenlenebilir YAML yolunu da alır. `uret --kuru` seçilen onayları denetleyip hangi işin şablondan, hangisinin özel oturumdan hazırlanacağını gösterir. Tek özel sahne için `--sahne YOL`, toplu yapımda `--sahne KIMLIK=YOL` kullan. Özel oturumun istemi ve cevabı aynı onay klasörü altında kaydedilir.

Elle kaynak denetimi için `Scripts/` içinden alt aracı da kullanabilirsin.

```bash
python3 post_generator/tanitim/uret.py denetle fikir.yml --taslak
python3 post_generator/tanitim/uret.py denetle fikir.yml --son-yayim N
```

`--taslak` kaynakları ve gereken okuma sınırını denetler. `--son-yayim N` ayrıca kamuya açıklık için kullanıcının teyit ettiği sınırı ve yerel tarihleri denetler. Onay aynı yayım kontrolünden geçer. Varsayılan onay ve render arşivi `Scripts/Reports/tanitim/` altında git dışında tutulur.

`--yalniz-html` ile tarayıcı açmadan önizleme paketi hazırlanır. Render için boş bir sürüm adı seç. `--tarayici auto|chromium|firefox` ve `--chromium YOL` ile tarayıcı seçilebilir; Playwright bütün tarayıcı yollarında yalıtılmış geçici `XDG_*` klasörleri ve aynı `kadraj.js` ön denetimini uygular, video karelerini doğrudan FFmpeg borusuna akıtır. [Yerel yaratıcı denemeler](../../Reports/tanitim-ozel/README.md)

- YAML'ı elle düzenlerken çok satırlı alıntılar için `|-` kullanılabilir. Betik son Türkçe bölüm gövdesinde tekil tam eşleşme arar. İşaretler, boş satırlar ve en baştaki biçim korunur. `_…_` vurgusu karuselde italik görünür. Künyeyi veya iki bitişik olmayan parçayı aynı alıntıya katma.
- Sözlük dayanağı için tam `cince` anahtar, güncel `terim` ve `alan` verilir. Mertebe kaydı için Yol'un anahtarına `mertebe` numarası eklenir. Alanlar `aciklama`, `cevirmen_notu`, başlığı `ek_baslik` ile verilen `cevirmen_notu_ek` ve Mertebe `isim` alanıdır. Not eki üst notun ve kendisinin sınırını taşır.
- Kabiliyet Fihristi dayanağı için Çince anahtarı `fihrist`, güncel Yol adını `yol` ve numarayı `mertebe` olarak ver. İsteğe bağlı `kabiliyet` alanı o Mertebedeki adlandırılmış kabiliyeti seçer. Wiki tarifine bir bölüm dayanağı ekle. `words.md` ve diğer yardımcı okuma atıfları `ek_dayanaklar` içinde editoryal kontrol içindir.
- Özel `--sahne` klasöründe video için `video.html`, karusel için `slayt-01.html` gibi numaralı dosyalar kullan. Betik klasörü yerel varlıklarıyla sürüme kopyalar. Video `main[data-sure]` ile sahnenin süresini ve `window.kareyeGit(saniye)` ile kare durumunu verir. `?t=saniye` o kareyi gösterir ve oynatma denetimlerini gizler. Tek dosyalık sahnelerde `{{baslik}}`, `{{dizi}}` ve onaylı `ekran` alanları JS `${...}` şablon dizelerine dokunmadan metin olarak yerleştirilir (eski `${alan}` anahtarları da korunur). Mevcut alıntı karuseli `arka_plan` ve bölüm alıntılarıyla çalışır; uzun alıntıları 30–38 px okunaklı aralıkta sığdırıp gerekirse slaytlara böler ve 6 adımlı arka plan kırpım döngüsü uygular.
- Her sürüm ayrı dizine gider ve kaynaklar yeniden okunur. Kaynak metni ya da açılma koşulu değişirse karar tekrar değerlendirilir. Özel bir sahnede alıntının görünür hâli, iddiaların anlamı ve görsel spoilerlar son incelemenin parçası.

## Platform kadrajı ve kapanış

| Çıktı ve profil | Boyut | Güvenli alan (sol üstten piksel) | Üst / sağ / alt / sol payı | Optik merkez bandı (`--merkez-yan`) |
| --- | --- | --- | --- | --- |
| Dikey video (`ortak`) | 1080 × 1920 | x 120–840, y 280–1220 (720 × 940) | 280 / 240 / 700 / 120 | x 240–840 (eksen x 540) |
| Kare karusel (`ortak`) | 1080 × 1080 | x 156–840, y 120–800 (684 × 680) | 120 / 240 / 280 / 156 | x 240–840 (eksen x 540) |
| Kare karusel (`instagram`) | 1080 × 1080 | x 144–936, y 120–960 (792 × 840) | 120 / 144 / 120 / 144 | x 144–936 (eksen x 540) |
| Kare karusel (`tiktok`) | 1080 × 1080 | x 120–840, y 120–800 (720 × 680) | 120 / 240 / 280 / 120 | x 240–840 (eksen x 540) |

TikTok standart kılavuzunu biçime, açıklama uzunluğuna ve ek düğmelere göre değiştiriyor. Instagram Reels reklam kılavuzu üstte %14, altta %35 ve yanlarda %6 boşluk öneriyor. Ekim 2026'daki uygulama ölçümleri, organik içerikte de sağdaki işlem sütununu ve alttaki hesap, açıklama ve ses katmanını gösteriyor. Projenin dikey kadrajı, reklam kılavuzunun üst ve alt payını yukarı yuvarlıyor ve işlem sütunu için sağı genişletiyor. Açılmış açıklama ve yorum panelleri ile hesap ve cihaz bazında değişen görünümler elden inceleme gerektirir. [TikTok In-Feed kılavuzu](https://ads.tiktok.com/resources/help/article/tiktok-auction-in-feed-ads) · [Meta Reels kılavuzu](https://www.facebook.com/business/ads-guide/update/video/instagram-reels) · [Organik uygulama ölçümleri](https://postutils.com/guides/reels-safe-zone)

Kare karuselin yan payları Instagram profilindeki 3:4 orta kırpımını karşılar. Üst pay köşedeki slayt sayacına yer bırakır. Sağ ve alt sınır, ortalanmış kare TikTok Photo Mode önizlemesinde sağdaki araçların ve alttaki açıklamanın payını da bırakır. Uygulama kare görseli farklı kırparsa paylaşım önizlemesindeki gerçek konumu kontrol et. [Instagram profil kırpımı](https://www.kapwing.com/resources/instagrams-new-grid-layout-size-and-dimensions-2025/) · [TikTok Photo Mode örnekleri](https://www.kapwing.com/resources/how-to-post-photos-and-carousels-on-tiktok-with-photo-mode/)

- `main` tam boyutu doldurur. Başlıkları, alıntıları, yüz ve nesne gibi hikâyeyi taşıyan görselleri ve diyagram etiketlerini hareket boyunca güvenli alanın içinde tut. Kenarlara süs ve arka plan taşabilir. Ortak `kadraj.css` dosyası `--guvenli-ust`, `--guvenli-sag`, `--guvenli-alt`, `--guvenli-sol` ve gerçek yatay tuval eksenine simetrik `--merkez-yan` oranlarını verir. Simetrik kompozisyonlarda ve kapanış kartlarında `--merkez-yan` kullan.
- Metin kutularında `data-okunur`, önemli görsellerin dar sınırında `data-onemli`, dekoratif görsellerde `data-dekor` kullan. İşaretli görsel hareket ediyorsa işareti hareket eden öğeye koy. `canvas`, `img`, `svg` ve `video` öğelerini veya uygun üst öğelerini sınıflandır. Güvenli alan içindeki `overflow: hidden` maske kutularıyla yapılan giriş/açılma animasyonlarında yalnız görünür (kırpılmış) bölge denetlenir; `main` sınırındaki taşmalar yine hata verir. Render, video için kare yakalamadan önce bütün zaman adımlarında hızlı ön denetim çalıştırır.
- `onizleme.html` içindeki güvenli alan düğmesi yerel kılavuzu ve yatay orta ekseni gösterir. `?kare=1&t=8` gibi bir bağlantı belirli sahne ve saniyeyi açabilir. Render özgün sahne dosyalarını açar. Kılavuz bunlardan ayrı bir sayfadadır.
- Ortak `kapanis.html` hem videonun sonuna 4 saniyelik kapanış olarak hem de karusellerin sonuna bağımsız kapanış slaytı (`slayt-NN.png`) olarak eklenir. Başlık (`Esrarın Hükümdarı`) ve profil metni `--merkez-yan` ile gerçek yatay eksende ortalanır. Sahnenin `data-sure` değerine kapanışı katma. Özel sahneye isteğe bağlı `ses.wav` eklenebilir. Ses sahnenin son 0,35 saniyesinde susar ve kapanış boyunca sessiz kalır. Konuşmalı bir sahnede cümleyi solmadan önce bitir.

## Görüntü ve video araçları

| Yol | Seçim |
|---|---|
| **Playwright ve FFmpeg** | Pilotun mevcut yolu. Aynı tarayıcı HTML'i durağan kareye veya zaman verilmiş kare dizisine dönüştürür, FFmpeg yerelde H.264 (+ isteğe bağlı `ses.wav` için AAC) üretir. Tek kompozisyon ve yerel sözsüz ses tasarımı için yeterli. Çok katmanlı ses miksajı, çekim kesmeleri, ağır efektler ve büyük işlerin kalite denetimi başka bir motoru gerekçelendirebilir. [Playwright](https://playwright.dev/python/docs/screenshots) · [FFmpeg image2](https://ffmpeg.org/ffmpeg-formats.html#image2-1) |
| **HyperFrames** | HTML/CSS/JS, seek edilebilir zaman çizgisi, yerel MP4 ve düzenlenebilir alt kompozisyonlar mevcut yapıya uyuyor. Node 22.19+ ve FFmpeg ile yerel çalıştırma belgelenmiş. Apache 2.0 altyapısı, önizleme, kontrol ve zaman damgalı kare alma sunuyor. `hyperframes`, `hyperframes-cli` ve `hyperframes-registry` yapım oturumuna uygun. Katalogdan alınan blokları yerel kaynak olarak sakla. Kullanılan sürümü sabitle ve yerel renderı ayrı dene. [Proje](https://github.com/heygen-com/hyperframes) · [Yapım becerileri](https://hyperframes.heygen.com/guides/skills) · [Render](https://hyperframes.heygen.com/guides/rendering) |
| **GSAP ve tarayıcı animasyonu** | GSAP, etiketlenebilir ve durdurulup istenen saniyeye taşınabilir zaman çizelgesi sağlar. Kare yakalama ve kodlama ayrı bir render motorunda yapılır. Pilot sahnenin matematiği basit olduğundan doğrudan kare zamanı kullanıldı. Tekrar eden hareketler için GSAP veya Web Animations, aynı HTML içinde ortak bir sahne parçası olabilir. [GSAP seek](https://gsap.com/docs/v3/GSAP/Timeline/seek()/) · [WAAPI](https://developer.mozilla.org/en-US/docs/Web/API/Animation/currentTime) |
| **Remotion** | React bileşenleri, kare tabanlı animasyon, parametreli yapım, Studio ve resmî ajan becerileri olgun seçenekler. Kişisel kullanıma ücretsiz lisans var. React bileşenleri ve yoğun tekrar gerektiren işler arttığında yeniden değerlendir. [Parametreli render](https://www.remotion.dev/docs/parameterized-rendering) · [Beceriler](https://www.remotion.dev/docs/agents/skills) · [Lisans](https://www.remotion.dev/license) |
| **Motion Canvas / Revideo** | TypeScript ile vektör hareketi ve tarayıcı önizlemesi. Revideo ayrıca başsız render API'si sunuyor. Projenin görsel dili ayrı bir çizim altyapısı gerektirirse incelemeye değer. [Motion Canvas](https://motioncanvas.io/docs/) · [Revideo](https://github.com/midrender/revideo) |

Varsayılan üretim yolu yerel HTML/JS, Playwright ve FFmpeg. Kullanıcının seçtiği fikir doğrudan yapım oturumuna gider. HyperFrames karşılaştırması, ihtiyaç olduğunda bakılabilecek ayrı bir deney olarak duruyor. [Karşılaştırma komutu](../../Reports/tanitim-ozel/karsilastirma/normal.sh)

## Bilinen sınırlar

- **Yazılım render hızı:** Donanım hızlandırmasız Chromium (SwiftShader) 1080×1920 PNG karelerini yaklaşık 2,5–3 fps hızında yakalar; 30–40 saniyelik bir video birkaç dakika sürer.
- **Canvas içi denetim:** `kadraj.js` yalnızca DOM metinlerini, `data-okunur` taşmalarını ve `data-onemli` kutularını (ör. `<canvas>` dış sınırını) doğrular. Canvas 2D içine çizilen yazılar ve kontrast `onizleme.html` veya örnek karelerle gözle kontrol edilmelidir.
- **Maske kapsamı:** Kırpılmış öğe denetimi `<main>` içindeki `overflow: hidden|clip|scroll|auto` kapsayıcılarını destekler; serbest `clip-path` çokgenlerini hesaplamaz.
- **Karusel metin bölme:** Uzun alıntılar HTML üretiminde deterministik olarak 30–38 px aralığına göre bölünür, Chromium render sırasında yalnızca yazı boyutunu `[30, 38]` px içinde ince ayarlar (tarayıcı içinde dinamik yeniden sayfalama yapmaz).
- **Yapım yalıtımı:** Özel yapım `sahne/` dışındaki depo dosyalarını değiştirirse (`yedek/` ve `handoff/` dışındaki `Reports/` hariç) sonuç reddedilir. Claude ile yapım Claude Code korumalı alanını ister; Linux'ta `sudo apt-get install bubblewrap socat`. Yarım kalan yapım (işaretsiz `sahne/`) `sahne.yarim-<zaman>` olarak saklanır ve aynı sürümde yeniden üretilir.
- **Motor doğrulaması:** Canlı çok dosyalı özel yapım `antigravity` (`agy`) ile doğrulandı; `claude` ve `codex` çalışma klasörü izinleri şimdilik sahte CLI entegrasyon testleriyle doğrulandı.
