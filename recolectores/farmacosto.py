"""Farmacosto — grupo «descuentos deportivos» (SPA Angular).

El API del sitio exige un token de sesión que genera el propio front, así que el
recolector abre la página del grupo en Chrome (?page=N) y lee la respuesta JSON
/producto/api/grupos/detalle?...&pagina=N que la página descarga, hasta cubrir
totalProductos.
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

    def recolectar(self):
        res = ResultadoTienda(tienda="Farmacosto", url=self.url)
        ids, total, sin_precio = set(), None, 0
        with navegador() as ctx:
            pag = Pagina(ctx)

            def procesar():
                nonlocal total, sin_precio
                for u, d in list(pag.json):
                    if "/grupos/detalle" not in u or not isinstance(d, dict):
                        continue
                    n = u.split("pagina=")[1].split("&")[0] if "pagina=" in u else "1"
                    total = d.get("totalProductos", total)
                    for p in d.get("productos") or []:
                        pid = p.get("productoId")
                        if not pid or pid in ids:
                            continue
                        ids.add(pid)
                        precio, regular = _precio(p)
                        if not precio:
                            sin_precio += 1
                            continue
                        res.ofertas.append(Oferta(
                            nombre=(p.get("prod_Desc") or "").strip(), precio=precio,
                            precio_regular=float(regular) if regular else None,
                            url=f"{self.url}?page={n}#{pid}", marca=p.get("marca")))

            def paginas_recibidas():
                return {u.split("pagina=")[1].split("&")[0] for u, d in list(pag.json)
                        if "/grupos/detalle" in u and "pagina=" in u and isinstance(d, dict)}

            def esperar_pagina(n, segundos=60):
                # el API responde lento (token de AWS WAF): hasta ~20 s por página
                for _ in range(segundos):
                    if str(n) in paginas_recibidas():
                        return True
                    pag.page.wait_for_timeout(1000)  # procesa eventos de red mientras espera
                return False

            try:
                pag.abrir(self.url, espera=2)
                if not esperar_pagina(1):
                    pag.page.reload(wait_until="domcontentloaded")  # un reintento
                    esperar_pagina(1)
                procesar()
                n = 1
                while total and len(ids) < total and n < 10:
                    n += 1
                    # como una persona: botón de paginación de la propia página
                    boton = pag.page.locator(f"button[aria-label='Página {n}']")
                    if not boton.count():
                        break
                    boton.first.scroll_into_view_if_needed()
                    boton.first.click()
                    if not esperar_pagina(n):
                        res.error = f"La página {n} del grupo no respondió a tiempo"
                        break
                    procesar()
                if total is None:
                    res.error = "El sitio no devolvió el listado del grupo"
            finally:
                pag.page.close()
        if total and len(ids) < total:
            res.error = f"Se capturaron {len(ids)} de {total} productos del grupo"
        if sin_precio:
            print(f"Farmacosto: {sin_precio} producto(s) sin precio publicado (omitidos)", flush=True)
        return [res]
