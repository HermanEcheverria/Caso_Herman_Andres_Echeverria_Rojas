"""Normalización de productos para comparar presentaciones equivalentes.

Extrae tamaño + unidad del nombre ("Leche Dos Pinos 1 L" -> 1000 ml) y arma una
clave de comparación = marca + palabras del nombre (ordenadas, sin ruido) + tamaño
en unidad base. Dos ofertas de tiendas distintas con la misma clave se comparan.
"""
import re
import unicodedata

# unidad -> (unidad base, factor)
UNIDADES = {
    "ml": ("ml", 1), "mililitros": ("ml", 1), "cc": ("ml", 1),
    "l": ("ml", 1000), "lt": ("ml", 1000), "lts": ("ml", 1000), "litro": ("ml", 1000), "litros": ("ml", 1000),
    "oz": ("ml", 29.5735), "onz": ("ml", 29.5735), "fl oz": ("ml", 29.5735),
    "gal": ("ml", 3785.41), "galon": ("ml", 3785.41), "galones": ("ml", 3785.41),
    "mg": ("g", 0.001), "g": ("g", 1), "gr": ("g", 1), "grs": ("g", 1), "gramos": ("g", 1),
    "kg": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000),
    "lb": ("g", 453.592), "lbs": ("g", 453.592), "libra": ("g", 453.592), "libras": ("g", 453.592),
    "un": ("un", 1), "und": ("un", 1), "unid": ("un", 1), "unidades": ("un", 1), "u": ("un", 1),
    "pza": ("un", 1), "pzas": ("un", 1), "piezas": ("un", 1), "pack": ("un", 1),
    "tabletas": ("un", 1), "tab": ("un", 1), "tabs": ("un", 1), "capsulas": ("un", 1),
    "caps": ("un", 1), "softgels": ("un", 1), "sobres": ("un", 1), "servicios": ("un", 1),
    "m": ("m", 1), "mts": ("m", 1), "metros": ("m", 1), "cm": ("m", 0.01), "mm": ("m", 0.001),
    "pulg": ("in", 1), "plg": ("in", 1), '"': ("in", 1),
}
_unid = "|".join(sorted((re.escape(u) for u in UNIDADES), key=len, reverse=True))
RE_TAMANO = re.compile(rf"(\d+(?:[.,]\d+)?)\s*(?:x\s*(\d+(?:[.,]\d+)?)\s*)?({_unid})(?![a-z])")
RUIDO = {"de", "del", "la", "el", "los", "las", "con", "y", "para", "en", "sabor", "x", "a", "pack"}


def texto(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def tamano_unidad(nombre: str):
    """'Agua Salvavidas 6 x 600 ml' -> (3600.0, 'ml'). Devuelve (None, None) si no hay."""
    m = None
    for m in RE_TAMANO.finditer(texto(nombre)):
        pass  # el último tamaño suele ser la presentación
    if not m:
        return None, None
    a = float(m.group(1).replace(",", "."))
    b = float(m.group(2).replace(",", ".")) if m.group(2) else None
    base, factor = UNIDADES[m.group(3)]
    total = (a * b if b else a) * factor
    return round(total, 3), base


def clave_comparacion(nombre: str, marca: str | None = None) -> str:
    t = texto(nombre)
    tam, uni = tamano_unidad(t)
    ultimos = list(RE_TAMANO.finditer(t))
    # quita solo la presentación (último tamaño); la concentración (500 mg) sigue en la clave
    sin_tam = t[:ultimos[-1].start()] + " " + t[ultimos[-1].end():] if ultimos else t
    sin_tam = re.sub(r"(\d+(?:[.,]\d+)?)\s*([a-z]+)", r"\1\2", sin_tam)
    # Palabras del nombre (la marca suele venir en el nombre). La marca reportada por
    # cada sitio no entra a la clave: cada tienda la informa distinto (laboratorio,
    # distribuidor o vacía) y rompería el emparejado; se guarda aparte en producto.marca.
    palabras = sorted({w for w in re.findall(r"[a-z0-9]+", sin_tam) if w not in RUIDO and len(w) > 1})
    partes = [" ".join(palabras), f"{tam:g}{uni}" if tam else "-"]
    return "|".join(partes)[:300]
