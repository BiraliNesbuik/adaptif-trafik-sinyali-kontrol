import os
from pyspark.sql import SparkSession
from pyspark.sql.functions import from_json, col

spark = SparkSession.builder \
    .appName("TrafficProcessor") \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")

# Kafka baglantisi
veriler = spark.readStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", os.environ["KAFKA_BOOTSTRAP"]) \
    .option("subscribe", os.environ["TOPIC_RAW"]) \
    .option("startingOffsets", "earliest") \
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

# Deneme icin arac bulunan seritleri goster
deneme = trafik.filter(col("arac") > 0).select(
    "sim_t",
    "tls",
    "kol",
    "serit",
    "arac",
    "duran",
    "doluluk",
    "hiz",
    "bekleme"
)

# Sonuclari terminale yazdir
sorgu = deneme.writeStream \
    .format("console") \
    .option("truncate", "false") \
    .option("numRows", 10) \
    .trigger(availableNow=True) \
    .start()

sorgu.awaitTermination()
spark.stop()