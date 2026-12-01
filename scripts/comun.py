"""Utilidades compartidas por los scripts."""
import os
import re
import sys
import unicodedata
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
load_dotenv(RAIZ / ".env")


def url_bd() -> str:
    return os.getenv("DATABASE_URL", "postgresql://caso:caso@127.0.0.1:5440/caso")


def motor():
    """Engine de SQLAlchemy (driver psycopg 3)."""
    return create_engine(url_bd().replace("postgresql://", "postgresql+psycopg://", 1))


def normalizar(nombre: str) -> str:
    """'Fecha de Venta (Q)' -> 'fecha_de_venta_q'"""
    s = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()
    return s or "columna"
