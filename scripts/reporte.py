"""Ejecuta una vista o consulta y la exporta a CSV / Excel.

Uso:
  python scripts/reporte.py --vista v_ventas_por_cliente
  python scripts/reporte.py --vista v_ventas_por_cliente --salida salidas/ventas.xlsx
  python scripts/reporte.py --sql "SELECT estado, COUNT(*) FROM pedido GROUP BY estado"
"""
import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from comun import RAIZ, motor, normalizar


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--vista")
    g.add_argument("--sql")
    ap.add_argument("--salida", type=Path, help=".csv o .xlsx (por defecto salidas/<vista>_<fecha>.csv)")
    args = ap.parse_args()

    if args.vista:
        consulta = f'SELECT * FROM "{normalizar(args.vista)}"'
    else:
        consulta = args.sql
    with motor().connect() as conn:
        df = pd.read_sql(text(consulta), conn)

    print(df.to_string(index=False, max_rows=30))

    salida = args.salida or RAIZ / "salidas" / f"{args.vista or 'consulta'}_{datetime.now():%Y%m%d_%H%M}.csv"
    salida.parent.mkdir(parents=True, exist_ok=True)
    if salida.suffix.lower() == ".xlsx":
        df.to_excel(salida, index=False)
    else:
        df.to_csv(salida, index=False, encoding="utf-8-sig")
    print(f"\n{len(df)} filas -> {salida}")


if __name__ == "__main__":
    main()
