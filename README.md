# Adaptif trafik sinyal kontrolü

Houston Midtown’da Travis Street üzerindeki McGowen, Webster ve Gray kavşaklarını izler. [Sekiz sayfalık rapor](docs/YazLab-Rapor.pdf) ve [yöntem](docs/RAPOR.md) ile birlikte [18 canlı deney](docs/canli/deneyler.csv), [sabit ve adaptif karşılaştırma](docs/canli/karsilastirma.csv) ve [kontrol kayıtları](docs/canli/kararlar.csv) bulunur. Ön çalışmadaki 27 koşu ayrı tutulur.

Canlı deneylerde ana yol yoğunluğunda bekleme %54,47, yan yol yoğunluğunda %8,81 azaldı. Normal akışta değişmedi. 489.220 şerit ölçümünde eksik veya tekrar bulunmadı. 42 uygulamanın ortalama gecikmesi 6,52 saniyedir.

![Canlı deneylerde ortalama bekleme](docs/canli/bekleme.svg)

## Windows üzerinde hızlı gösterim

Docker Desktop açıkken proje kökündeki DENEY_8.cmd dosyasını bir kez çalıştırın. Bu seçenek tek başına yeterlidir. Aynı anda başka bir simülasyon başlatmayın. Komut, mevcut .env dosyasını korur. Dosya yoksa örnek ayarları kopyalar. Örnek parolalar yalnız yerel gösterim içindir. Daha önce aynı isimli Docker projesini kullandıysanız mevcut veritabanı ve Grafana parolalarını koruyun.

Bu deney ana yol yoğunluğu, adaptif koridor ve 101 tohumunu kullanır. İlk indirme ve ağın boşalma süresi dışında en az 20 dakika gerekir. Terminalde koşu kimliğini gördükten sonra [Grafana](http://localhost:3000) üzerinden ilgili koşuyu seçin. İlk pencere için 90 simülasyon saniyesi geçmelidir. Yeni koşu listede görünmüyorsa sayfayı yenileyin. Terminal son özeti beklerken sessiz kalabilir.

Başarı denetimi için terminalde “Kontrol tamamlandı” ve “Deney ve analiz tamamlandı.” satırlarını arayın. İlgili denetim klasöründeki ozet.csv içinde eksik ve tekrar sıfır, kapsama_yuzde 100 olmalıdır. Uygulanan karar sayısını ve kararlar.jsonl kayıtlarını da inceleyin. Sadece pencerenin açılmış olması deneyin doğrulandığı anlamına gelmez.

## Başlatma

Docker Desktop (Linux konteynerleri) ve deney komutları için Python 3.10+ gerekir. Repo kökünde PowerShell açın. Aynı proje için elle açılmış Spark ve karar süreçlerini önce kapatın. Mevcut .env dosyasını koruyun.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up --build
```

İlk çalıştırmada imaj ve Spark bağımlılıkları indirilir. Bu komut varsayılan simülasyonu da başlatır. Grafana http://localhost:3000 üzerinden açılır. Kullanıcı ve parola .env içinde tanımlıdır. Simülasyon Seçimi bölümünde run_id seçin. İlk 90 simülasyon saniyesi dolmadan metrik oluşmaz. Uygulanan komut bulunmadığında karar geçmişi boş kalabilir.

## Tek tek deneyler

Varsayılan simülasyon yerine deney çalıştıracaksanız yukarıdaki son komutu atlayın. Hazır imajı üretin ve servisleri başlatın.

```powershell
docker compose build sumo-bridge decision-service
docker compose up -d --wait --wait-timeout 600 spark-processor decision-service grafana
python experiments/deney_calistir.py --liste
python experiments/deney_calistir.py 7
python experiments/deney_calistir.py 8
```

İlk altı numara normal, sonraki altı ana yol yoğunluğu, son altı yan yol yoğunluğudur. Her senaryoda sırasıyla 101, 102, 103 tohumları kullanılır. Tek numara sabit, çift numara adaptiftir. Komutları sırayla çalıştırın. --test yalnız 30 saniyelik SUMO kontrolüdür. Tam deneyler hız 1 ile çalışır ve ağ boşalınca sonlanır. Kafka kayıtları, Spark sayaçları ve ClickHouse pencereleri doğrulanmadan sonuç eklenmez. Her deneyde experiments/results/denetim_<run_id>/ozet.csv oluşur. İşlenmiş kayıt hızı toplam kayıt / etkin mikro parti süresidir. Üç kavşakta uygulanan kararların ortalama ve en uzun uçtan uca gecikmesi kaydedilir. Karar yoksa gecikme boş bırakılır.

18 koşudan sonra `python experiments/karsilastir.py --canli` komutu sonuçları experiments/results altında karşılaştırır. Bir koşul tekrarlanmışsa fazla denetim klasörünü başka dizinde arşivleyin. Test sonuçlarını resmi karşılaştırmaya eklemeyin.

## Ayarlar ve testler

.env içinde DECISION_STRATEGY=corridor varsayılandır. Bağımsız yöntem için local yazın. MAX_LATE_WINDOWS varsayılanı 6 kaymadır. TLS_IDS akış yönünde ve tekrarsız olmalıdır. Ayar değişince deneyler arasında `docker compose up -d --wait decision-service` çalıştırın. Önceki koşunun ortasında değiştirmeyin. Katmanları durdurmak için `docker compose stop` kullanın.

```powershell
python -m unittest discover -s services/decision-service -p "test*.py"
docker compose run --rm --no-deps sumo-bridge python -m pytest -q
```

Yerel pilot için SUMO 1.29.0 ve Python TraCI gerekir. SUMO bin dizini PATH içinde ve SUMO tools dizini PYTHONPATH içinde olmalıdır. `python experiments/pilot.py` deneyleri yeniden çalıştırır ve JSON satırlarını ekrana basar. `--teleport-kapali` yalnız yan yol 102 duyarlılık deneyini tekrarlar. `python experiments/karsilastir.py` repodaki docs/pilot.jsonl dosyasından çevrimdışı karşılaştırmayı üretir.

## Senaryolar

| Senaryo | Ne oluyor | Test ettiği plan |
|---|---|---|
| `normal` | 20 dk orta yoğunluk | sistem gereksiz yere müdahale etmemeli |
| `surge` | 300-900 sn Travis'e +3600 araç/sa | `travis_yogun` |
| `yan_yogunluk` | 300-900 sn McGowen/Webster/Gray'den ek araç | `yan_yogun` |

Her senaryo aynı taban talebi (`normal/normal.rou.xml`) yükler, üstüne kendi ek akışını koyar.
Araç gelişleri Poisson (`exp()`), seed değişince trafik gerçekten değişir.

## Yol ağı
- Konum: Houston (Midtown), Travis Street — McGowen, Webster ve Gray kavşakları
- Kaynak: OpenStreetMap (`sumo/network/osm_bbox.osm.xml.gz`)
- Ağı yeniden üretmek için (SUMO kurulu olmalı):

      netconvert -c sumo/network/netconvert.netccfg
