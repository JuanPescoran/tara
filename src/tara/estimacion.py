from collections.abc import Sequence
from datetime import datetime, timedelta
from statistics import median

from tara.decision import VIGENCIA, decidir, validar
from tara.habito import VENTANA, ritmo
from tara.modelos import Accion, Calibracion, Estado, Lectura, Riego

HORIZONTE = timedelta(days=60)


def proximo_riego(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
) -> datetime | None:
    """Fecha estimada del proximo riego segun la perdida de los ultimos 3 dias.

    Devuelve None si no hay al menos 24 horas de lecturas seguidas y utiles, si
    hay un riego sin resolver o si la decision actual es NO_SE.
    """
    lecturas, historial = validar(lecturas, historial, ahora)
    if any(r.estado not in (Estado.COMPROBADO, Estado.CONFIRMADO) for r in historial):
        return None
    if decidir(calibracion, lecturas, historial, ahora).accion is Accion.NO_SE:
        return None
    utiles = [
        x for x in lecturas
        if timedelta(0) <= ahora - x.instante <= VENTANA and calibracion.posible(x.gramos)
    ]
    por_hora = ritmo(calibracion, utiles, historial, ahora)
    desde = historial[-1].instante if historial else None
    recientes = [
        x.gramos for x in utiles
        if ahora - x.instante <= VIGENCIA and (desde is None or x.instante > desde)
    ]
    if por_hora is None or not recientes:
        return None
    gastado = calibracion.llena - median(recientes[-3:])
    faltan = max(0.0, calibracion.p * calibracion.disponible - gastado)
    espera = timedelta(hours=faltan / por_hora)
    return ahora + espera if espera <= HORIZONTE else None
