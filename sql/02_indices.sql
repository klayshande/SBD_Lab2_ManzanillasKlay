-- Índices de optimización sobre las columnas de filtrado de la API (se crean DESPUÉS de medir el rendimiento base)
USE sbd_lab2;
CREATE INDEX idx_ticket_estado_prioridad_fecha ON ticket (estado, prioridad, fecha_creacion);
CREATE INDEX idx_ticket_fecha_creacion ON ticket (fecha_creacion);
-- Índice cubridor para el reporte analítico (filtro + JOIN + agregaciones sin leer la tabla)
CREATE INDEX idx_ticket_reporte ON ticket (estado, fecha_creacion, id_desarrollador, id_repositorio, horas_estimadas, fecha_cierre);
ANALYZE TABLE ticket;
