"""Carga un CSV o Excel a una tabla de PostgreSQL (ETL simple).

Uso:
  python scripts/cargar_datos.py data/ventas.csv                    # tabla = ventas, append
  python scripts/cargar_datos.py data/ventas.xlsx --hoja Hoja1 --tabla venta
  python scripts/cargar_datos.py data/ventas.csv --modo replace     # recrea la tabla
  python scripts/cargar_datos.py data/x.csv --sep ";"               # CSV con punto y coma
"""
import argparse
from pathlib import Path

import pandas as pd

from comun import motor, normalizar


def leer(ruta: Path, hoja, sep) -> pd.DataFrame:
    if ruta.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(ruta, sheet_name=hoja or 0)
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(ruta, sep=sep, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"No se pudo leer {ruta}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivo", type=Path)
    ap.add_argument("--tabla", help="nombre destino (por defecto, el del archivo)")
    ap.add_argument("--modo", choices=["append", "replace", "fail"], default="append")
    ap.add_argument("--hoja", help="hoja de Excel")
    ap.add_argument("--sep", default=",", help="separador CSV")
    args = ap.parse_args()

    df = leer(args.archivo, args.hoja, args.sep)
    df.columns = [normalizar(c) for c in df.columns]
    df = df.dropna(how="all")                       # limpieza: filas vacías
    df = df.drop_duplicates()                       # limpieza: duplicados exactos
    tabla = normalizar(args.tabla or args.archivo.stem)

    n = df.to_sql(tabla, motor(), if_exists=args.modo, index=False, method="multi", chunksize=1000)
    print(f"{len(df)} filas -> tabla '{tabla}' (modo {args.modo})")
    print(df.head().to_string(index=False))
    return n


if __name__ == "__main__":
    main()
