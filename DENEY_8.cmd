@echo off
cd /d "%~dp0" || exit /b 1
if not exist services\decision-service\koridor.py goto hata
if not exist .env copy /Y .env.example .env >nul
if not exist .env goto hata
docker compose config --quiet || goto hata
set DECISION_STRATEGY=corridor
docker compose build sumo-bridge decision-service || goto hata
docker compose up -d --wait --wait-timeout 600 spark-processor decision-service grafana || goto hata
python -X utf8 experiments/deney_calistir.py 8 || goto hata
echo 8. deney bitti.
pause
exit /b 0
:hata
echo Python, .env ve Docker Desktop durumunu kontrol edin.
pause
exit /b 1
