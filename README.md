# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

Houston Midtown'da, Travis Street üzerindeki üç bağlantılı kavşağı (McGowen, Webster, Gray) canlı izleyen ve yoğunluk arttığında ışık planını kendiliğinden değiştiren bir prototip. Trafik SUMO'da akar, ölçümler Kafka ve Spark üzerinden işlenir, karar tekrar SUMO'ya döner.

**Sonuç:** Ana yol yoğunluğunda araç başına ortalama bekleme 46,88 saniyeden 21,35 saniyeye indi (%54,5 azalma). Normal trafikte sistem hiç müdahale etmedi.

Ayrıntılı anlatım: [Rapor (PDF)](docs/YazLab-Rapor.pdf)

## İçindekiler

1. [Problem ve fikir](#1-problem-ve-fikir)
2. [Mimari](#2-mimari)
3. [Karar mekanizması](#3-karar-mekanizması)
4. [Kurulum ve çalıştırma](#4-kurulum-ve-çalıştırma)
5. [Dashboard](#5-dashboard)
6. [Senaryolar ve deneyler](#6-senaryolar-ve-deneyler)
7. [Sonuçlar](#7-sonuçlar)
8. [Testler](#8-testler)
9. [Sorun giderme](#9-sorun-giderme)
10. [Klasör yapısı](#10-klasör-yapısı)
11. [Sınırlar](#11-sınırlar)
12. [Kaynaklar](#12-kaynaklar)

---

## 1. Problem ve fikir

Sabit zamanlı bir ışık, yoldaki araç sayısından habersizdir. Ana yol dolduğunda da boşken de aynı süre yeşil yanar.

Kavşaklar birbirine yakın olduğunda bir sorun daha çıkar. Webster ile Gray arası yaklaşık 80 metredir. Webster'ın yeşilini uzatmak tek başına yetmez: bırakılan araçlar bir sonraki ışıkta birikir ve kuyruk geriye taşabilir.

Bu yüzden sistem iki şey yapar:

- Her kavşağın doluluğunu sürekli ölçer ve yoğunluk **kalıcıysa** uygun ışık planına geçer.
- Ana yol yoğunluğunda kavşakları **koridor olarak birlikte** değerlendirir. Yoğunluğun başladığı kavşak ve akış yönünde ondan sonra gelenler birlikte plan değiştirir.

Makine öğrenmesi kullanılmaz. Kararlar ölçülebilir eşiklere dayanır, bu yüzden her kararın nedeni kayıtlardan görülebilir.

![SUMO'da ana yol yoğunluğu](docs/gorseller/sumo-webster-gray.png)

*SUMO'da ana yol yoğunluğu, yaklaşık 600. saniye. Altta Webster, üstte Gray kavşağı. Bu görüntü sabit planla alındı.*

## 2. Mimari

```mermaid
flowchart TD
    SUMO["SUMO<br/>simülasyon"]
    BRIDGE["sumo-bridge<br/>Python + TraCI"]
    SPARK["spark-processor<br/>pencere analizi"]
    KARAR["decision-service<br/>eşik kuralları"]

    subgraph IZLEME["İzleme"]
        CH[("ClickHouse")] --> GRAFANA["Grafana"]
    end

    SUMO -->|"şerit ölçümü"| BRIDGE
    BRIDGE -->|"traffic.raw"| SPARK
    SPARK -->|"traffic.metrics"| KARAR
    KARAR -->|"traffic.control"| BRIDGE
    BRIDGE -->|"plan değişimi"| SUMO
    SPARK -->|"traffic.metrics"| CH
    BRIDGE -->|"traffic.applied"| CH
```

`traffic.` ile başlayan oklar Kafka topic'leridir. SUMO'dan çıkıp bridge, Spark ve karar servisinden geçerek SUMO'ya dönen yol kapalı kontrol döngüsüdür. ClickHouse ve Grafana bu döngünün dışındadır, sadece izleme içindir.

| Servis | Görevi | Dışarı açılan adres |
|---|---|---|
| `kafka`, `kafka-init` | Mesaj taşıma, topic'lerin oluşturulması | `localhost:9094` |
| `sumo-bridge` | SUMO'yu çalıştırır, her saniye şerit ölçümü yayınlar, gelen kararı uygular | yok |
| `spark-processor` | 90 saniyelik pencerelerde doluluk, kuyruk, hız ve bekleme hesaplar | yok |
| `decision-service` | Pencerelere bakıp hangi planın çalışacağına karar verir | yok |
| `clickhouse`, `clickhouse-init` | Pencere metriklerini ve uygulanan kararları saklar | `localhost:8123` |
| `grafana` | Canlı dashboard | `localhost:3000` |

Adresi "yok" olan servislere tarayıcıdan bağlanılmaz, sadece Kafka üzerinden konuşurlar.

| Topic | Yazan → okuyan | İçerik |
|---|---|---|
| `traffic.raw` | bridge → Spark | Şerit başına saniyelik ölçüm |
| `traffic.metrics` | Spark → karar servisi, ClickHouse | Kavşak ve kol başına pencere metrikleri |
| `traffic.control` | karar servisi → bridge | "Bu ışığı bu plana geçir" |
| `traffic.applied` | bridge → ClickHouse | Kararın ne zaman ve nasıl uygulandığı |

### Neden böyle tasarlandı?

| Karar | Neden |
|---|---|
| Servisler birbirini çağırmaz, Kafka üzerinden konuşur | Bir servis değişince diğerleri etkilenmez. Karar kuralı Spark'a dokunmadan değiştirilebilir. |
| Spark sadece ölçer, karar vermez | Analiz ve kontrol ayrı katmanlardır, ayrı test edilir. |
| Yoğunluk ölçüsü araç sayısı değil **doluluk** (şeridin araçla kaplı oranı) | Tek şeritli yan yol ile dört şeritli Travis aynı ölçekte karşılaştırılabilir. |
| Pencere 90 saniye | Işık döngüsü de 90 saniyedir. Daha kısa pencere trafiği değil, ışığın o an kırmızı mı yeşil mi olduğunu ölçer. |
| Kafka mesaj anahtarı kavşak numarası | Aynı kavşağın mesajları aynı bölüme düşer, sıraları bozulmaz. |

## 3. Karar mekanizması

Doluluk her kol için üç düzeye ayrılır: %12'nin altı düşük, %24'ün üstü yüksek, arası orta.

```mermaid
stateDiagram-v2
    direction LR
    state "Yan yol yoğun" as Y
    state "Sabit plan" as S
    state "Ana yol yoğun" as A

    [*] --> S
    S --> A: ana kol 3 pencere yüksek
    A --> S: ana kol düşük
    S --> Y: yan kol 3 pencere yüksek
    Y --> S: yan kol düşük
```

Diyagram en sık geçişleri gösterir. Bir yoğunluk biterken diğer kol da kalıcı olarak yüksekse, sabit plana uğramadan diğer yoğun plana geçilir. İki kol aynı anda yüksekse daha dolu olan seçilir.

Gereksiz plan değişimini üç kural önler:

- **Kalıcılık:** Tek bir yüksek pencere yetmez, art arda üç pencere gerekir.
- **Hysteresis:** Yoğun plana %24'te girilir ama %12'nin altında çıkılır. Tek eşik olsaydı plan sınırda ileri geri giderdi.
- **En kısa süre:** Bir ışıkta iki değişim arasında en az 180 saniye geçer.

**Koridor kuralı:** Bir kavşakta ana yol yoğun planı gerekiyorsa, akış yönünde ondan sonraki kavşaklar kendi eşiklerini beklemeden aynı plana geçer. Sıra, `TLS_IDS` ayarındaki sıradır.

**Güvenli an:** SUMO'da plan rastgele bir anda değiştirilirse ışık sarıyı atlayıp yeşilden kırmızıya geçebilir. Bridge, eski ve yeni planın aynı fazda olduğu ana kadar bekler, sonra değiştirir. Bekleme süresi de gecikme olarak kaydedilir.

| Plan | Travis yeşili | Yan yol yeşili | Ne zaman |
|---|---:|---:|---|
| `sabit` | 55 sn | 27 sn | Normal durum ve sabit zamanlı deneyler |
| `travis_yogun` | 65 sn | 17 sn | Ana yol yoğun |
| `yan_yogun` | 40 sn | 42 sn | Yan yol yoğun |

Bütün planlar 90 saniyelik döngü kullanır. Kalan süre sarı ışıktır.

## 4. Kurulum ve çalıştırma

### Gerekenler

- Docker Desktop (Linux konteynerleri)
- İlk açılış için internet: imajlar ve Spark'ın Kafka kütüphanesi indirilir
- Sadece deney betikleri için Python 3.10+
- Sadece Docker dışındaki testler için SUMO 1.29.0

Komutlar proje kökünde, PowerShell içindir.

### Tek komutla başlatma

Ayarlar `.env` dosyasından okunur. Parola içerdiği için bu dosya depoda yoktur, yerine örneği (`.env.example`) vardır. İlk kurulumda örneği kopyalayarak kendi `.env` dosyanızı oluşturun. Bunu bir kez yapmak yeterlidir:

```powershell
Copy-Item .env.example .env
```

Sonra bütün sistemi başlatın:

```powershell
docker compose up --build
```

Bu komut bütün servisleri açar ve normal trafik senaryosunu adaptif modda çalıştırır.

[localhost:3000](http://localhost:3000) adresinden Grafana'yı açın. Kullanıcı adı ve parola `.env` içindeki `GRAFANA_USER` ve `GRAFANA_PASSWORD` değerleridir. Örnek parolalar yalnızca yerel kullanım içindir.

İlk 90 simülasyon saniyesi dolmadan grafikler boştur, çünkü ilk pencere o zaman tamamlanır.

### Işıkların değiştiğini görmek

Normal senaryoda plan değişmez, beklenen de budur. Değişimi görmek için ana yol yoğunluğu deneyini çalıştırın:

```powershell
docker compose build sumo-bridge decision-service
docker compose up -d --wait --wait-timeout 600 spark-processor decision-service grafana
python experiments/deney_calistir.py 8
```

Windows'ta `DENEY_8.cmd` dosyası aynı işi tek tıkla yapar. Deney gerçek zamanlı aktığı için 20 dakikadan biraz uzun sürer. Kayıtlı koşuda ışıklar yaklaşık 7. dakikada yoğun plana geçmiş, 18. dakikada sabit plana dönmüştür. Deney bitene kadar terminal sessiz kalır, ilerlemeyi Grafana'dan izleyin.

### Durdurma

```powershell
docker compose stop
```

Yeniden açmak için aynı `docker compose up` komutunu kullanın. `docker compose down` de güvenlidir: Kafka'daki mesajlar silinir ama ClickHouse'taki koşular ve Grafana ayarları kalır. Her şeyi silmek isterseniz `docker compose down -v` kullanın.

### Ayarlar

Bütün ayarlar açıklamalarıyla birlikte [.env.example](.env.example) dosyasındadır. En çok kullanılanlar:

| Ayar | Anlamı | Varsayılan |
|---|---|---|
| `SUMO_CONFIG` | Çalışacak senaryo | normal |
| `CONTROL_MODE` | `adaptive`: kararlar uygulanır, `fixed`: sadece kaydedilir | `adaptive` |
| `DECISION_STRATEGY` | `corridor`: kavşaklar birlikte, `local`: her kavşak kendi başına | `corridor` |
| `SIM_SPEED` | 1 gerçek zaman, 2 iki kat hızlı | 1 |
| `HIGH_ENTER_OCC`, `HIGH_EXIT_OCC` | Yoğun plana giriş ve çıkış eşikleri | 0.24, 0.12 |
| `WINDOW_SECONDS`, `SLIDE_SECONDS` | Pencere uzunluğu ve kayma adımı | 90, 10 |

Ayar değişikliğini deney sürerken yapmayın. Değişiklikten sonra servisleri açan `docker compose up -d` komutunu yeniden çalıştırın.

## 5. Dashboard

Sol üstteki **Simülasyon Seçimi** listesinden koşuyu seçin. Yatay eksen simülasyon saniyesidir, bu yüzden Grafana'nın saat aralığı seçimi grafikleri etkilemez.

![Grafana dashboard'u](docs/gorseller/grafana-dashboard.png)

*Ana yol yoğunluğu, adaptif mod, tohum 101 (8. deney).*

| Panel | Gösterdiği |
|---|---|
| Doluluk (ana, yan) | Kararı tetikleyen değer ve %24 eşik çizgisi |
| Kuyruk, bekleme, hız (ana, yan) | Üç kavşağın trafik durumu |
| Aktif Trafik Işığı Programları | Şu an hangi planın çalıştığı |
| Sinyal Planı Zaman Çizelgesi | Hangi planın hangi saniyeler arasında çalıştığı |
| Trafik Işığı Karar Geçmişi | Her kararın zamanı, durumu ve gecikmesi |
| Sistem Gecikmeleri | Ölçümden karara ve uygulamaya geçen süre |

Sabit modda kararlar "Yok Sayıldı" olarak görünür. Bu bir hata değildir: karar hesaplanır ama uygulanmaz, böylece iki mod aynı koşulda karşılaştırılır.

## 6. Senaryolar ve deneyler

| Senaryo | Ne oluyor? | Beklenen davranış |
|---|---|---|
| `normal` | 20 dakika orta yoğunluk | Sistem gereksiz müdahale etmemeli |
| `surge` | 300–900. saniyelerde Travis'e saatte 3600 ek araç | Ana yol yoğun planına geçmeli |
| `yan_yogunluk` | 300–900. saniyelerde yan yollardan ek araç | Yan yol yoğun planına geçmeli |

Üçü de aynı temel trafiği kullanır, yoğunluk senaryoları üstüne kendi akışını ekler. Araç gelişleri rastgeledir (Poisson) ama aynı tohum (seed) her zaman aynı trafiği üretir.

Her senaryo üç tohumla (101, 102, 103), hem sabit hem adaptif modda çalıştırıldı: 3 × 3 × 2 = **18 deney**. Eşikler farklı tohumlarla (1–3) ayarlandı. Böylece sistem, ayarlandığı trafikle sınanmamış oldu.

```powershell
python experiments/deney_calistir.py --liste
python experiments/deney_calistir.py 7
```

Tek numaralar sabit, çift numaralar adaptiftir. Betik her deneyin sonunda Kafka, Spark ve ClickHouse kayıtlarını sayar. Eksik ya da tekrarlı kayıt varsa sonucu tabloya yazmaz. 18 deney tamamlanınca karşılaştırmayı şu komut üretir:

```powershell
python experiments/karsilastir.py --canli
```

18 deneyin tamamı yaklaşık 7 saat sürer. Kayıtlı sonuçlar depoda hazırdır, yeniden koşmak zorunlu değildir.

## 7. Sonuçlar

Üç tohumun ortalamasıdır. Bekleme, seyahat ve duruş araç başınadır.

| Metrik | Ana yol: sabit | Ana yol: adaptif | Değişim | Yan yol: sabit | Yan yol: adaptif | Değişim |
|---|---:|---:|---:|---:|---:|---:|
| Bekleme (sn) | 46,88 | 21,35 | **−%54,5** | 48,34 | 44,08 | **−%8,8** |
| Seyahat süresi (sn) | 127,54 | 94,21 | −%26,1 | 96,15 | 91,68 | −%4,6 |
| Kuyruk (araç) | 22,68 | 15,53 | −%31,5 | 23,48 | 19,58 | −%16,6 |
| Ortalama hız (km/sa) | 20,82 | 27,53 | +%32,2 | 19,24 | 20,18 | +%4,9 |
| Duruş sayısı | 2,16 | 1,29 | −%40,4 | 1,28 | 1,28 | %0 |
| Throughput (araç/sa) | 3459 | 3629 | +%4,9 | 3184 | 3222 | +%1,2 |

Normal senaryoda iki mod aynı sonucu verdi (bekleme 24,71 sn), çünkü sistem hiç plan değiştirmedi.

![Canlı deneylerde ortalama bekleme](docs/canli/bekleme.svg)

**Koridor kuralı ne kazandırdı?** Veri hattı olmadan yapılan ön deneylerde, ana yol yoğunluğunda kavşaklar tek başına karar verdiğinde bekleme %13,7 azaldı. Birlikte karar verdiklerinde %54,5 azaldı.

**Veri hattı:**

| Ölçüm | Değer |
|---|---:|
| İşlenen şerit ölçümü | 489.220 |
| Eksik veya tekrarlı kayıt | 0 |
| İşleme hızı (Spark'ın etkin çalışma süresine göre) | 49,5 kayıt/sn |
| Uygulanan plan değişikliği | 42 |
| Ölçümden uygulamaya gecikme | ortalama 6,52 sn, en yüksek 21,00 sn |

Ham sonuçlar: [18 deney](docs/canli/deneyler.csv) · [karşılaştırma](docs/canli/karsilastirma.csv) · [kararlar](docs/canli/kararlar.csv)

## 8. Testler

```powershell
# Karar kuralları (ek kurulum gerekmez)
python -m unittest discover -s services/decision-service -p "test*.py"

# Bridge: ölçüm, güvenli an, Kafka (Kafka açıkken, konteyner içinde)
docker compose run --rm --no-deps sumo-bridge python -m pytest -q

# Senaryolar ve ClickHouse ayarları (SUMO kurulu olmalı)
python -m pytest tests -q
```

Son komut için `pytest` kurulu olmalı, SUMO'nun `bin` klasörü `PATH` içinde, `tools` klasörü `PYTHONPATH` içinde bulunmalıdır.

## 9. Sorun giderme

Grafana boşsa verinin yolunu sondan başa izleyin. Kaydın görüldüğü son durak ile görülmediği ilk durak arasındaki servis sorunludur.

| Belirti | Nereye bakılır? |
|---|---|
| Koşu listede yok | Koşu 90. saniyeyi geçti mi? Sayfayı yenileyin. `docker compose logs spark-processor` |
| Doluluk var, karar yok | Eşik art arda üç pencerede aşıldı mı? `docker compose logs decision-service` |
| Kararlar "Yok Sayıldı" | `CONTROL_MODE=fixed` ise beklenen davranıştır |
| Karar var, ışık değişmiyor | Güvenli an bekleniyor olabilir. `docker compose logs sumo-bridge` |
| Grafana parolası kabul edilmiyor | Parola ilk açılışta kaydedilir. `.env` sonradan değiştiyse eski parola geçerlidir |
| Git Bash'te "Could not access configuration" | Git Bash `/sumo/...` yolunu değiştirir. PowerShell kullanın |

## 10. Klasör yapısı

```
├── docker-compose.yml        Bütün servisler
├── .env.example              Bütün ayarlar ve açıklamaları
├── sumo/
│   ├── network/              Yol ağı ve ışık planları
│   └── scenarios/            normal, surge, yan_yogunluk
├── services/
│   ├── sumo-bridge/          SUMO ↔ Kafka köprüsü, kararın uygulanması
│   ├── spark-processor/      Pencere analizi
│   └── decision-service/     Eşik ve koridor kuralları
├── clickhouse/schema.sql     Tablolar ve Kafka bağlantısı
├── grafana/                  Veri kaynağı ve dashboard tanımı
├── experiments/              Deney çalıştırma, doğrulama, karşılaştırma
│   └── results/              Ham çıktılar ve kısa deneme koşuları
├── tests/                    Senaryo ve ayar testleri
└── docs/                     Rapor ve sonuçlar
    ├── gorseller/            Ekran görüntüleri
    └── canli/                Raporda kullanılan 18 deneyin sonuçları
```

## 11. Sınırlar

- Sonuçlar tek bir konum, sentetik trafik ve üç tohum içindir. Başka bir ağ için genellenemez.
- Ana yola verilen yeşil yan yoldan alınır. Yan yol senaryosunda da tersi olur: toplam kuyruk azalırken ana yol kuyruğu 2,50 araçtan 4,12 araca çıktı.
- Koridor kuralı tek yönlü bir ana yol varsayar.
- Başka bir ağa geçmek için `SUMO_CONFIG`, `TLS_IDS` ve o ağın ışık planları yeterlidir. Dashboard'daki kavşak adları ise sorguların içinde yazılıdır, ayrıca güncellenmelidir.

## 12. Kaynaklar

**Harita:** © [OpenStreetMap katkıcıları](https://www.openstreetmap.org/copyright), ODbL lisansı. Ham veri `sumo/network/osm_bbox.osm.xml.gz` dosyasındadır. SUMO ağı ondan şu komutla üretilir:

```powershell
netconvert -c sumo/network/netconvert.netccfg
```

**Trafik verisi:** Gerçek sayım verisi kullanılmadı, talep sentetik olarak üretildi.

| Araç | Sürüm | Kullanımı |
|---|---|---|
| [Eclipse SUMO](https://eclipse.dev/sumo/), TraCI, sumolib | 1.29.0 | Simülasyon ve kontrol |
| [Apache Kafka](https://kafka.apache.org/) | 3.9.1 | Veri akışı |
| [Apache Spark](https://spark.apache.org/) Structured Streaming | 3.5.7 | Pencere analizi |
| [ClickHouse](https://clickhouse.com/) | 25.8 | Saklama |
| [Grafana](https://grafana.com/) ve ClickHouse eklentisi | 13.4.0, 4.26.0 | Dashboard |
| [confluent-kafka](https://github.com/confluentinc/confluent-kafka-python) | 2.16.2 | Python Kafka istemcisi |
| [pytest](https://pytest.org/) | 9.0.2 | Testler |
