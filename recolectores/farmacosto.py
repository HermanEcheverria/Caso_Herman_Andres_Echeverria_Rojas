"""Farmacosto — grupo «descuentos deportivos» (SPA Angular).

El API del sitio exige un token de sesión que genera el propio front, así que el
recolector abre la página del grupo en Chrome y lee la respuesta JSON
/producto/api/grupos/detalle que la página descarga (40 productos por página),
y avanza con el botón «Página siguiente» hasta cubrir totalProductos.
"""
import time

from .base import Oferta, Recolector, ResultadoTienda
from .navegador import Pagina, navegador


def _precio(p):
    pr = p.get("precios") or {}
    candidatos = [pr.get("precioEcommerce"), pr.get("precioPublicoPromocion"), p.get("precio")]
    validos = [float(x) for x in candidatos if x]
    return (min(validos) if validos else None), (pr.get("precioSinDescuento") or None)


class Farmacosto(Recolector):
    clave = "farmacosto"

    def _respuestas(self, pag, vistas):
        nuevas = []
        for url, dato in pag.json:
            if "/grupos/detalle" in url and id(dato) not in vistas:
                vistas.add(id(dato))
                nuevas.append(dato)
        return nuevas

    def recolectar(self):
        res = ResultadoTienda(tienda="Farmacosto", url=self.url)
        vistas, ids, total = set(), set(), None
        with navegador() as ctx:
            pag = Pagina(ctx)
            try:
                pag.abrir(self.url, espera=6)
                for _ in range(10):  # máximo 10 páginas
                    for _ in range(15):
                        datos = self._respuestas(pag, vistas)
                        if datos:
                            break
                        time.sleep(1)
                    for d in datos:
                        total = d.get("totalProductos", total)
                        for p in d.get("productos") or []:
                            pid = p.get("productoId")
                            precio, regular = _precio(p)
                            if not pid or pid in ids or not precio:
                                continue
                            ids.add(pid)
                            res.ofertas.append(Oferta(
                                nombre=(p.get("prod_Desc") or "").strip(), precio=precio,
                                precio_regular=float(regular) if regular else None,
                                url=f"{self.url}#{pid}", marca=p.get("marca")))
                    if total is None or len(ids) >= total:
                        break
                    sig = pag.page.locator("button[aria-label='Página siguiente']")
                    if not sig.count() or sig.first.is_disabled():
                        break
                    sig.first.click()
                    time.sleep(3)
            finally:
                pag.page.close()
        if total and len(ids) < total:
            res.error = f"Se capturaron {len(ids)} de {total} productos del grupo"
        return [res]
