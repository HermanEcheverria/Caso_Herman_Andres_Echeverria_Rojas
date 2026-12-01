"""Genera docs/esquema_bd.md (diagrama ER en Mermaid + diccionario de datos)
leyendo la BD real. Correrlo cada vez que cambie el esquema.

Uso:  python scripts/generar_er.py
"""
from comun import RAIZ  # primero: agrega la raíz del repo al path
from app import db  # noqa: E402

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
