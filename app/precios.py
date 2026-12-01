"""Pantallas del portal: Resumen, Comparativos, Escaneo y Configuración."""
from collections import defaultdict
from statistics import mean
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db

SQL_OFERTAS_SECTOR = """
    SELECT u.*, r.sector, r.id AS recolector_id
    FROM v_ultima_oferta u
    JOIN tienda t     ON t.id = u.tienda_id
    JOIN recolector r ON r.id = t.recolector_id
    WHERE %(sector)s = 'Todos' OR r.sector = %(sector)s"""


def _sectores():
    return [f["sector"] for f in db.consultar("SELECT DISTINCT sector FROM recolector ORDER BY sector")]


def _tablero(sector: str, mi_tienda: str | None, q: str = ""):
    """Indicadores de comparación de precios entre tiendas de un sector."""
    filas = db.consultar(SQL_OFERTAS_SECTOR, {"sector": sector})
    por_producto = defaultdict(dict)
    info = {}
    for f in filas:
        actual = por_producto[f["producto_id"]].get(f["tienda"])
        if actual is None or f["precio"] < actual["precio"]:
            por_producto[f["producto_id"]][f["tienda"]] = f
        info[f["producto_id"]] = f
    comparables = {p: t for p, t in por_producto.items() if len(t) >= 2}
    tiendas = sorted({t for ts in comparables.values() for t in ts})
    conteo = {t: sum(1 for ts in comparables.values() if t in ts) for t in tiendas}
    if not mi_tienda or mi_tienda not in tiendas:
        mi_tienda = max(conteo, key=conteo.get) if conteo else None

    def dif(ts, t):  # % de la tienda t frente al promedio de las demás
        otros = [float(v["precio"]) for k, v in ts.items() if k != t]
        base = mean(otros)
        return (float(ts[t]["precio"]) - base) / base * 100 if base else 0

    nivel = []
    for t in tiendas:
        difs = [dif(ts, t) for ts in comparables.values() if t in ts]
        nivel.append({"tienda": t, "dif": mean(difs) if difs else 0, "n": len(difs),
                      "mas_barata": sum(1 for ts in comparables.values() if t in ts
                                        and float(ts[t]["precio"]) == min(float(v["precio"]) for v in ts.values()))})
    for n in nivel:
        n["pct_barata"] = n["mas_barata"] / n["n"] * 100 if n["n"] else 0

    kpi, duelo, categorias, revisar = None, [], [], []
    if mi_tienda:
        mios = {p: ts for p, ts in comparables.items() if mi_tienda in ts}
        difs = [dif(ts, mi_tienda) for ts in mios.values()]
        mejor = sum(1 for ts in mios.values()
                    if float(ts[mi_tienda]["precio"]) == min(float(v["precio"]) for v in ts.values()))
        for p, ts in mios.items():
            minimo = min(float(v["precio"]) for v in ts.values())
            mio = float(ts[mi_tienda]["precio"])
            if minimo and mio > minimo * 1.10:
                revisar.append({"producto_id": p, "producto": info[p]["producto"], "mio": mio, "minimo": minimo,
                                "tienda_min": min(ts.values(), key=lambda v: v["precio"])["tienda"],
                                "dif": (mio - minimo) / minimo * 100})
        revisar.sort(key=lambda r: -r["dif"])
        kpi = {"posicion": mean(difs) if difs else 0, "comparables": len(mios), "total": conteo.get(mi_tienda, 0),
               "mejor": mejor, "pct_mejor": mejor / len(mios) * 100 if mios else 0, "revisar": len(revisar)}
        for otra in tiendas:
            if otra == mi_tienda:
                continue
            g = e = p_ = 0
            ds = []
            for ts in mios.values():
                if otra in ts:
                    a, b = float(ts[mi_tienda]["precio"]), float(ts[otra]["precio"])
                    ds.append((a - b) / b * 100 if b else 0)
                    if a < b * 0.99:
                        g += 1
                    elif a > b * 1.01:
                        p_ += 1
                    else:
                        e += 1
            if g + e + p_:
                duelo.append({"tienda": otra, "gana": g, "empata": e, "pierde": p_, "n": g + e + p_,
                              "dif": mean(ds)})
        por_marca = defaultdict(list)
        for p, ts in mios.items():
            por_marca[info[p]["marca"] or "Sin marca"].append(dif(ts, mi_tienda))
        categorias = sorted(({"marca": m, "dif": mean(v), "n": len(v)} for m, v in por_marca.items() if len(v) >= 2),
                            key=lambda c: c["dif"])[:12]

    lista = []
    for p, ts in comparables.items():
        if q and q.lower() not in (info[p]["producto"] or "").lower() and q.lower() not in (info[p]["marca"] or "").lower():
            continue
        precios = sorted(ts.values(), key=lambda v: v["precio"])
        lista.append({"id": p, "producto": info[p]["producto"], "marca": info[p]["marca"],
                      "tamano": info[p]["tamano"], "unidad": info[p]["unidad"], "ofertas": precios,
                      "dif": float(precios[-1]["precio"] - precios[0]["precio"])})
    lista.sort(key=lambda x: -x["dif"])
    return {"tiendas": tiendas, "mi_tienda": mi_tienda, "kpi": kpi, "nivel": sorted(nivel, key=lambda n: n["dif"]),
            "duelo": duelo, "categorias": categorias, "revisar": revisar[:15], "lista": lista[:80],
            "n_comparables": len(comparables)}


def router(templates) -> APIRouter:
    r = APIRouter()

    # ------------------------------------------------------------ Resumen
    @r.get("/", response_class=HTMLResponse)
    def resumen(request: Request):
        sectores = []
        for s in _sectores():
            filas = db.consultar(SQL_OFERTAS_SECTOR, {"sector": s})
            tiendas = defaultdict(int)
            prods = defaultdict(set)
            for f in filas:
                tiendas[f["tienda"]] += 1
                prods[f["producto_id"]].add(f["tienda_id"])
            ultimo = max((f["capturado_en"] for f in filas), default=None)
            sectores.append({"sector": s, "tiendas": sorted(tiendas.items(), key=lambda x: -x[1]),
                             "productos": len(filas), "comparables": sum(1 for v in prods.values() if len(v) >= 2),
                             "ultimo": ultimo})
        escaneos = db.consultar(
            """SELECT e.*, r.nombre AS recolector FROM escaneo e JOIN recolector r ON r.id = e.recolector_id
               ORDER BY e.solicitado_en DESC LIMIT 10""")
        totales = db.consultar(
            """SELECT (SELECT COUNT(*) FROM oferta) ofertas, (SELECT COUNT(*) FROM producto) productos,
                      (SELECT COUNT(DISTINCT lower(COALESCE(url, nombre))) FROM tienda) tiendas,
                      (SELECT COUNT(*) FROM recolector WHERE habilitado) activos,
                      (SELECT COUNT(*) FROM recolector) recolectores""")[0]
        return templates.TemplateResponse(request, "resumen.html", {
            "sectores": sectores, "escaneos": escaneos, "t": totales})

    # ------------------------------------------------------------ Comparativos
    @r.get("/comparativos", response_class=HTMLResponse)
    def comparativos(request: Request, sector: str = "Todos", tienda: str | None = None, q: str = ""):
        sectores = ["Todos", *_sectores()]
        if sector not in sectores:
            sector = "Todos"
        return templates.TemplateResponse(request, "comparativos.html", {
            "sector": sector, "sectores": sectores, "q": q, **_tablero(sector, tienda, q)})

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
               ORDER BY e.solicitado_en DESC LIMIT 100""", {"r": recolector})
        progreso = db.consultar("SELECT * FROM v_resumen_recolector")
        bitacora = db.consultar(
            """SELECT ev.*, r.nombre AS recolector FROM escaneo_evento ev
               JOIN escaneo e ON e.id = ev.escaneo_id JOIN recolector r ON r.id = e.recolector_id
               WHERE %(r)s::int IS NULL OR e.recolector_id = %(r)s
               ORDER BY ev.momento DESC LIMIT 120""", {"r": recolector})
        en_marcha = any(p["estado"] in ("PENDIENTE", "EN_CURSO") for p in progreso)
        return templates.TemplateResponse(request, "escaneos.html", {
            "filas": filas, "progreso": progreso, "bitacora": bitacora, "filtro": recolector,
            "sectores": _sectores(), "en_marcha": en_marcha})

    @r.post("/escaneos/lanzar")
    def lanzar(que: str = Form("todo")):
        """que = 'todo' (habilitados) | 'sector:<nombre>' | 'rec:<id>'."""
        filtro, params = "r.habilitado", {}
        origen = "general"
        if que.startswith("sector:"):
            filtro, params = "r.habilitado AND r.sector = %(s)s", {"s": que[7:]}
        elif que.startswith("rec:"):
            filtro, params, origen = "r.id = %(id)s", {"id": int(que[4:])}, "manual"
        params["origen"] = origen
        with db.conexion() as conn:
            conn.execute(
                f"""INSERT INTO escaneo (recolector_id, origen)
                    SELECT r.id, %(origen)s FROM recolector r WHERE {filtro}
                      AND NOT EXISTS (SELECT 1 FROM escaneo e WHERE e.recolector_id = r.id
                                      AND e.estado IN ('PENDIENTE','EN_CURSO'))""", params)
            if que == "todo":
                conn.execute("UPDATE configuracion SET ultima_general = now() WHERE id = 1")
        return RedirectResponse("/escaneos", status_code=303)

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
        eventos = db.consultar(
            "SELECT * FROM escaneo_evento WHERE escaneo_id = %s ORDER BY momento", (escaneo_id,))
        muestra = db.consultar(
            """SELECT o.*, t.nombre AS tienda FROM oferta o JOIN tienda t ON t.id = o.tienda_id
               WHERE o.escaneo_id = %s ORDER BY t.nombre, o.nombre_original LIMIT 300""",
            (escaneo_id,))
        return templates.TemplateResponse(request, "escaneo.html", {
            "e": esc[0], "tiendas": tiendas, "eventos": eventos, "muestra": muestra})

    # ------------------------------------------------------------ Configuración
    @r.get("/configuracion", response_class=HTMLResponse)
    def configuracion(request: Request, msg: str | None = None):
        recolectores = db.consultar(
            """SELECT v.*, r.sector, r.nota, r.clave, r.es_categoria
               FROM v_resumen_recolector v JOIN recolector r ON r.id = v.id ORDER BY r.sector, r.id""")
        grupos = defaultdict(list)
        for rec in recolectores:
            grupos[rec["sector"]].append(rec)
        conf = db.consultar("SELECT * FROM configuracion WHERE id = 1")[0]
        return templates.TemplateResponse(request, "configuracion.html", {
            "grupos": dict(grupos), "conf": conf, "msg": msg})

    @r.post("/configuracion/programacion")
    def guardar_programacion(activa: str | None = Form(None), cada_horas: int = Form(...),
                             hora_inicio: str = Form(...), paralelos: int = Form(...)):
        if not (1 <= cada_horas <= 168 and 1 <= paralelos <= 8):
            raise HTTPException(400, "Valores fuera de rango")
        with db.conexion() as conn:
            conn.execute(
                """UPDATE configuracion SET activa=%s, cada_horas=%s, hora_inicio=%s, paralelos=%s,
                          actualizado_en=now() WHERE id = 1""",
                (activa is not None, cada_horas, hora_inicio, paralelos))
        return RedirectResponse("/configuracion?msg=" + quote("Programación guardada"), status_code=303)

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

    @r.get("/api/escaneos/{escaneo_id}/eventos", tags=["precios"])
    def api_eventos(escaneo_id: int):
        return db.consultar("SELECT * FROM escaneo_evento WHERE escaneo_id = %s ORDER BY momento", (escaneo_id,))

    return r
