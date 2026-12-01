# Arquitectura

## Componentes

```mermaid
flowchart TB
    subgraph Usuario
        OP["Operador / evaluador<br/>navegador web"]
    end

    subgraph DC["Docker Compose"]
        APP["app · Portal web + API REST<br/>FastAPI · Jinja2 · :8000"]
        WH["worker · recolectores http<br/>+ programador de ejecución general"]
        DB[("db · PostgreSQL 17<br/>volumen pgdata · :5440")]
        ADM["adminer · :8081"]
    end

    subgraph HOST["Máquina del operador"]
        WN["Worker navegador<br/>Python · Playwright"]
        CH["Google Chrome<br/>perfil .perfil_navegador · CDP :9222"]
    end

    subgraph Fuentes["Sitios de comercios"]
        NX["Novex"]
        BT["Farmacias Batres"]
        FC["Farmacosto"]
        GN["GNC Guatemala"]
        PY["PedidosYa<br/>2 tiendas + 2 categorías"]
    end

    OP -->|"HTTP"| APP
    OP -. "verificación humana<br/>(si el sitio la pide)" .-> CH
    APP <-->|"SQL psycopg 3"| DB
    WH <-->|"cola de escaneos"| DB
    WN <-->|"cola de escaneos"| DB
    ADM --> DB
    WH -->|"HTTPS requests"| NX & BT
    WN -->|"CDP"| CH
    CH -->|"HTTPS"| FC & GN & PY
```

| Componente | Tecnología | Responsabilidad |
|---|---|---|
| Portal (`app/`) | FastAPI, Jinja2 | Pantallas Resumen, Comparativos, Escaneo y Configuración; API JSON en `/docs` |
| Recolectores (`recolectores/*.py`) | Python, requests, BeautifulSoup, Playwright | Un módulo independiente por fuente; devuelven ofertas por tienda |
| Motor (`recolectores/motor.py`) | Python, psycopg | Ejecuta un escaneo, normaliza, guarda ofertas, resultados por tienda y bitácora; aísla errores |
| Worker (`recolectores/worker.py`) | Python, hilos | Toma escaneos `PENDIENTE` (`FOR UPDATE SKIP LOCKED`), varios en paralelo; el de Docker además lanza la ejecución general programada |
| Normalización (`recolectores/normalizar.py`) | Python, regex | Tamaño y unidad base, clave de comparación de presentaciones equivalentes |
| Base de datos | PostgreSQL 17, `pg_trgm` | Persistencia, integridad (PK, FK, CHECK), vistas de comparación |

## Flujo de datos de un escaneo

```mermaid
sequenceDiagram
    actor U as Operador
    participant P as Portal
    participant D as PostgreSQL
    participant W as Worker
    participant R as Recolector
    participant S as Sitio

    U->>P: «Escanear ahora» / ejecución general / horario
    P->>D: INSERT escaneo (PENDIENTE)
    W->>D: toma escaneo (SKIP LOCKED) → EN_CURSO
    W->>R: recolectar()
    R->>S: HTTPS (o Chrome vía CDP)
    S-->>R: HTML / JSON
    R-->>W: resultados por tienda (nombre, precio, moneda, URL)
    loop por tienda
        W->>D: tienda, producto (clave de comparación), oferta, escaneo_tienda
        W->>D: escaneo_evento (bitácora)
    end
    W->>D: escaneo → OK / PARCIAL / ERROR, productos, error
    U->>P: Comparativos
    P->>D: v_ultima_oferta / v_comparativo
    P-->>U: precios por tienda y presentación equivalente
```

## Decisiones de diseño

- **Recolectores independientes**: un módulo por fuente con el mismo contrato (`Recolector.recolectar()
  → [ResultadoTienda]`). Se importan de forma perezosa: si uno falla al cargar o al ejecutar, su escaneo
  queda en `ERROR` con el detalle y los demás siguen.
- **Cola en PostgreSQL** en lugar de un broker: el portal solo inserta escaneos; los workers los toman
  con `SELECT … FOR UPDATE SKIP LOCKED`. Menos piezas que operar y cada ejecución queda como evidencia.
- **Dos workers**: `http` en Docker (Novex, Batres) y `navegador` en la máquina del operador (PedidosYa,
  GNC, Farmacosto), porque esos sitios exigen un navegador real y, a veces, verificación humana.
- **Habilitar / deshabilitar**: la ejecución general solo encola recolectores con `habilitado = true`.
- **Histórico**: `oferta` guarda cada captura con fecha y hora; `v_ultima_oferta` toma la más reciente
  por producto y tienda.
- **Seguridad**: consultas parametrizadas e identificadores validados contra el catálogo (OWASP A03);
  credenciales en `.env` fuera del repositorio; no se evaden controles anti-robots.
