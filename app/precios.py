"""Pantallas del portal: Comparativos, Escaneo y Configuración."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db


def router(templates) -> APIRouter:
    r = APIRouter()

    # ------------------------------------------------------------ Comparativos
    @r.get("/comparativos", response_class=HTMLResponse)
    def comparativos(request: Request, q: str = "", minimo: int = 2):
        if q.strip():
            patron = f"%{q.strip()}%"
            productos = db.consultar(
                """SELECT p.id, p.nombre, p.marca, p.tamano, p.unidad,
                          COUNT(DISTINCT u.tienda_id) AS tiendas,
                          MIN(u.precio) AS precio_min, MAX(u.precio) AS precio_max
                   FROM producto p JOIN v_ultima_oferta u ON u.producto_id = p.id
                   WHERE p.nombre ILIKE %s OR p.marca ILIKE %s OR p.nombre %% %s
                   GROUP BY p.id
                   HAVING COUNT(DISTINCT u.tienda_id) >= %s
                   ORDER BY COUNT(DISTINCT u.tienda_id) DESC, similarity(p.nombre, %s) DESC
                   LIMIT 60""",
                (patron, patron, q, minimo, q))
        else:
            productos = db.consultar(
                """SELECT producto_id AS id, producto AS nombre, marca, tamano, unidad, tiendas,
                          precio_min, precio_max
                   FROM v_comparativo WHERE tiendas >= %s LIMIT 60""", (minimo,))
        ids = [p["id"] for p in productos]
        ofertas = db.consultar(
            """SELECT * FROM v_ultima_oferta WHERE producto_id = ANY(%s)
               ORDER BY producto_id, precio""", (ids,)) if ids else []
        por_producto = {}
        for o in ofertas:
            por_producto.setdefault(o["producto_id"], []).append(o)
        resumen = db.consultar(
            """SELECT (SELECT COUNT(*) FROM oferta) AS ofertas,
                      (SELECT COUNT(*) FROM producto) AS productos,
                      (SELECT COUNT(*) FROM tienda) AS tiendas,
                      (SELECT COUNT(*) FROM v_comparativo) AS comparables""")[0]
        return templates.TemplateResponse(request, "comparativos.html", {
            "q": q, "minimo": minimo, "productos": productos, "ofertas": por_producto,
            "resumen": resumen})

    @r.get("/comparativos/{producto_id}", response_class=HTMLResponse)
    def comparativo_producto(request: Request, producto_id: int):
        prod = db.consultar("SELECT * FROM producto WHERE id = %s", (producto_id,))
        if not prod:
            raise HTTPException(404, "Producto no encontrado")
        ultimas = db.consultar(
            "SELECT * FROM v_ultima_oferta WHERE producto_id = %s ORDER BY precio", (producto_id,))
        historial = db.consultar(
            """SELECT o.capturado_en, t.nombre AS tienda, o.precio, o.precio_regular, o.moneda,
                      o.nombre_original, o.url_origen
               FROM oferta o JOIN tienda t ON t.id = o.tienda_id
               WHERE o.producto_id = %s ORDER BY o.capturado_en DESC LIMIT 200""", (producto_id,))
        return templates.TemplateResponse(request, "producto.html", {
            "p": prod[0], "ultimas": ultimas, "historial": historial})

    # ------------------------------------------------------------ Escaneo
    @r.get("/escaneos", response_class=HTMLResponse)
    def escaneos(request: Request, recolector: int | None = None):
        filas = db.consultar(
            """SELECT e.*, r.nombre AS recolector, r.es_categoria,
                      (SELECT COUNT(*) FROM escaneo_tienda et WHERE et.escaneo_id = e.id) AS tiendas
               FROM escaneo e JOIN recolector r ON r.id = e.recolector_id
               WHERE %(r)s::int IS NULL OR e.recolector_id = %(r)s
               ORDER BY e.solicitado_en DESC LIMIT 150""", {"r": recolector})
        recolectores = db.consultar("SELECT * FROM v_resumen_recolector")
        return templates.TemplateResponse(request, "escaneos.html", {
            "filas": filas, "recolectores": recolectores, "filtro": recolector})

    @r.get("/escaneos/{escaneo_id}", response_class=HTMLResponse)
    def escaneo_detalle(request: Request, escaneo_id: int):
        esc = db.consultar(
            """SELECT e.*, r.nombre AS recolector, r.url AS fuente_url, r.es_categoria
               FROM escaneo e JOIN recolector r ON r.id = e.recolector_id WHERE e.id = %s""",
            (escaneo_id,))
        if not esc:
            raise HTTPException(404, "Escaneo no encontrado")
        tiendas = db.consultar(
            """SELECT et.*, t.nombre AS tienda, t.url FROM escaneo_tienda et
               JOIN tienda t ON t.id = et.tienda_id WHERE et.escaneo_id = %s
               ORDER BY et.productos DESC""", (escaneo_id,))
        muestra = db.consultar(
            """SELECT o.*, t.nombre AS tienda FROM oferta o JOIN tienda t ON t.id = o.tienda_id
               WHERE o.escaneo_id = %s ORDER BY t.nombre, o.nombre_original LIMIT 300""",
            (escaneo_id,))
        return templates.TemplateResponse(request, "escaneo.html", {
            "e": esc[0], "tiendas": tiendas, "muestra": muestra})

    @r.post("/escaneos/general")
    def escaneo_general():
        with db.conexion() as conn:
            conn.execute(
                """INSERT INTO escaneo (recolector_id, origen)
                   SELECT id, 'general' FROM recolector r WHERE habilitado
                     AND NOT EXISTS (SELECT 1 FROM escaneo e WHERE e.recolector_id = r.id
                                     AND e.estado IN ('PENDIENTE','EN_CURSO'))""")
        return RedirectResponse("/escaneos", status_code=303)

    # ------------------------------------------------------------ Configuración
    @r.get("/configuracion", response_class=HTMLResponse)
    def configuracion(request: Request):
        recolectores = db.consultar("SELECT * FROM v_resumen_recolector")
        pendientes = db.consultar(
            """SELECT recolector_id, estado FROM escaneo
               WHERE estado IN ('PENDIENTE','EN_CURSO')""")
        activos = {p["recolector_id"]: p["estado"] for p in pendientes}
        return templates.TemplateResponse(request, "configuracion.html", {
            "recolectores": recolectores, "activos": activos})

    @r.post("/recolectores/{rid}/habilitar")
    def alternar(rid: int):
        with db.conexion() as conn:
            conn.execute("""UPDATE recolector SET habilitado = NOT habilitado, actualizado_en = now()
                            WHERE id = %s""", (rid,))
        return RedirectResponse("/configuracion", status_code=303)

    @r.post("/recolectores/{rid}/escanear")
    def escanear_ahora(rid: int):
        with db.conexion() as conn:
            conn.execute(
                """INSERT INTO escaneo (recolector_id, origen)
                   SELECT %s, 'manual' WHERE NOT EXISTS (
                     SELECT 1 FROM escaneo WHERE recolector_id = %s AND estado IN ('PENDIENTE','EN_CURSO'))""",
                (rid, rid))
        return RedirectResponse(f"/escaneos?recolector={rid}", status_code=303)

    # ------------------------------------------------------------ API JSON
    @r.get("/api/comparar", tags=["precios"])
    def api_comparar(q: str):
        return db.consultar(
            """SELECT * FROM v_ultima_oferta WHERE producto ILIKE %s OR marca ILIKE %s
               ORDER BY producto_id, precio LIMIT 500""", (f"%{q}%", f"%{q}%"))

    @r.get("/api/recolectores", tags=["precios"])
    def api_recolectores():
        return db.consultar("SELECT * FROM v_resumen_recolector")

    return r
