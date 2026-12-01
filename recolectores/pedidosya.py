"""PedidosYa — tiendas específicas y categorías (Supermercados, Farmacias).

PedidosYa protege el sitio con Cloudflare y HUMAN (anti-robots). El recolector usa
el navegador asistido: el operador abre y verifica las páginas en el Chrome del
perfil del proyecto (ver README) y el recolector lee el contenido ya cargado,
sin recargar. Si una página no está abierta, la abre en una pestaña nueva; si el
sitio la bloquea, el error queda registrado para esa tienda y se continúa.

Tarjeta de producto: [id=infocard] con el nombre (texto / alt de la imagen) y el
precio en [id=price] ("Q18.75").
"""
import os
import re
import time
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .base import Oferta, Recolector, ResultadoTienda, precio_float
from .navegador import Pagina, navegador

BASE = "https://www.pedidosya.com.gt"
MAX_TIENDAS = int(os.getenv("PYA_MAX_TIENDAS", "20"))
RUIDO = re.compile(r"^(recibes en|env[ií]o|gratis|\d+(\.\d+)?|\d+\s*min|nuevo|promo.*|cerrado.*|abre.*)$", re.I)


def productos_de_tienda(html: str, url: str) -> list[Oferta]:
    soup = BeautifulSoup(html, "lxml")
    vistos, out = set(), []
    for card in soup.select("[id=infocard]"):
        precio_el = card.select_one("[id=price]")
        if not precio_el:
            continue
        textos = [s.get_text(" ", strip=True) for s in precio_el.find_all("span") if s.get_text(strip=True)]
        precios = [precio_float(t) for t in textos if "Q" in t]
        precios = [p for p in precios if p]
        if not precios:
            continue
        img = card.find("img")
        nombre = ""
        for sp in card.find_all("span"):
            t = sp.get_text(" ", strip=True)
            if t and "Q" not in t[:2] and len(t) > 3 and not sp.find_parent(id="price"):
                nombre = t
                break
        nombre = nombre or (img.get("alt", "") if img else "")
        if not nombre or nombre in vistos:
            continue
        vistos.add(nombre)
        out.append(Oferta(nombre=nombre, precio=min(precios),
                          precio_regular=max(precios) if max(precios) > min(precios) else None,
                          url=f"{url}#{re.sub(r'[^a-z0-9]+', '-', nombre.lower())[:60]}"))
    return out


def tiendas_de_categoria(html: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    tiendas, vistas = [], set()
    for a in soup.select('a[href*="/restaurantes/"][href$="-menu"], a[href*="-menu?"]'):
        href = urljoin(BASE, a["href"].split("?")[0])
        if href in vistas:
            continue
        partes = [p.strip() for p in a.get_text("|", strip=True).split("|") if p.strip()]
        nombre = next((p for p in partes if not RUIDO.match(p)), None)
        if nombre:
            vistas.add(href)
            tiendas.append((nombre, href))
    return tiendas


def _bloqueada(pag) -> str | None:
    t = (pag.page.title() or "").lower()
    if "denegado" in t or "denied" in t:
        return "Acceso denegado por el control anti-robots del sitio"
    return None


def _misma(url_a, url_b):
    a, b = urlparse(url_a), urlparse(url_b)
    return a.path.rstrip("/") == b.path.rstrip("/") and (a.query or "") == (b.query or "")


class _PedidosYa(Recolector):
    def _leer(self, ctx, url, espera=6):
        """HTML de la página: primero una pestaña ya abierta por el operador (sin recargar)."""
        for pg in ctx.pages:
            if _misma(pg.url, url):
                return pg.content(), None
        pag = Pagina(ctx)
        try:
            pag.abrir(url, espera=espera)
            pag.desplazar(veces=4, pausa=1)
            return pag.page.content(), _bloqueada(pag)
        finally:
            pag.page.close()


class PedidosYaTienda(_PedidosYa):
    def recolectar(self):
        with navegador() as ctx:
            html, bloqueo = self._leer(ctx, self.url)
        soup = BeautifulSoup(html, "lxml")
        titulo = soup.title.get_text(strip=True) if soup.title else ""
        nombre = titulo.split(" a Domicilio")[0].strip() or "Tienda PedidosYa"
        ofertas = [] if bloqueo else productos_de_tienda(html, self.url)
        error = bloqueo or (None if ofertas else "La página no mostró productos")
        return [ResultadoTienda(tienda=nombre, url=self.url, ofertas=ofertas, error=error)]


class PedidosYaCategoria(_PedidosYa):
    def recolectar(self):
        resultados = []
        with navegador() as ctx:
            html, bloqueo = self._leer(ctx, self.url, espera=8)
            if bloqueo:
                raise RuntimeError(f"Categoría: {bloqueo}")
            tiendas = tiendas_de_categoria(html)
            if not tiendas:
                raise RuntimeError("La categoría no mostró tiendas para la ubicación del enlace")
            print(f"Categoría con {len(tiendas)} tiendas; se escanean {min(len(tiendas), MAX_TIENDAS)}", flush=True)
            for nombre, url in tiendas[:MAX_TIENDAS]:
                try:
                    html_t, bloqueo_t = self._leer(ctx, url)
                    ofertas = [] if bloqueo_t else productos_de_tienda(html_t, url)
                    resultados.append(ResultadoTienda(
                        tienda=nombre, url=url, ofertas=ofertas,
                        error=bloqueo_t or (None if ofertas else "Sin productos visibles")))
                except Exception as e:  # una tienda que falla no detiene la categoría
                    resultados.append(ResultadoTienda(tienda=nombre, url=url, error=f"{type(e).__name__}: {e}"))
                time.sleep(2)
            for nombre, url in tiendas[MAX_TIENDAS:]:
                resultados.append(ResultadoTienda(tienda=nombre, url=url,
                                                  error=f"Identificada; fuera del tope PYA_MAX_TIENDAS={MAX_TIENDAS}"))
        return resultados
