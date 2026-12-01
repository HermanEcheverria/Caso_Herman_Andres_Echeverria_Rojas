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

            try:
                for n in range(1, 11):
                    pag.abrir(f"{self.url}?page={n}", espera=2)
                    for intento in range(2):  # la respuesta del API puede tardar (token AWS WAF)
                        for _ in range(45):
                            procesar()
                            if total and len(ids) >= min(total, n * 30):
                                break
                            time.sleep(1)
                        if total is not None:
                            break
                        pag.page.reload(wait_until="domcontentloaded")  # un reintento
                        time.sleep(3)
                    if total is not None and len(ids) >= total:
                        break
                    if total is None and n >= 2:
                        res.error = "El sitio no devolvió el listado del grupo"
                        break
            finally:
                pag.page.close()
        if total and len(ids) < total:
            res.error = f"Se capturaron {len(ids)} de {total} productos del grupo"
        if sin_precio:
            print(f"Farmacosto: {sin_precio} producto(s) sin precio publicado (omitidos)", flush=True)
        return [res]
