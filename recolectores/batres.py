"""Farmacias Batres — catálogo de farmacia (Next.js App Router, SSR).

Respeta robots.txt (prohíbe /api/ y /buscador):
  1. /sitemap.xml -> páginas /tienda/grupo/{id}/{slug}
  2. Cada página de grupo trae en el payload RSC (self.__next_f.push) el arreglo
     "productosIniciales" con Id, Description, Price y laboratorioFabricante.
La URL del producto se arma igual que el front: /detalle_producto/{Id}/{slug}.
"""
import json
import re
import time
import unicodedata

from .base import MAX_PRODUCTOS, Oferta, Recolector, ResultadoTienda

BASE = "https://farmaciasbatres.com"
RE_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def slugify(texto, maxlen=80):
    s = unicodedata.normalize("NFD", str(texto or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower().replace("&", " y ")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > maxlen:
        s = s[:maxlen]
        i = s.rfind("-")
        if i > maxlen / 2:
            s = s[:i]
    return s.rstrip("-")


def _rsc(html):
    return "".join(json.loads('"' + m + '"') for m in RE_PUSH.findall(html))


def _json(rsc, clave):
    i = rsc.find('"%s":' % clave)
    if i < 0:
        return None
    return json.JSONDecoder().raw_decode(rsc, i + len(clave) + 3)[0]


class Batres(Recolector):
    clave = "batres"

    def recolectar(self):
        res = ResultadoTienda(tienda="Farmacias Batres", url=BASE)
        grupos = re.findall(r"<loc>(https://farmaciasbatres\.com/tienda/grupo/[^<]+)</loc>",
                            self.get(BASE + "/sitemap.xml").text)
        if not grupos:
            raise RuntimeError("El sitemap no trae páginas de grupo")
        vistos, fallos = set(), 0
        for url in grupos:
            if len(res.ofertas) >= MAX_PRODUCTOS:
                break
            time.sleep(0.4)
            try:
                rsc = _rsc(self.get(url).text)
                items = _json(rsc, "productosIniciales") or []
            except Exception as e:
                fallos += 1
                res.error = f"{fallos} grupo(s) con error; último: {url} -> {e}"
                continue
            for p in items:
                sku, precio = str(p.get("Id") or ""), p.get("Price")
                if not sku or sku in vistos or not precio or not p.get("visibleWeb", True):
                    continue
                vistos.add(sku)
                nombre = (p.get("Description") or "").strip()
                res.ofertas.append(Oferta(
                    nombre=nombre, precio=float(precio),
                    url=f"{BASE}/detalle_producto/{sku}/{slugify(nombre)}",
                    marca=p.get("laboratorioFabricante") or None))
        return [res]
