CREATE TABLE IF NOT EXISTS traffic_metrics
(
    run_id String,
    senaryo String,
    seed Int64,
    mod String,

    tls String,
    kol String,

    baslangic UInt32,
    bitis UInt32,

    ort_doluluk Float64,
    ort_kuyruk Float64,
    ort_hiz Nullable(Float64),
    ort_bekleme Nullable(Float64),

    son_olcum_wall_t Float64,
    metrik_id String
)
ENGINE = ReplacingMergeTree()
ORDER BY (run_id, tls, kol, bitis, metrik_id);

CREATE TABLE IF NOT EXISTS traffic_applied
(
    run_id String,
    senaryo String,
    seed Int64,
    mod String,

    tls String,
    karar_id String,
    durum String,

    program String,
    onceki_program Nullable(String),

    sim_t Float64,

    kaynak_wall_t Nullable(Float64),
    karar_wall_t Nullable(Float64),
    uygulama_wall_t Nullable(Float64),

    guvenli_bekleme_sim Nullable(Float64),
    gecikme_sn Nullable(Float64),
    karar_gecikme_sn Nullable(Float64),

    hata Nullable(String)
)
ENGINE = ReplacingMergeTree()
ORDER BY (run_id, tls, karar_id, durum, sim_t);

-- Kafka'yi dinleyen tablolar (kafka_*) ve aktaricilar (mv_*) her acilista yeniden kurulur:
-- .env'deki adres ya da topic adi degisirse eski ayarla kalmasinlar. Bunlar veri saklamaz.
-- Kayitlar yukaridaki iki tabloda durur, onlara dokunulmaz. Kafka'da nerede kalindigini
-- consumer group bilir, okuma oradan devam eder.
DROP VIEW IF EXISTS mv_metrics SYNC;
DROP VIEW IF EXISTS mv_applied SYNC;
DROP TABLE IF EXISTS kafka_metrics SYNC;
DROP TABLE IF EXISTS kafka_applied SYNC;

-- @AD@ yer tutucularini clickhouse-init servisi .env degerleriyle doldurur (docker-compose.yml)
-- Spark analiz sonuclarini Kafka'dan okur
CREATE TABLE IF NOT EXISTS kafka_metrics
(
    raw String
)
ENGINE = Kafka()
SETTINGS
    kafka_broker_list = '@KAFKA_BOOTSTRAP@',
    kafka_topic_list = '@TOPIC_METRICS@',
    kafka_group_name = 'clickhouse_metrics_group',
    kafka_format = 'JSONAsString';

-- Uygulanan trafik isigi kararlarini Kafka'dan okur
CREATE TABLE IF NOT EXISTS kafka_applied
(
    raw String
)
ENGINE = Kafka()
SETTINGS
    kafka_broker_list = '@KAFKA_BOOTSTRAP@',
    kafka_topic_list = '@TOPIC_APPLIED@',
    kafka_group_name = 'clickhouse_applied_group',
    kafka_format = 'JSONAsString';

    -- Kafka'dan gelen analiz sonuclarini kalici tabloya aktarir

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_metrics
TO traffic_metrics
AS SELECT
    JSONExtractString(raw, 'run_id') AS run_id,
    JSONExtractString(raw, 'senaryo') AS senaryo,
    JSONExtractInt(raw, 'seed') AS seed,
    JSONExtractString(raw, 'mod') AS mod,
    JSONExtractString(raw, 'tls') AS tls,
    JSONExtractString(raw, 'kol') AS kol,
    JSONExtractUInt(raw, 'baslangic') AS baslangic,
    JSONExtractUInt(raw, 'bitis') AS bitis,
    JSONExtractFloat(raw, 'ort_doluluk') AS ort_doluluk,
    JSONExtractFloat(raw, 'ort_kuyruk') AS ort_kuyruk,
    JSONExtract(raw, 'ort_hiz', 'Nullable(Float64)') AS ort_hiz,
    JSONExtract(raw, 'ort_bekleme', 'Nullable(Float64)') AS ort_bekleme,
    JSONExtractFloat(raw, 'son_olcum_wall_t') AS son_olcum_wall_t,
    JSONExtractString(raw, 'metrik_id') AS metrik_id
FROM kafka_metrics;

-- Kafka'dan gelen karar uygulama sonuclarini kaydeder

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_applied
TO traffic_applied
AS SELECT
    JSONExtractString(raw, 'run_id') AS run_id,
    JSONExtractString(raw, 'senaryo') AS senaryo,
    JSONExtractInt(raw, 'seed') AS seed,
    JSONExtractString(raw, 'mod') AS mod,
    JSONExtractString(raw, 'tls') AS tls,
    JSONExtractString(raw, 'karar_id') AS karar_id,
    JSONExtractString(raw, 'durum') AS durum,
    JSONExtractString(raw, 'program') AS program,
    JSONExtract(raw, 'onceki_program', 'Nullable(String)') AS onceki_program,
    JSONExtractFloat(raw, 'sim_t') AS sim_t,
    JSONExtract(raw, 'kaynak_wall_t', 'Nullable(Float64)') AS kaynak_wall_t,
    JSONExtract(raw, 'karar_wall_t', 'Nullable(Float64)') AS karar_wall_t,
    JSONExtract(raw, 'uygulama_wall_t', 'Nullable(Float64)') AS uygulama_wall_t,
    JSONExtract(raw, 'guvenli_bekleme_sim', 'Nullable(Float64)') AS guvenli_bekleme_sim,
    JSONExtract(raw, 'gecikme_sn', 'Nullable(Float64)') AS gecikme_sn,
    JSONExtract(raw, 'karar_gecikme_sn', 'Nullable(Float64)') AS karar_gecikme_sn,
    JSONExtract(raw, 'hata', 'Nullable(String)') AS hata
FROM kafka_applied;