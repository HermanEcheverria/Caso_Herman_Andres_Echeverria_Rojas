"""Ejecuta db/init/*.sql y *.sql.gz en orden (modo SIN Docker, no requiere psql).

  01_esquema.sql · 02_datos.sql · 03_vistas.sql · 04_escaneos_evidencia.sql.gz (datos reales)

Uso:  python scripts/init_db.py              # crea esquema, recolectores, vistas y carga la evidencia
      python scripts/init_db.py --reset      # borra el esquema public y lo recrea
      python scripts/init_db.py --sin-datos  # sin los escaneos de evidencia
"""
import argparse
import gzip

import psycopg

from comun import RAIZ, url_bd


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="DROP SCHEMA public CASCADE antes de crear")
    ap.add_argument("--sin-datos", action="store_true", help="no cargar 04_escaneos_evidencia.sql.gz")
    args = ap.parse_args()

    carpeta = RAIZ / "db" / "init"
    archivos = sorted([*carpeta.glob("*.sql"), *carpeta.glob("*.sql.gz")], key=lambda f: f.name)
    with psycopg.connect(url_bd(), autocommit=True) as conn:
        if args.reset:
            conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
            print("Esquema public reiniciado")
        for f in archivos:
            if f.suffix == ".gz":
                if args.sin_datos:
                    continue
                sql = gzip.decompress(f.read_bytes()).decode("utf-8-sig")
                # pg_dump agrega meta-comandos de psql (\restrict, \unrestrict): no son SQL
                sql = "\n".join(l for l in sql.splitlines() if not l.startswith("\\"))
            else:
                sql = f.read_text(encoding="utf-8-sig")  # tolera BOM
            conn.execute(sql)
            conn.execute("SET search_path TO public")  # el respaldo de pg_dump lo deja vacío
            print(f"OK  {f.name}")


if __name__ == "__main__":
    main()
