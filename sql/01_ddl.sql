-- ============================================================================
-- LABORATORIO 2 - Integración de fuentes de datos y acceso mediante API REST
-- Esquema relacional destino (MySQL 8.0): 5 tablas de negocio + 2 de control ETL
-- Dominio: seguimiento de tickets de desarrollo sobre repositorios de software
-- ============================================================================
DROP DATABASE IF EXISTS sbd_lab2;
CREATE DATABASE sbd_lab2 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE sbd_lab2;

-- 1. Catálogo de lenguajes (origen: API de GitHub) -> 3FN
CREATE TABLE lenguaje (
    id_lenguaje SMALLINT AUTO_INCREMENT PRIMARY KEY,
    nombre      VARCHAR(50) NOT NULL,
    CONSTRAINT uq_lenguaje_nombre UNIQUE (nombre)
) ENGINE=InnoDB;

-- 2. Repositorios (origen: API de GitHub)
CREATE TABLE repositorio (
    id_repositorio  INT AUTO_INCREMENT PRIMARY KEY,
    github_id       BIGINT       NOT NULL,
    nombre_completo VARCHAR(120) NOT NULL,
    descripcion     VARCHAR(500) NULL,
    id_lenguaje     SMALLINT     NULL,
    estrellas       INT          NOT NULL DEFAULT 0,
    forks           INT          NOT NULL DEFAULT 0,
    creado_en       DATETIME     NOT NULL,
    url             VARCHAR(200) NOT NULL,
    CONSTRAINT uq_repositorio_github UNIQUE (github_id),
    CONSTRAINT uq_repositorio_nombre UNIQUE (nombre_completo),
    CONSTRAINT fk_repositorio_lenguaje FOREIGN KEY (id_lenguaje)
        REFERENCES lenguaje(id_lenguaje) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_repositorio_estrellas CHECK (estrellas >= 0),
    CONSTRAINT chk_repositorio_forks CHECK (forks >= 0)
) ENGINE=InnoDB;

-- 3. Equipos (origen: JSON)
CREATE TABLE equipo (
    id_equipo SMALLINT AUTO_INCREMENT PRIMARY KEY,
    nombre    VARCHAR(60) NOT NULL,
    area      VARCHAR(60) NOT NULL,
    CONSTRAINT uq_equipo_nombre UNIQUE (nombre)
) ENGINE=InnoDB;

-- 4. Desarrolladores (origen: JSON)
CREATE TABLE desarrollador (
    id_desarrollador INT AUTO_INCREMENT PRIMARY KEY,
    usuario   VARCHAR(40)  NOT NULL,
    nombre    VARCHAR(100) NOT NULL,
    email     VARCHAR(120) NOT NULL,
    pais      CHAR(2)      NOT NULL,
    id_equipo SMALLINT     NOT NULL,
    CONSTRAINT uq_desarrollador_usuario UNIQUE (usuario),
    CONSTRAINT uq_desarrollador_email UNIQUE (email),
    CONSTRAINT fk_desarrollador_equipo FOREIGN KEY (id_equipo)
        REFERENCES equipo(id_equipo) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_desarrollador_email CHECK (email LIKE '%_@__%.__%')
) ENGINE=InnoDB;

-- 5. Tickets (origen: CSV)
CREATE TABLE ticket (
    id_ticket        INT AUTO_INCREMENT PRIMARY KEY,
    id_repositorio   INT          NOT NULL,
    id_desarrollador INT          NOT NULL,
    titulo           VARCHAR(200) NOT NULL,
    prioridad        ENUM('BAJA','MEDIA','ALTA','CRITICA') NOT NULL,
    estado           ENUM('ABIERTO','EN_PROGRESO','RESUELTO','CERRADO') NOT NULL,
    fecha_creacion   DATE         NOT NULL,
    fecha_cierre     DATE         NULL,
    horas_estimadas  DECIMAL(6,2) NOT NULL,
    CONSTRAINT fk_ticket_repositorio FOREIGN KEY (id_repositorio)
        REFERENCES repositorio(id_repositorio) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_ticket_desarrollador FOREIGN KEY (id_desarrollador)
        REFERENCES desarrollador(id_desarrollador) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_ticket_horas CHECK (horas_estimadas > 0),
    CONSTRAINT chk_ticket_fechas CHECK (fecha_cierre IS NULL OR fecha_cierre >= fecha_creacion),
    CONSTRAINT chk_ticket_cierre_estado CHECK (
        (estado IN ('RESUELTO','CERRADO') AND fecha_cierre IS NOT NULL) OR
        (estado IN ('ABIERTO','EN_PROGRESO') AND fecha_cierre IS NULL))
) ENGINE=InnoDB;

-- 6. Control ETL: cuarentena de registros rechazados
CREATE TABLE etl_rechazo (
    id_rechazo    BIGINT AUTO_INCREMENT PRIMARY KEY,
    ejecucion     VARCHAR(20)  NOT NULL,
    fuente        ENUM('CSV','JSON','API') NOT NULL,
    referencia    VARCHAR(120) NOT NULL,
    motivo        VARCHAR(200) NOT NULL,
    registrado_en TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 7. Control ETL: métricas de calidad por fuente
CREATE TABLE etl_metrica (
    id_metrica   BIGINT AUTO_INCREMENT PRIMARY KEY,
    ejecucion    VARCHAR(20) NOT NULL,
    fuente       ENUM('CSV','JSON','API') NOT NULL,
    leidos       INT NOT NULL,
    normalizados INT NOT NULL,
    depurados    INT NOT NULL,
    rechazados   INT NOT NULL,
    insertados   INT NOT NULL,
    registrado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;
