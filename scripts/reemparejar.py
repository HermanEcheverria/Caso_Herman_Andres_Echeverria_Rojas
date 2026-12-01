"""Rehace el emparejado de productos con la normalización actual.

Recalcula la clave de comparación de cada oferta guardada (nombre_original),
reasigna producto_id y elimina productos que quedaron sin ofertas.

Uso:  python scripts/reemparejar.py
      docker compose run --rm scripts scripts/reemparejar.py
"""
import psycopg
from psycopg.rows import dict_row

from comun import url_bd
from recolectores.normalizar import clave_comparacion, tamano_unidad


def main():
    with psycopg.connect(url_bd(), row_factory=dict_row) as conn:
        ofertas = conn.execute(
            """SELECT o.id, o.nombre_original, p.marca, p.variante
               FROM oferta o JOIN producto p ON p.id = o.producto_id""").fetchall()
        cache = {}
        with conn.cursor() as cur:
            for o in ofertas:
                clave = clave_comparacion(o["nombre_original"])
                if clave not in cache:
                    tam, uni = tamano_unidad(o["nombre_original"])
                    cur.execute(
                        """INSERT INTO producto (clave_comparacion, nombre, marca, tamano, unidad, variante)
                           VALUES (%s, %s, %s, %s, %s, %s)
                           ON CONFLICT (clave_comparacion) DO UPDATE
                             SET marca = COALESCE(producto.marca, EXCLUDED.marca)
                           RETURNING id""",
                        (clave, o["nombre_original"][:300], o["marca"], tam, uni, o["variante"]))
                    cache[clave] = cur.fetchone()["id"]
                cur.execute("UPDATE oferta SET producto_id = %s WHERE id = %s", (cache[clave], o["id"]))
            cur.execute("DELETE FROM producto p WHERE NOT EXISTS (SELECT 1 FROM oferta o WHERE o.producto_id = p.id)")
            borrados = cur.rowcount
        conn.commit()
        comp = conn.execute("SELECT COUNT(*) AS n FROM v_comparativo").fetchone()["n"]
    print(f"{len(ofertas)} ofertas reemparejadas en {len(cache)} productos "
          f"({borrados} productos obsoletos eliminados); {comp} productos en 2+ tiendas")


if __name__ == "__main__":
    main()
