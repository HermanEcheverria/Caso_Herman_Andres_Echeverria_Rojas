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
MAX_PRODUCTOS = int(os.getenv("MAX_PRODUCTOS", "400"))
PAGINAR = os.getenv("PYA_PAGINAR", "0") == "1"          # páginas 2+ de cada categoría
PAUSA_PAGINA = float(os.getenv("PYA_PAUSA_PAGINA", "3"))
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


    def _escanear_tienda(self, ctx, url, nombre=None) -> ResultadoTienda:
        """Catálogo completo de una tienda.

        La página de la tienda pide al propio sitio /groceries/web/v1/vendors/{id}/categories
        y /products?categoryId=..&limit=20&page=0 (solo la primera página de cada categoría).
        Con la sesión del navegador se piden las páginas siguientes de cada categoría
        (las mismas consultas que hace «Ver todos»), con pausas, hasta lastPage.
        Si la tienda no usa ese catálogo (p. ej. restaurantes), se leen las tarjetas visibles.
        """
        pag = Pagina(ctx)
        try:
            pag.abrir(url, espera=7)
            titulo = pag.page.title() or ""
            nombre = nombre or titulo.split(" a Domicilio")[0].strip() or "Tienda PedidosYa"
            bloqueo = _bloqueada(pag)
            if bloqueo:
                return ResultadoTienda(tienda=nombre, url=url, error=bloqueo)
            vendor = next((m.group(1) for u, _ in pag.json
                           if (m := re.search(r"/groceries/web/v1/vendors/(\d+)/categories", u))), None)
            if not vendor:
                pag.desplazar(veces=6, pausa=1)
                ofertas = productos_de_tienda(pag.page.content(), url)
                return ResultadoTienda(tienda=nombre, url=url, ofertas=ofertas,
                                       error=None if ofertas else "Sin productos visibles")
            cats = next(d for u, d in pag.json if u.endswith(f"/vendors/{vendor}/categories"))
            return ResultadoTienda(tienda=nombre, url=url, ofertas=self._catalogo(pag, vendor, cats, url))
        finally:
            pag.page.close()

    def _catalogo(self, pag, vendor, cats, url) -> list[Oferta]:
        """1) Lee las respuestas /products?categoryId=..&page=0 que la página ya descargó
        (primeros 20 productos de cada categoría, sin consultas extra).
        2) Solo si PYA_PAGINAR=1, pide las páginas siguientes con pausas largas: más volumen
        activa el control anti-robots de PedidosYa, por eso viene desactivado."""
        pag.desplazar(veces=10, pausa=1.2)  # la página carga categorías al desplazarse
        vistos, ofertas, pendientes = set(), [], []

        def agregar(cuerpo):
            for it in cuerpo.get("items", []):
                pr = it.get("pricing") or {}
                precio = precio_float(pr.get("price"))
                if not precio or it.get("id") in vistos or it.get("active") is False:
                    continue
                vistos.add(it.get("id"))
                antes = precio_float(pr.get("beforePrice"))
                ofertas.append(Oferta(
                    nombre=(it.get("name") or "").strip(), precio=precio,
                    precio_regular=antes if antes and antes > precio else None,
                    url=f"{url}?producto={it.get('id')}", marca=it.get("defaultBrandName"),
                    variante=(f"GTIN {it['gtin']}" if it.get("gtin") else None)))

        for u, cuerpo in list(pag.json):
            m = re.search(rf"/vendors/{vendor}/products\?categoryId=([^&]+)", u)
            if m and isinstance(cuerpo, dict):
                agregar(cuerpo)
                if not cuerpo.get("lastPage", True):
                    pendientes.append(m.group(1))
        if PAGINAR:
            for cid in dict.fromkeys(pendientes):
                for n in range(1, 50):
                    if len(ofertas) >= MAX_PRODUCTOS:
                        return ofertas
                    time.sleep(PAUSA_PAGINA)
                    r = pag.page.evaluate(JS_GET, f"/groceries/web/v1/vendors/{vendor}/products"
                                                  f"?categoryId={cid}&limit=20&page={n}")
                    if not r or r.get("status") != 200 or not r.get("body"):
                        break
                    agregar(r["body"])
                    if r["body"].get("lastPage", True):
                        break
        return ofertas


# Consulta del mismo origen, con la sesión del navegador (igual que el front al pedir más productos)
JS_GET = """async (u) => {
  const r = await fetch(u, {credentials: 'same-origin', headers: {'accept': 'application/json'}});
  let body = null; try { body = await r.json(); } catch (e) {}
  return {status: r.status, body};
}"""


class PedidosYaTienda(_PedidosYa):
    def recolectar(self):
        with navegador() as ctx:
            return [self._escanear_tienda(ctx, self.url)]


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
                    res = self._escanear_tienda(ctx, url, nombre)
                    print(f"  {nombre}: {len(res.ofertas)} productos{' · ' + res.error if res.error else ''}", flush=True)
                    resultados.append(res)
                except Exception as e:  # una tienda que falla no detiene la categoría
                    resultados.append(ResultadoTienda(tienda=nombre, url=url, error=f"{type(e).__name__}: {e}"))
                time.sleep(2)
            for nombre, url in tiendas[MAX_TIENDAS:]:
                resultados.append(ResultadoTienda(tienda=nombre, url=url,
                                                  error=f"Identificada; fuera del tope PYA_MAX_TIENDAS={MAX_TIENDAS}"))
        return resultados
