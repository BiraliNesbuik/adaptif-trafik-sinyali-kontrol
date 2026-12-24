# Bağlantılı kavşaklarda eşik tabanlı sinyal kontrolü

## Problem ve kapsam

Travis Street'te bir kavşağın boşalttığı araçlar ilerideki kavşağa ulaşır. Araştırma sorusu, artan ana yol talebine birlikte tepki vermenin beklemeyi azaltıp azaltmadığıdır. Houston Midtown'da McGowen, Webster ve Gray sırasıyla izlenir. OpenStreetMap verisinden üretilmiş SUMO ağında Webster ile Gray arasındaki yaklaşım 80,52 metredir. Gray'deki dört giriş şeridinin üçü düz gidişe, biri sola dönüşe ayrılmıştır. Bu geometri kuyruk geri taşmasını mümkün kılar. Darboğazın tek neden olduğunu göstermek için ayrıca şerit bazlı kuyruk hareketleri incelenmelidir.

## Sistem ve veri akışı

```mermaid
flowchart TD
 S[SUMO] -->|TraCI| B[Python Bridge]
 B --> R[Kafka traffic.raw]
 R --> P[Spark Structured Streaming]
 P --> M[Kafka traffic.metrics]
 M --> D[Karar servisi]
 D --> C[Kafka traffic.control]
 C --> B
 B -->|Güvenli fazda plan değişimi| S
 B --> A[Kafka traffic.applied]
 A --> H[ClickHouse]
 M --> H
 H --> G[Grafana]
 S --> T[TripInfo XML]
 T --> V[Deney analizi]
```

Bridge her saniye şerit bazında ölçüm alır. Spark 90 saniyelik pencereleri 10 saniye kaydırır. Pencere içinde doluluk şerit ve zaman ortalamasıdır. Kuyruk, şeritlerdeki duran araç sayısının toplamının pencere süresine bölümüdür. Hız araç sayısıyla ağırlıklandırılır. Spark bekleme göstergesi anlık beklemelerin araç gözlemi başına ortalamasıdır. Aşağıdaki yolculuk beklemesi TripInfo üzerinden hesaplanır.

## Kontrol kuralı

Doluluk %12 altındaysa düşük, %24 üzerinde yüksek, diğer durumlarda ortadır. Üç ardışık yüksek pencere plan talebi üretir. Bu pencereler örtüşür. Mevcut yoğun plan, ilgili kol düşük seviyeye indiğinde yeniden değerlendirilir. İki kol da yüksekse daha dolu kol, eşitlikte ana yol seçilir. Plan değişimleri arasında en az 180 simülasyon saniyesi vardır.

Yerel yöntemde her kavşak kendi iki kolunu değerlendirir. Koridor yönteminde aynı koşu ve pencere sonu için altı kayıt birleştirilir. En gerideki ana yol talebinden itibaren çıkışa kadar ana yol planı önceliklidir. Yeni bir talep kapsamı genişletebilir. Son ana yol talebi de bitince grup yerel hedeflerine döner. Bir ışığın asgari süresi dolmamışsa grup geçişi bekletilir. Komutlar aynı pencereye aittir. Her ışık güvenli fazı ayrı beklediğinden uygulama anları farklı olabilir. Eksik bir pencere altı kayma sonrasında atlanır ve sonraki ölçümde ardışıklık sıfırlanır.

## Deney tasarımı

SUMO 1.29.0 ve TraCI ile gerçek ağda üç senaryo, üç yöntem ve üç rastgele tohum (101, 102, 103) kullanıldı. Her eşleşmede trafik dosyaları ve başlangıç ayarları aynıdır. Sentetik talep üstel geliş aralıkları kullanır. Normal akış 1200 saniye sürer. Ana yol testinde 300–900 saniyelerinde saatte 3600 ek araç beklenir. Yan yol testinde aynı zaman aralığında kesişen sokaklardan ek talep gelir. Geç biten yolculukları dışlamamak için ölçümden sonra ağın boşalması beklenir.

Pilot, gerçek SUMO şerit aboneliklerinden doluluk hesaplayıp karar kodunu aynı simülasyon adımında çağırır. Ağ ve mikro parti gecikmesini içermez. Her hücre üç koşunun eşit ağırlıklı ortalamasıdır. Bekleme, seyahat ve duruş tamamlanan araç başınadır. Kuyruk ilk 1200 saniyede koridor girişlerinde saniye başına duran toplam araçtır. Hız toplam mesafenin toplam seyahat süresine oranıdır. Saatlik çıkış ilk 1200 saniyede tamamlayan araç sayısının üç katıdır.

## Çevrimdışı trafik sonuçları

| Senaryo | Yöntem | Bekleme sn | Seyahat sn | Kuyruk | Hız km/sa | Duruş | Araç/sa |
|---|---|---:|---:|---:|---:|---:|---:|
| Normal | Sabit |24,72|75,10|8,93|29,37|0,94|1781|
| Normal | Yerel |24,72|75,10|8,93|29,37|0,94|1781|
| Normal | Koridor |24,72|75,10|8,93|29,37|0,94|1781|
| Ana yoğun | Sabit |46,88|127,54|22,68|20,82|2,16|3459|
| Ana yoğun | Yerel |40,46|122,29|20,23|21,70|2,04|3483|
| Ana yoğun | Koridor |21,35|94,21|15,53|27,53|1,29|3629|
| Yan yoğun | Sabit |48,34|96,15|23,48|19,24|1,28|3184|
| Yan yoğun | Yerel |44,12|91,71|19,58|20,17|1,29|3222|
| Yan yoğun | Koridor |44,12|91,71|19,58|20,17|1,29|3222|

![Üç senaryo ve üç yöntemde bekleme](bekleme.svg)

Ana talep artışında sabit plana göre ortalama bekleme yerel yöntemde %13,69 ve koridor yönteminde %54,46 azaldı. Koridorun ortalama zaman kaybındaki azalma %41,13 oldu. Bekleme ile zaman kaybı farklı büyüklüklerdir. Yan yol yoğunluğunda iki adaptif yöntemde de bekleme %8,74 azaldı, duruş ortalaması hafif arttı. Normal trafikte yöntemler aynı sonucu verdi. Dosyalarda pozitif iyileşme, yüksek olması istenen metriklerde artışı ve diğerlerinde azalmayı gösterir.

Yan yol senaryosunda 102 tohumuyla her yöntemde SUMO bir aracı otomatik taşıdı. Bu özellik kapatılarak aynı üç koşu tekrarlandı. Bekleme sabit planda 56,78, adaptif iki yöntemde 52,82 saniye oldu. Son üç kontrol ana ortalamaya katılmadı. [27 koşu](pilot.jsonl) · [Duyarlılık kontrolü](duyarlilik.jsonl) · [Yüzde değişimler](karsilastirma.csv)

## Canlı sistemden önceki ölçümler ve kayıt tekrarı

ClickHouse üzerinde 504b03bbd1f1 kimlikli 600 saniyelik surge koşusunda 52 pencere × 6 kol kaydı, toplam 312 metrik okundu. Önceki yerel sürümde McGowen ve Webster planları 423 ve 523. saniyede uygulanmıştı. Kaynaktan uygulamaya gecikmeler 2,9996 ve 2,9988 saniyeydi. Aynı kayıtların yeniden değerlendirilmesinde yerel kod 420 ve 520. saniyelerde aynı iki hedefi, koridor kodu 420. saniyede üç hedefi üretti. Kayıt tekrarı trafik akışını değiştirmediği için bu sonuçtan yeni gecikme veya trafik kazancı çıkarılamaz.

Ayrı bir 30 saniyelik sabit testte (a4128bb5cdd2) 20 şeridin beklenen 600 kaydı benzersiz ve eksiksizdi. Altı Spark grubunun toplam etkin süresi 30,672 saniye, işleme hızı 19,56 kayıt/sn idi. Kısa test ilk başlatma yükünü de içerir. Daha uzun koridor koşusunun ölçümleri aşağıda ayrıca verilmiştir.

## Canlı koridor deneyi

Deney 8, surge senaryosu ve 101 numaralı tohumla tam veri hattında yürütüldü. Koşu kimliği `corridor-db4ac4d18125` idi. McGowen ana kolu 400, 410 ve 420. saniyelerde sırasıyla %26,29, %29,06 ve %30,11 doluydu. Webster %11,83 ve Gray %5,76 doluyken üç ışık 422. saniyede travis_yogun planına geçti. 1.060. saniye penceresinde ana yol dolulukları sırasıyla %4,73, %10,15 ve %10,44 oldu. Üçü 1.062. saniyede sabit plana döndü.

Altı uygulamanın ortalama uçtan uca gecikmesi 1,9994 sn, en uzunu 2,0012 sn idi. 1.289 saniyede 25.780 ham kayıt beklendi ve Spark bunların tümünü 257 grupta işledi. Eksik ve tekrarlı kayıt bulunmadı. Etkin işlem süresi 572,675 sn, işleme hızı 45,02 kayıt/sn oldu. ClickHouse’ta 120 pencere ve her pencere için altı kol doğrulandı.

1.232 aracın tamamı bitirdi. Ortalama bekleme 19,17 sn, ortalama seyahat 89,44 sn oldu. 1.200 saniyede 1.200 araç çıktı. Bu tek canlı deneme, çevrimdışı ortalamaların dışında tutuldu.

[Özet](canli-08/ozet.csv) · [Kararlar](canli-08/kararlar.jsonl) · [Spark grupları](canli-08/spark_performans.csv) · [ClickHouse kol ölçümleri](canli-08/metrikler.jsonl)

## 18 canlı deneyin karşılaştırması

22–23 Aralık 2026 tarihlerinde, 101–103 tohumlarının her biri için üç farklı senaryoda sabit ve adaptif koridor kontrolü çalıştırıldı. Sekizinci deney bu 18 koşunun içindedir. Deney numarası ara dosyalarda koşu kimliğine bağlanır. Her tohumun ortalamaya katkısı eşittir.

| Senaryo | Sabit bekleme (sn) | Koridor bekleme (sn) | Azalma |
|---|---:|---:|---:|
| Normal | 24,71 | 24,71 | %0 |
| Ana yol yoğunluğu | 46,88 | 21,35 | %54,47 |
| Yan yol yoğunluğu | 48,34 | 44,08 | %8,81 |

![Canlı deneylerde bekleme](canli/bekleme.svg)

18.010 yolculuk tamamlandı. Spark, 489.220 şerit kaydını etkin işlem süresine göre saniyede 49,54 kayıt hızında işledi. Denetimlerde eksik veya mükerrer kayıt yoktu. 13.752 kol özeti doğrulandı. Uygulanan 42 komutta ortalama gecikme 6,52 sn, en yüksek gecikme 21,00 sn oldu. Sabit planda yok sayılan komutlar gecikme hesabına alınmadı.

Ana yol yoğunluğunda toplam kuyruk %31,54 azaldı. Yan yol yoğunluğunda toplam kuyruk %16,59 azalırken ana koldaki kuyruk 2,50 araçtan 4,12’ye yükseldi. Bu denge, öncelik verilen yönün dışında kalan kolların izlenmesini de gerektirir.

[18 deneyin özeti](canli/deneyler.csv) · [Kontrol kayıtları](canli/kararlar.csv) · [Dokuz ölçütün karşılaştırması](canli/karsilastirma.csv) · [PDF](YazLab-Rapor.pdf)

## Tartışma ve sınırlar

Sonuçlar bu ağ ve talep deseninde koridor yaklaşımını destekler. Ana yol önceliği, aynı anda yoğunlaşan yan kolları uzun süre bekletebilir. Örneğin Gray'de ana yeşil 55'ten 65 saniyeye çıkınca yan yeşil 27'den 17 saniyeye iner. Tek yönlü sıralama çok kollu bir ağa doğrudan genellenemez. Üç tohum ve tek bir konumdan şehir genelinde geçerli bir oran çıkarılamaz. Canlı koşularda ek gecikmeler planın devreye girme zamanını etkileyebilir.

## Kaynaklar ve araçlar

- © [OpenStreetMap katkıcıları](https://www.openstreetmap.org/copyright), yerel ağ ve rota dosyaları sumo/ altında.
- [Eclipse SUMO ve TripInfo](https://sumo.dlr.de/docs/Simulation/Output/TripInfo.html), TraCI ve sumolib.
- [Apache Spark Structured Streaming](https://spark.apache.org/docs/3.5.7/structured-streaming-programming-guide.html), Kafka, confluent-kafka, ClickHouse, Grafana ClickHouse eklentisi ve Docker Compose.
