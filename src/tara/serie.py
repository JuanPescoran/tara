"""Balanza y bomba reales por puerto serie. El protocolo esta en docs/protocolo.md."""

from functools import reduce
from typing import Protocol

from tara.modelos import ErrorDeDatos, numero

BAUDIOS = 115200
ESPERA_S = 2.0
INTENTOS_DE_PESO = 3
MARGEN_DE_BOMBEO_S = 3.0


class ErrorDePlaca(RuntimeError):
    """La placa no contesto o contesto algo que no se puede usar."""


class Puerto(Protocol):
    """Lo que se usa de serial.Serial."""

    timeout: float | None

    def write(self, datos: bytes, /) -> int | None: ...

    def readline(self) -> bytes: ...

    def reset_input_buffer(self) -> None: ...


def comprobacion(contenido: str) -> str:
    """XOR de los bytes en dos cifras hexadecimales."""
    return f"{reduce(lambda a, b: a ^ b, contenido.encode('ascii'), 0):02X}"


def armar(contenido: str) -> bytes:
    """Linea lista para mandar."""
    return f"{contenido}*{comprobacion(contenido)}\n".encode("ascii")


def leer_linea(linea: bytes) -> str | None:
    """Contenido de una linea recibida, o None si llego cortada o alterada."""
    try:
        contenido, separador, suma = linea.decode("ascii").strip().rpartition("*")
        return contenido if separador and suma == comprobacion(contenido) else None
    except UnicodeError:
        return None


def abrir(ruta: str) -> Puerto:
    """Abre el puerto con pyserial."""
    try:
        import serial
    except ImportError as error:
        raise ErrorDeDatos('Falta pyserial: instala con python -m pip install "tara[placa]".') from error
    try:
        puerto: Puerto = serial.Serial(ruta, BAUDIOS, timeout=ESPERA_S)
    except (serial.SerialException, ValueError) as error:
        raise ErrorDePlaca(f"No pude abrir el puerto {ruta}: revisa el cable y el nombre.") from error
    return puerto


class Placa:
    """La balanza y la bomba de una maceta en una placa conectada por USB."""

    def __init__(self, puerto: Puerto) -> None:
        self._puerto = puerto

    def _recibir(self, espera: float) -> str | None:
        self._puerto.timeout = espera
        return leer_linea(self._puerto.readline())

    def leer(self) -> float:
        """Peso en gramos. Reintenta, porque pesar dos veces no hace dano."""
        ultima: str | None = None
        for _ in range(INTENTOS_DE_PESO):
            self._puerto.reset_input_buffer()
            self._puerto.write(armar("P"))
            ultima = self._recibir(ESPERA_S)
            if ultima and ultima.startswith("P "):
                try:
                    return numero("El peso", float(ultima[2:]))
                except ValueError:
                    continue
        raise ErrorDePlaca(f"La placa no dio el peso en {INTENTOS_DE_PESO} intentos ({ultima or 'sin respuesta'}).")

    def bombear(self, segundos: float) -> None:
        """Bombea y vuelve cuando la placa dice que paro. La orden nunca se repite."""
        if numero("segundos", segundos) < 0:
            raise ErrorDeDatos("segundos no puede ser negativo.")
        ms = round(segundos * 1000)
        if ms == 0:
            return
        self._puerto.reset_input_buffer()
        self._puerto.write(armar(f"B {ms}"))
        empezo = self._recibir(ESPERA_S)
        if empezo != f"I {ms}":
            raise ErrorDePlaca(f"No sé si la bomba arrancó ({empezo or 'sin respuesta'}): mira la maceta.")
        termino = self._recibir(segundos + MARGEN_DE_BOMBEO_S)
        if termino != f"F {ms}":
            raise ErrorDePlaca(f"No sé si la bomba terminó ({termino or 'sin respuesta'}): mira la maceta.")
