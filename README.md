# SBD_Lab2_ManzanillasKlay — Integración de fuentes de datos y acceso mediante API REST

Laboratorio 2 de Sistema de Bases de Datos (ESPE). Pipeline **ETL** (CSV + JSON + API pública de GitHub) hacia **MySQL 8**
y **API REST** (FastAPI) con consultas parametrizadas, pruebas automatizadas y comparativa de rendimiento.

## Estructura
```
sql/    01_ddl.sql (esquema: 5 tablas de negocio + 2 de control) · 02_indices.sql · 03_drop_indices.sql
data/   tickets.csv (30 810 filas) · equipos_desarrolladores.json · github_repos_snapshot.json · generate_data.py
etl/    etl.py (pipeline) · logs/
api/    main.py (7 endpoints) · queries.py (SQL parametrizado)
common/ db.py (conexión, variables de entorno)
tests/  test_api.py (pytest) · postman_collection.json · benchmark.py
docs/   openapi.json · benchmark_*.json · etl_metricas.json · evidencias/ (salidas reales de cada paso)
```

## Requisitos
Python 3.10+, MySQL 8.0 activo, Node.js (solo para `newman`, opcional).

## Despliegue (Windows PowerShell o Linux/macOS)
```bash
cd SBD_Lab2_ManzanillasKlay
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env                                      # Windows: copy .env.example .env  (ajuste DB_USER / DB_PASSWORD)

# 1) Usuario y esquema (ejecutar como administrador de MySQL)
mysql -u root -p -e "CREATE USER IF NOT EXISTS 'sbd'@'localhost' IDENTIFIED BY 'sbd_pass_2026';"
mysql -u root -p < sql/01_ddl.sql
mysql -u root -p -e "GRANT ALL ON sbd_lab2.* TO 'sbd'@'localhost';"

# 2) ETL (opcional: python data/generate_data.py regenera las fuentes locales)
python etl/etl.py --simulate-failure     # demuestra ROLLBACK (las tablas quedan en 0 filas)
python etl/etl.py                        # carga real (COMMIT). --api live|snapshot|auto (por defecto auto)

# 3) API  ->  http://127.0.0.1:8000/docs
python -m uvicorn api.main:app --port 8000

# 4) Pruebas (en otra terminal)
python -m pytest -v tests/test_api.py
npm i -g newman && newman run tests/postman_collection.json

# 5) Rendimiento: antes -> crear índices -> después
python tests/benchmark.py antes
mysql -u root -p < sql/02_indices.sql
python tests/benchmark.py despues
mysql -u root -p < sql/03_drop_indices.sql    # opcional: volver al estado sin índices
```
`run_all.sh` ejecuta todo el flujo y guarda las salidas en `docs/evidencias/`.

## Endpoints
| # | Método y ruta | Descripción | Códigos |
|---|---|---|---|
| 1 | GET `/tickets` | Listado paginado y filtrado (`page`, `page_size`, `estado`, `prioridad`, `repo`, `desde`, `hasta`) | 200, 400 |
| 2 | GET `/tickets/{id}` | Consulta por identificador | 200, 404 |
| 3 | GET `/reportes/carga-equipos` | Reporte analítico (JOIN de 4 tablas + agregaciones) | 200, 400 |
| 4 | POST `/tickets` | Crea un ticket (transacción) | 201, 400, 409 |
| 4b | POST `/tickets/lote` | Crea varios tickets: todo o nada (ROLLBACK) | 201, 400, 409 |
| 5 | PATCH `/tickets/{id}` | Actualización parcial (`SELECT … FOR UPDATE`) | 200, 400, 404, 409 |
| 6 | DELETE `/tickets/{id}` | Elimina un ticket | 204, 404 |

## Seguridad y buenas prácticas aplicadas
* Todas las consultas usan **parámetros enlazados** (`:nombre`); no se concatenan valores en el SQL. Los nombres de columna del PATCH salen de una lista blanca.
* Credenciales en `.env` (no se versionan). Pool de conexiones (`pool_size=5`). Validación de entrada con Pydantic (errores → 400).
* Errores de integridad de MySQL se traducen a **409 Conflict** (FK 1452, UNIQUE 1062, CHECK 3819).

## Notas sobre las fuentes
* `tickets.csv` y `equipos_desarrolladores.json` son **datos sintéticos** generados con `data/generate_data.py` (semilla fija) con defectos de calidad inyectados a propósito (`data/defectos_inyectados.json`).
* La API externa es **GitHub REST** (`GET /orgs/pallets/repos`, sin autenticación, límite 60 solicitudes/hora). Si la API no responde, el ETL usa `data/github_repos_snapshot.json` (respuesta real guardada).
