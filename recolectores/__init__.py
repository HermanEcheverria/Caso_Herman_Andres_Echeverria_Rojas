"""Recolectores de precios. Cada fuente es un módulo independiente."""
import importlib

# clave en BD -> módulo.clase
REGISTRO = {
    "novex": "recolectores.novex:Novex",
    "batres": "recolectores.batres:Batres",
    "farmacosto": "recolectores.farmacosto:Farmacosto",
    "gnc": "recolectores.gnc:Gnc",
    "pya_super": "recolectores.pedidosya:PedidosYaCategoria",
    "pya_farmacias": "recolectores.pedidosya:PedidosYaCategoria",
    "pya_fresh_naranjo": "recolectores.pedidosya:PedidosYaTienda",
    "pya_super24": "recolectores.pedidosya:PedidosYaTienda",
}


def cargar(clave: str):
    """Importa la clase solo cuando se usa: si un módulo falla, los demás siguen."""
    modulo, clase = REGISTRO[clave].split(":")
    return getattr(importlib.import_module(modulo), clase)
