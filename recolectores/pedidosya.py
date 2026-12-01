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
MAX_DESPLAZAMIENTOS = int(os.getenv("PYA_MAX_DESPLAZAMIENTOS", "40"))
# Segundos para que el operador navegue la tienda («Ver todos») mientras se captura (0 = no)
CAPTURA_OPERADOR_S = int(os.getenv("PYA_CAPTURA_OPERADOR_S", "0"))
PAUSA_TIENDAS = float(os.getenv("PYA_PAUSA_TIENDAS", "6"))  # ritmo moderado entre tiendas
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
        """Catálogo de una tienda: todas sus categorías y subcategorías.

        Al abrir la tienda, la página pide al sitio /groceries/web/v1/vendors/{id}/categories
        (categorías y subcategorías con su cantidad de productos, children_qty) y, al
        desplazarse, la primera página (20 productos) de cada subcategoría. El recolector
        se desplaza por toda la tienda y lee esas respuestas.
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
            ofertas, nota = self._catalogo(pag, vendor, cats, url)
            return ResultadoTienda(tienda=nombre, url=url, ofertas=ofertas, nota=nota,
                                   error=None if ofertas else "Sin productos en el catálogo")
        finally:
            pag.page.close()

    def _catalogo(self, pag, vendor, cats, url):
        """Lectura pasiva del catálogo: la página carga la primera página (20 productos) de
        cada subcategoría a medida que se desplaza. Se desplaza hasta que todas las
        subcategorías respondieron (o deja de cargar) y se leen esas respuestas.
        No se hacen consultas propias: PedidosYa las rechaza (403) y activa su control
        anti-robots. Devuelve (ofertas, nota de cobertura)."""
        subcats = {}
        for c in cats.get("categories", []):
            for h in (c.get("children") or [c]):
                subcats[h["id"]] = int(h.get("children_qty") or 0)
        patron = re.compile(rf"/vendors/{vendor}/products\?categoryId=([^&]+)")

        def cargadas():
            return {m.group(1) for u, _ in pag.json if (m := patron.search(u))}

        quietos = 0
        for _ in range(MAX_DESPLAZAMIENTOS):
            antes = len(cargadas())
            if antes >= len(subcats):
                break
            pag.page.mouse.wheel(0, 1800)
            pag.page.wait_for_timeout(1300)
            quietos = quietos + 1 if len(cargadas()) == antes else 0
            if quietos >= 6:  # llegó al final y no cargó más
                break

        if CAPTURA_OPERADOR_S > 0:
            # Captura asistida: el operador navega la misma pestaña (categorías, «Ver todos»,
            # desplazamiento) y se registran todas las respuestas de productos que la página
            # recibe, incluidas las páginas 2, 3… (equivalente a la pestaña Network de F12).
            print(f">>> Captura asistida: navegue las categorías de la tienda en la pestaña abierta "
                  f"durante {CAPTURA_OPERADOR_S} s", flush=True)
            pag.page.bring_to_front()
            fin = time.time() + CAPTURA_OPERADOR_S
            while time.time() < fin:
                pag.page.wait_for_timeout(10000)
                ids_vistos = {it.get("id") for u, c in pag.json if patron.search(u) and isinstance(c, dict)
                              for it in c.get("items", [])}
                print(f"    {len(cargadas())}/{len(subcats)} subcategorías · {len(ids_vistos)} productos "
                      f"capturados · quedan {int(fin - time.time())} s", flush=True)
                if len(ids_vistos) >= sum(subcats.values()):
                    break

        vistos, ofertas = set(), []
        for u, cuerpo in list(pag.json):
            if not patron.search(u) or not isinstance(cuerpo, dict):
                continue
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
        cubiertas = cargadas() & set(subcats)
        mas_de_20 = {k: q for k, q in subcats.items() if q > 20}
        nota = (f"Cobertura: {len(cubiertas)}/{len(subcats)} subcategorías; "
                f"{len(ofertas)} productos únicos de ~{sum(subcats.values())} listados")
        if mas_de_20 and len(ofertas) < sum(subcats.values()):
            nota += (f"; {len(mas_de_20)} subcategoría(s) con más de 20 productos muestran "
                     f"los primeros 20 (el resto requiere «Ver todos»)")
        print("    " + nota, flush=True)
        return ofertas, nota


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
                time.sleep(PAUSA_TIENDAS)
            for nombre, url in tiendas[MAX_TIENDAS:]:
                resultados.append(ResultadoTienda(tienda=nombre, url=url,
                                                  error=f"Identificada; fuera del tope PYA_MAX_TIENDAS={MAX_TIENDAS}"))
        return resultados
