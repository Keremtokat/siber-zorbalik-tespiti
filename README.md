# Siber Zorbalık Tespit Sistemi

Türkçe sosyal medya mesajlarını analiz ederek saldırgan veya siber zorbalık niteliği taşıyabilecek ifadeleri işaretleyen masaüstü uygulaması. Sistem, otomatik yaptırım uygulamak yerine insan moderasyonunu destekleyen bir **ön filtre** olarak tasarlanmıştır.

![Analiz ekranı](docs/ekran-analiz.png)

## Özellikler

- Tek mesaj için anlık tahmin, olasılık göstergesi ve karar eşiği
- Doğrusal model katsayılarıyla **kelime düzeyinde açıklama** (kararı zorbalık/temiz yönünde etkileyen ifadeler)
- Üç modelin gerçek test sonuçlarını karşılaştıran performans sekmesi ve karmaşıklık matrisi
- **Canlı İzleme** (Windows): Chrome/Edge penceresindeki görünür yorumları kırmızı kutuyla işaretleyen ekran üstü katman — eklenti veya tarayıcı bağlantısı gerektirmez
- Tamamen çevrimdışı çalışır; mesajlar hiçbir yere gönderilmez ve saklanmaz
- Türkçe arayüz, örnek mesajlar ve `Ctrl+Enter` kısayolu

## Hızlı başlangıç

Python 3.10 veya üzeri gerekir. Tkinter, Windows ve macOS'taki resmî Python kurulumlarıyla birlikte gelir; Linux'ta `python3-tk` paketi kurulmalıdır. Canlı İzleme yalnızca Windows'ta çalışır; diğer özellikler tüm platformlarda kullanılabilir.

```bash
pip install -r requirements.txt
python app.py
```

Eğitilmiş model (`models/model.joblib`) repoda hazır olduğu için uygulama doğrudan açılır. Veri kümesi repoda tutulmaz; yeniden eğitim için aşağıdaki adımlar izlenir.

## Yeniden eğitim

```bash
python scripts/download_data.py
python -m src.train
```

`scripts/download_data.py`, OffensEval-TR 2020 derlemesini kaynak adresinden indirir. `src/train.py` ön işleme, TF-IDF, model eğitimi, eşik ayarı ve test değerlendirmesini uçtan uca çalıştırır; çıktı olarak `models/model.joblib` ve `models/metrics.json` üretir.

Testler:

```bash
python -m unittest discover -s tests -v
```

## Canlı İzleme

Uygulamanın **Canlı İzleme** sekmesi, Chrome/Edge penceresinde görünen yorumları Windows UI Automation ile okur ve modelin zorbalık sinyali verdiği yorumların üzerine kırmızı kutu ile `Siber zorbalık riski: %NN · incele` etiketi çizer. Tarayıcıya bağlanılmaz ve eklenti kurulmaz; yalnızca ekranda zaten görünen metin yerel olarak analiz edilir.

![Canlı izleme](docs/ekran-izleme.png)

Kullanım (Windows):

1. **İzleme Tarayıcısını Aç** — uygulama, ayrı bir profil (`%LOCALAPPDATA%\SiberZorbalik\izleme-profili`) ve erişilebilirlik açık şekilde Chrome/Edge açar. Açılan pencerede X veya Instagram'a giriş yapılır (oturum bu profile kaydedilir).
2. **Taramayı Başlat** — görünür yorumlar seçilen aralıkla (varsayılan 2 sn) taranır; işaretlenenler "Son Tespitler" listesine de düşer.
3. Listeden bir satıra çift tıklayarak mesajı Analiz sekmesinde ayrıntılı açabilirsiniz.

Ayrı profil ve parametre neden gerekli? Chromium 117'den itibaren erişilebilirlik ağacı yalnızca `--force-renderer-accessibility=complete` parametresiyle dolar (Chromium hata kaydı 40072866); normal açılmış bir tarayıcıda ağaç boş döner. Uygulama kendi penceresini bu ayarla açar ve mevcut tarayıcı oturumunuza dokunmaz.

Sınırlar:

- Yalnızca Windows ve Chromium tabanlı tarayıcılar (Chrome, Edge) desteklenir.
- İşaretleme yorum düzeyindedir; kelime düzeyinde vurgu için OCR gerekir.
- Kaydırılan sayfadaki yeni içerik bir sonraki taramada işaretlenir.
- Yanlış pozitifler olabilir; etiketler "incele" çağrısıdır, kesin hüküm değildir.

## Sonuçlar

Değerlendirme, OffensEval-TR 2020'nin **resmî test bölümünde** (3.528 tweet) yapılmıştır. Eğitim verisinin %15'i doğrulama kümesi olarak ayrılmış, test kümesi model seçiminde kullanılmamıştır.

| Model | Doğrulama makro-F1 | Test doğruluğu | OFF precision | OFF recall | OFF F1 | Makro F1 |
|---|---:|---:|---:|---:|---:|---:|
| Naive Bayes | 0.716 | 0.830 | 0.583 | 0.563 | **0.573** | **0.733** |
| **Lojistik Regresyon** | **0.735** | 0.828 | 0.582 | 0.536 | 0.558 | 0.726 |
| Destek Vektör Makinesi (SVM) | 0.733 | **0.832** | **0.597** | 0.531 | 0.562 | 0.729 |

Uygulamada kullanılan model **Lojistik Regresyon**'dur; seçim yalnızca doğrulama kümesi makro-F1 skoruna göre yapılmıştır. Test kümesinde en yüksek OFF F1 değerini Naive Bayes vermektedir, ancak test sonuçları seçim sürecine dahil edilmediği için bu fark model seçimini değiştirmez. Sınıf dengesizliği (~%19 OFF) nedeniyle doğruluk tek başına yeterli bir ölçüt değildir.

![Model performansı](docs/ekran-performans.png)

## Yöntem

1. **Ön işleme:** Türkçe `I/İ` kurallarına uygun küçük harfe çevirme, URL ve kullanıcı adlarının `url` / `@user` belirteçlerine dönüştürülmesi, noktalama ve fazla boşluk temizliği. `değil`, `yok` gibi olumsuzluk ifadeleri korunur.
2. **Özellik çıkarımı:** TF-IDF, unigram + bigram, `min_df=2`, `sublinear_tf=True`; 52.317 özellik.
3. **Modeller:** Multinomial Naive Bayes (α=0.3), Lojistik Regresyon (C=8, `class_weight="balanced"`), Doğrusal SVM (C=0.25, `class_weight="balanced"`).
4. **Eşik ayarı:** Doğrulama kümesinde makro-F1'i en yükselten karar eşiği seçilir. SVM karar puanları Platt ölçeklemesiyle olasılığa çevrilir.
5. **Açıklama:** `TF-IDF değeri × model katsayısı` çarpımıyla her belirtecin karar puanına katkısı hesaplanır.

Eğitimde 9 tekrarlı kayıt ayıklanmış, 31.747 tweet ile çalışılmıştır. Doğrulama kümesi 4.763 tweet içerir.

## Proje yapısı

```
app.py                  Tkinter masaüstü arayüzü
src/
  preprocessing.py      Türkçe metin ön işleme
  data.py               OffensEval-TR okuma
  train.py              Eğitim, eşik ayarı ve değerlendirme
  predict.py            Tek mesaj tahmini
  explain.py            Kelime katkılarının çıkarılması
  calibration.py        SVM karar puanı kalibrasyonu
  monitor.py            Canlı izleme: UIA ile tarayıcı penceresindeki metni okuma
  overlay.py            Şeffaf, tıklama geçirgen kutu katmanı
models/
  model.joblib          Eğitilmiş model ve vektörleştirici
  metrics.json          Tüm modellerin doğrulama/test metrikleri
scripts/download_data.py
tests/                  Birim, model duman ve izleme gruplama testleri
docs/                   Ekran görüntüleri ve teknik dokümantasyon
```

## Veri kümesi ve lisans

- **OffensEval-TR 2020** — Çöltekin, Ç. (2020). *A Corpus of Turkish Offensive Language on Social Media.* LREC 2020, s. 6174–6184.
- Kaynak: <https://coltekin.github.io/offensive-turkish/>
- Lisans: **CC-BY 2.0**. Veri kümesi telif ve boyut nedeniyle repoya dahil edilmemiştir; indirme betiği kullanılır.
- Proje kodu: MIT (bkz. `LICENSE`).

## Sınırlamalar ve etik

- `OFF` etiketi siber zorbalığın tüm alt türlerini kapsamaz; veri kümesi saldırgan dil odaklıdır.
- Argo, örtük hakaret, ironi, alay ve bağlam eksikliği hatalı tahminlere yol açabilir.
- Çıktı kesin bir hüküm değil, insan incelemesini destekleyen bir uyarıdır; otomatik yaptırım için kullanılmamalıdır.
- Uygulama eğitim verisi dışından kişisel bilgi toplamaz, mesajları kaydetmez ve dış servislere göndermez.
- Canlı İzleme tarayıcı oturumunu okumaz; yalnızca ekranda görünen metni işler ve bu metni diske yazmaz.
- Ekran görüntülerindeki örnek mesajlar yalnızca uygulamayı göstermek için yerel bir test sayfasında oluşturulmuştur.

## Bağlantılar

- GitHub: <https://github.com/Keremtokat/siber-zorbalik-tespiti>
- Veri kümesi: <https://coltekin.github.io/offensive-turkish/>
- Teknik dokümantasyon: [docs/teknik-dokumantasyon.md](docs/teknik-dokumantasyon.md) — kod yapısı, algoritmalar ve tasarım kararları
