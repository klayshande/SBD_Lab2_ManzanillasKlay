"""Genera tests/postman_collection.json (Postman v2.1) con pruebas de éxito, errores de integridad, ROLLBACK e inyección SQL."""
import json, os

def req(nombre, metodo, ruta, tests, body=None, query=None, pre=None):
    url = {'raw': '{{baseUrl}}' + ruta, 'host': ['{{baseUrl}}'], 'path': [p for p in ruta.strip('/').split('/') if p]}
    if query:
        url['query'] = [{'key': k, 'value': v} for k, v in query.items()]
        url['raw'] += '?' + '&'.join(f'{k}={v}' for k, v in query.items())
    r = {'method': metodo, 'header': [{'key': 'Content-Type', 'value': 'application/json'}], 'url': url}
    if body is not None:
        r['body'] = {'mode': 'raw', 'raw': json.dumps(body, indent=2, ensure_ascii=False)}
    ev = [{'listen': 'test', 'script': {'type': 'text/javascript', 'exec': tests}}]
    if pre:
        ev.append({'listen': 'prerequest', 'script': {'type': 'text/javascript', 'exec': pre}})
    return {'name': nombre, 'request': r, 'event': ev}

T = lambda *l: list(l)
nuevo = {'id_repositorio': '{{id_repositorio}}', 'id_desarrollador': '{{id_desarrollador}}', 'titulo': 'Ticket creado desde Postman', 'prioridad': 'ALTA',
         'estado': 'ABIERTO', 'fecha_creacion': '2026-12-01', 'horas_estimadas': 7.5}
items = [
    req('00 Health', 'GET', '/health', T('pm.test("200 OK", () => pm.response.to.have.status(200));')),
    req('01 GET /tickets (paginado y filtrado)', 'GET', '/tickets', T(
        'pm.test("200 OK", () => pm.response.to.have.status(200));',
        'const j = pm.response.json();',
        'pm.test("paginación y filtros", () => { pm.expect(j.items.length).to.be.at.most(5); j.items.forEach(x => pm.expect(x.estado).to.eql("ABIERTO")); });',
        'pm.collectionVariables.set("ticket_id", j.items[0].id_ticket); pm.collectionVariables.set("id_repositorio", j.items[0].id_repositorio); pm.collectionVariables.set("id_desarrollador", j.items[0].id_desarrollador);'),
        query={'page': '1', 'page_size': '5', 'estado': 'ABIERTO', 'prioridad': 'ALTA'}),
    req('02 GET /tickets/{id} (200)', 'GET', '/tickets/{{ticket_id}}', T(
        'pm.test("200 OK", () => pm.response.to.have.status(200));',
        'pm.test("trae el ticket pedido", () => pm.expect(pm.response.json().id_ticket).to.eql(parseInt(pm.collectionVariables.get("ticket_id"))));')),
    req('03 GET /tickets/{id} inexistente (404)', 'GET', '/tickets/99999999', T('pm.test("404 Not Found", () => pm.response.to.have.status(404));')),
    req('04 GET /reportes/carga-equipos (JOIN + agregaciones)', 'GET', '/reportes/carga-equipos', T(
        'pm.test("200 OK", () => pm.response.to.have.status(200));',
        'pm.test("agrega por equipo", () => { const e = pm.response.json().equipos; pm.expect(e.length).to.be.above(0); pm.expect(e[0]).to.have.all.keys("equipo","total_tickets","abiertos","horas_estimadas_total","dias_promedio_resolucion"); });'),
        query={'estado': 'CERRADO', 'desde': '2025-01-01', 'hasta': '2025-12-31'}),
    req('05 GET filtro inválido (400)', 'GET', '/tickets', T('pm.test("400 Bad Request", () => pm.response.to.have.status(400));'), query={'estado': 'BOGUS'}),
    req('06 GET total antes de POST', 'GET', '/tickets', T('pm.test("200", () => pm.response.to.have.status(200)); pm.collectionVariables.set("total_antes", pm.response.json().total);'), query={'page_size': '1'}),
    req('07 POST /tickets (201 + Location)', 'POST', '/tickets', T(
        'pm.test("201 Created", () => pm.response.to.have.status(201));',
        'pm.test("Location presente", () => pm.expect(pm.response.headers.get("Location")).to.include("/tickets/"));',
        'pm.collectionVariables.set("nuevo_id", pm.response.json().id_ticket);'), body=nuevo),
    req('08 POST FK inexistente (409)', 'POST', '/tickets', T(
        'pm.test("409 Conflict", () => pm.response.to.have.status(409));',
        'pm.test("error de integridad referencial", () => pm.expect(pm.response.json().detail.codigo_mysql).to.eql(1452));'),
        body=dict(nuevo, id_repositorio=99999999)),
    req('09 POST datos inválidos (400)', 'POST', '/tickets', T('pm.test("400 Bad Request", () => pm.response.to.have.status(400));'), body=dict(nuevo, horas_estimadas=-1)),
    req('10 POST /tickets/lote con 1 inválido (409 + ROLLBACK)', 'POST', '/tickets/lote', T(
        'pm.test("409 Conflict", () => pm.response.to.have.status(409));',
        'pm.test("indica ROLLBACK", () => pm.expect(pm.response.json().detail.transaccion).to.include("ROLLBACK"));'),
        body={'tickets': [nuevo, dict(nuevo, titulo='Segundo ticket del lote'), dict(nuevo, id_desarrollador=99999999)]}),
    req('11 GET total tras ROLLBACK (sin cambios)', 'GET', '/tickets', T(
        'pm.test("el lote fallido no insertó nada (solo el ticket del paso 07)", () => pm.expect(pm.response.json().total).to.eql(parseInt(pm.collectionVariables.get("total_antes")) + 1));'),
        query={'page_size': '1'}),
    req('12 PATCH /tickets/{id} (200)', 'PATCH', '/tickets/{{nuevo_id}}', T(
        'pm.test("200 OK", () => pm.response.to.have.status(200));',
        'pm.test("prioridad y estado actualizados", () => { const j = pm.response.json(); pm.expect(j.prioridad).to.eql("CRITICA"); pm.expect(j.estado).to.eql("RESUELTO"); });'),
        body={'prioridad': 'CRITICA', 'estado': 'RESUELTO', 'fecha_cierre': '2026-12-10'}),
    req('13 PATCH viola CHECK (409)', 'PATCH', '/tickets/{{nuevo_id}}', T('pm.test("409 Conflict", () => pm.response.to.have.status(409));'), body={'estado': 'ABIERTO'}),
    req('14 DELETE /tickets/{id} (204)', 'DELETE', '/tickets/{{nuevo_id}}', T('pm.test("204 No Content", () => pm.response.to.have.status(204));')),
    req('15 DELETE repetido (404)', 'DELETE', '/tickets/{{nuevo_id}}', T('pm.test("404 Not Found", () => pm.response.to.have.status(404));')),
    req('16 Inyección SQL en filtro de texto (sin efecto)', 'GET', '/tickets', T(
        'pm.test("200 y 0 resultados: el texto se trató como literal", () => { pm.response.to.have.status(200); pm.expect(pm.response.json().total).to.eql(0); });'),
        query={'repo': "x' OR '1'='1"}),
]
col = {'info': {'name': 'SBD Lab2 - API de tickets', 'schema': 'https://schema.getpostman.com/json/collection/v2.1.0/collection.json'},
       'variable': [{'key': 'baseUrl', 'value': 'http://127.0.0.1:8000'}], 'item': items}
json.dump(col, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'postman_collection.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=2)
print('colección con', len(items), 'peticiones')
