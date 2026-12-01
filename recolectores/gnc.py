"""GNC Guatemala — catálogo de suplementos (tienda Shopify detrás de Cloudflare).

Con la sesión del navegador verificada, se lee el feed público de Shopify
/products.json (250 por página). Cada variante (sabor / tamaño) es una oferta.
"""
import json
import time

from .base import MAX_PRODUCTOS, Oferta, Recolector, ResultadoTienda, precio_float
from .navegador import Pagina, navegador

BASE = "https://gnc.com.gt"


class Gnc(Recolector):
    clave = "gnc"

    def recolectar(self):
        res = ResultadoTienda(tienda="GNC Guatemala", url=BASE)
        with navegador() as ctx:
            pag = Pagina(ctx)
            try:
                pag.abrir(BASE + "/", espera=4)
                for n in range(1, 6):
                    pag.abrir(f"{BASE}/products.json?limit=250&page={n}", espera=1)
                    productos = json.loads(pag.page.inner_text("body")).get("products", [])
                    if not productos:
                        break
                    for p in productos:
                        for v in p.get("variants", []):
                            precio = precio_float(v.get("price"))
                            if not precio or (v.get("available") is False and len(p["variants"]) > 1):
                                continue
                            nombre = p["title"].strip()
                            if v.get("title") and v["title"] != "Default Title":
                                nombre = f"{nombre} - {v['title']}"
                            res.ofertas.append(Oferta(
                                nombre=nombre, precio=precio,
                                precio_regular=precio_float(v.get("compare_at_price")),
                                url=f"{BASE}/products/{p['handle']}?variant={v['id']}",
                                marca=p.get("vendor"), variante=v.get("title")))
                    if len(res.ofertas) >= MAX_PRODUCTOS:
                        break
                    pag.page.wait_for_timeout(1000)
            finally:
                pag.page.close()
        return [res]
