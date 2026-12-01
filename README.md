# [Nombre del caso]

> Examen General Privado · Ingeniería en Sistemas y Ciencias de la Computación · Universidad del Istmo
> Autor: Herman Andrés Echeverría Rojas · Guatemala, 1 de diciembre de 2026

## 1. Descripción

[Organización, problema y objetivo en 2–3 líneas.]

**Solución:** portal web + API (FastAPI) sobre PostgreSQL, con scripts Python para carga de datos y reportes. Todo se despliega con Docker Compose.

## 2. Arquitectura

```mermaid
flowchart LR
    U["Usuario"] -->|HTTP :8000| P["Portal + API<br/>FastAPI"]
    P -->|SQL| DB[("PostgreSQL 17")]
    S["Scripts Python<br/>ETL / reportes"] --> DB
    F[/"CSV / Excel"/] --> S
    S --> R[/"Reportes"/]
```

Detalle y decisiones de diseño: [docs/arquitectura.md](docs/arquitectura.md)
Esquema de la base de datos (ER + diccionario): [docs/esquema_bd.md](docs/esquema_bd.md)

## 3. Requisitos

- Docker Desktop (con Docker Compose v2)
- Git
- *(Opcional, modo sin Docker)* Python 3.11+ y PostgreSQL 15+

## 4. Despliegue con Docker (recomendado)

```bash
git clone <url-del-repo>
cd <carpeta-del-repo>
cp .env.example .env          # en PowerShell: Copy-Item .env.example .env
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Portal | http://localhost:8000 |
| API (Swagger) | http://localhost:8000/docs |
| Adminer (BD) | http://localhost:8081 — sistema PostgreSQL, servidor `db`, usuario/clave/BD `caso` |
| PostgreSQL desde el host | `127.0.0.1:5440` |

La base se crea sola con los scripts de `db/init/` (esquema → datos → vistas) **la primera vez**.
Para recrearla desde cero:

```bash
docker compose down -v && docker compose up -d --build
```

### Scripts Python dentro de Docker

```bash
docker compose run --rm scripts scripts/cargar_datos.py data/ejemplo_clientes.csv --tabla cliente
docker compose run --rm scripts scripts/reporte.py --vista v_ventas_por_cliente
docker compose run --rm scripts scripts/generar_er.py
```

## 5. Ejecución sin Docker

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # ajustar DATABASE_URL a su PostgreSQL
python scripts/init_db.py          # crea tablas, datos y vistas (--reset para recrear)
python -m uvicorn app.main:app --reload      # http://localhost:8000
```

## 6. Scripts

| Script | Qué hace |
|---|---|
| `scripts/init_db.py` | Ejecuta `db/init/*.sql` en orden (no necesita `psql`) |
| `scripts/cargar_datos.py` | Carga CSV/Excel a una tabla: normaliza columnas, quita vacíos y duplicados |
| `scripts/reporte.py` | Ejecuta una vista o SQL y exporta a CSV/XLSX en `salidas/` |
| `scripts/generar_er.py` | Regenera `docs/esquema_bd.md` (diagrama ER Mermaid) desde la BD real |

## 7. Estructura

```
├── app/                 Portal y API (FastAPI + Jinja2)
├── scripts/             Scripts Python (ETL, reportes, ER)
├── db/init/             01_esquema.sql · 02_datos.sql · 03_vistas.sql
├── data/                Archivos de entrada
├── docs/                Arquitectura y esquema de BD
├── salidas/             Reportes generados (no se versionan)
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## 8. Versionado

Historial en GitHub con commits pequeños y descriptivos (`feat:`, `fix:`, `docs:`).
Entrega: `.\empaquetar.ps1` genera el ZIP de la última versión (`git archive` del último commit).
