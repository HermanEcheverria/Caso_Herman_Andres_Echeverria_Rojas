"""Contrato común de los recolectores."""
import os
import time
from dataclasses import dataclass, field

import requests

try:  # en Windows con antivirus que inspecciona HTTPS: usar el almacén de certificados del SO
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
MAX_PRODUCTOS = int(os.getenv("MAX_PRODUCTOS", "400"))


@dataclass
class Oferta:
    nombre: str
    precio: float
    url: str
    marca: str | None = None
    precio_regular: float | None = None
    moneda: str = "GTQ"
    variante: str | None = None


@dataclass
class ResultadoTienda:
    tienda: str
    url: str | None = None
    ofertas: list[Oferta] = field(default_factory=list)
    error: str | None = None
    nota: str | None = None   # información de cobertura (no es error)


class Recolector:
    """Cada recolector implementa recolectar() y devuelve resultados por tienda.

    Un recolector de catálogo devuelve una sola tienda; uno de categoría
    (PedidosYa) devuelve una por cada comercio encontrado.
    """
    clave = ""
    tienda = ""

    def __init__(self, url: str):
        self.url = url
        self.sesion = requests.Session()
        self.sesion.headers.update({"User-Agent": UA, "Accept-Language": "es-GT,es;q=0.9"})

    def get(self, url, **kw):
        kw.setdefault("timeout", 30)
        r = self.sesion.get(url, **kw)
        r.raise_for_status()
        time.sleep(0.3)  # cortesía con el sitio
        return r

    def recolectar(self) -> list[ResultadoTienda]:
        raise NotImplementedError


def precio_float(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = "".join(ch for ch in str(v) if ch.isdigit() or ch in ".,")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None
