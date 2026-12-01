# Diagrama de arquitectura

```mermaid
flowchart LR
    U["Usuario<br/>(navegador)"] -->|"HTTP :8000"| P
    F[/"Archivos CSV / Excel"/] --> S

    subgraph DC["Docker Compose"]
        P["Portal web + API REST<br/>FastAPI · Jinja2<br/>contenedor app"]
        S["Scripts Python<br/>ETL · reportes · ER<br/>contenedor scripts"]
        DB[("PostgreSQL 17<br/>contenedor db<br/>volumen pgdata")]
        A["Adminer :8081<br/>administración BD"]
    end

    P -->|"SQL (psycopg 3)"| DB
    S -->|"SQLAlchemy / pandas"| DB
    A --> DB
    S --> R[/"Reportes CSV / XLSX<br/>carpeta salidas/"/]
```

## Componentes

| Componente | Tecnología | Responsabilidad | Puerto |
|---|---|---|---|
| Portal / API | Python 3.13, FastAPI, Jinja2 | Consultar y registrar datos; API JSON documentada en `/docs` | 8000 |
| Base de datos | PostgreSQL 17 | Persistencia, integridad (PK, FK, CHECK), vistas de reportes | 5440 → 5432 |
| Scripts | Python, pandas, SQLAlchemy | Carga de datos (ETL), reportes, generación del diagrama ER | — |
| Adminer | Adminer | Inspección de la BD durante la evaluación | 8081 |

## Decisiones de diseño

- **Arquitectura en 3 capas** (presentación, lógica, datos): cada capa en su contenedor, se escalan y reemplazan por separado.
- **PostgreSQL**: ACID, integridad referencial y vistas para reportes; requisito del caso.
- **FastAPI**: genera la documentación OpenAPI automáticamente y es el mismo lenguaje que los scripts (un solo stack).
- **Docker Compose**: despliegue reproducible con un comando; el esquema se crea solo con `db/init/*.sql`.
- **Seguridad**: consultas parametrizadas e identificadores validados contra el catálogo (mitiga inyección SQL, OWASP A03); credenciales en `.env` fuera del repositorio.
