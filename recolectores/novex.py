"""Novex — catálogo de ferretería (sitio PHP propio, HTML renderizado en servidor).

Las categorías hoja (ID de 6 dígitos) listan 15 productos por página (?page=N).
La lista de categorías sale del menú del home. Se toma una muestra repartida en
todo el catálogo para cubrir distintos departamentos.
Nota: robots.txt pide Crawl-delay; se usa una pausa configurable (NOVEX_PAUSA)
y un tope de productos por escaneo para no cargar el sitio.
"""
import os
import re
import time

from bs4 import BeautifulSoup

from .base import MAX_PRODUCTOS, Oferta, Recolector, ResultadoTienda, precio_float

BASE = "https://www.novex.com.gt"
PAUSA = float(os.getenv("NOVEX_PAUSA", "1.0"))


class Novex(Recolector):
    clave = "novex"

    def categorias(self):
        soup = BeautifulSoup(self.get(BASE + "/").text, "lxml")
        cats, vistos = [], set()
        for a in soup.select('a[href*="/catalogo/"]'):
            m = re.search(r"/catalogo/(\d{6})/", a["href"])
            if m and m.group(1) not in vistos:
                vistos.add(m.group(1))
                href = a["href"] if a["href"].startswith("http") else BASE + a["href"]
                cats.append((href, a.get_text(" ", strip=True)))
        if not cats:
            raise RuntimeError("No se encontraron categorías en el home (¿cambió el sitio?)")
        paso = max(1, len(cats) // 40)  # ~40 categorías repartidas en el catálogo
        return cats[::paso]

    def parsear(self, html):
        soup = BeautifulSoup(html, "lxml")
        for c in soup.select("#main_products_container .catalog_products_card"):
            a = c.select_one(".catalog_products_card_name a")
            p = c.select_one(".catalog_products_card_currentPrice span")
            if not a or not p:
                continue
            precio = precio_float(p.get_text())
            if not precio:
                continue
            marca = c.select_one(".catalog_products_card_brand")
            href = a["href"] if a["href"].startswith("http") else BASE + a["href"]
            yield Oferta(nombre=a.get_text(" ", strip=True), precio=precio, url=href,
                         marca=(marca.get_text(" ", strip=True) or None) if marca else None)

    def recolectar(self):
        res = ResultadoTienda(tienda="Novex", url=BASE)
        vistos, fallos = set(), 0
        for url_cat, _nombre in self.categorias():
            if len(res.ofertas) >= MAX_PRODUCTOS:
                break
            time.sleep(PAUSA)
            try:
                html = self.get(url_cat).text
            except Exception as e:
                fallos += 1
                res.error = f"{fallos} categoría(s) con error; última: {url_cat} -> {e}"
                continue
            for o in self.parsear(html):
                if o.url not in vistos:
                    vistos.add(o.url)
                    res.ofertas.append(o)
        return [res]
