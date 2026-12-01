"""Conexión a PostgreSQL y lectura del catálogo (information_schema)."""
import os
from contextlib import contextmanager

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()  # sin Docker lee DATABASE_URL del .env; en Docker la pone compose


def dsn() -> str:
    return os.getenv("DATABASE_URL", "postgresql://caso:caso@localhost:5440/caso")


@contextmanager
def conexion():
    with psycopg.connect(dsn(), row_factory=dict_row) as conn:
        yield conn


def consultar(query, params=None):
    with conexion() as conn:
        return conn.execute(query, params).fetchall()


def objetos():
    """Tablas y vistas del esquema public."""
    return consultar(
        """SELECT table_name AS nombre, table_type AS tipo
           FROM information_schema.tables
           WHERE table_schema = 'public'
           ORDER BY table_type, table_name"""
    )


def columnas(tabla: str):
    return consultar(
        """SELECT column_name AS nombre, data_type AS tipo, is_nullable = 'YES' AS nulo,
                  column_default AS defecto, is_identity = 'YES' AS identidad
           FROM information_schema.columns
           WHERE table_schema = 'public' AND table_name = %s
           ORDER BY ordinal_position""",
        (tabla,),
    )


def llave_primaria(tabla: str) -> list[str]:
    filas = consultar(
        """SELECT kcu.column_name AS nombre
           FROM information_schema.table_constraints tc
           JOIN information_schema.key_column_usage kcu
             ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
           WHERE tc.table_schema = 'public' AND tc.table_name = %s
             AND tc.constraint_type = 'PRIMARY KEY'
           ORDER BY kcu.ordinal_position""",
        (tabla,),
    )
    return [f["nombre"] for f in filas]


def llaves_foraneas():
    return consultar(
        """SELECT tc.table_name AS tabla, kcu.column_name AS columna,
                  ccu.table_name AS ref_tabla, ccu.column_name AS ref_columna
           FROM information_schema.table_constraints tc
           JOIN information_schema.key_column_usage kcu
             ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
           JOIN information_schema.constraint_column_usage ccu
             ON tc.constraint_name = ccu.constraint_name AND tc.table_schema = ccu.table_schema
           WHERE tc.table_schema = 'public' AND tc.constraint_type = 'FOREIGN KEY'
           ORDER BY tc.table_name, kcu.column_name"""
    )
