from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tara.corridas import grabar
from tara.modelos import ErrorDeDatos


class _Estatico(SimpleHTTPRequestHandler):
    extensions_map = SimpleHTTPRequestHandler.extensions_map | {
        ".js": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
    }

    def list_directory(self, path: object) -> None:
        self.send_error(404)

    def log_message(self, formato: str, *args: object) -> None:
        pass


def crear_servidor(web: Path, puerto: int) -> ThreadingHTTPServer:
    """Servidor del panel, solo en 127.0.0.1. Graba las corridas si faltan."""
    if not (web / "index.html").is_file():
        raise ErrorDeDatos(f"No encuentro {web / 'index.html'}: indica la carpeta con --web.")
    if not 0 <= puerto <= 65535:
        raise ErrorDeDatos(f"El puerto debe estar entre 0 y 65535 y llegó {puerto}.")
    if not (web / "corridas" / "indice.json").is_file():
        grabar(web / "corridas")
    return ThreadingHTTPServer(("127.0.0.1", puerto), partial(_Estatico, directory=str(web)))
