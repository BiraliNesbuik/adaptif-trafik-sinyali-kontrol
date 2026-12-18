import os
from pyspark.sql import SparkSession
from pyspark.sql.functions import from_json, col
from pyspark.sql import functions as F
import time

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
sorgu = kafka_mesajlari.writeStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", os.environ["KAFKA_BOOTSTRAP"]) \
    .option("topic", os.environ["TOPIC_METRICS"]) \
    .option("checkpointLocation", "/checkpoints/metrics-live-v1") \
    .outputMode("update") \
    .trigger(processingTime="5 seconds") \
    .start()

sorgu.awaitTermination()

while sorgu.isActive and sorgu.lastProgress is None:
    time.sleep(1)

if sorgu.isActive:
    print("Spark canli veri okumaya hazir.", flush=True)

sorgu.awaitTermination()
spark.stop()