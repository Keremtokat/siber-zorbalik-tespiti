# Teknik Dokümantasyon

Bu belge, sistemin kod yapısını, kullanılan algoritmaları ve tasarım kararlarını açıklar. Projeyi inceleyen bir okuyucunun (ör. ders değerlendirmesi sırasında) kodun hangi bölümünün ne iş yaptığını hızlıca bulabilmesi için hazırlanmıştır. Tüm sayısal değerler `models/metrics.json` ve koddaki gerçek yapılandırmalardan alınmıştır.

## 1. Genel bakış

Sistem üç katmandan oluşur:

1. **Eğitim hattı** (`src/train.py`): Veri okuma, ön işleme, TF-IDF, üç modelin eğitimi, eşik ayarı ve resmî test değerlendirmesi. Çıktı: `models/model.joblib`, `models/metrics.json`.
2. **Çıkarım katmanı** (`src/predict.py`, `src/explain.py`): Tek mesajı puanlar ve karara etki eden belirteçleri çıkarır.
3. **Arayüz** (`app.py`, `src/monitor.py`, `src/overlay.py`): Tkinter masaüstü uygulaması; mesaj analizi, performans görünümü ve canlı izleme.

| Dosya | Sorumluluk |
|---|---|
| `src/data.py` | OffensEval-TR TSV dosyalarını okur, `NOT/OFF` etiketlerini sayısallaştırır |
| `src/preprocessing.py` | Türkçe'ye uygun normalizasyon; token deseni |
| `src/train.py` | Hiperparametre araması, eşik ayarı, metrik üretimi, model kaydı |
| `src/calibration.py` | Doğrusal SVM karar puanı için Platt ölçekleme |
| `src/predict.py` | Yüklü modelle tek mesaj tahmini (`Prediction` veri sınıfı) |
| `src/explain.py` | Doğrusal model katsayılarından kelime katkısı |
| `src/monitor.py` | Tarayıcı penceresinden UI Automation ile metin okuma, gruplama, arka plan taraması |
| `src/overlay.py` | Şeffaf, tıklama geçirgen işaretleme katmanı |
| `app.py` | Tkinter arayüzü, sekmeler, olay döngüsü, kuyruk yönetimi |
| `scripts/download_data.py` | Veri kümesini kaynak adresinden indirir |
| `tests/` | Birim ve duman testleri (19 test) |

## 2. Veri kümesi ve bölümleme

- **Veri kümesi:** OffensEval-TR 2020 (Çöltekin, LREC 2020), CC-BY 2.0.
- Eğitim dosyası 31.756 kayıt içerir; **9 tekrarlı kayıt** ayıklanır, 31.747 kayıt kalır.
- Eğitim verisinin **%15'i** (4.763 kayıt) doğrulama kümesi olarak ayrılır; ayırma sınıf oranını koruyacak şekilde **stratified** yapılır, `random_state=42`.
- **Resmî test bölümü** (3.528 kayıt) yalnızca son değerlendirmede kullanılır; model seçimine ve eşik ayarına **dahil edilmez**.
- OFF oranı: eğitimde %19,31; testte %20,29. Dengesizlik nedeniyle ana ölçüt **makro-F1**'dir; doğruluk tek başına yeterli değildir.

Kod: `src/data.py` (`load_train`, `load_test`, `to_binary`), bölümleme `src/train.py:157`.

## 3. Ön işleme (`src/preprocessing.py`)

`normalize()` sırasıyla şunları uygular:

1. Türkçe küçük harfe çevirme: `I → ı`, `İ → i`, ardından `.lower()`. Bu, Python'un varsayılan `lower()` davranışının Türkçe'de bozduğu eşleşmeleri düzeltir (`Ispanak` → `ıspanak`).
2. URL'ler → `url` belirteci, kullanıcı adları → `@user`, hashtag'ler `#` işareti atılarak kelimeye dönüştürülür.
3. Noktalama ve semboller boşluğa çevrilir, çoklu boşluklar tekleştirilir.
4. **Stopword (dolgu sözcüğü) atılmaz.** Böylece `değil`, `yok`, `hiç` gibi olumsuzluk ifadeleri korunur; olumsuzluğun anlamı tersine çevirdiği cümlelerde bilgi kaybı önlenir.

`TOKEN_PATTERN = r"(?u)@user|\b\w+\b"` deseni, `@user` belirtecini ve tek karakterli sözcükleri (ör. "a") vektörleştiriciye taşır. `TfidfVectorizer` `lowercase=False` ile çalışır çünkü küçültme zaten Türkçe kurallarla yapılmıştır.

## 4. Özellik çıkarımı: TF-IDF

`src/train.py:48` içindeki yapılandırma:

| Parametre | Değer |
|---|---|
| `ngram_range` | `(1, 2)` — unigram + bigram |
| `min_df` | 2 (tek geçen belirteçler atılır) |
| `max_features` | 150.000 |
| `sublinear_tf` | `True` — `1 + log(tf)` ölçekleme |
| `dtype` | `float32` |
| Sözlük boyutu | **52.317** |

Bigram'ler "hiç bir", "ne kadar" gibi kalıpları yakalar. `sublinear_tf`, çok tekrarlanan belirteçlerin ağırlığını doğrusal büyümekten çıkarır. TF-IDF ağırlığı klasik tanımla hesaplanır: `tf(t,d) · idf(t)`, `idf(t) = log((1+n)/(1+df(t)))+1`, ardından L2 normalizasyonu (scikit-learn varsayılanı).

## 5. Modeller ve hiperparametreler

Üç model de aynı TF-IDF matrisi üzerinde çalışır (`src/train.py:58-84`):

| Model | Hiperparametre ızgarası | Seçilen | Ek ayarlar |
|---|---|---|---|
| Multinomial Naive Bayes | α ∈ {0.1, 0.3, 0.5, 1.0} | **α = 0.3** | — |
| Lojistik Regresyon | C ∈ {0.5, 1, 2, 4, 8} | **C = 8** | `class_weight="balanced"`, `solver="liblinear"`, `max_iter=2000` |
| Doğrusal SVM | C ∈ {0.1, 0.25, 0.5, 1} | **C = 0.25** | `class_weight="balanced"`, `dual="auto"`, `max_iter=5000` |

`class_weight="balanced"` azınlık sınıfın (OFF) kaybını sınıf frekansıyla ters orantılı ağırlıklandırır. Naive Bayes'te `predict_proba` doğrudan olasılık verir; SVM yalnızca karar puanı verdiği için kalibrasyon gerekir (Bölüm 7).

## 6. Model seçimi, eşik ayarı ve değerlendirme

Akış (`src/train.py` `main()`):

1. Eğitim verisi eğitim/doğrulama olarak ayrılır; TF-IDF **yalnızca eğitim parçasında** fit edilir.
2. Her model ailesi için ızgaradaki her parametre denenir, doğrulama kümesinde **makro-F1** hesaplanır; ailenin en iyi parametresi saklanır.
3. Her aile için **karar eşiği** doğrulama kümesinde aranır: `np.linspace(0.05, 0.95, 181)` (adım 0.005). Amaç yine makro-F1'i en yükseltmektir (`tune_threshold`).
4. Aileler arası seçim **yalnızca doğrulama makro-F1**'ine göre yapılır → Lojistik Regresyon (0.7347).
5. Seçilen hiperparametrelerle üç model **tüm eğitim verisiyle** yeniden eğitilir; test kümesi bir kez değerlendirilir.
6. Sonuçlar `metrics.json`'a, seçilen model `model.joblib`'e yazılır.

Eşik değerleri (doğrulamada seçilen): NB 0,20 · LR 0,53 · SVM 0,33. Uygulama seçilen modelin eşiğini kullanır.

### Sonuçlar (resmî test kümesi, 3.528 tweet)

| Model | Doğrulama makro-F1 | Test doğruluğu | OFF precision | OFF recall | OFF F1 | Makro F1 |
|---|---:|---:|---:|---:|---:|---:|
| Naive Bayes | 0,7161 | 0,8296 | 0,5832 | 0,5628 | **0,5729** | **0,7332** |
| Lojistik Regresyon | **0,7347** | 0,8277 | 0,5818 | 0,5363 | 0,5581 | 0,7255 |
| Doğrusal SVM | 0,7328 | **0,8319** | **0,5965** | 0,5307 | 0,5617 | 0,7289 |

Seçilen Lojistik Regresyon'un test karmaşıklık matrisi: TN 2.536 · FP 276 · FN 332 · TP 384.

**Dürüstlük notu:** Test kümesinde en yüksek OFF F1'i Naive Bayes verir. Ancak test sonuçları seçim sürecine hiçbir aşamada dahil edilmediği için bu fark model seçimini değiştirmez; bu bilinçli bir tercihtir ve raporlanır.

## 7. Olasılık kalibrasyonu (`src/calibration.py`)

Doğrusal SVM `decision_function` ile sınırsız karar puanı üretir. Bu puanı olasılığa çevirmek için **Platt ölçekleme** kullanılır: tek özellikli (`score`) lojistik regresyon modeli doğrulama puanları üzerinde eğitilir, `sigmoid(w·score + b)` dönüşümü uygulanır. Kalibratör doğrulama kümesinde fit edilir; test ve uygulama çıkarımında aynı dönüşüm kullanılır. Lojistik Regresyon ve Naive Bayes `predict_proba` verdiği için ayrıca kalibrasyon gerekmez.

## 8. Açıklanabilirlik (`src/explain.py`)

Her belirtecin karar puanına katkısı doğrudan çarpımla hesaplanır:

```
katkı(t) = TF-IDF değeri(t, mesaj) × model ağırlığı(t)
```

- Lojistik Regresyon / SVM için model ağırlığı `coef_` değerleridir.
- Naive Bayes için `log P(t|OFF) − log P(t|NOT)` kullanılır.
- Katkılar belirteç bazında toplanır (bigram tekrarı varsa birikir), büyükten küçüğe sıralanır.
- Pozitif katkı zorbalık yönü, negatif katkı temiz yön olarak gösterilir; arayüzde en etkili 6 belirteç "hap" biçiminde listelenir.

Lineer modellerde bu çarpım, mesajın karar puanına yapılan **tam katkıyı** verir (yaklaşık değil). Bu yüzden SHAP gibi yaklaşık yöntemlere gerek kalmamıştır.

## 9. Uygulama mimarisi (`app.py`)

- **Tkinter** tek pencereli uygulama; üç sekme: **Analiz**, **Canlı İzleme**, **Model Performansı**.
- Model ve metrikler açılışta **bir kez** yüklenir (`load_bundle`, `metrics.json`); her analizde yalnızca çıkarım yapılır.
- `predict()` → `Prediction` veri sınıfı: etiket, olasılık, eşik, model adı, temiz metin, iki katkı listesi.
- Gösterge (gauge) bir `Canvas` yayıyla çizilir: `start=180`, `extent=−180×olasılık`; merkezde yüzde metni.
- Eşiğe ±0,08 yakın sonuçlarda "insan incelemesi önerilir" uyarısı eklenir.
- `Ctrl+Enter` analiz kısayolu; kısa durum çubuğunda seçilen model ve test makro-F1'i gösterilir.
- Uygulama DPI-farkında başlatılır (`SetProcessDpiAwareness(1)`); Win32 ve Tk koordinatları fiziksel pikselde aynı uzaydadır. Bu, ekran üstü katmanın tarayıcı penceresiyle hizalanması için gereklidir.

## 10. Canlı izleme alt sistemi

### 10.1 Tarayıcı açılışı (`monitor.launch_browser`)

- Chrome/Edge ikilisi sırayla aranır; bulunan tarayıcı **ayrı bir profil** ile açılır: `%LOCALAPPDATA%\SiberZorbalik\izleme-profili`.
- Bayraklar: `--force-renderer-accessibility=complete`, `--user-data-dir=...`, `--no-first-run`, `--no-default-browser-check`, `--new-window`.
- **Neden ayrı profil ve bayrak?** Chromium 117'den itibaren erişilebilirlik ağacı, tarayıcı bu bayrakla başlatılmadıkça boş döner (Chromium hata kaydı 40072866). Çalışmakta olan bir tarayıcı sürecine bayrak sonradan eklenemez; ayrı `user-data-dir` yeni bir süreç başlatılmasını garanti eder ve kullanıcının normal tarayıcı oturumuna dokunulmaz.

### 10.2 Metin okuma (UI Automation)

- Üst düzey pencere: sınıfı `Chrome_WidgetWin_1`, görünür ve sahipli olmayan pencereler.
- Pencere içinde derinlik 25'e kadar `Chrome_RenderWidgetHostHWND` sınıflı `Pane` aranır; altındaki `Document` erişilebilirlik ağacı `WalkControl` ile derinlik 40'a kadar gezilir.
- Yalnızca `TextControl` türündeki, ekran dışında olmayan ve boş olmayan metinler toplanır; her metnin `BoundingRectangle` sınır kutusu saklanır.
- Kaynak tüketimi sınırlıdır: en fazla 6.000 düğüm ve 2,0 saniye (`MAX_NODES`, `MAX_SECONDS`).
- UIA çağrıları iş parçacığı başına COM başlatma gerektirir; tarama işçisi `auto.UIAutomationInitializerInThread()` içinde çalışır.

### 10.3 Gruplama algoritması (`group_blocks`)

Erişilebilirlik ağacı metni rastgele parçalar hâlinde verir; önce satırlar, sonra paragraflar birleştirilir:

1. Parçalar `(top, left)` sırasına dizilir.
2. **Aynı satır:** dikey kesişim, iki kutunun küçük yüksekliğinin %50'sinden büyükse parçalar aynı satıra eklenir.
3. **Aynı paragraf (sarma):** satır kutusu ile öncekinin arası `−1 ≤ boşluk ≤ 3 px`, yatay örtüşme oranı `> 0,5` ve sol kenarlar arası fark `≤ 30 px` ise birleştirilir.
4. Birleşik kutu tüm parçaların sınırlarının birleşimidir (`_union`); metin boşluklarla birleştirilip sıkıştırılır.

Dar aralık kuralı, kullanıcı adı/başlık satırlarının gövde metnine karışmasını engeller. Bu davranış 5 birim testiyle sabitlenmiştir.

### 10.4 Aday süzgeci (`is_candidate`)

Aşağıdakiler analiz edilmez: 10 karakterden kısa metinler, 2 kelimeden az metinler, tek başına kullanıcı adı (`@kisi`), sayaç/zaman etiketleri ("12 beğeni", "3 sa"), ve "Burak A. @burak_a" gibi **ad + kullanıcı adı satırları** (tüm ad belirteçleri büyük harfle başlıyorsa). Son kural, modelin isim benzeri kısa satırları yanlış işaretlemesini önler.

### 10.5 Arka plan taraması (`MonitorWorker`)

- `threading.Thread` (daemon); arayüzü kilitlememek için tarama ayrı iş parçacığında yapılır.
- Her turda: pencere kapanmışsa `lost`, simge durumundaysa `minimized` olayı yayınlanır (katman gizlenir).
- Aksi hâlde görünür metinler çıkarılır, aday süzgecinden geçirilir, modelle puanlanır; eşiği aşanlar `rect` ve ilk 3 etkili belirteçle birlikte raporlanır (en fazla 12 tespit).
- **Tahmin önbelleği:** aynı metin tekrar puanlanmaz (`cache`), sayfa yenilenmediği sürece model maliyeti sabittir.
- Sonuçlar `queue.Queue` üzerinden arayüze bırakılır; arayüz 120 ms'de bir kuyruğu boşaltır (`_poll_monitor_queue`). Tkinter tek iş parçacıklı olduğundan işçi doğrudan widget güncellemez.

### 10.6 Ekran üstü katman (`OverlayWindow`)

- `Toplevel`, `overrideredirect(True)`, `-topmost`, `-transparentcolor "#010203"`; arka plan anahtar rengi tamamen saydam yapılır.
- Win32 genişletilmiş stiller: `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`. `WS_EX_TRANSPARENT` tıklamaların tarayıcıya geçmesini, `NOACTIVATE` katmanın odak çalmamasını, `TOOLWINDOW` görev çubuğunda görünmemesini sağlar.
- `SetWindowLong` Tk'nin renk anahtarını sıfırlayabildiği için `SetLayeredWindowAttributes(hwnd, 0x00030201, 0, LWA_COLORKEY)` yeniden uygulanır (`#010203` → COLORREF BBGGRR).
- Katman, tarayıcı penceresinin `GetWindowRect` dikdörtgenine oturtulur; her tespit kutusu ±6 px genişletilerek çizilir, üstüne risk yüzdesi etiketi konur.
- Pencere taşınırsa geometri bir sonraki taramada güncellenir; simge durumunda gizlenir.

### 10.7 Gizlilik

Tüm analiz yereldir. Uygulama ağ isteği yapmaz; yalnızca `scripts/download_data.py` (eğitim öncesi, elle çalıştırılır) interneti kullanır. Mesajlar diske yazılmaz; önbellek ve tespit listesi yalnızca bellekte tutulur.

## 11. Testler (`tests/`)

`python -m unittest discover -s tests` → 19 test:

- `test_preprocessing.py` (6): Türkçe küçültme, URL/@user belirteçleri, noktalama/boşluk, olumsuzluk koruma, hashtag, boş girdi.
- `test_model.py` (3): saldırgan, temiz ve boş mesajda uçtan uca tahmin duman testleri (gerçek model dosyasıyla).
- `test_monitor.py` (10): satır birleştirme, sarma satırı birleşimi, ayrı gönderilerin ayrı kalması, kullanıcı adı satırının gövdeye karışmaması, bitişik olmayan sütunlar; aday süzgecinde meta/zaman/tek kelime/ad satırı reddi ve bahisli cümle kabulü.

Gruplama ve süzgeç kuralları saf fonksiyonlar olarak yazıldığından işletim sistemi ve tarayıcı olmadan test edilebilir.

## 12. Muhtemel sorular ve kısa cevaplar

**Neden derin öğrenme (BERT vb.) değil?**
Veri kümesi görece küçük, sınıf dengesiz ve hedef yorumlanabilirlik. TF-IDF + lineer model hızlı eğitilir, CPU'da çalışır, katsayıları doğrudan kelime katkısına çevrilebilir ve bu veri kümesinde makul bir temel çizgi (test makro-F1 ≈ 0,73) verir. Derin modeller bu projede karşılaştırma kapsamına alınmadı.

**Test kümesi neden sadece bir kez kullanıldı?**
Test sonucuna bakıp model/eşik seçmek, test kümesini dolaylı olarak eğitime katar (veri sızıntısı) ve raporlanan skoru iyimserleştirir. Bu yüzden seçim yalnızca doğrulama kümesinde yapıldı; test skorları olduğu gibi raporlandı.

**Karar eşiği neden 0,5 değil?**
Sınıf dengesizliğinde 0,5 keyfîdir. Eşik, doğrulama kümesinde makro-F1'i en yükseltecek biçimde 0,005 adımlarla arandı; Lojistik Regresyon için 0,53 seçildi. Eşik uygulamada gösterilir.

**SVM için kalibrasyon neden gerekli?**
`LinearSVC` olasılık değil, işaretsiz karar puanı üretir. Platt ölçekleme (tek özellikli lojistik regresyon) bu puanı [0,1] aralığına taşır; eşik ve arayüz yüzdeleri anlamlı olur.

**Açıklama neden SHAP değil?**
Lineer modelde katkı `TF-IDF × katsayı` çarpımıyla tam olarak hesaplanır; SHAP lineer modeller için de aynı değere yakınsar ancak ek bağımlılık ve yaklaşıklık getirir.

**Canlı izleme sosyal medya API'si mi kullanıyor?**
Hayır. Tarayıcıya bağlanılmaz, ağ isteği yapılmaz. Windows UI Automation, ekranda zaten görünen metni okur; kutu ve etiket ayrı bir şeffaf pencereye çizilir.

**Neden kutular kelime yerine yorum düzeyinde?**
UIA metni cümle/paragraf düzeyinde sınır kutusuyla verir; kelime koordinatları yoktur. Kelime vurgusu OCR gerektirir ve bu projenin kapsamı dışındadır. Kelime düzeyi bilgi "Etkili ifadeler" sütununda ve Analiz sekmesinde sunulur.

**Yanlış pozitifler nasıl sınırlandı?**
`class_weight="balanced"`, doğrulamada ayarlanan eşik, aday süzgeci (meta/isim satırlarını atma) ve "incele" dili. Sistem hüküm vermez; otomatik yaptırım üretmez.

**Neden olumsuzluk sözcükleri atılmıyor?**
"Bu iyi değil" ile "Bu iyi" arasındaki farkı korumak için stopword temizliği yapılmadı; TF-IDF `min_df=2` ile nadir gürültüyü zaten azaltır.

## 13. Sınırlamalar

- `OFF` etiketi saldırgan dil odaklıdır; siber zorbalığın tüm alt türlerini kapsamaz.
- Argo, örtük hakaret, ironi ve bağlam eksikliği hatalı tahmin üretir; OFF recall testte ≈ 0,54'tür (saldırgan mesajların yaklaşık yarısı kaçar).
- Canlı izleme yalnızca Windows + Chromium tabanlı tarayıcıda çalışır ve yalnızca görünür içeriği analiz eder.
- Yanlış pozitifler olabilir; çıktı insan incelemesini destekleyen bir uyarıdır.
