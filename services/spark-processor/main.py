from pathlib import Path
import csv
import os
from pyspark.sql import SparkSession
from pyspark.sql.functions import from_json, col
from pyspark.sql import functions as F
import time

def performans_kaydet(ilerleme, gozlem):

    dosya_yolu = "/results/spark_performans.csv"

    dosya_var = (
        os.path.exists(dosya_yolu)
        and os.path.getsize(dosya_yolu) > 0
    )

    min_id = gozlem.get("min_run_id")
    max_id = gozlem.get("max_run_id")

    if not min_id or not max_id:
        run_id = "bilinmiyor"
    elif min_id == max_id:
        run_id = min_id
    else:
        run_id = "karisik"

    sonuc = {
        "run_id": run_id,
        "spark_query_id": ilerleme["id"],
        "batch_id": ilerleme["batchId"],
        "zaman": ilerleme["timestamp"],
        "ilk_sim_t": gozlem.get("ilk_sim_t"),
        "son_sim_t": gozlem.get("son_sim_t"),
        "kayit_sayisi": ilerleme["numInputRows"],
        "ham_kayit": gozlem.get("ham_kayit"),
        "giris_hizi": round(ilerleme["inputRowsPerSecond"], 2),
        "isleme_hizi": round(ilerleme["processedRowsPerSecond"], 2),
        "islem_suresi_ms": ilerleme.get(
            "durationMs", {}
        ).get("triggerExecution")
    }

    with open(
        dosya_yolu,
        "a",
        newline="",
        encoding="utf-8-sig"
    ) as dosya:

        yazici = csv.DictWriter(
            dosya,
            fieldnames=sonuc.keys(),
            delimiter=";"
        )

        if not dosya_var:
            yazici.writeheader()

        yazici.writerow(sonuc)

hazir_dosya = Path("/tmp/spark-hazir")
hazir_dosya.unlink(missing_ok=True)
spark = SparkSession.builder \
    .appName("TrafficProcessor") \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")

# Kafka baglantisi
veriler = spark.readStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", os.environ["KAFKA_BOOTSTRAP"]) \
    .option("subscribe", os.environ["TOPIC_RAW"]) \
    .option("startingOffsets", "latest") \
    .load()

# Kafka mesajlarini metne donustur
mesajlar = veriler.selectExpr("CAST(value AS STRING) AS mesaj")

# Veri semasi
schema = """
    tip STRING,
    sim_t DOUBLE,
    wall_t DOUBLE,
    tls STRING,
    kol STRING,
    serit STRING,
    arac INT,
    duran INT,
    doluluk DOUBLE,
    hiz DOUBLE,
    bekleme DOUBLE,
    run_id STRING,
    senaryo STRING,
    seed INT,
    mod STRING
"""

# JSON verilerini sutunlara ayir
trafik = mesajlar.select(
    from_json(col("mesaj"), schema).alias("veri")
).select("veri.*")

# Performans olcumu icin simulasyon bilgilerini gozlemle
trafik = trafik.observe(
    "simulasyon",
    F.min("run_id").alias("min_run_id"),
    F.max("run_id").alias("max_run_id"),
    F.min("sim_t").alias("ilk_sim_t"),
    F.max("sim_t").alias("son_sim_t"),
    F.count("*").alias("ham_kayit")
)

# Pencere ayarlarini ortam degiskenlerinden al
pencere = int(os.environ["WINDOW_SECONDS"])
kayma = int(os.environ["SLIDE_SECONDS"])

# Kucuk veri seti icin islem bolumu sayisini azalt
spark.conf.set("spark.sql.shuffle.partitions", "4")

# Simulasyon zamanini Spark zaman formatina donustur
trafik = trafik.filter(F.col("tip") == "serit").withColumn(
    "zaman",
    F.timestamp_seconds(F.col("sim_t") - 1)
)

# Verileri zaman penceresi, kavsak ve yol koluna gore grupla
metrikler = trafik.groupBy(
    F.window("zaman", f"{pencere} seconds", f"{kayma} seconds"),
    "run_id",
    "senaryo",
    "seed",
    "mod",
    "tls",
    "kol"
).agg(
    F.avg("doluluk").alias("ort_doluluk"),
    F.sum("duran").alias("duran_toplam"),
    F.sum("arac").alias("arac_toplam"),
    F.sum(F.col("hiz") * F.col("arac")).alias("hiz_toplam"),
    F.sum("bekleme").alias("bekleme_toplam"),
    F.count("*").alias("olcum_sayisi"),
    F.collect_set("serit").alias("seritler"),
    F.min("sim_t").alias("ilk_saniye"),
    F.max("sim_t").alias("son_saniye"),
    F.max("wall_t").alias("son_olcum_wall_t")
)

# Pencere baslangic ve bitis zamanlari
metrikler = metrikler.withColumn(
    "baslangic", F.col("window.start").cast("long")
).withColumn(
    "bitis", F.col("window.end").cast("long")
)

# Sadece tamamlanmis pencereleri kullan
metrikler = metrikler.filter(
    (F.col("baslangic") >= 0) &
    (F.col("ilk_saniye") == F.col("baslangic") + 1) &
    (F.col("son_saniye") == F.col("bitis")) &
    (F.col("olcum_sayisi") == F.size("seritler") * pencere)
)

# Nihai ortalama degerleri hesapla
sonuclar = metrikler.select(
    "run_id",
    "senaryo",
    "seed",
    "mod",
    "son_olcum_wall_t",
    "tls",
    "kol",
    "baslangic",
    "bitis",
    F.round("ort_doluluk", 4).alias("ort_doluluk"),
    F.round(F.col("duran_toplam") / pencere, 2).alias("ort_kuyruk"),
    F.round(
        F.when(F.col("arac_toplam") > 0,
               F.col("hiz_toplam") / F.col("arac_toplam")),
        2
    ).alias("ort_hiz"),
    F.round(
        F.when(F.col("arac_toplam") > 0,
               F.col("bekleme_toplam") / F.col("arac_toplam")),
        2
    ).alias("ort_bekleme")
)

# Her analiz kaydina benzersiz kimlik olustur
sonuclar = sonuclar.withColumn(
    "metrik_id",
    F.concat_ws(":", "run_id", "tls", "kol", "bitis")
)

# Sonuclari JSON mesajlarina donustur
kafka_mesajlari = sonuclar.select(
    F.col("tls").alias("key"),
    F.to_json(
        F.struct(*sonuclar.columns),
        {"ignoreNullFields": "false"}
    ).alias("value")
)

# Analiz sonuclarini Kafka'ya gonder
# Checkpoint bilincli olarak konteynerin icinde: "docker compose down" Kafka'yi silince o da silinir.
# Bilgisayarda kalirsa Spark, silinmis mesajlardan devam etmeye calisip coker.
sorgu = kafka_mesajlari.writeStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", os.environ["KAFKA_BOOTSTRAP"]) \
    .option("topic", os.environ["TOPIC_METRICS"]) \
    .option("checkpointLocation", "/tmp/checkpoints/metrics-live-v1") \
    .outputMode("update") \
    .trigger(processingTime="5 seconds") \
    .start()

# Spark performans takibi
son_batch = -1
toplam_kayit = 0
hazir = False

try:
    while sorgu.isActive:

        ilerlemeler = sorgu.recentProgress

        if ilerlemeler and not hazir:
            print("Spark canli veri okumaya hazir.", flush=True)
            hazir_dosya.touch()
            hazir = True

        for ilerleme in ilerlemeler:

            batch_id = ilerleme["batchId"]
            kayit_sayisi = ilerleme["numInputRows"]

            if kayit_sayisi == 0 or batch_id <= son_batch:
                continue

            son_batch = batch_id

            gozlem = ilerleme.get(
                "observedMetrics", {}
            ).get("simulasyon", {})

            print("Gozlem:", gozlem, flush=True)
            performans_kaydet(ilerleme, gozlem)

            giris_hizi = ilerleme["inputRowsPerSecond"]
            isleme_hizi = ilerleme["processedRowsPerSecond"]

            islem_suresi = ilerleme.get(
                "durationMs", {}
            ).get("triggerExecution", 0)

            toplam_kayit += kayit_sayisi

            print(
                f"Batch: {batch_id} | "
                f"Kayit: {kayit_sayisi} | "
                f"Giris: {giris_hizi:.2f} kayit/sn | "
                f"Isleme: {isleme_hizi:.2f} kayit/sn | "
                f"Sure: {islem_suresi} ms | "
                f"Toplam: {toplam_kayit}",
                flush=True
            )

        sorgu.awaitTermination(1)

    sorgu.awaitTermination()

finally:
    hazir_dosya.unlink(missing_ok=True)
    spark.stop()
