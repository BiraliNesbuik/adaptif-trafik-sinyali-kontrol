import os
from pyspark.sql import SparkSession

spark = SparkSession.builder \
    .appName("TrafficProcessor") \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")

veriler = spark.readStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", os.environ["KAFKA_BOOTSTRAP"]) \
    .option("subscribe", os.environ["TOPIC_RAW"]) \
    .option("startingOffsets", "earliest") \
    .load()

mesajlar = veriler.selectExpr("CAST(value AS STRING) AS mesaj")

sorgu = mesajlar.writeStream \
    .format("console") \
    .option("truncate", "false") \
    .option("numRows", 5) \
    .trigger(availableNow=True) \
    .start()

sorgu.awaitTermination()
spark.stop()