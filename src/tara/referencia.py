"""La maceta recien drenada siempre pesa lo mismo, asi que sirve de pesa de referencia.

Si al drenar marca de mas o de menos, o se corrio la balanza o crecio la planta. Las dos cosas
suben por igual el peso llena y el peso marchita, asi que se corrigen con el mismo numero.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from statistics import median

from tara.decision import fin_del_bombeo
from tara.habito import ritmo
from tara.modelos import Calibracion, ErrorDeDatos, Estado, EstadoDeReferencia, Lectura, Referencia, Riego

ESCURRE = timedelta(minutes=30)
PLAZO = timedelta(minutes=60)
LECTURAS_QUIETAS = 3
VARIACION_QUIETA_G = 6.0
CAIDA_MINIMA_G = 8.0
FRACCION_DE_CAIDA = 0.04
FRACCION_POR_VEZ = 0.15
FRACCION_TOTAL = 0.50
AGUA_DE_MAS_POR_RIEGO = 0.25
AGUA_DE_MAS_MAXIMA = 0.75


def peso_drenada(
    calibracion: Calibracion, riego: Riego, lecturas: Sequence[Lectura], ahora: datetime
) -> float | None:
    """Peso con la maceta llena y escurrida, o None si no hay prueba de que dreno.

    La prueba es que el peso llego a un maximo al parar la bomba y despues bajo hasta quedarse
    quieto. A ese peso se le suma lo que la planta gasto mientras escurria.
    """
    fin = fin_del_bombeo(calibracion, riego)
    if riego.estado is not Estado.COMPROBADO or riego.pico is None or ahora < fin + PLAZO:
        return None
    quietas = [
        x for x in lecturas
        if fin + ESCURRE <= x.instante <= fin + PLAZO and calibracion.posible(x.gramos)
    ]
    pesos = [x.gramos for x in quietas]
    if len(pesos) < LECTURAS_QUIETAS or max(pesos) - min(pesos) > VARIACION_QUIETA_G:
        return None
    peso = float(median(pesos))
    if riego.pico - peso < max(CAIDA_MINIMA_G, FRACCION_DE_CAIDA * calibracion.disponible):
        return None
    medio = quietas[len(quietas) // 2].instante
    gastado = (ritmo(calibracion, lecturas, [riego], ahora) or 0) * (medio - fin).total_seconds() / 3600
    return peso + gastado


def correccion(referencias: Sequence[Referencia]) -> float:
    """Gramos que hoy se suman a los pesos anotados a mano."""
    return next((r.gramos for r in reversed(referencias) if r.estado is not EstadoDeReferencia.RARA), 0.0)


def juzgar(
    a_mano: Calibracion, referencias: Sequence[Referencia], peso: float, instante: datetime
) -> Referencia:
    """Convierte el peso drenado en una correccion, o la marca RARA si el salto es demasiado grande."""
    gramos = round(peso - a_mano.llena, 1)
    salto = abs(gramos - correccion(referencias))
    estado = EstadoDeReferencia.APLICADA
    if salto > FRACCION_POR_VEZ * a_mano.disponible or corregida(a_mano, gramos) is None:
        estado = EstadoDeReferencia.RARA
    return Referencia(instante, gramos, estado)


def corregida(a_mano: Calibracion, gramos: float) -> Calibracion | None:
    """La calibracion con sus dos pesos movidos, o None si deja de ser posible."""
    try:
        return replace(a_mano, llena=a_mano.llena + gramos, marchita=a_mano.marchita + gramos)
    except ErrorDeDatos:
        return None


def agua_de_mas(riegos: Sequence[Riego], referencias: Sequence[Referencia]) -> float:
    """Fraccion que se agrega a la dosis para que la maceta drene y se pueda medir.

    Es 0 mientras los riegos normales alcanzan. Crece con cada riego comprobado que no dreno, y el
    primero de todos ya lleva de mas.
    """
    if any(r.estado is EstadoDeReferencia.DESHECHA for r in referencias):
        return 0.0
    ultima = referencias[-1].instante if referencias else None
    sin_medir = sum(
        r.estado is Estado.COMPROBADO and (ultima is None or r.instante > ultima) for r in riegos
    )
    return min(AGUA_DE_MAS_POR_RIEGO * (sin_medir + (ultima is None)), AGUA_DE_MAS_MAXIMA)


def duda(a_mano: Calibracion, referencias: Sequence[Referencia]) -> str | None:
    """Motivo para no fiarse, si la ultima referencia fue un salto que no se corrige solo."""
    if not referencias or referencias[-1].estado is not EstadoDeReferencia.RARA:
        return None
    salto = referencias[-1].gramos - correccion(referencias)
    if abs(salto) <= FRACCION_POR_VEZ * a_mano.disponible:
        return f"Ya tendría que corregir {referencias[-1].gramos:+.0f} g y con eso tus pesos dejan de tener sentido"
    return (
        f"Recién drenada marcó {abs(salto):.0f} g {'más' if salto > 0 else 'menos'} de lo esperado "
        f"y solo corrijo hasta {FRACCION_POR_VEZ * a_mano.disponible:.0f} g por vez"
    )


def pide_pesada(a_mano: Calibracion, referencias: Sequence[Referencia]) -> str | None:
    """Aviso cuando lo corregido ya es tanto que toca pesar a mano."""
    gramos = correccion(referencias)
    if abs(gramos) <= FRACCION_TOTAL * a_mano.disponible:
        return None
    return f"ya corregí {gramos:+.0f} g desde la última pesada a mano, vuelve a pesar"
