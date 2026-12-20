"""Genera las fuentes locales del Laboratorio 2 (reproducible, semilla fija).
  - data/tickets.csv                (>= 30 000 filas, con defectos de calidad inyectados a propósito)
  - data/equipos_desarrolladores.json (equipos y desarrolladores, con defectos)
  - data/defectos_inyectados.json   (manifiesto: cuántos defectos de cada tipo se inyectaron)
Los nombres de repositorios se toman de data/github_repos_snapshot.json si existe
(respuesta real de la API de GitHub); de lo contrario se usa una lista por defecto.
"""
import csv, json, random, os, datetime as dt
random.seed(2026)
HERE = os.path.dirname(os.path.abspath(__file__))
N_VALID = 30000

# ---------------- repositorios (catálogo que vendrá de la API) ----------------
snap = os.path.join(HERE, 'github_repos_snapshot.json')
if os.path.exists(snap):
    repos = [r['full_name'] for r in json.load(open(snap, encoding='utf8'))]
else:
    repos = ['pallets/flask', 'pallets/click', 'pallets/jinja', 'pallets/werkzeug', 'pallets/itsdangerous', 'pallets/markupsafe']

# ---------------- equipos y desarrolladores (JSON) ----------------
EQUIPOS = [('Backend', 'Servicios'), ('Frontend', 'Experiencia de usuario'), ('DevOps', 'Infraestructura'),
           ('QA', 'Calidad'), ('Datos', 'Analítica'), ('Seguridad', 'Ciberseguridad')]
NOMBRES = ['Andrés', 'María', 'José', 'Lucía', 'Carlos', 'Valeria', 'Diego', 'Camila', 'Luis', 'Daniela', 'Mateo', 'Sofía', 'Jorge', 'Paula', 'Felipe',
           'Gabriela', 'Pablo', 'Natalia', 'Santiago', 'Fernanda']
APELLIDOS = ['Gómez', 'Paredes', 'Cevallos', 'Andrade', 'Salazar', 'Intriago', 'Mejía', 'Cedeño', 'Torres', 'Macías', 'Vera', 'Zambrano', 'Reinoso',
             'Aymacana', 'Loor', 'Mora', 'Quillupangui', 'Naranjo', 'Chávez', 'Villacís']
PAISES = ['EC', 'CO', 'PE', 'MX', 'ES', 'AR', 'CL']
PAIS_NOMBRE = {'EC': 'Ecuador', 'CO': 'Colombia', 'PE': 'Perú', 'MX': 'México', 'ES': 'España', 'AR': 'Argentina', 'CL': 'Chile'}

def sin_tildes(s):
    return s.lower().translate(str.maketrans('áéíóúñ', 'aeioun'))

devs = []
usados = set()
while len(devs) < 60:
    n, a = random.choice(NOMBRES), random.choice(APELLIDOS)
    u = f"{sin_tildes(n)[0]}{sin_tildes(a)}{random.randint(1, 99)}"
    if u in usados:
        continue
    usados.add(u)
    devs.append(dict(usuario=u, nombre=f"{n} {a}", email=f"{u}@devops-ec.example.com",
                     pais=random.choice(PAISES), equipo=EQUIPOS[len(devs) % 6][0]))
json_defects = {'usuario_duplicado': 0, 'email_faltante': 0, 'email_invalido': 0, 'pais_como_nombre(normalizable)': 0, 'equipo_con_formato_distinto(normalizable)': 0}
equipos_json = []
for nom, area in EQUIPOS:
    equipos_json.append(dict(equipo=nom, area=area, miembros=[]))
valid_dev_users = [d['usuario'] for d in devs]
bad = []
for i, d in enumerate(devs):
    m = dict(usuario=d['usuario'], nombre=d['nombre'], email=d['email'], pais=d['pais'])
    idx = [e[0] for e in EQUIPOS].index(d['equipo'])
    # normalizables
    if i % 11 == 0:
        m['pais'] = PAIS_NOMBRE[d['pais']]; json_defects['pais_como_nombre(normalizable)'] += 1
    equipos_json[idx]['miembros'].append(m)
# defectos rechazables (se agregan al final de cada equipo)
for k in range(3):   # email faltante
    equipos_json[k]['miembros'].append(dict(usuario=f"sinemail{k}", nombre=f"Sin Correo {k}", email=None, pais='EC')); json_defects['email_faltante'] += 1
for k in range(2):   # email inválido
    equipos_json[k + 2]['miembros'].append(dict(usuario=f"mailmalo{k}", nombre=f"Correo Malo {k}", email=f"correo-invalido-{k}", pais='CO')); json_defects['email_invalido'] += 1
for k in range(3):   # usuario duplicado
    src = devs[k * 7]
    equipos_json[(k + 1) % 6]['miembros'].append(dict(usuario=src['usuario'], nombre=src['nombre'], email=src['email'], pais=src['pais'])); json_defects['usuario_duplicado'] += 1
for k, e in enumerate(equipos_json):
    if k % 3 == 1:
        e['equipo'] = e['equipo'].upper() + ' '; json_defects['equipo_con_formato_distinto(normalizable)'] += 1
json.dump(dict(generado='2026-12', origen='sintético', equipos=equipos_json), open(os.path.join(HERE, 'equipos_desarrolladores.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)

# ---------------- tickets (CSV) ----------------
ACCIONES = ['Error al', 'Fallo en', 'Mejorar', 'Documentar', 'Refactorizar', 'Optimizar', 'Corregir', 'Agregar soporte para']
OBJETOS = ['la autenticación', 'el enrutador', 'el manejo de cookies', 'las plantillas', 'la carga de archivos', 'el middleware', 'las pruebas unitarias',
           'la configuración', 'el manejo de sesiones', 'los mensajes de error', 'la compatibilidad con Python', 'el rendimiento de consultas', 'la CLI', 'el despliegue']
PRIO = ['BAJA', 'MEDIA', 'ALTA', 'CRITICA']; PRIO_W = [30, 40, 22, 8]
EST = ['ABIERTO', 'EN_PROGRESO', 'RESUELTO', 'CERRADO']; EST_W = [20, 15, 25, 40]
PRIO_VAR = {'BAJA': ['baja', 'Baja ', 'BAJA'], 'MEDIA': ['media', 'Media', ' MEDIA'], 'ALTA': ['alta', 'Alta ', 'ALTA'], 'CRITICA': ['crítica', 'Critica', 'CRITICA', 'urgente']}
EST_VAR = {'ABIERTO': ['abierto', 'Abierto', 'ABIERTO '], 'EN_PROGRESO': ['en progreso', 'En Progreso', 'EN_PROGRESO'],
           'RESUELTO': ['resuelto', 'Resuelto', 'RESUELTO '], 'CERRADO': ['cerrado', 'Cerrado', 'CERRADO']}
D0, D1 = dt.date(2024, 1, 1), dt.date(2026, 11, 30)
def rdate():
    return D0 + dt.timedelta(days=random.randint(0, (D1 - D0).days))

rows = []
manif = {k: 0 for k in ['duplicado_exacto', 'id_duplicado_distinto_contenido', 'titulo_nulo', 'fecha_invalida', 'cierre_antes_de_creacion', 'horas_invalidas',
                        'repositorio_inexistente', 'desarrollador_inexistente', 'estado_cierre_inconsistente',
                        'normalizable_prioridad', 'normalizable_estado', 'normalizable_fecha_ddmmyyyy', 'normalizable_horas_coma']}
for i in range(1, N_VALID + 1):
    f = rdate(); est = random.choices(EST, EST_W)[0]
    fc = None if est in ('ABIERTO', 'EN_PROGRESO') else f + dt.timedelta(days=random.randint(0, 60))
    if fc and fc > dt.date(2026, 12, 18): fc = dt.date(2026, 12, 18)
    if fc and fc < f: fc = f
    pr = random.choices(PRIO, PRIO_W)[0]; h = round(random.uniform(0.5, 40), 1)
    r = dict(id_ticket=str(i), repositorio=random.choice(repos), asignado_a=random.choice(valid_dev_users),
             titulo=f"{random.choice(ACCIONES)} {random.choice(OBJETOS)}", prioridad=pr, estado=est,
             fecha_creacion=f.isoformat(), fecha_cierre=fc.isoformat() if fc else '', horas_estimadas=str(h))
    # variaciones normalizables
    if random.random() < 0.18: r['prioridad'] = random.choice(PRIO_VAR[pr]); manif['normalizable_prioridad'] += 1
    if random.random() < 0.18: r['estado'] = random.choice(EST_VAR[est]); manif['normalizable_estado'] += 1
    if random.random() < 0.12:
        r['fecha_creacion'] = f.strftime('%d/%m/%Y')
        if fc: r['fecha_cierre'] = fc.strftime('%d/%m/%Y')
        manif['normalizable_fecha_ddmmyyyy'] += 1
    if random.random() < 0.10: r['horas_estimadas'] = str(h).replace('.', ','); manif['normalizable_horas_coma'] += 1
    rows.append(r)

def pick(excl=()):
    while True:
        k = random.randint(0, N_VALID - 1)
        if k not in excl: return k
base = list(rows)
def add_defects(kind, n, mut):
    for _ in range(n):
        r = dict(base[pick()]); r['id_ticket'] = str(len(rows) + 1000000 + _ + manif[kind] * 0) if kind not in ('duplicado_exacto', 'id_duplicado_distinto_contenido') else r['id_ticket']
        mut(r); rows.append(r)
    manif[kind] += n
nextid = [N_VALID + 1]
def newid(r): r['id_ticket'] = str(nextid[0]); nextid[0] += 1
def m_dup(r): pass
def m_iddup(r): r['titulo'] = 'Contenido distinto con ID repetido'; r['horas_estimadas'] = '3.5'
def m_tnull(r): newid(r); r['titulo'] = random.choice(['', '   '])
def m_fecha(r): newid(r); r['fecha_creacion'] = random.choice(['31/02/2026', 'sin-fecha', '2026-13-45', '99/99/9999'])
def m_cierre(r):
    newid(r); r['estado'] = 'CERRADO'; r['fecha_creacion'] = '2026-06-10'; r['fecha_cierre'] = '2026-05-01'
def m_horas(r): newid(r); r['horas_estimadas'] = random.choice(['0', '-4', 'abc', '', '-0,5'])
def m_repo(r): newid(r); r['repositorio'] = random.choice(['org-fantasma/proyecto-x', 'desconocido/repo', ''])
def m_dev(r): newid(r); r['asignado_a'] = random.choice(['fantasma99', 'usuario_no_existe', 'jdoe0'])
def m_incons(r):
    newid(r)
    if random.random() < 0.5: r['estado'] = 'CERRADO'; r['fecha_cierre'] = ''
    else: r['estado'] = 'ABIERTO'; r['fecha_cierre'] = '2026-07-01'
    r['fecha_creacion'] = '2026-06-01'
for kind, n, f in [('duplicado_exacto', 150, m_dup), ('id_duplicado_distinto_contenido', 60, m_iddup), ('titulo_nulo', 120, m_tnull), ('fecha_invalida', 100, m_fecha),
                   ('cierre_antes_de_creacion', 80, m_cierre), ('horas_invalidas', 90, m_horas), ('repositorio_inexistente', 70, m_repo),
                   ('desarrollador_inexistente', 60, m_dev), ('estado_cierre_inconsistente', 80, m_incons)]:
    for _ in range(n):
        r = dict(base[pick()]); f(r); rows.append(r)
    manif[kind] = n
random.shuffle(rows)   # mezcla las filas defectuosas con las válidas
with open(os.path.join(HERE, 'tickets.csv'), 'w', newline='', encoding='utf8') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
json.dump(dict(filas_csv=len(rows), tickets_validos_base=N_VALID, csv=manif, json=json_defects, repos_usados=repos),
          open(os.path.join(HERE, 'defectos_inyectados.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print('CSV filas:', len(rows), '| defectos CSV:', {k: v for k, v in manif.items()}, '| JSON:', json_defects)
