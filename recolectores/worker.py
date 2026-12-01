"""Worker de escaneos.

Toma los escaneos PENDIENTES (creados por «Escanear ahora» o por una ejecución
general) y los ejecuta. Los recolectores deshabilitados no entran a la general.

  python -m recolectores.worker --tipo http --programador  # Docker: cola http + horario
  python -m recolectores.worker --tipo navegador           # local: PedidosYa, GNC, Farmacosto
  python -m recolectores.worker --general                  # encola una ejecución general y sale
  python -m recolectores.worker --ahora novex              # escanea un recolector ya y sale
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from .motor import ejecutar
from .programacion import TZ, encolar_general, proxima

load_dotenv()
DSN = os.getenv("DATABASE_URL", "postgresql://caso:caso@127.0.0.1:5440/caso?connect_timeout=10")


def encolar(conn, clave) -> int:
    return conn.execute(
        "INSERT INTO escaneo (recolector_id) SELECT id FROM recolector WHERE clave=%s RETURNING id",
        (clave,)).fetchone()["id"]


def tomar(conn, tipo):
    """Toma un escaneo pendiente (SKIP LOCKED permite varios workers)."""
    with conn.transaction():
        fila = conn.execute(
            """SELECT e.id FROM escaneo e JOIN recolector r ON r.id = e.recolector_id
               WHERE e.estado = 'PENDIENTE' AND (%s = 'todos' OR r.tipo = %s)
               ORDER BY e.solicitado_en LIMIT 1 FOR UPDATE OF e SKIP LOCKED""",
            (tipo, tipo)).fetchone()
        if fila:
            conn.execute("UPDATE escaneo SET estado='EN_CURSO', inicio=now() WHERE id=%s", (fila["id"],))
        return fila["id"] if fila else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tipo", choices=["http", "navegador", "todos"], default=os.getenv("WORKER_TIPO", "http"))
    ap.add_argument("--programador", action="store_true",
                    help="lanza la ejecución general según la tabla configuracion")
    ap.add_argument("--general", action="store_true", help="encola una ejecución general y sale")
    ap.add_argument("--ahora", metavar="CLAVE", help="escanea ese recolector y sale")
    ap.add_argument("--paralelos", type=int, default=0, help="escaneos simultáneos (por defecto, configuración)")
    args = ap.parse_args()

    with psycopg.connect(DSN, row_factory=dict_row, autocommit=True) as conn:
        if args.general:
            print(f"Ejecución general: {encolar_general(conn)} escaneo(s) encolados")
            return
        if args.ahora:
            ejecutar(DSN, encolar(conn, args.ahora))
            return

        conf = conn.execute("SELECT * FROM configuracion WHERE id = 1").fetchone()
        # http: varios en paralelo; navegador: uno a la vez (una sola ventana de Chrome)
        paralelos = args.paralelos or (1 if args.tipo == "navegador" else (conf["paralelos"] if conf else 4))
        n = conn.execute(  # escaneos que quedaron EN_CURSO por un reinicio -> ERROR registrado
            """UPDATE escaneo e SET estado='ERROR', fin=now(),
                      error='Interrumpido: el worker se reinició durante el escaneo'
               FROM recolector r WHERE r.id = e.recolector_id AND e.estado='EN_CURSO'
                 AND (%(t)s = 'todos' OR r.tipo = %(t)s) RETURNING e.id""", {"t": args.tipo}).fetchall()
        if n:
            print(f"{len(n)} escaneo(s) interrumpidos marcados como ERROR", flush=True)
        if args.tipo in ("navegador", "todos"):
            from .navegador import abrir_chrome
            if abrir_chrome():
                print("Chrome del proyecto abierto: si un sitio pide verificación, complétela en esa ventana.",
                      flush=True)
            else:
                print("No se encontró Google Chrome; se usará el navegador de Playwright.", flush=True)
        print(f"Worker '{args.tipo}' atendiendo la cola ({paralelos} en paralelo)"
              f"{' + programador' if args.programador else ''}...", flush=True)

        def correr(eid):
            try:
                ejecutar(DSN, eid)
            except Exception as e:  # nunca tumbar el worker
                with psycopg.connect(DSN, autocommit=True) as c2:
                    c2.execute("UPDATE escaneo SET estado='ERROR', fin=now(), error=%s WHERE id=%s",
                               (f"Fallo del worker: {e}", eid))

        en_curso, revisar_prog, latido = set(), 0.0, 0.0
        with ThreadPoolExecutor(max_workers=paralelos) as pool:
            while True:
                if args.programador and time.time() >= revisar_prog:
                    revisar_prog = time.time() + 30
                    conf = conn.execute("SELECT * FROM configuracion WHERE id = 1").fetchone()
                    sig = proxima(conf)
                    if sig and sig <= datetime.now(TZ):
                        print(f"Ejecución general programada: {encolar_general(conn)} encolados", flush=True)
                if args.tipo in ("navegador", "todos") and time.time() >= latido:
                    latido = time.time() + 10  # el portal sabe que hay un worker de navegador activo
                    conn.execute("UPDATE configuracion SET worker_navegador_visto = now() WHERE id = 1")
                en_curso = {f for f in en_curso if not f.done()}
                eid = tomar(conn, args.tipo) if len(en_curso) < paralelos else None
                if eid:
                    en_curso.add(pool.submit(correr, eid))
                else:
                    time.sleep(2)


if __name__ == "__main__":
    main()
