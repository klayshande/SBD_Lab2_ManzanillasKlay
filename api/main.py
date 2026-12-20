"""API REST - Laboratorio 2 (SBD). FastAPI + SQLAlchemy (pool de conexiones) + MySQL.
Ejecutar:  uvicorn api.main:app --reload --port 8000     (documentación: /docs  y  /openapi.json)"""
import os, sys, re
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, Response, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common.db import get_engine
from api import queries as Q

engine = get_engine(pool_size=5)          # pool de conexiones reutilizable (no se abre una conexión por petición)
app = FastAPI(title='SBD Lab2 - API de tickets de desarrollo', version='1.0.0',
              description='Integración de fuentes heterogéneas (CSV, JSON, API GitHub) expuesta mediante una API REST con consultas parametrizadas.')


class Prioridad(str, Enum):
    BAJA = 'BAJA'; MEDIA = 'MEDIA'; ALTA = 'ALTA'; CRITICA = 'CRITICA'


class Estado(str, Enum):
    ABIERTO = 'ABIERTO'; EN_PROGRESO = 'EN_PROGRESO'; RESUELTO = 'RESUELTO'; CERRADO = 'CERRADO'


class TicketIn(BaseModel):
    id_repositorio: int = Field(gt=0, examples=[1])
    id_desarrollador: int = Field(gt=0, examples=[5])
    titulo: str = Field(min_length=3, max_length=200, examples=['Corregir el manejo de sesiones'])
    prioridad: Prioridad = Prioridad.MEDIA
    estado: Estado = Estado.ABIERTO
    fecha_creacion: date = Field(examples=['2026-12-01'])
    fecha_cierre: Optional[date] = None
    horas_estimadas: Decimal = Field(gt=0, max_digits=6, decimal_places=2, examples=[8.5])


class TicketPatch(BaseModel):
    id_desarrollador: Optional[int] = Field(default=None, gt=0)
    titulo: Optional[str] = Field(default=None, min_length=3, max_length=200)
    prioridad: Optional[Prioridad] = None
    estado: Optional[Estado] = None
    fecha_cierre: Optional[date] = None
    horas_estimadas: Optional[Decimal] = Field(default=None, gt=0, max_digits=6, decimal_places=2)

    @model_validator(mode='after')
    def al_menos_un_campo(self):
        if not self.model_fields_set:
            raise ValueError('debe enviar al menos un campo a modificar')
        return self


class LoteIn(BaseModel):
    tickets: List[TicketIn] = Field(min_length=1, max_length=100)


# ----------------------------------------------------------------- manejo de errores
@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    detalle = [{'campo': '.'.join(str(x) for x in e['loc'][1:]) or e['loc'][0], 'error': e['msg']} for e in exc.errors()]
    return JSONResponse(status_code=400, content={'error': 'Solicitud inválida', 'detalle': detalle})


def integrity_error(e: DBAPIError, indice: Optional[int] = None) -> HTTPException:
    code = e.orig.args[0] if getattr(e, 'orig', None) and e.orig.args else 0
    msg = str(e.orig.args[1]) if getattr(e, 'orig', None) and len(e.orig.args) > 1 else str(e)
    if code == 1452:
        motivo = 'integridad referencial: el repositorio o el desarrollador indicado no existe'
    elif code == 1062:
        motivo = 'registro duplicado'
    elif code == 3819:
        c = re.search(r"'(\w+)'", msg)
        motivo = f"regla de negocio violada (CHECK {c.group(1) if c else ''})"
    elif code == 1451:
        motivo = 'el registro está referenciado por otros datos'
    else:
        return HTTPException(status_code=500, detail='error interno de base de datos')
    det = {'error': 'Conflicto', 'motivo': motivo, 'codigo_mysql': code}
    if indice is not None:
        det['indice_en_lote'] = indice; det['transaccion'] = 'ROLLBACK: no se insertó ningún ticket del lote'
    return HTTPException(status_code=409, detail=det)


def fila(r):
    d = dict(r._mapping)
    for k in ('fecha_creacion', 'fecha_cierre'):
        d[k] = d[k].isoformat() if d.get(k) else None
    d['horas_estimadas'] = float(d['horas_estimadas'])
    return d


# ----------------------------------------------------------------- endpoints
@app.get('/health', tags=['sistema'])
def health():
    with engine.connect() as c:
        c.execute(text('SELECT 1'))
    return {'estado': 'ok'}


@app.get('/tickets', tags=['tickets'], summary='1. Listado paginado y filtrado')
def listar_tickets(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), estado: Optional[Estado] = None,
                   prioridad: Optional[Prioridad] = None, repo: Optional[str] = Query(None, max_length=120),
                   desde: Optional[date] = None, hasta: Optional[date] = None):
    where, params = Q.build_filters(estado.value if estado else None, prioridad.value if prioridad else None, repo, desde, hasta)
    with engine.connect() as c:
        total = c.execute(text(Q.COUNT_SQL + where), params).scalar()
        rows = c.execute(text(Q.SELECT_TICKET + where + Q.LIST_ORDER), dict(params, limit=page_size, offset=(page - 1) * page_size)).all()
    return {'page': page, 'page_size': page_size, 'total': total, 'paginas': -(-total // page_size), 'items': [fila(r) for r in rows]}


@app.get('/tickets/{id_ticket}', tags=['tickets'], summary='2. Consulta por identificador')
def obtener_ticket(id_ticket: int):
    with engine.connect() as c:
        r = c.execute(text(Q.SELECT_TICKET + ' WHERE t.id_ticket = :id'), {'id': id_ticket}).first()
    if not r:
        raise HTTPException(status_code=404, detail={'error': 'No encontrado', 'id_ticket': id_ticket})
    return fila(r)


@app.get('/reportes/carga-equipos', tags=['reportes'], summary='3. Reporte analítico (JOIN + agregaciones)')
def reporte_equipos(estado: Optional[Estado] = None, prioridad: Optional[Prioridad] = None, desde: Optional[date] = None, hasta: Optional[date] = None):
    where, params = Q.build_filters(estado.value if estado else None, prioridad.value if prioridad else None, None, desde, hasta)
    with engine.connect() as c:
        rows = c.execute(text(Q.REPORT_SQL + where + Q.REPORT_GROUP), params).all()
    out = []
    for r in rows:
        d = dict(r._mapping)
        out.append({k: (int(v) if k in ('total_tickets', 'abiertos') and v is not None else float(v) if isinstance(v, Decimal) else v) for k, v in d.items()})
    return {'filtros': {k: str(v) for k, v in params.items()}, 'equipos': out}


@app.post('/tickets', status_code=201, tags=['tickets'], summary='4. Crear ticket (transaccional)')
def crear_ticket(t: TicketIn, response: Response):
    try:
        with engine.begin() as c:                      # BEGIN ... COMMIT / ROLLBACK automático
            nuevo = c.execute(text(Q.INSERT_TICKET), t.model_dump(mode='python')).lastrowid
            r = c.execute(text(Q.SELECT_TICKET + ' WHERE t.id_ticket = :id'), {'id': nuevo}).first()
    except (IntegrityError, OperationalError) as e:
        raise integrity_error(e)
    response.headers['Location'] = f'/tickets/{nuevo}'
    return fila(r)


@app.post('/tickets/lote', status_code=201, tags=['tickets'], summary='4b. Crear varios tickets: todo o nada (ROLLBACK)')
def crear_lote(lote: LoteIn):
    ids = []
    try:
        with engine.begin() as c:
            for i, t in enumerate(lote.tickets):
                try:
                    ids.append(c.execute(text(Q.INSERT_TICKET), t.model_dump(mode='python')).lastrowid)
                except (IntegrityError, OperationalError) as e:
                    raise integrity_error(e, indice=i)   # la excepción hace que engine.begin() ejecute ROLLBACK
    except HTTPException:
        raise
    return {'creados': len(ids), 'ids': ids}


@app.patch('/tickets/{id_ticket}', tags=['tickets'], summary='5. Actualización parcial')
def actualizar_ticket(id_ticket: int, cambios: TicketPatch):
    datos = cambios.model_dump(exclude_unset=True, mode='python')
    sets = [f'{c} = :{c}' for c in Q.PATCH_COLUMNS if c in datos]     # nombres de columna tomados de una lista blanca
    try:
        with engine.begin() as c:
            if not c.execute(text('SELECT id_ticket FROM ticket WHERE id_ticket = :id FOR UPDATE'), {'id': id_ticket}).first():
                raise HTTPException(status_code=404, detail={'error': 'No encontrado', 'id_ticket': id_ticket})
            c.execute(text(f"UPDATE ticket SET {', '.join(sets)} WHERE id_ticket = :id"), dict(datos, id=id_ticket))
            r = c.execute(text(Q.SELECT_TICKET + ' WHERE t.id_ticket = :id'), {'id': id_ticket}).first()
    except (IntegrityError, OperationalError) as e:
        raise integrity_error(e)
    return fila(r)


@app.delete('/tickets/{id_ticket}', status_code=204, tags=['tickets'], summary='6. Eliminación')
def eliminar_ticket(id_ticket: int):
    with engine.begin() as c:
        n = c.execute(text('DELETE FROM ticket WHERE id_ticket = :id'), {'id': id_ticket}).rowcount
    if n == 0:
        raise HTTPException(status_code=404, detail={'error': 'No encontrado', 'id_ticket': id_ticket})
    return Response(status_code=204)
