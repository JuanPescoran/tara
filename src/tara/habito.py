from collections.abc import Sequence
from datetime import datetime, timedelta
from itertools import pairwise
from statistics import median

from tara.modelos import Calibracion, Estado, Lectura, Riego

PASO_MAXIMO = timedelta(hours=2)
DRENAJE = timedelta(hours=2)
VENTANA = timedelta(hours=72)
MINIMO_OBSERVADO_H = 24.0
DIAS_DE_HABITO = 10
DIAS_RECIENTES = 2
DIAS_HABITUALES_MINIMOS = 3
INTERVALOS_MINIMOS = 2


def perdidas(
    calibracion: Calibracion, lecturas: Sequence[Lectura], historial: Sequence[Riego]
) -> list[tuple[datetime, float, float]]:
    """Tramos (fin, gramos perdidos, horas) entre lecturas seguidas, sin contar riegos."""
    minimo, maximo = calibracion.peso_minimo_posible, calibracion.peso_maximo_posible
    utiles = [x for x in lecturas if minimo <= x.gramos <= maximo]
    if not utiles:
        return []
    primero = utiles[0].instante - DRENAJE
    riegos = sorted(r.instante for r in historial if r.instante > primero)
    tramos = []
    siguiente = 0
    for a, b in pairwise(utiles):
        paso = b.instante - a.instante
        while siguiente < len(riegos) and riegos[siguiente] + DRENAJE <= a.instante:
            siguiente += 1
        regada = siguiente < len(riegos) and riegos[siguiente] < b.instante
        if timedelta(0) < paso <= PASO_MAXIMO and not regada:
            tramos.append((b.instante, a.gramos - b.gramos, paso.total_seconds() / 3600))
    return tramos


def ritmo(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
) -> float | None:
    """Gramos por hora gastados en los ultimos 3 dias, o None con menos de 24 horas de lecturas."""
    tramos = perdidas(
        calibracion, [x for x in lecturas if timedelta(0) <= ahora - x.instante <= VENTANA], historial
    )
    horas = sum(h for _, _, h in tramos)
    gastado = sum(gramos for _, gramos, _ in tramos)
    return gastado / horas if horas >= MINIMO_OBSERVADO_H and gastado > 0 else None


def motivo_de_duda(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
) -> str | None:
    """Dice por que la balanza no parece creible frente a lo habitual, o None.

    Mira desde la ultima calibracion: si pasaron mas del doble del intervalo
    habitual sin regar, o si en 2 dias se consume menos de la mitad que antes.
    """
    fecha = calibracion.calibrada_el
    if fecha and fecha <= ahora.date():
        lecturas = [x for x in lecturas if x.instante.date() >= fecha]
        historial = [r for r in historial if r.instante.date() >= fecha]
    riegos = [
        r.instante for r in historial if r.estado in (Estado.COMPROBADO, Estado.CONFIRMADO)
    ]
    intervalos = [(b - a).total_seconds() for a, b in pairwise(riegos)][-5:]
    if len(intervalos) >= INTERVALOS_MINIMOS:
        habitual = median(intervalos)
        pasado = (ahora - riegos[-1]).total_seconds()
        if pasado > 2 * habitual:
            return (
                f"Van {pasado / 86400:.1f} días sin regar y lo habitual son "
                f"{habitual / 86400:.1f}"
            )
    dias: dict[int, tuple[float, float]] = {}
    for fin, gramos, horas in perdidas(calibracion, lecturas, historial):
        dia = (ahora - fin) // timedelta(days=1)
        if 0 <= dia < DIAS_DE_HABITO:
            antes = dias.get(dia, (0.0, 0.0))
            dias[dia] = (antes[0] + gramos, antes[1] + horas)
    recientes = [dias[d] for d in range(DIAS_RECIENTES) if d in dias]
    horas_recientes = sum(h for _, h in recientes)
    anteriores = [
        24 * g / h for d, (g, h) in dias.items() if d >= DIAS_RECIENTES and h >= 12
    ]
    if horas_recientes < 24 or len(anteriores) < DIAS_HABITUALES_MINIMOS:
        return None
    ahora_al_dia = 24 * sum(g for g, _ in recientes) / horas_recientes
    habitual = median(anteriores)
    if habitual > 0 and ahora_al_dia < 0.5 * habitual:
        return (
            f"La balanza marca un consumo de {ahora_al_dia:.0f} g al día y lo habitual son "
            f"{habitual:.0f}"
        )
    return None
