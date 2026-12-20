"""Pruebas automatizadas (pytest) de la API: éxito, errores de integridad, ROLLBACK y resistencia a inyección SQL.
Requiere la base cargada por el ETL.  Ejecutar:  pytest -v tests/test_api.py"""
import os, sys
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from api.main import app, engine

client = TestClient(app)
VALIDO = dict(id_repositorio=1, id_desarrollador=1, titulo='Ticket de prueba automatizada', prioridad='ALTA', estado='ABIERTO',
              fecha_creacion='2026-12-01', horas_estimadas=6.5)


def scalar(sql, **p):
    with engine.connect() as c:
        return c.execute(text(sql), p).scalar()


def n_tickets():
    return scalar('SELECT COUNT(*) FROM ticket')


@pytest.fixture(autouse=True)
def ids_ref():
    """Ids válidos de repositorio/desarrollador y limpieza de los tickets creados por las pruebas."""
    VALIDO['id_repositorio'] = scalar('SELECT MIN(id_repositorio) FROM repositorio')
    VALIDO['id_desarrollador'] = scalar('SELECT MIN(id_desarrollador) FROM desarrollador')
    antes = scalar('SELECT COALESCE(MAX(id_ticket),0) FROM ticket')
    yield
    with engine.begin() as c:
        c.execute(text('DELETE FROM ticket WHERE id_ticket > :m AND titulo LIKE :p'), {'m': antes, 'p': '%prueba%'})
        c.execute(text("DELETE FROM ticket WHERE id_ticket > :m AND titulo LIKE 'x%DROP%'"), {'m': antes})


# ---------------------------------------------------------------- GET (éxito)
def test_01_listado_paginado_y_filtrado_200():
    r = client.get('/tickets', params=dict(page=2, page_size=5, estado='ABIERTO', prioridad='ALTA'))
    assert r.status_code == 200
    j = r.json()
    assert j['page'] == 2 and len(j['items']) == 5
    assert all(x['estado'] == 'ABIERTO' and x['prioridad'] == 'ALTA' for x in j['items'])
    assert j['total'] == scalar("SELECT COUNT(*) FROM ticket WHERE estado='ABIERTO' AND prioridad='ALTA'")


def test_02_listado_con_rango_de_fechas_y_repositorio():
    r = client.get('/tickets', params=dict(repo='pallets/flask', desde='2025-01-01', hasta='2025-03-31', page_size=100))
    assert r.status_code == 200
    assert all('2025-01-01' <= x['fecha_creacion'] <= '2025-03-31' and x['repositorio'] == 'pallets/flask' for x in r.json()['items'])


def test_03_get_por_id_200_y_404():
    ok = client.get('/tickets/1')
    assert ok.status_code in (200, 404)
    uno = scalar('SELECT MIN(id_ticket) FROM ticket')
    assert client.get(f'/tickets/{uno}').status_code == 200
    assert client.get('/tickets/99999999').status_code == 404


def test_04_reporte_analitico_con_join_y_agregaciones():
    r = client.get('/reportes/carga-equipos', params=dict(estado='CERRADO', desde='2025-01-01', hasta='2025-12-31'))
    assert r.status_code == 200
    eq = r.json()['equipos']
    esperado = scalar("SELECT COUNT(*) FROM ticket WHERE estado='CERRADO' AND fecha_creacion BETWEEN '2025-01-01' AND '2025-12-31'")
    assert sum(e['total_tickets'] for e in eq) == esperado
    assert all(e['abiertos'] == 0 for e in eq)


# ---------------------------------------------------------------- errores de validación (400)
def test_05_filtro_con_valor_fuera_de_dominio_400():
    assert client.get('/tickets', params=dict(estado='NO_EXISTE')).status_code == 400
    assert client.get('/tickets', params=dict(page=0)).status_code == 400


def test_06_post_con_datos_invalidos_400():
    malo = dict(VALIDO, horas_estimadas=-3, titulo='ab')
    r = client.post('/tickets', json=malo)
    assert r.status_code == 400 and 'detalle' in r.json()


# ---------------------------------------------------------------- POST / PATCH / DELETE
def test_07_post_201_location_y_persistencia():
    antes = n_tickets()
    r = client.post('/tickets', json=VALIDO)
    assert r.status_code == 201
    nuevo = r.json()['id_ticket']
    assert r.headers['location'] == f'/tickets/{nuevo}'
    assert n_tickets() == antes + 1
    assert client.get(f'/tickets/{nuevo}').json()['titulo'] == VALIDO['titulo']


def test_08_post_409_integridad_referencial():
    antes = n_tickets()
    r = client.post('/tickets', json=dict(VALIDO, id_repositorio=99999999))
    assert r.status_code == 409 and r.json()['detail']['codigo_mysql'] == 1452
    assert n_tickets() == antes


def test_09_post_409_regla_check_cierre_estado():
    antes = n_tickets()
    r = client.post('/tickets', json=dict(VALIDO, estado='CERRADO'))      # CERRADO sin fecha_cierre
    assert r.status_code == 409 and r.json()['detail']['codigo_mysql'] == 3819
    assert n_tickets() == antes


def test_10_lote_201_todo_o_nada():
    antes = n_tickets()
    r = client.post('/tickets/lote', json={'tickets': [VALIDO, dict(VALIDO, titulo='Segundo ticket de prueba')]})
    assert r.status_code == 201 and r.json()['creados'] == 2
    assert n_tickets() == antes + 2


def test_11_lote_con_error_hace_ROLLBACK_completo():
    antes = n_tickets()
    lote = {'tickets': [VALIDO, dict(VALIDO, titulo='Otro ticket de prueba'), dict(VALIDO, id_desarrollador=99999999)]}
    r = client.post('/tickets/lote', json=lote)
    assert r.status_code == 409
    d = r.json()['detail']
    assert d['indice_en_lote'] == 2 and 'ROLLBACK' in d['transaccion']
    assert n_tickets() == antes            # los 2 primeros inserts válidos fueron revertidos


def test_12_patch_200_actualiza_parcialmente():
    nuevo = client.post('/tickets', json=VALIDO).json()['id_ticket']
    r = client.patch(f'/tickets/{nuevo}', json={'prioridad': 'CRITICA', 'estado': 'RESUELTO', 'fecha_cierre': '2026-12-10'})
    assert r.status_code == 200 and r.json()['prioridad'] == 'CRITICA' and r.json()['estado'] == 'RESUELTO'


def test_13_patch_409_no_cambia_el_registro_y_404_inexistente():
    nuevo = client.post('/tickets', json=VALIDO).json()['id_ticket']
    r = client.patch(f'/tickets/{nuevo}', json={'estado': 'CERRADO'})      # viola chk_ticket_cierre_estado
    assert r.status_code == 409
    assert client.get(f'/tickets/{nuevo}').json()['estado'] == 'ABIERTO'   # ROLLBACK: queda igual
    assert client.patch('/tickets/99999999', json={'prioridad': 'BAJA'}).status_code == 404
    assert client.patch(f'/tickets/{nuevo}', json={}).status_code == 400


def test_14_delete_204_y_404():
    nuevo = client.post('/tickets', json=VALIDO).json()['id_ticket']
    assert client.delete(f'/tickets/{nuevo}').status_code == 204
    assert client.get(f'/tickets/{nuevo}').status_code == 404
    assert client.delete(f'/tickets/{nuevo}').status_code == 404


# ---------------------------------------------------------------- seguridad: inyección SQL
def test_15_inyeccion_sql_en_parametro_de_texto_no_tiene_efecto():
    antes = n_tickets()
    r = client.get('/tickets', params=dict(repo="x' OR '1'='1"))
    assert r.status_code == 200 and r.json()['total'] == 0              # se trata como texto literal
    r2 = client.get('/tickets', params=dict(repo="'; DROP TABLE ticket; --"))
    assert r2.status_code == 200 and r2.json()['total'] == 0
    assert n_tickets() == antes                                         # la tabla sigue intacta


def test_16_inyeccion_sql_en_enum_es_rechazada_400():
    assert client.get('/tickets', params=dict(estado="ABIERTO' OR 1=1 --")).status_code == 400


def test_17_titulo_malicioso_se_guarda_como_texto_literal():
    payload = "x'); DROP TABLE ticket; --"
    r = client.post('/tickets', json=dict(VALIDO, titulo=payload))
    assert r.status_code == 201 and r.json()['titulo'] == payload
    assert n_tickets() > 0
