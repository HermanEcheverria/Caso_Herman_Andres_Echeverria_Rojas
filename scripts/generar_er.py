"""Genera docs/esquema_bd.md (diagrama ER en Mermaid + diccionario de datos)
leyendo la BD real. Correrlo cada vez que cambie el esquema.

Uso:  python scripts/generar_er.py
"""
from comun import RAIZ  # primero: agrega la raíz del repo al path
from app import db  # noqa: E402

DESCRIPCION = {
    "recolector": ("Una fuente de escaneo por enlace del enunciado; habilitado y sector",
                   "PK id · UNIQUE clave · CHECK tipo"),
    "tienda": ("Comercio donde se capturó el precio (varias por categoría de PedidosYa)",
               "PK id · FK recolector_id · UNIQUE (recolector_id, nombre)"),
    "escaneo": ("Cada ejecución: origen, estado, inicio, fin, productos y error",
                "PK id · FK recolector_id · CHECK estado/origen"),
    "escaneo_tienda": ("Resultado por tienda dentro de un escaneo", "PK id · FK escaneo_id, tienda_id · UNIQUE (escaneo_id, tienda_id)"),
    "escaneo_evento": ("Bitácora con fecha y hora de cada escaneo", "PK id · FK escaneo_id (ON DELETE CASCADE)"),
    "producto": ("Producto normalizado que agrupa presentaciones equivalentes", "PK id · UNIQUE clave_comparacion · índice trigram en nombre"),
    "oferta": ("Precio capturado: nombre, tienda, precio, moneda, fecha y hora, URL de origen",
               "PK id · FK escaneo_id, tienda_id, producto_id · CHECK precio >= 0"),
    "configuracion": ("Programación de la ejecución general (fila única)", "PK id = 1 · CHECK rangos"),
}

ABREV = {
    "character varying": "varchar", "timestamp without time zone": "timestamp",
    "timestamp with time zone": "timestamptz", "double precision": "double",
    "time without time zone": "time",
}


def main():
    objs = db.objetos()
    tablas = [o["nombre"] for o in objs if o["tipo"] == "BASE TABLE"]
    vistas = [o["nombre"] for o in objs if o["tipo"] == "VIEW"]
    fks = db.llaves_foraneas()
    fk_cols = {(f["tabla"], f["columna"]) for f in fks}

    er = ["erDiagram"]
    dic = []
    for t in tablas:
        pk = set(db.llave_primaria(t))
        cols = db.columnas(t)
        er.append(f"    {t} {{")
        dic += [f"\n### {t}\n", "| Columna | Tipo | Nulo | Llave | Defecto |", "|---|---|---|---|---|"]
        for c in cols:
            tipo = ABREV.get(c["tipo"], c["tipo"]).replace(" ", "_")
            llaves = [k for k, ok in (("PK", c["nombre"] in pk), ("FK", (t, c["nombre"]) in fk_cols)) if ok]
            er.append(f"        {tipo} {c['nombre']}{' ' + ', '.join(llaves) if llaves else ''}")
            dic.append(
                f"| {c['nombre']} | {c['tipo']} | {'Sí' if c['nulo'] else 'No'} | "
                f"{', '.join(llaves)} | {(c['defecto'] or '').replace('|', '/')} |"
            )
        er.append("    }")
    for f in fks:
        er.append(f'    {f["ref_tabla"]} ||--o{{ {f["tabla"]} : "{f["columna"]}"')

    md = [
        "# Esquema de la base de datos",
        "",
        "> Generado automáticamente con `python scripts/generar_er.py` a partir de PostgreSQL.",
        "",
        "| Tabla | Propósito | Claves y restricciones |",
        "|---|---|---|",
        *[f"| `{t}` | {d} | {k} |" for t, (d, k) in DESCRIPCION.items() if t in tablas],
        "",
        "```mermaid",
        *er,
        "```",
        "",
        "## Diccionario de datos",
        *dic,
    ]
    if vistas:
        md += ["", "## Vistas (reportes)", "", *[f"- `{v}`" for v in vistas]]

    destino = RAIZ / "docs" / "esquema_bd.md"
    destino.parent.mkdir(exist_ok=True)
    destino.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"OK -> {destino}  ({len(tablas)} tablas, {len(fks)} relaciones, {len(vistas)} vistas)")


if __name__ == "__main__":
    main()
