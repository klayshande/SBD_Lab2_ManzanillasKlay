#!/usr/bin/env python3
"""Pipeline ETL - Laboratorio 2 (SBD).
Extrae 3 fuentes heterogéneas (CSV, JSON, API pública de GitHub), limpia/normaliza/deduplica/valida
integridad referencial y carga TODO en una única transacción (BEGIN / COMMIT / ROLLBACK).
Uso:  python etl/etl.py [--reset] [--api auto|live|snapshot] [--simulate-failure]
"""
import argparse, json, logging, os, re, sys, time, unicodedata
import datetime as dt
import pandas as pd
import requests
from sqlalchemy import text

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from common.db import get_engine

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
DATA = os.path.join(ROOT, 'data')
RUN_ID = dt.datetime.now().strftime('%Y%m%d_%H%M%S')
os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs'), exist_ok=True)
LOGFILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs', f'etl_{RUN_ID}.log')
logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)-7s | %(message)s', datefmt='%H:%M:%S',
                    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(LOGFILE, encoding='utf8')])
log = logging.getLogger('etl')

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]{2,}$')
PAIS_ISO = {'ecuador': 'EC', 'colombia': 'CO', 'peru': 'PE', 'mexico': 'MX', 'espana': 'ES', 'argentina': 'AR', 'chile': 'CL'}
PRIO_MAP = {'BAJA': 'BAJA', 'MEDIA': 'MEDIA', 'ALTA': 'ALTA', 'CRITICA': 'CRITICA', 'URGENTE': 'CRITICA'}
EST_MAP = {'ABIERTO': 'ABIERTO', 'EN_PROGRESO': 'EN_PROGRESO', 'RESUELTO': 'RESUELTO', 'CERRADO': 'CERRADO'}


def sin_tildes(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


class Metrics(dict):
    def __init__(self, fuente):
        super().__init__(fuente=fuente, leidos=0, normalizados=0, depurados=0, rechazados=0, insertados=0)


# ------------------------------------------------------------------ EXTRACT
def extract_csv(path):
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf8')
    log.info('[EXTRACT][CSV ] %s -> %d filas, columnas=%s', os.path.basename(path), len(df), list(df.columns))
    return df


def extract_json(path):
    doc = json.load(open(path, encoding='utf8'))
    miembros = []
    for eq in doc['equipos']:
        for m in eq['miembros']:
            miembros.append(dict(m, equipo=eq['equipo'], area=eq['area']))
    log.info('[EXTRACT][JSON] %s -> %d equipos, %d miembros', os.path.basename(path), len(doc['equipos']), len(miembros))
    return miembros


def extract_api(org, mode, snapshot):
    url = f'https://api.github.com/orgs/{org}/repos'
    def live():
        last = None
        for intento in range(1, 4):
            try:
                r = requests.get(url, params={'per_page': 100, 'type': 'public', 'sort': 'full_name'}, timeout=20,
                                 headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'sbd-lab2-etl'})
                if r.status_code == 200:
                    return r.json()
                last = f'HTTP {r.status_code}: {r.json().get("message", "")[:80] if r.headers.get("content-type", "").startswith("application/json") else ""}'
            except requests.RequestException as e:
                last = str(e)
            log.warning('[EXTRACT][API ] intento %d/3 fallido (%s)', intento, last)
            time.sleep(2 * intento)
        raise RuntimeError(f'API no disponible: {last}')
    data = None
    if mode in ('auto', 'live'):
        try:
            data = live()
            json.dump(data, open(snapshot, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
            log.info('[EXTRACT][API ] GET %s -> %d repositorios (respuesta en vivo; snapshot actualizado)', url, len(data))
        except RuntimeError as e:
            if mode == 'live':
                raise
            log.warning('[EXTRACT][API ] %s -> se usa el snapshot local %s', e, os.path.basename(snapshot))
    if data is None:
        data = json.load(open(snapshot, encoding='utf8'))
        log.info('[EXTRACT][API ] snapshot %s -> %d repositorios', os.path.basename(snapshot), len(data))
    return data


# ------------------------------------------------------------------ TRANSFORM
def transform_api(raw):
    m, rej, rows = Metrics('API'), [], []
    m['leidos'] = len(raw)
    vistos = set()
    for r in raw:
        ref = str(r.get('full_name') or r.get('id') or '?')
        if not r.get('id') or not r.get('full_name') or not r.get('created_at'):
            rej.append(('API', ref, 'campos obligatorios ausentes (id/full_name/created_at)')); continue
        if r['id'] in vistos:
            m['depurados'] += 1; continue
        vistos.add(r['id'])
        est, frk = r.get('stargazers_count', 0) or 0, r.get('forks_count', 0) or 0
        if est < 0 or frk < 0:
            rej.append(('API', ref, 'estrellas/forks negativos')); continue
        try:
            creado = dt.datetime.strptime(r['created_at'], '%Y-%m-%dT%H:%M:%SZ')
        except ValueError:
            rej.append(('API', ref, 'created_at con formato inválido')); continue
        desc = (r.get('description') or None)
        rows.append(dict(github_id=int(r['id']), nombre_completo=r['full_name'], descripcion=desc[:500] if desc else None,
                         lenguaje=(r.get('language') or None), estrellas=int(est), forks=int(frk), creado_en=creado, url=r.get('html_url') or f"https://github.com/{r['full_name']}"))
        m['normalizados'] += 1 if (desc is None or r.get('language') is None) else 0
    m['rechazados'] = len(rej)
    return pd.DataFrame(rows), rej, m


def transform_json(miembros):
    m, rej, rows = Metrics('JSON'), [], []
    m['leidos'] = len(miembros)
    vistos_u, vistos_e = set(), set()
    for x in miembros:
        u = (x.get('usuario') or '').strip()
        if not u:
            rej.append(('JSON', '?', 'usuario vacío')); continue
        if u in vistos_u:
            m['depurados'] += 1; continue          # duplicado: se conserva la primera aparición
        email = (x.get('email') or '').strip().lower()
        if not email:
            rej.append(('JSON', u, 'email faltante (NOT NULL)')); continue
        if not EMAIL_RE.match(email):
            rej.append(('JSON', u, 'email con formato inválido')); continue
        if email in vistos_e:
            m['depurados'] += 1; continue
        pais_raw = (x.get('pais') or '').strip()
        pais = pais_raw.upper() if len(pais_raw) == 2 else PAIS_ISO.get(sin_tildes(pais_raw).lower())
        if not pais:
            rej.append(('JSON', u, f'país no reconocido: {pais_raw!r}')); continue
        equipo = ' '.join(w.upper() if len(w) <= 2 else w.capitalize() for w in (x.get('equipo') or '').split())
        norm = (pais != pais_raw) or (equipo != x.get('equipo')) or (email != x.get('email'))
        vistos_u.add(u); vistos_e.add(email)
        rows.append(dict(usuario=u, nombre=x['nombre'].strip(), email=email, pais=pais, equipo=equipo, area=x['area'].strip()))
        m['normalizados'] += 1 if norm else 0
    m['rechazados'] = len(rej)
    df = pd.DataFrame(rows)
    return df[['equipo', 'area']].drop_duplicates('equipo').reset_index(drop=True), df, rej, m


def _fecha(s):
    s = (s or '').strip()
    if not s:
        return None, False
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
        return dt.datetime.strptime(s, '%Y-%m-%d').date(), False
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}', s):
        return dt.datetime.strptime(s, '%d/%m/%Y').date(), True
    raise ValueError(s)


def transform_csv(df, repos_ok, devs_ok):
    m, rej, out = Metrics('CSV'), [], []
    m['leidos'] = len(df)
    vistos = set()
    for r in df.itertuples(index=False):
        ref = f'id_ticket={r.id_ticket}'
        if not re.fullmatch(r'\d+', r.id_ticket.strip()):
            rej.append(('CSV', ref, 'id_ticket no numérico')); continue
        tid = int(r.id_ticket)
        if tid in vistos:
            m['depurados'] += 1; continue           # duplicado por clave: se conserva la primera aparición
        vistos.add(tid)
        titulo = r.titulo.strip()
        if not titulo:
            rej.append(('CSV', ref, 'titulo nulo/vacío')); continue
        try:
            fc, c1 = _fecha(r.fecha_creacion); fz, c2 = _fecha(r.fecha_cierre)
            if fc is None: raise ValueError('vacía')
        except ValueError:
            rej.append(('CSV', ref, 'fecha inválida o con formato desconocido')); continue
        hs = r.horas_estimadas.strip()
        c3 = ',' in hs
        try:
            horas = float(hs.replace(',', '.'))
            if horas <= 0: raise ValueError
        except ValueError:
            rej.append(('CSV', ref, 'horas_estimadas inválidas (no numérico o <= 0)')); continue
        prio = PRIO_MAP.get(sin_tildes(r.prioridad.strip()).upper())
        est = EST_MAP.get(sin_tildes(r.estado.strip()).upper().replace(' ', '_'))
        if prio is None or est is None:
            rej.append(('CSV', ref, 'prioridad/estado fuera de dominio')); continue
        if fz is not None and fz < fc:
            rej.append(('CSV', ref, 'fecha_cierre anterior a fecha_creacion')); continue
        if (est in ('RESUELTO', 'CERRADO')) != (fz is not None):
            rej.append(('CSV', ref, 'estado inconsistente con fecha_cierre')); continue
        repo = r.repositorio.strip()
        if repo not in repos_ok:
            rej.append(('CSV', ref, f'integridad referencial: repositorio inexistente ({repo or "vacío"})')); continue
        dev = r.asignado_a.strip()
        if dev not in devs_ok:
            rej.append(('CSV', ref, f'integridad referencial: desarrollador inexistente ({dev})')); continue
        norm = c1 or c2 or c3 or prio != r.prioridad or est != r.estado
        m['normalizados'] += 1 if norm else 0
        out.append((tid, repo, dev, titulo[:200], prio, est, fc, fz, round(horas, 2)))
    m['rechazados'] = len(rej)
    return pd.DataFrame(out, columns=['id_ticket', 'repositorio', 'usuario', 'titulo', 'prioridad', 'estado', 'fecha_creacion', 'fecha_cierre', 'horas']), rej, m


# ------------------------------------------------------------------ LOAD
def count_tables(conn):
    return {t: conn.execute(text(f'SELECT COUNT(*) FROM {t}')).scalar() for t in
            ['lenguaje', 'repositorio', 'equipo', 'desarrollador', 'ticket', 'etl_rechazo', 'etl_metrica']}


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def load(engine, repos, equipos, devs, tickets, rechazos, metricas, reset, simulate_failure):
    with engine.begin() as conn:                       # BEGIN ... COMMIT (o ROLLBACK ante cualquier excepción)
        antes = count_tables(conn)
        log.info('[LOAD] BEGIN  | filas antes: %s', antes)
        if any(antes[t] for t in ('repositorio', 'equipo', 'desarrollador', 'ticket')) and not reset:
            raise RuntimeError('las tablas destino ya contienen datos; use --reset para recargar')
        if reset:
            for t in ('ticket', 'desarrollador', 'repositorio', 'equipo', 'lenguaje', 'etl_rechazo', 'etl_metrica'):
                conn.execute(text(f'DELETE FROM {t}'))
            log.info('[LOAD] --reset: tablas vaciadas dentro de la transacción')
        # 1) lenguajes
        langs = sorted(set(repos['lenguaje'].dropna()))
        conn.execute(text('INSERT INTO lenguaje (nombre) VALUES (:n)'), [{'n': l} for l in langs])
        lang_id = {n: i for i, n in conn.execute(text('SELECT id_lenguaje, nombre FROM lenguaje')).all()}
        # 2) repositorios
        conn.execute(text('INSERT INTO repositorio (github_id,nombre_completo,descripcion,id_lenguaje,estrellas,forks,creado_en,url) '
                          'VALUES (:g,:n,:d,:l,:e,:f,:c,:u)'),
                     [dict(g=r.github_id, n=r.nombre_completo, d=r.descripcion, l=lang_id.get(r.lenguaje), e=r.estrellas, f=r.forks, c=r.creado_en, u=r.url)
                      for r in repos.itertuples()])
        repo_id = {n: i for i, n in conn.execute(text('SELECT id_repositorio, nombre_completo FROM repositorio')).all()}
        # 3) equipos y 4) desarrolladores
        conn.execute(text('INSERT INTO equipo (nombre, area) VALUES (:n,:a)'), [dict(n=r.equipo, a=r.area) for r in equipos.itertuples()])
        eq_id = {n: i for i, n in conn.execute(text('SELECT id_equipo, nombre FROM equipo')).all()}
        conn.execute(text('INSERT INTO desarrollador (usuario,nombre,email,pais,id_equipo) VALUES (:u,:n,:e,:p,:q)'),
                     [dict(u=r.usuario, n=r.nombre, e=r.email, p=r.pais, q=eq_id[r.equipo]) for r in devs.itertuples()])
        dev_id = {u: i for i, u in conn.execute(text('SELECT id_desarrollador, usuario FROM desarrollador')).all()}
        log.info('[LOAD] dimensiones cargadas: %d lenguajes, %d repositorios, %d equipos, %d desarrolladores', len(langs), len(repo_id), len(eq_id), len(dev_id))
        if simulate_failure:
            raise RuntimeError('FALLO SIMULADO (--simulate-failure) tras cargar las dimensiones y antes de los tickets')
        # 5) tickets en lotes
        filas = [dict(i=r.id_ticket, r=repo_id[r.repositorio], d=dev_id[r.usuario], t=r.titulo, p=r.prioridad, e=r.estado, fc=r.fecha_creacion, fz=r.fecha_cierre, h=r.horas)
                 for r in tickets.itertuples()]
        sql = text('INSERT INTO ticket (id_ticket,id_repositorio,id_desarrollador,titulo,prioridad,estado,fecha_creacion,fecha_cierre,horas_estimadas) '
                   'VALUES (:i,:r,:d,:t,:p,:e,:fc,:fz,:h)')
        for lote in chunks(filas, 5000):
            conn.execute(sql, lote)
        # 6) cuarentena y métricas
        for lote in chunks([dict(e=RUN_ID, f=f, r=ref, m=mot) for f, ref, mot in rechazos], 2000):
            conn.execute(text('INSERT INTO etl_rechazo (ejecucion,fuente,referencia,motivo) VALUES (:e,:f,:r,:m)'), lote)
        for m in metricas:
            conn.execute(text('INSERT INTO etl_metrica (ejecucion,fuente,leidos,normalizados,depurados,rechazados,insertados) VALUES (:e,:f,:l,:n,:d,:r,:i)'),
                         dict(e=RUN_ID, f=m['fuente'], l=m['leidos'], n=m['normalizados'], d=m['depurados'], r=m['rechazados'], i=m['insertados']))
        despues = count_tables(conn)
        log.info('[LOAD] COMMIT | filas después: %s', despues)
    return antes, despues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--reset', action='store_true'); ap.add_argument('--api', default='auto', choices=['auto', 'live', 'snapshot'])
    ap.add_argument('--simulate-failure', action='store_true'); ap.add_argument('--org', default=os.getenv('GITHUB_ORG', 'pallets'))
    ap.add_argument('--snapshot', default=os.path.join(DATA, 'github_repos_snapshot.json'))
    a = ap.parse_args()
    t0 = time.time()
    log.info('==== ETL SBD-Lab2 | ejecución %s ====', RUN_ID)
    raw_csv = extract_csv(os.path.join(DATA, 'tickets.csv'))
    raw_json = extract_json(os.path.join(DATA, 'equipos_desarrolladores.json'))
    raw_api = extract_api(a.org, a.api, a.snapshot)
    repos, rej_api, m_api = transform_api(raw_api)
    equipos, devs, rej_json, m_json = transform_json(raw_json)
    tickets, rej_csv, m_csv = transform_csv(raw_csv, set(repos['nombre_completo']), set(devs['usuario']))
    m_api['insertados'], m_json['insertados'], m_csv['insertados'] = len(repos), len(devs), len(tickets)
    rechazos = rej_api + rej_json + rej_csv
    for m in (m_api, m_json, m_csv):
        assert m['leidos'] == m['depurados'] + m['rechazados'] + m['insertados'], f'balance de registros roto en {m["fuente"]}'
        log.info('[TRANSFORM][%-4s] leídos=%d normalizados=%d depurados(duplicados)=%d rechazados=%d insertados=%d', m['fuente'], m['leidos'], m['normalizados'], m['depurados'], m['rechazados'], m['insertados'])
    pd.DataFrame(rechazos, columns=['fuente', 'referencia', 'motivo']).to_csv(os.path.join(DATA, 'rechazados_cuarentena.csv'), index=False, encoding='utf8')
    ok = True
    try:
        antes, despues = load(get_engine(), repos, equipos, devs, tickets, rechazos, [m_api, m_json, m_csv], a.reset, a.simulate_failure)
    except Exception as e:
        ok = False
        log.error('[LOAD] ROLLBACK | %s', e)
        with get_engine().connect() as c:
            log.info('[LOAD] filas tras el ROLLBACK: %s', count_tables(c))
    resumen = dict(ejecucion=RUN_ID, exito=ok, segundos=round(time.time() - t0, 2), metricas=[m_api, m_json, m_csv], rechazos_por_motivo=pd.Series([m for _, _, m in rechazos]).str.replace(r'\(.*\)', '', regex=True).str.strip().value_counts().to_dict())
    json.dump(resumen, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'metrics_last.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    log.info('==== ETL %s en %.2f s | log: %s ====', 'FINALIZADO' if ok else 'ABORTADO (rollback)', time.time() - t0, os.path.relpath(LOGFILE, ROOT))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
