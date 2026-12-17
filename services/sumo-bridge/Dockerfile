# sumo-bridge: SUMO + TraCI + Kafka istemcisi tek konteynerde.
# SUMO'yu apt yerine pip'teki eclipse-sumo paketinden kuruyoruz: sürümü (1.29.0) tam sabitleyebiliyoruz,
# yereldeki SUMO ile aynı sürüm olsun diye. GUI gerekmiyor, sadece "sumo" komutu.
FROM python:3.12-slim

WORKDIR /app

# eclipse-sumo'nun Linux ikili dosyası, komut satırı "sumo" bile olsa bazı grafik/sistem kütüphanelerine
# bağlı derlenmiş; slim imajda yoklar. Liste konteynerde `ldd .../sumo/bin/sumo | grep "not found"` ile çıkarıldı.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libx11-6 libxext6 libxrender1 libgl1 libexpat1 libatomic1 \
 && rm -rf /var/lib/apt/lists/*

# Önce sadece bağımlılıklar: kod değişince bu katman önbellekten gelir, paketler yeniden inmez
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY bridge ./bridge
COPY tests ./tests

# Kayıtlar beklemeden loglara düşsün (Python çıktıyı varsayılan olarak tamponlar)
ENV PYTHONUNBUFFERED=1 \
    SUMO_DIR=/sumo

CMD ["python", "-m", "bridge"]
