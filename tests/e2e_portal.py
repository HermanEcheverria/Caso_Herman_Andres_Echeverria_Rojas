"""Prueba de extremo a extremo del portal contra una instalación en marcha.

Recorre lo que pide el enunciado usando el portal (HTTP) y verifica el resultado en
PostgreSQL. Deja la configuración como estaba y borra solo lo que la prueba crea.

  python tests/e2e_portal.py                       # portal en :8000, BD en :5440
  python tests/e2e_portal.py --sin-escaneo-real    # no espera escaneos reales
Variables: PORTAL_URL, DATABASE_URL
"""
import argparse
import os
import re
import sys
import time

import psycopg
import requests
from psycopg.rows import dict_row

PORTAL = os.getenv("PORTAL_URL", "http://127.0.0.1:8000")
DSN = os.getenv("DATABASE_URL", "postgresql://caso:caso@127.0.0.1:5440/caso")
resultados = []


def caso(nombre, ok, detalle=""):
    resultados.append((ok, nombre, detalle))
    print(f"{'PASA' if ok else 'FALLA'}  {nombre}{'  · ' + detalle if detalle else ''}", flush=True)


def bd():
    return psycopg.connect(DSN, row_factory=dict_row, autocommit=True)


def get(ruta):
    return requests.get(PORTAL + ruta, timeout=60)


def post(ruta, datos=None):
    return requests.post(PORTAL + ruta, data=datos or {}, timeout=60, allow_redirects=False)


def esperar_escaneo(eid, limite=600):
    fin = time.time() + limite
    with bd() as c:
        while time.time() < fin:
            e = c.execute("SELECT * FROM escaneo WHERE id = %s", (eid,)).fetchone()
            if e["estado"] in ("OK", "PARCIAL", "ERROR"):
                return e
            time.sleep(3)
    return e


def ultimo_escaneo(c, rid):
    return c.execute("SELECT * FROM escaneo WHERE recolector_id = %s ORDER BY id DESC LIMIT 1", (rid,)).fetchone()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sin-escaneo-real", action="store_true")
    args = ap.parse_args()
    c = bd()
    recs = c.execute("SELECT * FROM recolector ORDER BY id").fetchall()
    estado_original = {r["id"]: r["habilitado"] for r in recs}
    conf_original = c.execute("SELECT * FROM configuracion WHERE id = 1").fetchone()

    # ---------------------------------------------------------------- 1. Pantallas
    paginas = ["/", "/comparativos", "/escaneos", "/configuracion", "/datos", "/docs", "/salud",
               "/api/recolectores", "/api/comparar?q=coca", "/t/oferta", "/t/v_comparativo"]
    paginas += [f"/comparativos?sector={s['sector']}" for s in
                c.execute("SELECT DISTINCT sector FROM recolector").fetchall()]
    for p in paginas:
        r = get(p)
        caso(f"GET {p}", r.status_code == 200, str(r.status_code))
    for r_ in recs:
        e = ultimo_escaneo(c, r_["id"])
        if e:
            r = get(f"/escaneos/{e['id']}")
            caso(f"Detalle del escaneo #{e['id']} ({r_['nombre']})", r.status_code == 200 and r_["nombre"] in r.text)
    pid = c.execute("SELECT producto_id FROM v_comparativo LIMIT 1").fetchone()
    if pid:
        r = get(f"/comparativos/{pid['producto_id']}")
        caso("Detalle de producto comparable", r.status_code == 200 and "Precio actual por tienda" in r.text)
    caso("Producto inexistente devuelve 404", get("/comparativos/99999999").status_code == 404)

    # ---------------------------------------------------------------- 2. Consistencia con PostgreSQL
    html = get("/").text
    tot = c.execute("""SELECT (SELECT COUNT(*) FROM oferta) ofertas,
                              (SELECT COUNT(DISTINCT lower(COALESCE(url, nombre))) FROM tienda) tiendas""").fetchone()
    nums = [int(n.replace(",", "")) for n in re.findall(r'class="num">([\d,]+)', html)]
    caso("Resumen: precios capturados = filas de oferta", tot["ofertas"] in nums, f"BD {tot['ofertas']}")
    caso("Resumen: tiendas = tiendas físicas", tot["tiendas"] in nums, f"BD {tot['tiendas']}")
    comp = c.execute("SELECT COUNT(*) n FROM v_comparativo").fetchone()["n"]
    caso("Comparativos (Todos) = vista v_comparativo",
         f"{comp:,} productos comparables" in get("/comparativos?sector=Todos").text, f"BD {comp}")
    dup = c.execute("""SELECT COUNT(*) n FROM (SELECT producto_id, lower(COALESCE(t.url, t.nombre)) k, COUNT(*)
                       FROM v_ultima_oferta u JOIN tienda t ON t.id = u.tienda_id
                       GROUP BY 1, 2 HAVING COUNT(*) > 1) x""").fetchone()["n"]
    caso("Una tienda física no se compara consigo misma", dup == 0, f"{dup} duplicados")
    faltan = c.execute("""SELECT COUNT(*) n FROM oferta WHERE nombre_original = '' OR precio IS NULL
                          OR moneda IS NULL OR capturado_en IS NULL OR url_origen IS NULL OR url_origen = ''""").fetchone()["n"]
    caso("Ofertas con nombre, precio, moneda, fecha y URL", faltan == 0, f"{faltan} incompletas")
    caso("Cada oferta ligada a una tienda",
         c.execute("SELECT COUNT(*) n FROM oferta o LEFT JOIN tienda t ON t.id=o.tienda_id WHERE t.id IS NULL").fetchone()["n"] == 0)
    for r_ in recs:
        e = c.execute("""SELECT * FROM escaneo WHERE recolector_id=%s AND estado IN ('OK','PARCIAL')
                         ORDER BY id DESC LIMIT 1""", (r_["id"],)).fetchone()
        caso(f"Cobertura real: {r_['nombre']}", bool(e and e["productos"] > 0),
             f"escaneo #{e['id']}: {e['productos']} productos" if e else "sin escaneo OK")
    for r_ in [x for x in recs if x["es_categoria"]]:
        e = c.execute("""SELECT e.id, COUNT(et.*) t FROM escaneo e JOIN escaneo_tienda et ON et.escaneo_id = e.id
                         WHERE e.recolector_id=%s AND e.estado IN ('OK','PARCIAL') GROUP BY e.id ORDER BY e.id DESC LIMIT 1""",
                      (r_["id"],)).fetchone()
        caso(f"Categoría con tiendas identificadas: {r_['nombre']}", bool(e and e["t"] > 1), f"{e['t'] if e else 0} tiendas")
    for clave in ("pya_super24", "pya_fresh_naranjo"):
        r_ = next(x for x in recs if x["clave"] == clave)
        directo = c.execute("SELECT COUNT(*) n FROM escaneo WHERE recolector_id=%s AND estado='OK'", (r_["id"],)).fetchone()["n"]
        caso(f"Enlace directo escaneado aparte: {r_['nombre']}", directo > 0)

    # ---------------------------------------------------------------- 3. Habilitar / deshabilitar
    rid = next(x["id"] for x in recs if x["clave"] == "batres")
    post(f"/recolectores/{rid}/habilitar")
    h1 = c.execute("SELECT habilitado FROM recolector WHERE id=%s", (rid,)).fetchone()["habilitado"]
    caso("Deshabilitar desde el portal", h1 is (not estado_original[rid]))
    caso("Configuración muestra el estado", "Deshabilitar" in get("/configuracion").text)

    # ---------------------------------------------------------------- 4. Ejecución general excluye deshabilitados
    antes = c.execute("SELECT COALESCE(MAX(id),0) m FROM escaneo").fetchone()["m"]
    activos_previos = {x["recolector_id"] for x in c.execute(
        "SELECT recolector_id FROM escaneo WHERE estado IN ('PENDIENTE','EN_CURSO')").fetchall()}
    post("/escaneos/lanzar", {"que": "todo"})
    nuevos = c.execute("SELECT e.*, r.clave, r.tipo FROM escaneo e JOIN recolector r ON r.id=e.recolector_id WHERE e.id > %s",
                       (antes,)).fetchall()
    caso("Ejecución general excluye el deshabilitado", all(n["recolector_id"] != rid for n in nuevos),
         f"{len(nuevos)} encolados")
    esperados = {x["id"] for x in recs if x["habilitado"] and x["id"] != rid} - activos_previos
    caso("Ejecución general incluye todos los habilitados", {n["recolector_id"] for n in nuevos} == esperados)
    # limpiar: los de navegador quedan en cola si no hay worker local; los http se ejecutan de verdad
    c.execute("DELETE FROM escaneo WHERE id > %s AND estado = 'PENDIENTE' AND recolector_id IN "
              "(SELECT id FROM recolector WHERE tipo = 'navegador')", (antes,))
    post(f"/recolectores/{rid}/habilitar")
    caso("Volver a habilitar", c.execute("SELECT habilitado FROM recolector WHERE id=%s", (rid,)).fetchone()["habilitado"]
         is estado_original[rid])

    # ---------------------------------------------------------------- 5. Escanear ahora: sin duplicar
    novex = next(x for x in recs if x["clave"] == "novex")
    post(f"/recolectores/{novex['id']}/escanear")
    post(f"/recolectores/{novex['id']}/escanear")
    pend = c.execute("SELECT COUNT(*) n FROM escaneo WHERE recolector_id=%s AND estado IN ('PENDIENTE','EN_CURSO')",
                     (novex["id"],)).fetchone()["n"]
    caso("«Escanear ahora» dos veces no duplica el escaneo", pend == 1, f"{pend} activos")

    # ---------------------------------------------------------------- 6. Error aislado de un recolector
    c.execute("""INSERT INTO recolector (clave, nombre, url, alcance, sector, tipo)
                 VALUES ('e2e_falla', 'Prueba E2E (falla a propósito)', 'https://invalido.local', 'prueba', 'Prueba', 'http')""")
    fid = c.execute("SELECT id FROM recolector WHERE clave='e2e_falla'").fetchone()["id"]
    post(f"/recolectores/{fid}/escanear")
    ef = ultimo_escaneo(c, fid)
    ef = esperar_escaneo(ef["id"], 90)
    caso("Recolector con fallo queda en ERROR con detalle", ef["estado"] == "ERROR" and bool(ef["error"]),
         (ef["error"] or "")[:60])
    ev = c.execute("SELECT COUNT(*) n FROM escaneo_evento WHERE escaneo_id=%s AND nivel='ERROR'", (ef["id"],)).fetchone()["n"]
    caso("El fallo queda en la bitácora", ev > 0)
    caso("El fallo se ve en la pantalla Escaneo", "Prueba E2E" in get("/escaneos").text)
    c.execute("DELETE FROM escaneo WHERE recolector_id=%s", (fid,))
    c.execute("DELETE FROM recolector WHERE id=%s", (fid,))

    # ---------------------------------------------------------------- 7. Programación
    r = post("/configuracion/programacion", {"activa": "on", "cada_horas": "12", "hora_inicio": "03:30", "paralelos": "3"})
    cf = c.execute("SELECT * FROM configuracion WHERE id=1").fetchone()
    caso("Guardar programación", r.status_code == 303 and cf["cada_horas"] == 12 and str(cf["hora_inicio"])[:5] == "03:30")
    caso("Programación fuera de rango se rechaza",
         post("/configuracion/programacion", {"cada_horas": "0", "hora_inicio": "02:00", "paralelos": "4"}).status_code == 400)
    c.execute("UPDATE configuracion SET activa=%s, cada_horas=%s, hora_inicio=%s, paralelos=%s, ultima_general=%s WHERE id=1",
              (conf_original["activa"], conf_original["cada_horas"], conf_original["hora_inicio"],
               conf_original["paralelos"], conf_original["ultima_general"]))

    # ---------------------------------------------------------------- 8. Escaneo real completo (Novex, worker Docker)
    if not args.sin_escaneo_real:
        e = ultimo_escaneo(c, novex["id"])
        e = esperar_escaneo(e["id"], 600)
        caso("Escaneo real de Novex termina OK", e["estado"] == "OK", f"{e['productos']} productos")
        n = c.execute("SELECT COUNT(*) n FROM oferta WHERE escaneo_id=%s", (e["id"],)).fetchone()["n"]
        caso("Productos del registro = ofertas guardadas", n == e["productos"], f"{n} ofertas")
        caso("Fecha y hora de inicio y fin registradas", bool(e["inicio"] and e["fin"] and e["fin"] >= e["inicio"]))
        caso("Resultado por tienda registrado",
             c.execute("SELECT COUNT(*) n FROM escaneo_tienda WHERE escaneo_id=%s", (e["id"],)).fetchone()["n"] == 1)
        caso("Bitácora con inicio y fin",
             c.execute("SELECT COUNT(*) n FROM escaneo_evento WHERE escaneo_id=%s", (e["id"],)).fetchone()["n"] >= 3)

    # restaurar habilitados por si algo quedó distinto
    for k, v in estado_original.items():
        c.execute("UPDATE recolector SET habilitado=%s WHERE id=%s", (v, k))
    c.close()
    fallas = [r for r in resultados if not r[0]]
    print(f"\n{len(resultados) - len(fallas)}/{len(resultados)} pruebas pasaron")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
