# Esquema de la base de datos

> Generado automáticamente con `python scripts/generar_er.py` a partir de PostgreSQL.

| Tabla | Propósito | Claves y restricciones |
|---|---|---|
| `recolector` | Una fuente de escaneo por enlace del enunciado; habilitado y sector | PK id · UNIQUE clave · CHECK tipo |
| `tienda` | Comercio donde se capturó el precio (varias por categoría de PedidosYa) | PK id · FK recolector_id · UNIQUE (recolector_id, nombre) |
| `escaneo` | Cada ejecución: origen, estado, inicio, fin, productos y error | PK id · FK recolector_id · CHECK estado/origen |
| `escaneo_tienda` | Resultado por tienda dentro de un escaneo | PK id · FK escaneo_id, tienda_id · UNIQUE (escaneo_id, tienda_id) |
| `escaneo_evento` | Bitácora con fecha y hora de cada escaneo | PK id · FK escaneo_id (ON DELETE CASCADE) |
| `producto` | Producto normalizado que agrupa presentaciones equivalentes | PK id · UNIQUE clave_comparacion · índice trigram en nombre |
| `oferta` | Precio capturado: nombre, tienda, precio, moneda, fecha y hora, URL de origen | PK id · FK escaneo_id, tienda_id, producto_id · CHECK precio >= 0 |
| `configuracion` | Programación de la ejecución general (fila única) | PK id = 1 · CHECK rangos |

```mermaid
erDiagram
    configuracion {
        smallint id PK
        boolean activa
        integer cada_horas
        time hora_inicio
        integer paralelos
        timestamptz ultima_general
        timestamptz actualizado_en
    }
    escaneo {
        integer id PK
        integer recolector_id FK
        varchar origen
        varchar estado
        timestamptz solicitado_en
        timestamptz inicio
        timestamptz fin
        integer productos
        text error
    }
    escaneo_evento {
        bigint id PK
        integer escaneo_id FK
        timestamptz momento
        varchar nivel
        text mensaje
    }
    escaneo_tienda {
        integer id PK
        integer escaneo_id FK
        integer tienda_id FK
        varchar estado
        integer productos
        text error
    }
    oferta {
        bigint id PK
        integer escaneo_id FK
        integer tienda_id FK
        integer producto_id FK
        varchar nombre_original
        numeric precio
        numeric precio_regular
        character moneda
        timestamptz capturado_en
        text url_origen
    }
    producto {
        integer id PK
        varchar clave_comparacion
        varchar nombre
        varchar marca
        numeric tamano
        varchar unidad
        varchar variante
    }
    recolector {
        integer id PK
        varchar clave
        varchar nombre
        text url
        varchar alcance
        varchar tipo
        boolean es_categoria
        boolean habilitado
        timestamptz actualizado_en
        varchar sector
        text nota
    }
    tienda {
        integer id PK
        varchar nombre
        text url
        integer recolector_id FK
        timestamptz creada_en
    }
    recolector ||--o{ escaneo : "recolector_id"
    escaneo ||--o{ escaneo_evento : "escaneo_id"
    escaneo ||--o{ escaneo_tienda : "escaneo_id"
    tienda ||--o{ escaneo_tienda : "tienda_id"
    escaneo ||--o{ oferta : "escaneo_id"
    producto ||--o{ oferta : "producto_id"
    tienda ||--o{ oferta : "tienda_id"
    recolector ||--o{ tienda : "recolector_id"
```

## Diccionario de datos

### configuracion

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | smallint | No | PK | 1 |
| activa | boolean | No |  | true |
| cada_horas | integer | No |  | 24 |
| hora_inicio | time without time zone | No |  | '02:00:00'::time without time zone |
| paralelos | integer | No |  | 4 |
| ultima_general | timestamp with time zone | Sí |  |  |
| actualizado_en | timestamp with time zone | No |  | now() |

### escaneo

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | integer | No | PK | nextval('escaneo_id_seq'::regclass) |
| recolector_id | integer | No | FK |  |
| origen | character varying | No |  | 'manual'::character varying |
| estado | character varying | No |  | 'PENDIENTE'::character varying |
| solicitado_en | timestamp with time zone | No |  | now() |
| inicio | timestamp with time zone | Sí |  |  |
| fin | timestamp with time zone | Sí |  |  |
| productos | integer | No |  | 0 |
| error | text | Sí |  |  |

### escaneo_evento

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | bigint | No | PK | nextval('escaneo_evento_id_seq'::regclass) |
| escaneo_id | integer | No | FK |  |
| momento | timestamp with time zone | No |  | now() |
| nivel | character varying | No |  | 'INFO'::character varying |
| mensaje | text | No |  |  |

### escaneo_tienda

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | integer | No | PK | nextval('escaneo_tienda_id_seq'::regclass) |
| escaneo_id | integer | No | FK |  |
| tienda_id | integer | No | FK |  |
| estado | character varying | No |  |  |
| productos | integer | No |  | 0 |
| error | text | Sí |  |  |

### oferta

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | bigint | No | PK | nextval('oferta_id_seq'::regclass) |
| escaneo_id | integer | No | FK |  |
| tienda_id | integer | No | FK |  |
| producto_id | integer | No | FK |  |
| nombre_original | character varying | No |  |  |
| precio | numeric | No |  |  |
| precio_regular | numeric | Sí |  |  |
| moneda | character | No |  | 'GTQ'::bpchar |
| capturado_en | timestamp with time zone | No |  | now() |
| url_origen | text | No |  |  |

### producto

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | integer | No | PK | nextval('producto_id_seq'::regclass) |
| clave_comparacion | character varying | No |  |  |
| nombre | character varying | No |  |  |
| marca | character varying | Sí |  |  |
| tamano | numeric | Sí |  |  |
| unidad | character varying | Sí |  |  |
| variante | character varying | Sí |  |  |

### recolector

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | integer | No | PK | nextval('recolector_id_seq'::regclass) |
| clave | character varying | No |  |  |
| nombre | character varying | No |  |  |
| url | text | No |  |  |
| alcance | character varying | No |  |  |
| tipo | character varying | No |  | 'http'::character varying |
| es_categoria | boolean | No |  | false |
| habilitado | boolean | No |  | true |
| actualizado_en | timestamp with time zone | No |  | now() |
| sector | character varying | No |  | 'General'::character varying |
| nota | text | Sí |  |  |

### tienda

| Columna | Tipo | Nulo | Llave | Defecto |
|---|---|---|---|---|
| id | integer | No | PK | nextval('tienda_id_seq'::regclass) |
| nombre | character varying | No |  |  |
| url | text | Sí |  |  |
| recolector_id | integer | No | FK |  |
| creada_en | timestamp with time zone | No |  | now() |

## Vistas (reportes)

- `v_comparativo`
- `v_resumen_recolector`
- `v_ultima_oferta`
