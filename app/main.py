"""Portal comparador de precios (FastAPI).

Pantallas del caso en precios.py (Comparativos, Escaneo, Configuración).
Además, explorador genérico de tablas:

- /                  panel con conteo por tabla
- /t/{tabla}         listado (tablas y vistas)
- /t/{tabla}/nuevo   formulario de alta generado desde information_schema
- /api/{tabla}       JSON (documentado en /docs)
- /salud             health check
"""
import os
from pathlib import Path
from urllib.parse import quote

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from psycopg import sql

from . import db
from .precios import router as router_precios

BASE = Path(__file__).parent
TITULO = os.getenv("APP_TITULO", "Comparador de precios GT")
LIMITE = 500

app = FastAPI(title=TITULO, description="API y portal del caso (FastAPI + PostgreSQL)")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
def _contexto_global(request):
    """Disponible en todas las plantillas: próxima ejecución general programada."""
    from recolectores.programacion import proxima
    try:
        conf = db.consultar("""SELECT *, COALESCE(worker_navegador_visto > now() - interval '45 seconds', false)
                                      AS worker_nav_activo FROM configuracion WHERE id = 1""")[0]
        sig = proxima(conf)
    except Exception:
        conf, sig = {}, None
    return {"proximo_escaneo": sig.strftime("%Y-%m-%d %H:%M") if sig else None,
            "worker_nav_activo": bool(conf.get("worker_nav_activo"))}


templates = Jinja2Templates(directory=BASE / "templates", context_processors=[_contexto_global])
templates.env.globals["titulo"] = TITULO
app.include_router(router_precios(templates))


def _objeto(nombre: str) -> dict:
    """Valida contra el catálogo (evita inyección SQL por nombre de tabla)."""
    for o in db.objetos():
        if o["nombre"] == nombre:
            return o
    raise HTTPException(404, f"No existe la tabla o vista '{nombre}'")


def _menu():
    objs = db.objetos()
    return (
        [o["nombre"] for o in objs if o["tipo"] == "BASE TABLE"],
        [o["nombre"] for o in objs if o["tipo"] == "VIEW"],
    )


def _filas(nombre: str, limite: int = LIMITE):
    q = sql.SQL("SELECT * FROM {} LIMIT %s").format(sql.Identifier(nombre))
    return db.consultar(q, (limite,))


def _editable(col: dict) -> bool:
    defecto = col["defecto"] or ""
    return not (col["identidad"] or defecto.startswith("nextval("))


def _tipo_input(tipo: str) -> str:
    if tipo in ("integer", "bigint", "smallint", "numeric", "real", "double precision"):
        return "number"
    if tipo == "date":
        return "date"
    if tipo.startswith("timestamp"):
        return "datetime-local"
    if tipo == "boolean":
        return "bool"
    return "text"


@app.get("/salud")
def salud():
    db.consultar("SELECT 1 AS ok")
    return {"estado": "ok"}


@app.get("/datos", response_class=HTMLResponse)
def inicio(request: Request):
    tablas, vistas = _menu()
    conteos = []
    for t in tablas:
        q = sql.SQL("SELECT COUNT(*) AS n FROM {}").format(sql.Identifier(t))
        conteos.append((t, db.consultar(q)[0]["n"]))
    return templates.TemplateResponse(
        request, "inicio.html", {"tablas": tablas, "vistas": vistas, "conteos": conteos}
    )


@app.get("/t/{nombre}", response_class=HTMLResponse)
def listar(request: Request, nombre: str, msg: str | None = None):
    obj = _objeto(nombre)
    tablas, vistas = _menu()
    cols = [c["nombre"] for c in db.columnas(nombre)]
    pk = db.llave_primaria(nombre) if obj["tipo"] == "BASE TABLE" else []
    return templates.TemplateResponse(
        request,
        "tabla.html",
        {
            "nombre": nombre, "es_tabla": obj["tipo"] == "BASE TABLE", "cols": cols,
            "filas": _filas(nombre), "pk": pk[0] if len(pk) == 1 else None,
            "tablas": tablas, "vistas": vistas, "msg": msg, "limite": LIMITE,
        },
    )


@app.get("/t/{nombre}/nuevo", response_class=HTMLResponse)
def formulario(request: Request, nombre: str, error: str | None = None):
    _objeto(nombre)
    tablas, vistas = _menu()
    campos = [
        {**c, "input": _tipo_input(c["tipo"])} for c in db.columnas(nombre) if _editable(c)
    ]
    return templates.TemplateResponse(
        request, "form.html",
        {"nombre": nombre, "campos": campos, "tablas": tablas, "vistas": vistas, "error": error},
    )


@app.post("/t/{nombre}/nuevo")
async def crear(request: Request, nombre: str):
    obj = _objeto(nombre)
    if obj["tipo"] != "BASE TABLE":
        raise HTTPException(400, "Solo se puede insertar en tablas")
    form = await request.form()
    validas = {c["nombre"] for c in db.columnas(nombre) if _editable(c)}
    datos = {k: v for k, v in form.items() if k in validas and str(v).strip() != ""}
    if not datos:
        return RedirectResponse(f"/t/{nombre}/nuevo?error={quote('Formulario vacío')}", status_code=303)
    q = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(nombre),
        sql.SQL(", ").join(map(sql.Identifier, datos)),
        sql.SQL(", ").join(sql.Placeholder() * len(datos)),
    )
    try:
        with db.conexion() as conn:
            conn.execute(q, list(datos.values()))
    except psycopg.Error as e:
        error = (e.diag.message_primary or str(e)).replace("\n", " ")
        return RedirectResponse(f"/t/{nombre}/nuevo?error={quote(error)}", status_code=303)
    return RedirectResponse(f"/t/{nombre}?msg={quote('Registro creado')}", status_code=303)


@app.post("/t/{nombre}/{valor}/eliminar")
def eliminar(nombre: str, valor: str):
    _objeto(nombre)
    pk = db.llave_primaria(nombre)
    if len(pk) != 1:
        raise HTTPException(400, "La tabla no tiene llave primaria simple")
    q = sql.SQL("DELETE FROM {} WHERE {} = %s").format(
        sql.Identifier(nombre), sql.Identifier(pk[0])
    )
    try:
        with db.conexion() as conn:
            conn.execute(q, (valor,))
    except psycopg.Error as e:
        return RedirectResponse(
            f"/t/{nombre}?msg=" + quote(f"No se pudo eliminar: {e.diag.message_primary}"), status_code=303
        )
    return RedirectResponse(f"/t/{nombre}?msg={quote('Registro eliminado')}", status_code=303)


@app.get("/api/{nombre}")
def api_listar(nombre: str, limite: int = 1000):
    _objeto(nombre)
    return _filas(nombre, min(limite, 10000))
