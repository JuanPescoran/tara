"""Recorre la pagina en 360x640 y 1280x800. Necesita Playwright con Chromium; no corre en CI.

python -m tara grabar
python pruebas/recorrer_pantalla.py
"""

import shutil
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).parent.parent / "web"


class Callado(SimpleHTTPRequestHandler):
    def log_message(self, formato: str, *args: object) -> None:
        pass


def recorrer() -> None:
    with tempfile.TemporaryDirectory() as raiz:
        shutil.copytree(WEB, Path(raiz) / "tara")
        servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Callado, directory=raiz))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{servidor.server_address[1]}"
        with sync_playwright() as p:
            navegador = p.chromium.launch(args=["--enable-unsafe-swiftshader"])
            for ancho, alto in ((360, 640), (1280, 800)):
                pagina = navegador.new_page(viewport={"width": ancho, "height": alto})
                errores: list[str] = []
                ajenos: list[str] = []
                pagina.on("pageerror", lambda e: errores.append(str(e)))
                pagina.on("console", lambda m: m.type == "error" and errores.append(m.text))
                pagina.on("request", lambda r: r.url.startswith(base) or ajenos.append(r.url))
                pagina.goto(f"{base}/tara/")
                pagina.wait_for_selector("#momento:not([disabled])")
                assert pagina.evaluate("document.documentElement.scrollWidth") <= ancho
                assert pagina.locator(".tiempo").bounding_box()["y"] < alto
                assert pagina.locator("#c-filas tr").count() == 6
                for falla, texto in (
                    ("manguera_suelta", "El agua no llegó"),
                    ("sensor_cero", "no riego"),
                ):
                    pagina.focus(f'input[value="{falla}.json"]')
                    pagina.keyboard.press("Space")
                    pagina.wait_for_selector("#momento:not([disabled])")
                    if pagina.inner_text("#andar") == "Pausar":
                        pagina.click("#andar")
                    for _ in range(40):
                        if texto in pagina.inner_text("#decision"):
                            break
                        pagina.click("#riego")
                    assert texto in pagina.inner_text("#decision"), falla
                for escenario in ("deriva", "crecimiento"):
                    pagina.focus(f'input[value="{escenario}.json"]')
                    pagina.keyboard.press("Space")
                    pagina.wait_for_selector("#momento:not([disabled])")
                    pagina.focus("#momento")
                    pagina.keyboard.press("End")
                    assert "Tara corrige" in pagina.inner_text("#numeros"), escenario
                sed = pagina.inner_text("#c-filas tr:nth-child(2)")
                pagina.locator("input[name=caso]").first.check(force=True)
                assert pagina.inner_text("#c-filas tr:nth-child(2)") != sed
                antes = pagina.input_value("#momento")
                pagina.focus("#momento")
                pagina.keyboard.press("ArrowLeft")
                assert pagina.input_value("#momento") != antes
                assert not errores, errores
                assert not ajenos, ajenos
                pagina.close()
            sin_datos = navegador.new_page()
            sin_datos.route("**/corridas/**", lambda ruta: ruta.fulfill(status=404))
            sin_datos.goto(f"{base}/tara/")
            sin_datos.wait_for_selector("text=python -m tara grabar")
            assert sin_datos.is_visible("#reintentar")
            navegador.close()
        servidor.shutdown()


if __name__ == "__main__":
    recorrer()
    print("La pantalla pasa en 360x640 y 1280x800.")
