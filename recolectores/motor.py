"""Ejecuta un escaneo y guarda resultados. Aísla errores: un recolector o una
tienda que falla queda registrado y no detiene a los demás."""
import traceback

import psycopg
from psycopg.rows import dict_row

from . import cargar
from .normalizar import clave_comparacion, tamano_unidad


def _tienda_id(cur, recolector_id, nombre, url):
    cur.execute(
        """INSERT INTO tienda (recolector_id, nombre, url) VALUES (%s, %s, %s)
           ON CONFLICT (recolector_id, nombre) DO UPDATE SET url = COALESCE(EXCLUDED.url, tienda.url)
           RETURNING id""",
        (recolector_id, nombre[:160], url),
    )
    return cur.fetchone()["id"]


def _producto_id(cur, o):
    clave = clave_comparacion(o.nombre, o.marca)
    tam, uni = tamano_unidad(o.nombre)
    cur.execute(
        """INSERT INTO producto (clave_comparacion, nombre, marca, tamano, unidad, variante)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (clave_comparacion) DO UPDATE SET nombre = producto.nombre
           RETURNING id""",
        (clave, o.nombre[:300], (o.marca or None) and o.marca[:120], tam, uni, o.variante),
    )
    return cur.fetchone()["id"]


def evento(conn, escaneo_id, mensaje, nivel="INFO"):
    """Registra una línea en la bitácora del escaneo."""
    conn.execute("INSERT INTO escaneo_evento (escaneo_id, nivel, mensaje) VALUES (%s, %s, %s)",
                 (escaneo_id, nivel, mensaje[:2000]))


def ejecutar(dsn: str, escaneo_id: int) -> str:
    with psycopg.connect(dsn, row_factory=dict_row, autocommit=True) as conn:
        esc = conn.execute(
            """UPDATE escaneo SET estado = 'EN_CURSO', inicio = now() WHERE id = %s
               RETURNING recolector_id""", (escaneo_id,)).fetchone()
        rec = conn.execute("SELECT * FROM recolector WHERE id = %s", (esc["recolector_id"],)).fetchone()
        print(f"[escaneo {escaneo_id}] {rec['nombre']} ...", flush=True)
        evento(conn, escaneo_id, f"Inicio: recolectar {rec['nombre']} ({rec['tipo']})")
        try:
            resultados = cargar(rec["clave"])(rec["url"]).recolectar()
        except Exception as e:  # error de todo el recolector
            detalle = f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
            conn.execute("UPDATE escaneo SET estado='ERROR', fin=now(), error=%s WHERE id=%s",
                         (detalle[:4000], escaneo_id))
            evento(conn, escaneo_id, f"Error del recolector: {type(e).__name__}: {e}", "ERROR")
            print(f"[escaneo {escaneo_id}] ERROR {e}", flush=True)
            return "ERROR"

        total, errores = 0, []
        for r in resultados:
            with conn.transaction(), conn.cursor() as cur:
                tid = _tienda_id(cur, rec["id"], r.tienda, r.url)
                n = 0
                for o in r.ofertas:
                    if o.precio is None or not o.nombre:
                        continue
                    pid = _producto_id(cur, o)
                    cur.execute(
                        """INSERT INTO oferta (escaneo_id, tienda_id, producto_id, nombre_original,
                               precio, precio_regular, moneda, url_origen)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (escaneo_id, tid, pid, o.nombre[:400], o.precio, o.precio_regular,
                         o.moneda, o.url or r.url or rec["url"]),
                    )
                    n += 1
                estado = "ERROR" if r.error and not n else ("OK" if n else "VACIO")
                cur.execute(
                    """INSERT INTO escaneo_tienda (escaneo_id, tienda_id, estado, productos, error)
                       VALUES (%s,%s,%s,%s,%s) ON CONFLICT (escaneo_id, tienda_id)
                       DO UPDATE SET productos = escaneo_tienda.productos + EXCLUDED.productos""",
                    (escaneo_id, tid, estado, n, r.error),
                )
            total += n
            if r.nota:
                evento(conn, escaneo_id, f"{r.tienda}: {r.nota}")
            evento(conn, escaneo_id, f"{r.tienda}: {n} productos" + (f" · {r.error}" if r.error else ""),
                   "ERROR" if r.error and not n else "OK")
            if r.error:
                errores.append(f"{r.tienda}: {r.error}")

        if total == 0:
            estado = "ERROR"
        elif errores:
            estado = "PARCIAL"
        else:
            estado = "OK"
        conn.execute(
            "UPDATE escaneo SET estado=%s, fin=now(), productos=%s, error=%s WHERE id=%s",
            (estado, total, ("\n".join(errores) or ("Sin productos" if not total else None)), escaneo_id),
        )
        evento(conn, escaneo_id, f"Fin: {estado} · {total} productos en {len(resultados)} tienda(s)",
               "ERROR" if estado == "ERROR" else "OK")
        print(f"[escaneo {escaneo_id}] {estado}: {total} productos, {len(resultados)} tienda(s)", flush=True)
        return estado
