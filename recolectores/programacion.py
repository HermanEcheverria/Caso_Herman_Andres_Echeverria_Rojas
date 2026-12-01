"""Cálculo de la próxima ejecución general según la tabla configuracion.

Las ejecuciones ocurren en la hora_inicio y luego cada `cada_horas`.
Solo entran los recolectores habilitados.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Guatemala")


def proxima(conf: dict, ahora: datetime | None = None) -> datetime | None:
    if not conf or not conf["activa"]:
        return None
    ahora = ahora or datetime.now(TZ)
    paso = timedelta(hours=conf["cada_horas"])
    ancla = datetime.combine(ahora.date(), conf["hora_inicio"], TZ)
    while ancla > ahora:          # último horario programado que ya pasó
        ancla -= paso
    ultima = conf["ultima_general"]
    if ultima is None or ultima < ancla:
        return ancla               # vencida: se ejecuta ya
    return ancla + paso


def encolar_general(conn, origen="general") -> int:
    filas = conn.execute(
        """INSERT INTO escaneo (recolector_id, origen)
           SELECT r.id, %s FROM recolector r
           WHERE r.habilitado AND NOT EXISTS (
               SELECT 1 FROM escaneo e WHERE e.recolector_id = r.id
                 AND e.estado IN ('PENDIENTE', 'EN_CURSO'))
           RETURNING id""", (origen,)).fetchall()
    conn.execute("UPDATE configuracion SET ultima_general = now() WHERE id = 1")
    return len(filas)
