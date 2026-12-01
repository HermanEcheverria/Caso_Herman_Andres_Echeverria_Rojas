"""Genera docs/evidencia_escaneos.md: último escaneo de cada enlace y resultado por tienda.

Uso:  python scripts/evidencia.py
"""
from datetime import datetime

import psycopg
from psycopg.rows import dict_row

from comun import RAIZ, url_bd


def main():
    with psycopg.connect(url_bd(), row_factory=dict_row) as conn:
        recs = conn.execute(
            """SELECT r.id, r.nombre, r.url, r.alcance, r.es_categoria, e.id AS escaneo, e.estado,
                      e.inicio, e.fin, e.productos, e.error
               FROM recolector r
               LEFT JOIN LATERAL (SELECT * FROM escaneo e WHERE e.recolector_id = r.id AND e.estado <> 'PENDIENTE'
                                  ORDER BY (e.estado IN ('OK','PARCIAL')) DESC, e.fin DESC NULLS LAST LIMIT 1) e ON true
               ORDER BY r.id""").fetchall()
        totales = conn.execute(
            """SELECT (SELECT COUNT(*) FROM oferta) ofertas, (SELECT COUNT(DISTINCT lower(COALESCE(url, nombre))) FROM tienda) tiendas,
                      (SELECT COUNT(*) FROM producto) productos, (SELECT COUNT(*) FROM v_comparativo) comparables""").fetchone()
        md = ["# Evidencia de ejecución por enlace y por tienda", "",
              f"> Generado con `python scripts/evidencia.py` el {datetime.now():%Y-%m-%d %H:%M} desde PostgreSQL.",
              "",
              f"**Totales:** {totales['ofertas']} precios capturados · {totales['tiendas']} tiendas · "
              f"{totales['productos']} productos normalizados · {totales['comparables']} productos comparables en 2+ tiendas.",
              "",
              "| # | Enlace | Alcance | Escaneo | Estado | Inicio | Fin | Productos | Tiendas |",
              "|---|---|---|---|---|---|---|---|---|"]
        detalle = []
        for r in recs:
            tiendas = conn.execute(
                """SELECT t.nombre, t.url, et.estado, et.productos, et.error FROM escaneo_tienda et
                   JOIN tienda t ON t.id = et.tienda_id WHERE et.escaneo_id = %s ORDER BY et.productos DESC""",
                (r["escaneo"],)).fetchall() if r["escaneo"] else []
            f = lambda d: d.strftime("%Y-%m-%d %H:%M:%S") if d else "—"
            md.append(f"| {r['id']} | [{r['nombre']}]({r['url']}) | {r['alcance']} | #{r['escaneo'] or '—'} | "
                      f"{r['estado'] or 'sin ejecutar'} | {f(r['inicio'])} | {f(r['fin'])} | {r['productos'] or 0} | {len(tiendas)} |")
            detalle += ["", f"## {r['id']}. {r['nombre']}", "",
                        "| Tienda | Estado | Productos | Detalle |", "|---|---|---|---|"]
            for t in tiendas:
                nombre = f"[{t['nombre']}]({t['url']})" if t["url"] else t["nombre"]
                detalle.append(f"| {nombre} | {t['estado']} | {t['productos']} | {t['error'] or ''} |")
            muestra = conn.execute(
                """SELECT t.nombre AS tienda, o.nombre_original, o.precio, o.moneda, o.capturado_en, o.url_origen
                   FROM oferta o JOIN tienda t ON t.id = o.tienda_id WHERE o.escaneo_id = %s
                   ORDER BY o.id LIMIT 5""", (r["escaneo"],)).fetchall() if r["escaneo"] else []
            if muestra:
                detalle += ["", "Muestra de precios guardados:", "",
                            "| Tienda | Producto | Precio | Moneda | Capturado | URL de origen |", "|---|---|---|---|---|---|"]
                for m in muestra:
                    detalle.append(f"| {m['tienda']} | {m['nombre_original']} | {m['precio']} | {m['moneda']} | "
                                   f"{m['capturado_en']:%Y-%m-%d %H:%M:%S} | [ver]({m['url_origen']}) |")
        destino = RAIZ / "docs" / "evidencia_escaneos.md"
        destino.write_text("\n".join(md + detalle) + "\n", encoding="utf-8")
        print(f"OK -> {destino}")


if __name__ == "__main__":
    main()
