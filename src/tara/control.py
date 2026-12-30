from datetime import datetime, timedelta

from tara.adaptadores import Balanza, Bomba
from tara.decision import comprobar, decidir
from tara.modelos import Accion, Calibracion, Decision, ErrorDeDatos, Estado
from tara.registro import Registro

HISTORIA_PARA_DECIDIR = timedelta(hours=26)


def ciclo(
    maceta: str,
    calibracion: Calibracion,
    balanza: Balanza,
    bomba: Bomba,
    registro: Registro,
    ahora: datetime,
) -> Decision:
    """Una vuelta: pesa, comprueba el riego anterior, decide y, si toca, riega.

    Llamar de a una por maceta. Un riego que quedo en intencion (se corto a
    mitad) pasa a dudoso y no se repite.
    """
    peso = balanza.leer()
    if not isinstance(peso, (int, float)):
        raise ErrorDeDatos(f"La balanza devolvió {peso!r} y esperaba un peso en gramos.")
    registro.descartar_futuras(maceta, ahora)
    registro.guardar_lectura(maceta, ahora, peso)
    riegos = registro.riegos(maceta)
    desde = min([ahora - HISTORIA_PARA_DECIDIR] + [r.instante for r in riegos if r.estado is Estado.HECHO])
    lecturas = registro.lecturas(maceta, desde)
    for riego in riegos:
        if riego.estado is Estado.INTENCION:
            registro.cambiar_estado(maceta, riego.instante, Estado.INTENCION, Estado.DUDOSO)
        elif riego.estado is Estado.HECHO:
            nuevo = comprobar(calibracion, riego, lecturas, ahora)
            registro.cambiar_estado(maceta, riego.instante, Estado.HECHO, nuevo)
    decision = decidir(calibracion, lecturas, registro.riegos(maceta), ahora)
    if decision.accion is not Accion.REGAR:
        return decision
    if not registro.anotar_intencion(
        maceta, ahora, decision.ml, decision.numeros["peso_g"], calibracion.tope_diario_ml
    ):
        return Decision(
            Accion.ESPERAR, "ocupada", "Ya hay un riego en curso o reciente para esta maceta."
        )
    bomba.bombear(decision.segundos)
    registro.cambiar_estado(maceta, ahora, Estado.INTENCION, Estado.HECHO)
    return decision
