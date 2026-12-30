"""El programa que cuida una maceta de verdad: una vuelta cada pocos minutos."""

import time
from collections.abc import Callable
from datetime import datetime

from tara.control import ciclo
from tara.modelos import Calibracion, ErrorDeDatos
from tara.registro import Registro
from tara.serie import ErrorDePlaca, Placa

MINUTOS_MAXIMOS = 30


def cuidar(
    maceta: str,
    calibracion: Calibracion,
    placa: Placa,
    registro: Registro,
    cada_min: float = 10,
    vueltas: int | None = None,
    reloj: Callable[[], datetime] = datetime.now,
    dormir: Callable[[float], None] = time.sleep,
    decir: Callable[[str], None] = print,
) -> None:
    """Pesa, decide y riega cada cada_min minutos. Un error de la placa se dice y se sigue."""
    if not 1 <= cada_min <= MINUTOS_MAXIMOS:
        raise ErrorDeDatos(f"cada debe estar entre 1 y {MINUTOS_MAXIMOS} minutos y llegó {cada_min:g}.")
    hechas = 0
    while vueltas is None or hechas < vueltas:
        if hechas:
            dormir(cada_min * 60)
        ahora = reloj()
        try:
            decision = ciclo(maceta, calibracion, placa, placa, registro, ahora)
            alerta = f" [{decision.alerta}]" if decision.alerta else ""
            decir(f"{ahora:%d/%m %H:%M}  {decision.accion}{alerta}  {decision.motivo}")
        except ErrorDePlaca as error:
            decir(f"{ahora:%d/%m %H:%M}  Error: {error}")
        hechas += 1
