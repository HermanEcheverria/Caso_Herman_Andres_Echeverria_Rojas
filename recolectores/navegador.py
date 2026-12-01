"""Navegador asistido para sitios con verificación anti-bots (Cloudflare / HUMAN).

Usa el Google Chrome instalado (Playwright, channel="chrome") con un perfil
persistente (.perfil_navegador). No evade la verificación: si el sitio la muestra,
el operador la completa en la ventana una vez y la sesión queda guardada en el
perfil para los siguientes escaneos. Lo que se lee son las mismas respuestas JSON
y el HTML que el sitio entrega a cualquier visitante.
"""
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

PERFIL = Path(os.getenv("PERFIL_NAVEGADOR", Path(__file__).resolve().parent.parent / ".perfil_navegador"))
ESPERA_VERIFICACION = int(os.getenv("ESPERA_VERIFICACION_S", "60"))
TITULOS_RETO = ("un momento", "just a moment", "verif", "attention required", "access denied")


CDP = os.getenv("CHROME_CDP", "http://127.0.0.1:9222")


def _cdp_disponible() -> bool:
    import urllib.request
    try:
        urllib.request.urlopen(CDP + "/json/version", timeout=2)
        return True
    except Exception:
        return False


def _ruta_chrome() -> str | None:
    import shutil
    import sys
    candidatos = [os.getenv("CHROME_PATH")]
    if sys.platform.startswith("win"):
        for base in (os.getenv("PROGRAMFILES"), os.getenv("PROGRAMFILES(X86)"), os.getenv("LOCALAPPDATA")):
            if base:
                candidatos.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    elif sys.platform == "darwin":
        candidatos.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    candidatos += [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chrome")]
    return next((c for c in candidatos if c and os.path.exists(c)), None)


def abrir_chrome() -> bool:
    """Abre Google Chrome normal (no automatizado) con el perfil del proyecto y el puerto de
    depuración, para que el operador pueda completar verificaciones en esa ventana."""
    if _cdp_disponible():
        return True
    import subprocess
    from urllib.parse import urlparse
    ruta = _ruta_chrome()
    if not ruta:
        return False
    puerto = urlparse(CDP).port or 9222
    PERFIL.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([ruta, f"--user-data-dir={PERFIL}", f"--remote-debugging-port={puerto}",
                      "--no-first-run", "--no-default-browser-check", "about:blank"])
    for _ in range(30):
        if _cdp_disponible():
            return True
        time.sleep(1)
    return False


@contextmanager
def navegador():
    """Se conecta (protocolo DevTools) al Chrome del operador con el perfil del proyecto.
    Si no está abierto, lo abre; solo si Chrome no existe recurre a Playwright."""
    from playwright.sync_api import sync_playwright  # solo se importa en el worker local

    with sync_playwright() as p:
        if abrir_chrome():
            b = p.chromium.connect_over_cdp(CDP)
            ctx = b.contexts[0]
            try:
                yield ctx
            finally:
                b.close()  # solo desconecta; la ventana del operador sigue abierta
        else:
            ctx = p.chromium.launch_persistent_context(
                str(PERFIL), channel=os.getenv("CANAL_NAVEGADOR", "chrome"), headless=False,
                viewport={"width": 1280, "height": 900}, locale="es-GT")
            try:
                yield ctx
            finally:
                ctx.close()


class Pagina:
    """Pestaña nueva que guarda las respuestas JSON que el propio sitio descarga.

    Importante: con la API síncrona de Playwright los eventos de red solo se procesan
    durante llamadas a Playwright; por eso las esperas usan page.wait_for_timeout()
    y no time.sleep()."""

    def __init__(self, ctx):
        self.page = ctx.new_page()
        try:  # al frente: Chrome frena las pestañas en segundo plano y la página no carga a tiempo
            self.page.bring_to_front()
        except Exception:
            pass
        self.json = []
        self.page.on("response", self._captura)

    def _captura(self, r):
        if "json" not in r.headers.get("content-type", ""):
            return
        try:
            self.json.append((r.url, json.loads(r.text())))
        except Exception:
            pass

    def en_reto(self) -> bool:
        try:
            t = self.page.title().lower()
        except Exception:
            return True
        return any(x in t for x in TITULOS_RETO)

    def abrir(self, url: str, espera: float = 5):
        self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        self.page.wait_for_timeout(int(espera * 1000))
        limite = time.time() + ESPERA_VERIFICACION
        avisado = False
        while self.en_reto():
            if time.time() > limite:
                raise RuntimeError("El sitio pidió verificación humana y no se completó a tiempo "
                                   f"({ESPERA_VERIFICACION}s). Complétela en la ventana de Chrome y reintente.")
            if not avisado:
                print(">>> Verificación del sitio: complétela en la ventana de Chrome", flush=True)
                avisado = True
            self.page.wait_for_timeout(2000)
        if avisado:
            self.page.wait_for_timeout(4000)

    def desplazar(self, veces=8, pausa=1.2):
        for _ in range(veces):
            self.page.mouse.wheel(0, 2500)
            self.page.wait_for_timeout(int(pausa * 1000))


def buscar_objetos(dato, pred, encontrados=None):
    """Recorre un JSON y devuelve los dicts que cumplen pred (p. ej. tienen nombre y precio)."""
    if encontrados is None:
        encontrados = []
    if isinstance(dato, dict):
        if pred(dato):
            encontrados.append(dato)
        for v in dato.values():
            buscar_objetos(v, pred, encontrados)
    elif isinstance(dato, list):
        for v in dato:
            buscar_objetos(v, pred, encontrados)
    return encontrados
