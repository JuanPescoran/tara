import math
from datetime import datetime, timedelta

from tara import referencia
from tara.adaptadores import Balanza, Bomba
from tara.decision import comprobar, decidir
from tara.habito import DIAS_DE_HABITO
from tara.modelos import (
    PESO_MAXIMO_G,
    Accion,
    Calibracion,
    Decision,
    ErrorDeDatos,
    Estado,
    EstadoDeReferencia,
    Lectura,
    Referencia,
    Riego,
)
from tara.registro import Registro

HISTORIA_PARA_DECIDIR = timedelta(hours=26)


def lecturas_para_decidir(
    registro: Registro, maceta: str, riegos: list[Riego], ahora: datetime
) -> list[Lectura]:
    """Todas las de las ultimas 26 horas y una por hora de los 10 dias anteriores."""
    pendientes = [r.instante for r in riegos if r.estado is Estado.HECHO]
    desde = min([ahora - HISTORIA_PARA_DECIDIR, *pendientes])
    antes = registro.lecturas_por_hora(maceta, ahora - timedelta(days=DIAS_DE_HABITO), desde)
    return antes + registro.lecturas(maceta, desde)


def _pesar(balanza: Balanza) -> float:
    peso = balanza.leer()
    if not isinstance(peso, (int, float)) or isinstance(peso, int) and abs(peso) > PESO_MAXIMO_G:
        raise ErrorDeDatos(f"La balanza devolvió {peso!r} y esperaba un peso en gramos.")
    return peso


def calibracion_vigente(registro: Registro, maceta: str, a_mano: Calibracion) -> Calibracion:
    """Los pesos anotados a mano mas lo que Tara corrigio desde entonces."""
    return referencia.corregida(
        a_mano, referencia.correccion(registro.referencias(maceta, a_mano))
    ) or a_mano


def deshacer_correccion(registro: Registro, maceta: str, a_mano: Calibracion, ahora: datetime) -> None:
    """Vuelve a los pesos anotados a mano y deja de corregir hasta que los cambies."""
    registro.anotar_referencia(maceta, a_mano, Referencia(ahora, 0.0, EstadoDeReferencia.DESHECHA))


def ciclo(
    maceta: str,
    calibracion: Calibracion,
    balanza: Balanza,
    bomba: Bomba,
    registro: Registro,
    ahora: datetime,
    *,
    ayudas: bool = True,
) -> Decision:
    """Una vuelta: pesa, comprueba el riego anterior, decide y, si toca, riega.

    Llamar de a una por maceta. Un riego que quedo en intencion (se corto a mitad) pasa a dudoso y
    no se repite. calibracion son los pesos tomados a mano. Con ayudas, Tara los corrige cuando la
    maceta drena y riega antes de cruzar el limite; sin ellas, decide solo con lo anotado a mano.
    """
    a_mano = calibracion
    peso = _pesar(balanza)
    registro.descartar_futuras(maceta, ahora)
    registro.guardar_lectura(maceta, ahora, peso)
    if ayudas:
        calibracion = calibracion_vigente(registro, maceta, a_mano)
    riegos = registro.riegos(maceta)
    lecturas = lecturas_para_decidir(registro, maceta, riegos, ahora)
    pendientes = [r for r in riegos if r.estado in (Estado.INTENCION, Estado.HECHO)]
    for riego in pendientes:
        if riego.estado is Estado.INTENCION:
            registro.cambiar_estado(maceta, riego.instante, Estado.INTENCION, Estado.DUDOSO)
        else:
            nuevo = comprobar(calibracion, riego, lecturas, ahora)
            registro.cambiar_estado(maceta, riego.instante, Estado.HECHO, nuevo)
    if pendientes:
        riegos = registro.riegos(maceta)
    duda = pesada = None
    de_mas = 0.0
    if ayudas:
        referencias = _tomar_referencia(registro, maceta, a_mano, calibracion, riegos, lecturas, ahora)
        calibracion = referencia.corregida(a_mano, referencia.correccion(referencias)) or a_mano
        duda = referencia.duda(a_mano, referencias) or registro.duda(maceta, a_mano)
        pesada = referencia.pide_pesada(a_mano, referencias)
        de_mas = referencia.agua_de_mas(riegos, referencias)
    decision = decidir(
        calibracion, lecturas, riegos, ahora, anticipar=ayudas, de_mas=de_mas, duda=duda, pesada=pesada
    )
    if ayudas and duda is None and decision.codigo == "deriva":
        registro.abrir_duda(maceta, a_mano, decision.motivo.split(":")[0])
    if decision.accion is not Accion.REGAR:
        return decision
    if not registro.anotar_intencion(
        maceta, ahora, decision.ml, decision.numeros["peso_g"], calibracion.tope_diario_ml
    ):
        return Decision(
            Accion.ESPERAR, "ocupada", "Ya hay un riego en curso o reciente para esta maceta."
        )
    registro.cerrar_duda(maceta)
    bomba.bombear(decision.segundos)
    registro.cambiar_estado(maceta, ahora, Estado.INTENCION, Estado.HECHO)
    if ayudas:
        pico = _pesar(balanza)
        if math.isfinite(pico):
            registro.anotar_pico(maceta, ahora, pico)
    return decision


def _tomar_referencia(
    registro: Registro,
    maceta: str,
    a_mano: Calibracion,
    calibracion: Calibracion,
    riegos: list[Riego],
    lecturas: list[Lectura],
    ahora: datetime,
) -> list[Referencia]:
    referencias = registro.referencias(maceta, a_mano)
    if not riegos or any(r.estado is EstadoDeReferencia.DESHECHA for r in referencias):
        return referencias
    ultimo = riegos[-1]
    if any(r.instante == ultimo.instante for r in referencias):
        return referencias
    peso = referencia.peso_drenada(calibracion, ultimo, lecturas, ahora)
    if peso is None:
        return referencias
    nueva = referencia.juzgar(a_mano, referencias, peso, ultimo.instante)
    registro.anotar_referencia(maceta, a_mano, nueva)
    return [*referencias, nueva]
