from collections.abc import Sequence
from datetime import datetime, timedelta
from itertools import pairwise
from statistics import median

from tara.decision import VIGENCIA, validar
from tara.modelos import Calibracion, Estado, Lectura, Riego

VENTANA = timedelta(hours=72)
MINIMO_OBSERVADO_H = 24.0
HORIZONTE = timedelta(days=60)
DRENAJE = timedelta(hours=2)


def proximo_riego(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
) -> datetime | None:
    """Fecha estimada del proximo riego segun la perdida de los ultimos 3 dias.

    Devuelve None si no hay al menos 24 horas de lecturas seguidas y utiles, si
    hay un riego sin resolver o si la ultima lectura es vieja.
    """
    lecturas, historial = validar(lecturas, historial, ahora)
    if any(r.estado not in (Estado.COMPROBADO, Estado.CONFIRMADO) for r in historial):
        return None
    utiles = [
        x for x in lecturas
        if timedelta(0) <= ahora - x.instante <= VENTANA and calibracion.posible(x.gramos)
    ]
    perdido = horas = 0.0
    for a, b in pairwise(utiles):
        paso = b.instante - a.instante
        if timedelta(0) < paso <= VIGENCIA and not any(
            a.instante - DRENAJE < r.instante < b.instante for r in historial
        ):
            perdido += a.gramos - b.gramos
            horas += paso.total_seconds() / 3600
    desde = historial[-1].instante if historial else None
    recientes = [
        x.gramos for x in utiles
        if ahora - x.instante <= VIGENCIA and (desde is None or x.instante > desde)
    ]
    if horas < MINIMO_OBSERVADO_H or perdido <= 0 or not recientes:
        return None
    gastado = calibracion.llena - median(recientes[-3:])
    faltan = max(0.0, calibracion.p * calibracion.disponible - gastado)
    espera = timedelta(hours=faltan / (perdido / horas))
    return ahora + espera if espera <= HORIZONTE else None
