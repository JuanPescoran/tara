import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from statistics import median

from tara.habito import motivo_de_duda, ritmo
from tara.modelos import (
    BOMBEO_MAXIMO_S,
    FALLA_DE_AGUA,
    RECALIBRAR,
    REVISAR_BALANZA,
    RIEGO_DUDOSO,
    Accion,
    Calibracion,
    Decision,
    ErrorDeDatos,
    Estado,
    Lectura,
    Riego,
    numero,
)

VIGENCIA = timedelta(hours=2)
PEGADO = timedelta(hours=24)
PLAZO_DE_LLEGADA = timedelta(minutes=30)
FRACCION_QUE_DEBE_LLEGAR = 0.6
LECTURAS_MINIMAS = 3
LECTURAS_USADAS = 5
DISPERSION_MINIMA_G = 10.0
VIGENCIA_DE_CALIBRACION = timedelta(days=60)
VECES_EL_RITMO_AL_MEDIODIA = 1.8
FRACCION_MAXIMA_DE_ADELANTO = 0.05


def _orden(lectura: Lectura) -> tuple[datetime, float]:
    return lectura.instante, lectura.gramos if math.isfinite(lectura.gramos) else -math.inf


def validar(
    lecturas: Sequence[Lectura], historial: Sequence[Riego], ahora: datetime
) -> tuple[list[Lectura], list[Riego]]:
    """Revisa tipos y zonas horarias y devuelve lecturas y riegos en orden."""
    if not isinstance(ahora, datetime):
        raise ErrorDeDatos("ahora debe ser una fecha con hora (datetime).")
    con_zona = ahora.utcoffset() is not None
    for nombre, instante in [("lectura", x.instante) for x in lecturas] + [
        ("riego", r.instante) for r in historial
    ]:
        if not isinstance(instante, datetime):
            raise ErrorDeDatos(f"El instante de cada {nombre} debe ser una fecha con hora.")
        if (instante.utcoffset() is not None) != con_zona:
            raise ErrorDeDatos(
                f"Hay un {nombre} {instante} y ahora es {ahora}: "
                "usa zona horaria en todas las fechas o en ninguna."
            )
    for lectura in lecturas:
        if isinstance(lectura.gramos, bool) or not isinstance(lectura.gramos, (int, float)):
            raise ErrorDeDatos(f"El peso de una lectura debe ser un número y llegó {lectura.gramos!r}.")
    try:
        lecturas = [
            x if type(x.gramos) is float else Lectura(x.instante, float(x.gramos)) for x in lecturas
        ]
    except OverflowError as error:
        raise ErrorDeDatos("El peso de una lectura es demasiado grande: revisa la unidad.") from error
    for riego in historial:
        if numero("ml de un riego", riego.ml) < 0:
            raise ErrorDeDatos("ml de un riego no puede ser negativo.")
        if riego.estado is Estado.HECHO:
            numero("peso_antes de un riego sin comprobar", riego.peso_antes)
    return (
        sorted(lecturas, key=_orden),
        sorted(historial, key=lambda r: r.instante),
    )


def fin_del_bombeo(calibracion: Calibracion, riego: Riego) -> datetime:
    """Hora en que la bomba debio parar."""
    return riego.instante + timedelta(seconds=riego.ml / calibracion.caudal_ml_s)


def comprobar(
    calibracion: Calibracion, riego: Riego, lecturas: Sequence[Lectura], ahora: datetime
) -> Estado:
    """Dice en que queda un riego hecho: sigue HECHO, COMPROBADO, FALLA o DUDOSO.

    Espera 30 minutos desde que la bomba para y compara la mediana de las ultimas 3 lecturas posibles de
    ese plazo con el peso anterior. Sin lecturas en el plazo, es DUDOSO.
    """
    fin = fin_del_bombeo(calibracion, riego)
    limite = fin + PLAZO_DE_LLEGADA
    if ahora < limite:
        return Estado.HECHO
    pesos = [
        x.gramos
        for x in sorted(lecturas, key=lambda x: x.instante)
        if fin < x.instante <= limite and calibracion.posible(x.gramos)
    ]
    if not pesos or riego.peso_antes is None:
        return Estado.DUDOSO
    subida = median(pesos[-LECTURAS_MINIMAS:]) - riego.peso_antes
    if subida >= FRACCION_QUE_DEBE_LLEGAR * riego.ml:
        return Estado.COMPROBADO
    return Estado.FALLA


def usado_en_24_horas(historial: Sequence[Riego], ahora: datetime) -> float:
    """mL pedidos a la bomba en las ultimas 24 horas, llegaran o no."""
    return math.fsum(r.ml for r in historial if timedelta(0) <= ahora - r.instante <= timedelta(days=1))


def _no_se(codigo: str, motivo: str, numeros: dict[str, float], alerta: str | None = None) -> Decision:
    return Decision(Accion.NO_SE, codigo, motivo, numeros, alerta=alerta)


def _esperar(codigo: str, motivo: str, numeros: dict[str, float], alerta: str | None = None) -> Decision:
    return Decision(Accion.ESPERAR, codigo, motivo, numeros, alerta=alerta)


def _bloqueo(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
    numeros: dict[str, float],
) -> Decision | None:
    estados = [
        (comprobar(calibracion, r, lecturas, ahora) if r.estado is Estado.HECHO else r.estado, r)
        for r in historial
    ]
    for estado, riego in estados:
        if estado is Estado.FALLA:
            return _esperar(
                "falla_de_agua",
                f"Falla de agua: pedí {riego.ml:g} mL y el peso no subió el 60 %; revisa depósito "
                "y manguera (o pesa a mano: la balanza puede estar descalibrada) y confirma antes de regar.",
                numeros,
                FALLA_DE_AGUA,
            )
    for estado, riego in estados:
        if estado in (Estado.INTENCION, Estado.DUDOSO):
            return _no_se(
                "riego_dudoso",
                f"No sé si llegó el riego de {riego.ml:g} mL del {riego.instante:%d/%m %H:%M}: "
                "mira la maceta y confirma antes de volver a regar.",
                numeros,
                RIEGO_DUDOSO,
            )
    for estado, riego in estados:
        if estado is Estado.HECHO:
            return _esperar(
                "comprobando",
                f"Regué {riego.ml:g} mL y espero 30 minutos desde que la bomba para para ver si el agua llegó.",
                numeros,
            )
    return None


def decidir(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
    *,
    anticipar: bool = True,
    de_mas: float = 0.0,
    duda: str | None = None,
    pesada: str | None = None,
) -> Decision:
    """Decide REGAR, ESPERAR o NO_SE a partir del peso de la maceta.

    Con anticipar, riega ya si el limite se va a cruzar antes de la proxima lectura. de_mas es la
    fraccion de agua que se agrega a la dosis para que la maceta drene. duda es un motivo
    de fuera para no fiarse de la balanza: se dice solo cuando el peso no pide agua. pesada, y una
    calibracion de mas de 60 dias, agregan el aviso RECALIBRAR sin cambiar la accion.
    """
    decision = _decidir(calibracion, lecturas, historial, ahora, anticipar, de_mas, duda)
    fecha = calibracion.calibrada_el
    if pesada is None and fecha is not None and ahora.date() - fecha > VIGENCIA_DE_CALIBRACION:
        pesada = f"la calibración tiene {(ahora.date() - fecha).days} días, vuelve a pesar"
    if pesada is None:
        return decision
    return replace(
        decision,
        motivo=f"{decision.motivo.rstrip('.')}; {pesada}.",
        alerta=decision.alerta or RECALIBRAR,
    )


def _adelanto(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    usadas: Sequence[datetime],
    ahora: datetime,
) -> float:
    """Gramos que se habran gastado al llegar la proxima lectura, contando la demora de la mediana."""
    por_hora = ritmo(calibracion, lecturas, historial, ahora)
    if por_hora is None:
        return 0.0
    demora = (ahora - usadas[len(usadas) // 2]).total_seconds()
    espera = (usadas[-1] - usadas[0]).total_seconds() / (len(usadas) - 1)
    gastara = VECES_EL_RITMO_AL_MEDIODIA * por_hora * (demora + espera) / 3600
    return min(gastara, FRACCION_MAXIMA_DE_ADELANTO * calibracion.disponible)


def _decidir(
    calibracion: Calibracion,
    lecturas: Sequence[Lectura],
    historial: Sequence[Riego],
    ahora: datetime,
    anticipar: bool,
    de_mas: float,
    duda: str | None,
) -> Decision:
    lecturas, historial = validar(lecturas, historial, ahora)
    futuras = sum(x.instante > ahora for x in lecturas)
    lecturas = [x for x in lecturas if x.instante <= ahora]
    historial = [r for r in historial if r.instante <= ahora or r.estado is not Estado.CONFIRMADO]
    disponible = calibracion.disponible
    numeros = {
        "disponible_g": disponible,
        "umbral_gastado_g": calibracion.p * disponible,
        "usado_24h_ml": usado_en_24_horas(historial, ahora),
        "tope_diario_ml": calibracion.tope_diario_ml,
    }
    if futuras:
        numeros["lecturas_descartadas"] = futuras
    adelantados = [r.instante for r in historial if r.instante > ahora]
    if adelantados:
        return _no_se(
            "reloj",
            f"Hay un riego anotado el {adelantados[-1]:%d/%m/%Y %H:%M}, después de la hora actual: "
            "revisa el reloj y, si ya está bien, mira la maceta y confirma.",
            numeros,
        )
    bloqueo = _bloqueo(calibracion, lecturas, historial, ahora, numeros)
    if bloqueo:
        return bloqueo
    if not lecturas:
        return _no_se("sin_lecturas", "No hay ninguna lectura: revisa la balanza.", numeros)
    edad = ahora - lecturas[-1].instante
    if edad > VIGENCIA:
        return _no_se(
            "lectura_vieja",
            f"La última lectura tiene {edad.total_seconds() / 3600:.1f} horas (máximo 2): "
            "revisa la balanza.",
            numeros,
        )
    desde = fin_del_bombeo(calibracion, historial[-1]) if historial else None
    recientes = {
        x.instante: x.gramos
        for x in lecturas
        if ahora - x.instante <= VIGENCIA and (desde is None or x.instante > desde)
    }
    pesos = list(recientes.values())[-LECTURAS_USADAS:]
    numeros["lecturas"] = len(pesos)
    if len(pesos) < LECTURAS_MINIMAS:
        return _no_se(
            "pocas_lecturas",
            f"Necesito 3 lecturas útiles en las últimas 2 horas y hay {len(pesos)}.",
            numeros,
        )
    imposibles = [g for g in pesos if not calibracion.posible(g)]
    if imposibles:
        return _no_se(
            "peso_imposible",
            f"Una lectura de {imposibles[-1]:g} g está fuera de lo posible "
            f"({calibracion.peso_minimo_posible:g} a {calibracion.peso_maximo_posible:g} g): "
            "¿levantaron la maceta o falló el sensor?",
            numeros,
        )
    iguales: list[datetime] = []
    for lectura in reversed(lecturas):
        hueco = iguales and iguales[-1] - lectura.instante > VIGENCIA
        if lectura.gramos != lecturas[-1].gramos or hueco:
            break
        iguales.append(lectura.instante)
    if len(iguales) >= LECTURAS_MINIMAS and iguales[0] - iguales[-1] >= PEGADO:
        return _no_se(
            "sensor_pegado",
            f"El sensor marca exactamente {lecturas[-1].gramos:g} g desde hace 24 horas o más: "
            "parece pegado.",
            numeros,
        )
    dispersion = max(pesos) - min(pesos)
    limite = max(DISPERSION_MINIMA_G, 0.05 * disponible)
    numeros["dispersion_g"] = dispersion
    if dispersion > limite:
        return _no_se(
            "dispersion",
            f"Las lecturas varían {dispersion:.1f} g (máximo {limite:g} g): espera a que la "
            "balanza se estabilice.",
            numeros,
        )
    peso = float(median(pesos))
    gastado = calibracion.llena - peso
    umbral = calibracion.p * disponible
    adelanto = 0.0
    if anticipar and gastado < umbral <= gastado + FRACCION_MAXIMA_DE_ADELANTO * disponible:
        adelanto = _adelanto(calibracion, lecturas, historial, list(recientes)[-LECTURAS_USADAS:], ahora)
    numeros |= {"peso_g": peso, "gastado_g": gastado, "adelanto_g": adelanto}
    if gastado + adelanto < umbral - 1e-9:
        duda = duda or motivo_de_duda(calibracion, lecturas, historial, ahora)
        if duda:
            return _no_se("deriva", f"{duda}: pésala a mano o recalibra.", numeros, REVISAR_BALANZA)
        return _esperar(
            "humedad_suficiente",
            f"Se gastaron {max(gastado, 0):.0f} g de agua y riego al llegar a {umbral:.0f} g.",
            numeros,
        )
    dosis = min(gastado * (1 + calibracion.lavado + de_mas), calibracion.caudal_ml_s * BOMBEO_MAXIMO_S)
    resto = calibracion.tope_diario_ml - numeros["usado_24h_ml"]
    ml = math.floor(min(dosis, resto) * 10 + 1e-6) / 10
    numeros["dosis_sin_tope_ml"] = dosis
    if ml < calibracion.dosis_minima:
        if resto < dosis:
            return _esperar(
                "tope_diario",
                f"Falta agua, pero del tope de {calibracion.tope_diario_ml:g} mL en 24 horas "
                f"quedan {max(resto, 0):.0f} mL.",
                numeros,
            )
        return _esperar(
            "dosis_minima",
            f"La dosis sería de {dosis:.1f} mL y con menos de {calibracion.dosis_minima:g} mL no puedo "
            "comprobar que llegó.",
            numeros,
        )
    sobra = ", con agua de más para que drene y poder comprobar la balanza" if de_mas else ""
    recorte = " (recortado por el tope diario)" if ml < dosis - 0.1 else ""
    return Decision(
        Accion.REGAR,
        "regar",
        f"Se gastaron {gastado:.0f} g de {disponible:.0f} disponibles: riego {ml:g} mL{recorte}{sobra}.",
        numeros,
        ml=ml,
        segundos=math.floor(ml / calibracion.caudal_ml_s * 100 + 1e-6) / 100,
    )
