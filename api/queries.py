"""Consultas SQL de la API. Todas usan parámetros enlazados (:nombre): ningún valor del usuario se concatena en el SQL.
Los únicos fragmentos dinámicos son cláusulas fijas elegidas por el servidor (lista blanca)."""

SELECT_TICKET = """
SELECT t.id_ticket, t.id_repositorio, r.nombre_completo AS repositorio, t.id_desarrollador, d.usuario AS asignado_a,
       t.titulo, t.prioridad, t.estado, t.fecha_creacion, t.fecha_cierre, t.horas_estimadas
FROM ticket t
JOIN repositorio r   ON r.id_repositorio   = t.id_repositorio
JOIN desarrollador d ON d.id_desarrollador = t.id_desarrollador
"""

LIST_ORDER = " ORDER BY t.fecha_creacion DESC, t.id_ticket DESC LIMIT :limit OFFSET :offset"

COUNT_SQL = "SELECT COUNT(*) FROM ticket t JOIN repositorio r ON r.id_repositorio = t.id_repositorio"

REPORT_SQL = """
SELECT e.nombre AS equipo,
       COUNT(*)                                              AS total_tickets,
       SUM(t.estado IN ('ABIERTO','EN_PROGRESO'))            AS abiertos,
       ROUND(SUM(t.horas_estimadas), 1)                      AS horas_estimadas_total,
       ROUND(AVG(DATEDIFF(t.fecha_cierre, t.fecha_creacion)), 1) AS dias_promedio_resolucion
FROM ticket t
JOIN desarrollador d ON d.id_desarrollador = t.id_desarrollador
JOIN equipo e        ON e.id_equipo        = d.id_equipo
JOIN repositorio r   ON r.id_repositorio   = t.id_repositorio
"""
REPORT_GROUP = " GROUP BY e.id_equipo, e.nombre ORDER BY total_tickets DESC"

INSERT_TICKET = """
INSERT INTO ticket (id_repositorio, id_desarrollador, titulo, prioridad, estado, fecha_creacion, fecha_cierre, horas_estimadas)
VALUES (:id_repositorio, :id_desarrollador, :titulo, :prioridad, :estado, :fecha_creacion, :fecha_cierre, :horas_estimadas)
"""

# lista blanca de columnas actualizables por PATCH
PATCH_COLUMNS = ('id_desarrollador', 'titulo', 'prioridad', 'estado', 'fecha_cierre', 'horas_estimadas')


def build_filters(estado=None, prioridad=None, repo=None, desde=None, hasta=None):
    """Devuelve (WHERE, params) con marcadores :param; los valores nunca se interpolan."""
    cond, params = [], {}
    if estado:
        cond.append("t.estado = :estado"); params['estado'] = estado
    if prioridad:
        cond.append("t.prioridad = :prioridad"); params['prioridad'] = prioridad
    if repo:
        cond.append("r.nombre_completo = :repo"); params['repo'] = repo
    if desde:
        cond.append("t.fecha_creacion >= :desde"); params['desde'] = desde
    if hasta:
        cond.append("t.fecha_creacion <= :hasta"); params['hasta'] = hasta
    return (" WHERE " + " AND ".join(cond)) if cond else "", params
