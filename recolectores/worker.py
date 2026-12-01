"""Worker de escaneos.

Toma los escaneos PENDIENTES (creados por "Escanear ahora" o por una ejecución
general) y los ejecuta. Los recolectores deshabilitados no entran a la general.

  python -m recolectores.worker                  # bucle: atiende la cola (tipo http)
  python -m recolectores.worker --tipo navegador # atiende recolectores con navegador
  python -m recolectores.worker --general        # encola una ejecución general y sale
  python -m recolectores.worker --ahora novex    # escanea un recolector ya y sale
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from .motor import ejecutar

load_dotenv()
DSN = os.getenv("DATABASE_URL", "postgresql://caso:caso@127.0.0.1:5440/caso?connect_timeout=10")


def encolar_general(conn, tipo=None) -> int:
    q = """INSERT INTO escaneo (recolector_id, origen)
           SELECT id, 'general' FROM recolector
           WHERE habilitado AND (%(t)s::text IS NULL OR tipo = %(t)s)
             AND NOT EXISTS (SELECT 1 FROM escaneo e WHERE e.recolector_id = recolector.id
                             AND e.estado IN ('PENDIENTE','EN_CURSO'))
           RETURNING id"""
    return len(conn.execute(q, {"t": tipo}).fetchall())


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
    ap.add_argument("--general", action="store_true", help="encola una ejecución general y sale")
    ap.add_argument("--ahora", metavar="CLAVE", help="escanea ese recolector y sale")
    ap.add_argument("--intervalo-general", type=int, default=int(os.getenv("INTERVALO_GENERAL_MIN", "0")),
                    help="minutos entre ejecuciones generales automáticas (0 = desactivado)")
    ap.add_argument("--paralelos", type=int, default=0, help="escaneos simultáneos")
    args = ap.parse_args()

    with psycopg.connect(DSN, row_factory=dict_row, autocommit=True) as conn:
        if args.general:
            print(f"Ejecución general: {encolar_general(conn)} escaneo(s) encolados")
            return
        if args.ahora:
            ejecutar(DSN, encolar(conn, args.ahora))
            return

        # http: varios recolectores en paralelo; navegador: uno a la vez (una sola ventana de Chrome)
        paralelos = args.paralelos or (1 if args.tipo == "navegador" else 4)
        # escaneos que quedaron EN_CURSO por un reinicio del worker -> ERROR registrado
        n = conn.execute(
            """UPDATE escaneo e SET estado='ERROR', fin=now(),
                      error='Interrumpido: el worker se reinició durante el escaneo'
               FROM recolector r WHERE r.id = e.recolector_id AND e.estado='EN_CURSO'
                 AND (%(t)s = 'todos' OR r.tipo = %(t)s) RETURNING e.id""", {"t": args.tipo}).fetchall()
        if n:
            print(f"{len(n)} escaneo(s) interrumpidos marcados como ERROR", flush=True)
        print(f"Worker '{args.tipo}' atendiendo la cola ({paralelos} en paralelo)...", flush=True)

        def correr(eid):
            try:
                ejecutar(DSN, eid)
            except Exception as e:  # nunca tumbar el worker
                with psycopg.connect(DSN, autocommit=True) as c2:
                    c2.execute("UPDATE escaneo SET estado='ERROR', fin=now(), error=%s WHERE id=%s",
                               (f"Fallo del worker: {e}", eid))

        proxima_general = time.time() + args.intervalo_general * 60
        en_curso = set()
        with ThreadPoolExecutor(max_workers=paralelos) as pool:
            while True:
                if args.intervalo_general and time.time() >= proxima_general:
                    n = encolar_general(conn, None if args.tipo == "todos" else args.tipo)
                    print(f"Ejecución general automática: {n} encolados", flush=True)
                    proxima_general = time.time() + args.intervalo_general * 60
                en_curso = {f for f in en_curso if not f.done()}
                eid = tomar(conn, args.tipo) if len(en_curso) < paralelos else None
                if eid:
                    en_curso.add(pool.submit(correr, eid))
                else:
                    time.sleep(2)


if __name__ == "__main__":
    main()
