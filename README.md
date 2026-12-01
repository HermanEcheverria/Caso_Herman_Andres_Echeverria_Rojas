# Portal de monitoreo y comparación de precios — Guatemala

> Examen General Privado · Ingeniería en Sistemas y Ciencias de la Computación · Universidad del Istmo
> Herman Andrés Echeverría Rojas · Guatemala, 1 de diciembre de 2026
> Versión de entrega **1.0** · etiqueta `entrega-final`

Portal web que **recolecta precios** de comercios en Guatemala, los **guarda en PostgreSQL** y permite
**comparar ofertas del mismo producto entre tiendas** (presentaciones equivalentes por marca, tamaño,
unidad y variante).

| | |
|---|---|
| Portal | FastAPI + Jinja2 (Python 3.13) |
| Recolectores | Python independientes: `requests` + BeautifulSoup y navegador asistido (Playwright + Chrome) |
| Base de datos | PostgreSQL 17 |
| Despliegue | Docker Compose |

## 1. Fuentes de escaneo (los 8 enlaces obligatorios)

| # | Fuente | Alcance | Recolector | Técnica |
|---|---|---|---|---|
| 1 | [Novex](https://www.novex.com.gt) | Catálogo de ferretería | `novex` · http | HTML del servidor, categorías hoja del menú |
| 2 | [PedidosYa Supermercados](https://www.pedidosya.com.gt/restaurantes?bt=GROCERIES&origin=home&lat=14.64072&lng=-90.51327&areaId=40581&areaName=Zona%25201) | Categoría con varias tiendas | `pya_super` · navegador | Identifica las tiendas de la categoría y escanea el catálogo de cada una |
| 3 | [PedidosYa Mi Super Fresh Naranjo](https://www.pedidosya.com.gt/restaurantes/ciudad-de-guatemala/mi-super-fresh-naranjo-eb9c30ad-0255-436e-9a87-bef0f0f8c33f-menu) | Tienda específica | `pya_fresh_naranjo` · navegador | Catálogo de la tienda: todas sus secciones (JSON que descarga la página) |
| 4 | [PedidosYa Super 24 Plaza Flamingo](https://www.pedidosya.com.gt/restaurantes/ciudad-de-guatemala/super-24-plaza-flamingo-menu) | Tienda específica | `pya_super24` · navegador | Catálogo de la tienda: todas sus secciones (JSON que descarga la página) |
| 5 | [PedidosYa Farmacias](https://www.pedidosya.com.gt/restaurantes?bt=PHARMACY&origin=home&lat=14.64072&lng=-90.51327&areaId=40581&areaName=Zona%25201) | Categoría con varias tiendas | `pya_farmacias` · navegador | Identifica las tiendas de la categoría y escanea el catálogo de cada una |
| 6 | [Farmacias Batres](https://farmaciasbatres.com/) | Catálogo de farmacia | `batres` · http | Sitemap + payload SSR de Next.js (respeta `robots.txt`, sin `/api/`) |
| 7 | [Farmacosto](https://farmacosto.com/grupos/descdeportivo) | Grupo de descuentos deportivos | `farmacosto` · navegador | JSON que descarga la página del grupo (el API exige token de sesión) |
| 8 | [GNC Guatemala](https://gnc.com.gt/) | Catálogo de suplementos | `gnc` · navegador | Feed `/products.json` de Shopify con la sesión del navegador |

**Sitios con acceso restringido.** GNC y PedidosYa usan Cloudflare; PedidosYa además HUMAN (anti-robots).
No se evaden esos controles: el **worker de navegador** usa el Chrome real del operador con un perfil
del proyecto (`.perfil_navegador/`). Si el sitio pide verificación humana, el operador la completa una vez
en esa ventana y el recolector lee el contenido ya cargado. Si una página queda bloqueada, el error se
registra para esa tienda y los demás recolectores siguen.

**Cómo se recolecta PedidosYa.** Con DevTools (F12 → Network) se identificó que la página de cada
tienda descarga su catálogo desde `/groceries/web/v1/vendors/{id}/categories` (secciones y
subcategorías con su cantidad de productos) y `/groceries/web/v1/vendors/{id}/products?categoryId=…`
(productos de cada sección: nombre, marca, precio, precio anterior, GTIN). El recolector abre la tienda
en el Chrome del operador, se desplaza por todas las secciones y **lee esas mismas respuestas**
(protocolo DevTools), por lo que obtiene también los productos ocultos en los carruseles; «Ver todos»
solo despliega en pantalla esos mismos productos. Por tienda se registra en la bitácora la cobertura
(secciones respondidas y productos únicos). No se lanzan consultas propias al API: PedidosYa las
rechaza (HTTP 403) y su control anti-robots muestra «tráfico inusual». Para que el operador navegue
la tienda mientras se capturan las respuestas, existe la captura asistida `PYA_CAPTURA_OPERADOR_S`.
En restaurantes (sin catálogo de supermercado) se leen las tarjetas de producto del menú.

**Cobertura de PedidosYa.** La tienda web muestra una portada con sus secciones (hasta 20 productos
cada una); el recolector captura todo lo que esa portada carga. La lista de categorías del sitio
informa más subcategorías de las que la web presenta (p. ej. Mi Super Fresh: 17 de 138), y el
catálogo restante solo es accesible por el buscador (`/groceries/web/v1/catalogues/{id}/search`) o la
app; esas consultas fueron rechazadas por el control anti-robots (HTTP 403), incluso al hacerlas de
forma manual tras varias ejecuciones. Por eso cada escaneo registra en la bitácora la cobertura real
de cada tienda (secciones respondidas y productos únicos frente a los listados).

## 2. Arquitectura

```mermaid
flowchart LR
    OP["Operador<br/>(navegador)"] -->|HTTP :8000| APP
    subgraph DC["Docker Compose"]
        APP["Portal web + API<br/>FastAPI · Jinja2"]
        WH["Worker http<br/>+ programador"]
        DB[("PostgreSQL 17")]
        ADM["Adminer :8081"]
    end
    subgraph HOST["Máquina del operador"]
        WN["Worker navegador<br/>Playwright"]
        CH["Chrome · perfil del proyecto<br/>CDP :9222"]
    end
    APP -->|"encola escaneos /<br/>habilita recolectores"| DB
    WH -->|"toma escaneos http"| DB
    WN -->|"toma escaneos navegador"| DB
    WH -->|HTTPS| S1["Novex · Batres"]
    WN --> CH -->|HTTPS| S2["PedidosYa · GNC · Farmacosto"]
    ADM --> DB
```

Detalle de componentes y flujo de datos: [docs/arquitectura.md](docs/arquitectura.md) ·
Esquema PostgreSQL (tablas, claves y relaciones): [docs/esquema_bd.md](docs/esquema_bd.md)

## 3. Requisitos

- Docker Desktop 4.x con Docker Compose v2 (probado con Docker 29.4)
- Git
- Para los recolectores con navegador: Python 3.11+ y Google Chrome en la máquina del operador
- ~2 GB libres de disco (imágenes de Python y PostgreSQL)

## 4. Variables de entorno

Copie `.env.example` a `.env`. Todas tienen valor por defecto.

| Variable | Defecto | Uso |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `caso` / `caso` / `caso` | Credenciales de la BD del contenedor |
| `DB_PORT` | `5440` | Puerto de PostgreSQL publicado en el host |
| `APP_PORT` | `8000` | Puerto del portal |
| `ADMINER_PORT` | `8081` | Puerto de Adminer |
| `MAX_PRODUCTOS` | `400` | Tope de productos por tienda en cada escaneo |
| `NOVEX_PAUSA` | `1.0` | Pausa (s) entre páginas de Novex |
| `PYA_MAX_TIENDAS` | `20` | Tiendas por categoría de PedidosYa |
| `PYA_MAX_DESPLAZAMIENTOS` | `40` | Desplazamientos para cargar todas las secciones de una tienda |
| `PYA_CAPTURA_OPERADOR_S` | `0` | Segundos de captura asistida mientras el operador navega la tienda |
| `ESPERA_VERIFICACION_S` | `60` | Espera si un sitio pide verificación humana; luego se registra el error y se sigue |
| `PYA_PAUSA_TIENDAS` | `6` | Segundos entre tiendas de una categoría de PedidosYa |
| `CHROME_CDP` | `http://127.0.0.1:9222` | Chrome del operador para el worker de navegador |
| `DATABASE_URL` | `postgresql://caso:caso@127.0.0.1:5440/caso` | Conexión desde fuera de Docker |

## 5. Despliegue con Docker

### Inicio rápido (un solo comando)

```powershell
git clone https://github.com/HermanEcheverria/Caso_Herman_Andres_Echeverria_Rojas.git
cd Caso_Herman_Andres_Echeverria_Rojas
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1     # Linux/macOS: ./iniciar.sh
```

El script crea `.env`, levanta Docker (PostgreSQL, portal, worker http y Adminer), abre el portal,
instala las dependencias del worker de navegador en `.venv` y lo deja atendiendo la cola: abre
Google Chrome con el perfil del proyecto. **Desde ahí todos los escaneos se lanzan en el portal**
(«Escanear ahora» o ejecución general). Deje abierta la ventana del script; si un sitio pide
verificación humana, complétela en la ventana de Chrome.

### Paso a paso

```bash
git clone https://github.com/HermanEcheverria/Caso_Herman_Andres_Echeverria_Rojas.git
cd Caso_Herman_Andres_Echeverria_Rojas
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
docker compose up -d --build
```

**Inicialización de PostgreSQL.** Al crear el volumen por primera vez, el contenedor `db` ejecuta en
orden `db/init/01_esquema.sql` (tablas, claves, índices), `02_datos.sql` (los 8 recolectores) y
`03_vistas.sql` (vistas de comparación) y `04_escaneos_evidencia.sql.gz` (**datos reales de los escaneos de los 8 enlaces**, para que el portal muestre comparativos y evidencia desde el primer arranque; los escaneos nuevos se agregan encima). Para reiniciar la base desde cero:

```bash
docker compose down -v && docker compose up -d --build
```

| Servicio | Acceso |
|---|---|
| Portal | http://localhost:8000 |
| API (OpenAPI) | http://localhost:8000/docs |
| Adminer | http://localhost:8081 — Sistema *PostgreSQL*, servidor `db`, usuario/clave/BD `caso` |
| PostgreSQL | `localhost:5440` |

## 6. Worker de navegador (PedidosYa, GNC, Farmacosto)

Corre en la máquina del operador (no en Docker) porque esos sitios exigen un navegador real y, a
veces, verificación humana; un contenedor no tiene pantalla. `iniciar.ps1` / `iniciar.sh` lo arrancan
solos. Manualmente:

```bash
pip install -r requirements-navegador.txt
python -m recolectores.worker --tipo navegador
```

El worker abre Google Chrome normal con el perfil `.perfil_navegador/` y el puerto de depuración
(`CHROME_CDP`), se conecta por el protocolo DevTools y atiende los escaneos de tipo navegador que se
lancen desde el portal. Si Chrome no está instalado, usa el navegador de Playwright.

## 7. Cómo lanzar un escaneo

- **Portal → Configuración:** cada recolector tiene su interruptor (habilitar/deshabilitar) y
  **«Escanear ahora»**. Uno deshabilitado queda fuera de las siguientes ejecuciones generales.
- **Portal → Escaneo:** «Qué escanear» → todo lo habilitado, un sector o un recolector.
- **Programado:** en Configuración se define la repetición (cada N horas desde una hora de inicio y
  cuántos recolectores en paralelo). El worker de Docker la ejecuta sola.
- **Consola:**
  ```bash
  docker compose exec worker python -m recolectores.worker --general      # ejecución general
  docker compose exec worker python -m recolectores.worker --ahora novex  # un recolector
  ```

**Registro de escaneos** (Portal → Escaneo y el detalle de cada ejecución): estado
(`PENDIENTE`, `EN_CURSO`, `OK`, `PARCIAL`, `ERROR`), fecha y hora de inicio y fin, cantidad de productos,
detalle del error y bitácora con hora. En las categorías de PedidosYa se listan **las tiendas cubiertas
y el resultado de cada una**. El error de un recolector o de una tienda queda registrado y no detiene
a los demás.

## 8. Cómo consultar los comparativos

- **Portal → Comparativos:** elija sector y «Mi tienda». Muestra posición de precio contra el mercado,
  nivel de precios por tienda, frente a frente, quién tiene el precio más bajo, productos a revisar y la
  lista de productos comparables con el precio en cada tienda, el precio por unidad y la URL de origen.
- **Buscar:** campo «Buscar producto» (por nombre o marca).
- **API:** `GET /api/comparar?q=leche` · `GET /api/recolectores`.
- **SQL:** vistas `v_ultima_oferta` y `v_comparativo`.

**Presentaciones equivalentes.** Cada oferta se normaliza (`recolectores/normalizar.py`): se extrae
tamaño y unidad del nombre y se lleva a unidad base (ml, g, unidades, metros: `1 L` = `1000 ml`,
`6 x 600 ml` = `3600 ml`, `5 lbs` = `2268 g`); la concentración (`500 mg`) y la variante se conservan.
La **clave de comparación** = palabras del nombre (sin acentos ni ruido, ordenadas) + tamaño normalizado.
Ofertas de tiendas distintas con la misma clave se comparan; el precio por unidad compara tamaños
distintos. Para rehacer el emparejado tras cambiar las reglas: `python scripts/reemparejar.py`.

## 9. Ejecución sin Docker (procedimiento alternativo)

Desde un entorno limpio con Python 3.11+ y PostgreSQL 15+:

```bash
python -m venv .venv && .venv\Scripts\activate      # Linux/Mac: source .venv/bin/activate
pip install -r requirements-navegador.txt
createdb -U postgres caso
set DATABASE_URL=postgresql://postgres:<clave>@127.0.0.1:5432/caso   # Linux/Mac: export ...
python scripts/init_db.py                            # ejecuta db/init/*.sql en orden
python -m uvicorn app.main:app --port 8000           # portal
python -m recolectores.worker --tipo todos --programador   # recolectores
```

## 10. Pruebas de extremo a extremo

`tests/e2e_portal.py` recorre el portal como un usuario y verifica cada resultado en PostgreSQL:
pantallas, consistencia de cifras, campos obligatorios de cada oferta, cobertura de los 8 enlaces,
tiendas de las categorías, habilitar/deshabilitar, exclusión de la ejecución general, «Escanear ahora»
sin duplicados, aislamiento de un recolector que falla, programación y un escaneo real completo.

```bash
python tests/e2e_portal.py                      # contra el portal en :8000 y la BD en :5440
python tests/e2e_portal.py --sin-escaneo-real   # sin esperar el escaneo real
```

## 11. Estructura

```
├── app/                 Portal (FastAPI): precios.py (pantallas), main.py, templates/, static/
├── recolectores/        Un módulo por fuente + motor, worker, programación, normalización y navegador
├── scripts/             init_db.py, reemparejar.py, generar_er.py, evidencia.py, reporte.py
├── tests/               e2e_portal.py (prueba de extremo a extremo)
├── db/init/             01_esquema.sql · 02_datos.sql · 03_vistas.sql
├── docs/                arquitectura.md · esquema_bd.md
├── Dockerfile · docker-compose.yml · requirements*.txt · .env.example
```

## 12. Entrega

- Repositorio: https://github.com/HermanEcheverria/Caso_Herman_Andres_Echeverria_Rojas (privado, colaborador `tono88`)
- Evidencia de ejecución por enlace y por tienda: [docs/evidencia_escaneos.md](docs/evidencia_escaneos.md)
  (se regenera con `python scripts/evidencia.py`)
- ZIP de la última versión: `.\empaquetar.ps1` verifica que el commit local sea el mismo publicado en GitHub
  y genera `Caso_Herman_Andres_Echeverria_Rojas_<commit>.zip` con `git archive` de ese commit; imprime el
  identificador completo del commit evaluado. Ese commit lleva además la etiqueta `entrega-final`.
