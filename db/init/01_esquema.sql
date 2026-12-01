-- =========================================================
-- Portal de monitoreo y comparación de precios
-- Esquema PostgreSQL
-- =========================================================
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- búsqueda aproximada de productos

-- Recolector = una fuente de escaneo (uno por enlace del enunciado)
CREATE TABLE recolector (
    id              SERIAL PRIMARY KEY,
    clave           VARCHAR(40)  NOT NULL UNIQUE,      -- id técnico (módulo Python)
    nombre          VARCHAR(120) NOT NULL,
    url             TEXT         NOT NULL,             -- enlace obligatorio del enunciado
    alcance         VARCHAR(60)  NOT NULL,             -- catálogo, categoría, tienda específica...
    sector          VARCHAR(40)  NOT NULL DEFAULT 'General', -- Supermercados, Farmacias, Ferretería...
    nota            TEXT,                              -- observaciones (p. ej. control anti-robots)
    tipo            VARCHAR(12)  NOT NULL DEFAULT 'http'
                    CHECK (tipo IN ('http', 'navegador')),
    es_categoria    BOOLEAN      NOT NULL DEFAULT false, -- categoría con varias tiendas (PedidosYa)
    habilitado      BOOLEAN      NOT NULL DEFAULT true,
    actualizado_en  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- Tienda = comercio donde se capturó el precio
CREATE TABLE tienda (
    id              SERIAL PRIMARY KEY,
    nombre          VARCHAR(160) NOT NULL,
    url             TEXT,
    recolector_id   INTEGER      NOT NULL REFERENCES recolector(id),
    creada_en       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (recolector_id, nombre)
);

-- Escaneo = una ejecución de un recolector (manual o general)
CREATE TABLE escaneo (
    id              SERIAL PRIMARY KEY,
    recolector_id   INTEGER      NOT NULL REFERENCES recolector(id),
    origen          VARCHAR(10)  NOT NULL DEFAULT 'manual'
                    CHECK (origen IN ('manual', 'general')),
    estado          VARCHAR(12)  NOT NULL DEFAULT 'PENDIENTE'
                    CHECK (estado IN ('PENDIENTE', 'EN_CURSO', 'OK', 'PARCIAL', 'ERROR')),
    solicitado_en   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    inicio          TIMESTAMPTZ,
    fin             TIMESTAMPTZ,
    productos       INTEGER      NOT NULL DEFAULT 0,
    error           TEXT
);
CREATE INDEX idx_escaneo_recolector ON escaneo(recolector_id, solicitado_en DESC);
CREATE INDEX idx_escaneo_pendiente  ON escaneo(estado) WHERE estado = 'PENDIENTE';

-- Resultado por tienda dentro de un escaneo (categorías de PedidosYa)
CREATE TABLE escaneo_tienda (
    id              SERIAL PRIMARY KEY,
    escaneo_id      INTEGER      NOT NULL REFERENCES escaneo(id) ON DELETE CASCADE,
    tienda_id       INTEGER      NOT NULL REFERENCES tienda(id),
    estado          VARCHAR(12)  NOT NULL CHECK (estado IN ('OK', 'ERROR', 'VACIO')),
    productos       INTEGER      NOT NULL DEFAULT 0,
    error           TEXT,
    UNIQUE (escaneo_id, tienda_id)
);

-- Producto normalizado: agrupa presentaciones equivalentes entre tiendas
CREATE TABLE producto (
    id              SERIAL PRIMARY KEY,
    clave_comparacion VARCHAR(300) NOT NULL UNIQUE,    -- marca + nombre base + tamaño normalizado
    nombre          VARCHAR(300) NOT NULL,
    marca           VARCHAR(120),
    tamano          NUMERIC(12,3),                     -- en unidad base (ml, g, un, m)
    unidad          VARCHAR(10),
    variante        VARCHAR(120)
);
CREATE INDEX idx_producto_nombre_trgm ON producto USING gin (nombre gin_trgm_ops);

-- Oferta = precio capturado (histórico: una fila por captura)
CREATE TABLE oferta (
    id              BIGSERIAL PRIMARY KEY,
    escaneo_id      INTEGER       NOT NULL REFERENCES escaneo(id) ON DELETE CASCADE,
    tienda_id       INTEGER       NOT NULL REFERENCES tienda(id),
    producto_id     INTEGER       NOT NULL REFERENCES producto(id),
    nombre_original VARCHAR(400)  NOT NULL,
    precio          NUMERIC(12,2) NOT NULL CHECK (precio >= 0),
    precio_regular  NUMERIC(12,2),
    moneda          CHAR(3)       NOT NULL DEFAULT 'GTQ',
    capturado_en    TIMESTAMPTZ   NOT NULL DEFAULT now(),
    url_origen      TEXT          NOT NULL
);
CREATE INDEX idx_oferta_producto ON oferta(producto_id, capturado_en DESC);
CREATE INDEX idx_oferta_tienda   ON oferta(tienda_id);

-- Bitácora de cada escaneo (eventos con fecha y hora)
CREATE TABLE escaneo_evento (
    id              BIGSERIAL PRIMARY KEY,
    escaneo_id      INTEGER      NOT NULL REFERENCES escaneo(id) ON DELETE CASCADE,
    momento         TIMESTAMPTZ  NOT NULL DEFAULT now(),
    nivel           VARCHAR(8)   NOT NULL DEFAULT 'INFO' CHECK (nivel IN ('INFO', 'OK', 'ERROR')),
    mensaje         TEXT         NOT NULL
);
CREATE INDEX idx_evento_escaneo ON escaneo_evento(escaneo_id, momento);

-- Programación de la ejecución general (una sola fila)
CREATE TABLE configuracion (
    id              SMALLINT     PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    activa          BOOLEAN      NOT NULL DEFAULT true,
    cada_horas      INTEGER      NOT NULL DEFAULT 24 CHECK (cada_horas BETWEEN 1 AND 168),
    hora_inicio     TIME         NOT NULL DEFAULT '02:00',
    paralelos       INTEGER      NOT NULL DEFAULT 4 CHECK (paralelos BETWEEN 1 AND 8),
    ultima_general  TIMESTAMPTZ,
    worker_navegador_visto TIMESTAMPTZ,              -- latido del worker de navegador
    actualizado_en  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
-- ultima_general = now(): una instalación nueva no dispara la ejecución general de inmediato
INSERT INTO configuracion (ultima_general) VALUES (now());
