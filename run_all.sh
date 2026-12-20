#!/usr/bin/env bash
# Ejecuta TODO el flujo del laboratorio y guarda la evidencia en docs/evidencias/. Requiere MySQL activo y el usuario de .env.
set -u
cd "$(dirname "$0")"
EV=docs/evidencias; mkdir -p $EV
MYSQL_ROOT="${MYSQL_ROOT:-mysql -uroot}"
echo "== 1. Esquema destino (DDL) =="; $MYSQL_ROOT < sql/01_ddl.sql && $MYSQL_ROOT -e "GRANT ALL ON sbd_lab2.* TO 'sbd'@'localhost';"
echo "== 2. ETL con fallo simulado (demuestra ROLLBACK) =="; python3 etl/etl.py --simulate-failure 2>&1 | tee $EV/etl_rollback.txt
echo "== 3. ETL real (COMMIT) =="; python3 etl/etl.py 2>&1 | tee $EV/etl_ejecucion.txt; cp etl/metrics_last.json docs/etl_metricas.json
echo "== 4. API =="; (python3 -m uvicorn api.main:app --port 8000 > $EV/uvicorn.log 2>&1 &) ; sleep 4
curl -s localhost:8000/openapi.json > docs/openapi.json
echo "== 5. Pruebas pytest =="; python3 -m pytest -v tests/test_api.py 2>&1 | tee $EV/pytest.txt
echo "== 6. Colección Postman (newman) =="; python3 tests/make_postman_collection.py; newman run tests/postman_collection.json --reporters cli,json --reporter-json-export $EV/newman_resultado.json 2>&1 | tee $EV/newman.txt
echo "== 7. Rendimiento ANTES de indexar =="; python3 tests/benchmark.py antes 2>&1 | tee $EV/benchmark_antes.txt
$MYSQL_ROOT < sql/02_indices.sql
echo "== 8. Rendimiento DESPUÉS de indexar =="; python3 tests/benchmark.py despues 2>&1 | tee $EV/benchmark_despues.txt
