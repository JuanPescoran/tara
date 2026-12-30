"""Tara contra dos reglas comunes, sobre la misma maceta y las mismas semillas."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import mean

from tara.control import ciclo
from tara.corridas import DIAS_MAXIMOS, INICIO, MACETA_DE_EJEMPLO, PASOS_POR_DIA
from tara.modelos import Calibracion, ErrorDeDatos, numero
from tara.registro import Registro
from tara.simulador import MacetaSimulada

HORA_DEL_HORARIO = 7
HORA_DE_HUMEDAD = 12
HUMEDAD_MINIMA = 50.0
VECES_LA_DOSIS_DIARIA = 1.5
KS_DE_SED = 0.9
REGLAS = ("tara", "horario", "humedad del aire")


@dataclass(frozen=True)
class Medida:
    """Promedio entre semillas de una regla."""

    regla: str
    litros: float
    dias_de_sed: float
    horas_con_estres: float
    litros_drenados: float


def _paso(
    regla: str, sim: MacetaSimulada, registro: Registro, veces_horario: float
) -> Callable[[], None]:
    c = sim.calibracion
    dosis = sim.evaporacion_dia * (1 + c.lavado)

    def regar(ml: float) -> None:
        sim.bombear(ml / c.caudal_ml_s)

    def horario() -> None:
        if (sim.instante.hour, sim.instante.minute) == (HORA_DEL_HORARIO, 0):
            regar(veces_horario * dosis)

    def humedad() -> None:
        if (sim.instante.hour, sim.instante.minute) == (HORA_DE_HUMEDAD, 0):
            if sim.humedad_aire < HUMEDAD_MINIMA:
                regar(VECES_LA_DOSIS_DIARIA * dosis)

    def tara() -> None:
        ciclo("m", c, sim, sim, registro, sim.instante)

    return {"tara": tara, "horario": horario, "humedad del aire": humedad}[regla]


def _una(
    regla: str, calibracion: Calibracion, semilla: int, dias: int, veces_horario: float
) -> tuple[float, ...]:
    sim = MacetaSimulada(calibracion, semilla, INICIO)
    sed = estres = 0.0
    with Registro(":memory:") as registro:
        paso = _paso(regla, sim, registro, veces_horario)
        for dia in range(dias):
            ks_del_dia = []
            for i in range(PASOS_POR_DIA):
                if dia or i:
                    sim.avanzar()
                paso()
                ks_del_dia.append(sim.coeficiente_estres)
            sed += mean(ks_del_dia) < KS_DE_SED
            estres += sum(k < 1 for k in ks_del_dia) * 24 / PASOS_POR_DIA
    return sim.bombeada / 1000, sed, estres, sim.drenada / 1000


def comparar(
    calibracion: Calibracion = MACETA_DE_EJEMPLO,
    semillas: Sequence[int] = range(1, 11),
    dias: int = 30,
    veces_horario: float = 1.0,
) -> list[Medida]:
    """Mide litros, dias de sed (Ks medio bajo 0.9), horas con Ks < 1 y drenaje.

    veces_horario multiplica la dosis del horario fijo; 1 es el consumo medio
    exacto de la maceta simulada, que en la vida real no se conoce.
    """
    if not semillas:
        raise ErrorDeDatos("Pasa al menos una semilla.")
    if not 1 <= dias <= DIAS_MAXIMOS:
        raise ErrorDeDatos(f"dias debe estar entre 1 y {DIAS_MAXIMOS} y llegó {dias}.")
    if not 0 <= numero("veces_horario", veces_horario) <= 100:
        raise ErrorDeDatos("veces_horario debe estar entre 0 y 100.")
    resultados = []
    for regla in REGLAS:
        corridas = [_una(regla, calibracion, s, dias, veces_horario) for s in semillas]
        resultados.append(Medida(regla, *(mean(x) for x in zip(*corridas))))
    return resultados
