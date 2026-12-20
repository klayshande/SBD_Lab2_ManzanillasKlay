-- Revierte la optimización para repetir la medición "antes de indexar"
USE sbd_lab2;
DROP INDEX idx_ticket_estado_prioridad_fecha ON ticket;
DROP INDEX idx_ticket_fecha_creacion ON ticket;
DROP INDEX idx_ticket_reporte ON ticket;
ANALYZE TABLE ticket;
