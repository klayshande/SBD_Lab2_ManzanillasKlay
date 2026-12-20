"""Comparativa de rendimiento antes/después de indexar (EXPLAIN ANALYZE + latencia HTTP en ms).
Uso:  python tests/benchmark.py antes|despues      (la API debe estar corriendo en http://127.0.0.1:8000)"""
import json, os, re, statistics, sys, time
import requests
from sqlalchemy import text

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common.db import get_engine
from api import queries as Q

BASE = 'http://127.0.0.1:8000'
N, WARM = 50, 5
ESCENARIOS = {
    'S1 listado filtrado (estado+prioridad+rango de fechas)': dict(
        ruta='/tickets', params=dict(estado='ABIERTO', prioridad='ALTA', desde='2026-01-01', hasta='2026-11-30', page_size=20),
        sql=lambda: (Q.SELECT_TICKET + Q.build_filters('ABIERTO', 'ALTA', None, '2026-01-01', '2026-11-30')[0] + Q.LIST_ORDER,
                     dict(Q.build_filters('ABIERTO', 'ALTA', None, '2026-01-01', '2026-11-30')[1], limit=20, offset=0))),
    'S2 reporte analítico (JOIN + GROUP BY, estado CERRADO, año 2025)': dict(
        ruta='/reportes/carga-equipos', params=dict(estado='CERRADO', desde='2025-01-01', hasta='2025-12-31'),
        sql=lambda: (Q.REPORT_SQL + Q.build_filters('CERRADO', None, None, '2025-01-01', '2025-12-31')[0] + Q.REPORT_GROUP,
                     Q.build_filters('CERRADO', None, None, '2025-01-01', '2025-12-31')[1])),
    'S3 listado por rango de fechas (noviembre 2026)': dict(
        ruta='/tickets', params=dict(desde='2026-11-01', hasta='2026-11-30', page_size=20),
        sql=lambda: (Q.SELECT_TICKET + Q.build_filters(None, None, None, '2026-11-01', '2026-11-30')[0] + Q.LIST_ORDER,
                     dict(Q.build_filters(None, None, None, '2026-11-01', '2026-11-30')[1], limit=20, offset=0))),
}


def main(fase):
    eng = get_engine()
    res = {'fase': fase, 'filas_ticket': None, 'indices_ticket': None, 'escenarios': {}}
    with eng.connect() as c:
        res['filas_ticket'] = c.execute(text('SELECT COUNT(*) FROM ticket')).scalar()
        res['indices_ticket'] = sorted({r[2] for r in c.execute(text('SHOW INDEX FROM ticket')).all()})
    explain_txt = []
    for nombre, e in ESCENARIOS.items():
        sql, params = e['sql']()
        with eng.connect() as c:
            plan = '\n'.join(r[0] for r in c.execute(text('EXPLAIN ANALYZE ' + sql), params).all())
            ms_plan = float(re.search(r'actual time=[\d.]+\.\.([\d.]+)', plan).group(1))   # tiempo del nodo raíz
        for _ in range(WARM):
            requests.get(BASE + e['ruta'], params=e['params'])
        t = []
        for _ in range(N):
            t0 = time.perf_counter(); r = requests.get(BASE + e['ruta'], params=e['params']); t.append((time.perf_counter() - t0) * 1000)
            assert r.status_code == 200
        t.sort()
        res['escenarios'][nombre] = dict(explain_ms=ms_plan, media_ms=round(statistics.mean(t), 2), mediana_ms=round(statistics.median(t), 2),
                                         p95_ms=round(t[int(0.95 * N) - 1], 2), plan=plan)
        explain_txt.append(f'### {nombre}  [{fase}]\n{plan}\n')
        print(f"{fase:8s} | {nombre[:58]:58s} | EXPLAIN ANALYZE raíz={ms_plan:8.2f} ms | latencia HTTP media={statistics.mean(t):7.2f} ms  mediana={statistics.median(t):7.2f}  p95={t[int(0.95*N)-1]:7.2f}")
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump(res, open(os.path.join(here, '..', 'docs', f'benchmark_{fase}.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    open(os.path.join(here, '..', 'docs', 'evidencias', f'explain_analyze_{fase}.txt'), 'w', encoding='utf8').write('\n'.join(explain_txt))


if __name__ == '__main__':
    main(sys.argv[1])
