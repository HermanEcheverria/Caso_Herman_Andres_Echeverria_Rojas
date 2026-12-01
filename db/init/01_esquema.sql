-- =========================================================
-- ESQUEMA DEL CASO  (REEMPLAZAR con las entidades del caso)
-- El portal lee information_schema: cualquier tabla nueva
-- aparece sola en el menú, con su formulario de alta.
-- =========================================================

CREATE TABLE cliente (
    id            SERIAL PRIMARY KEY,
    nombre        VARCHAR(120) NOT NULL,
    correo        VARCHAR(120) UNIQUE,
    telefono      VARCHAR(20),
    creado_en     TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE producto (
    id            SERIAL PRIMARY KEY,
    nombre        VARCHAR(120) NOT NULL,
    precio        NUMERIC(10,2) NOT NULL CHECK (precio >= 0),
    existencia    INTEGER NOT NULL DEFAULT 0 CHECK (existencia >= 0),
    activo        BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE pedido (
    id            SERIAL PRIMARY KEY,
    cliente_id    INTEGER NOT NULL REFERENCES cliente(id),
    fecha         DATE NOT NULL DEFAULT CURRENT_DATE,
    estado        VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE'
                  CHECK (estado IN ('PENDIENTE','PAGADO','ENTREGADO','ANULADO'))
);

CREATE TABLE detalle_pedido (
    id            SERIAL PRIMARY KEY,
    pedido_id     INTEGER NOT NULL REFERENCES pedido(id) ON DELETE CASCADE,
    producto_id   INTEGER NOT NULL REFERENCES producto(id),
    cantidad      INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unit   NUMERIC(10,2) NOT NULL
);

CREATE INDEX idx_pedido_cliente   ON pedido(cliente_id);
CREATE INDEX idx_detalle_pedido   ON detalle_pedido(pedido_id);
