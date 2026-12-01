"""Ejecuta db/init/*.sql en orden (para el modo SIN Docker, no requiere psql).

Uso:  python scripts/init_db.py            # crea esquema, datos y vistas
      python scripts/init_db.py --reset    # borra el esquema public y lo recrea
"""
import argparse

import psycopg

from comun import RAIZ, url_bd


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="DROP SCHEMA public CASCADE antes de crear")
    args = ap.parse_args()

    archivos = sorted((RAIZ / "db" / "init").glob("*.sql"))
    with psycopg.connect(url_bd(), autocommit=True) as conn:
        if args.reset:
            conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
            print("Esquema public reiniciado")
        for f in archivos:
            conn.execute(f.read_text(encoding="utf-8"))
            print(f"OK  {f.name}")


if __name__ == "__main__":
    main()
