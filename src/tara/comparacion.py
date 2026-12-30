"""Tara contra otras reglas, sobre la misma maceta y las mismas semillas."""

from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from statistics import mean
from typing import Any

from tara.control import ciclo
from tara.corridas import DIAS_MAXIMOS, INICIO, MACETA_DE_EJEMPLO, PASOS_POR_DIA
from tara.modelos import Calibracion, ErrorDeDatos, numero
from tara.registro import Registro
from tara.simulador import Falla, MacetaSimulada, TipoFalla

HORA_DEL_HORARIO = 7
HORA_DE_HUMEDAD = 12
HUMEDAD_MINIMA = 50.0
VECES_LA_DOSIS_DIARIA = 1.5
KS_DE_SED = 0.9
REGLAS = {
    "tara": "Tara",
    "sin_ayudas": "Tara, primera versión",
    "horario": "Horario perfecto",
    "horario_corto": "Horario 30 % corto",
    "horario_largo": "Horario 30 % largo",
    "humedad": "Humedad del aire",
}
VECES_DEL_HORARIO = {"horario": 1.0, "horario_corto": 0.7, "horario_largo": 1.3}
CASOS = {
    "normal": ("Todo bien", 0.0, 0.0),
    "deriva": ("La balanza se corre 3 g al día", 3.0, 0.0),
    "crecimiento": ("La planta crece 2 g al día", 0.0, 2.0),
}


@dataclass(frozen=True)
class Medida:
    """Promedio entre semillas de una regla."""

    regla: str
    litros: float
    dias_de_sed: float
    horas_con_estres: float
    litros_drenados: float


def _paso(regla: str, sim: MacetaSimulada, registro: Registro) -> Callable[[], None]:
    c = sim.calibracion
    dosis = sim.evaporacion_dia * (1 + c.lavado)

    def a_la_hora(hora: int, ml: float) -> None:
        if (sim.instante.hour, sim.instante.minute) == (hora, 0):
            sim.bombear(ml / c.caudal_ml_s)

    if regla in VECES_DEL_HORARIO:
        return lambda: a_la_hora(HORA_DEL_HORARIO, VECES_DEL_HORARIO[regla] * dosis)
    if regla == "humedad":
        return lambda: a_la_hora(
            HORA_DE_HUMEDAD, VECES_LA_DOSIS_DIARIA * dosis if sim.humedad_aire < HUMEDAD_MINIMA else 0
        )

    def tara() -> None:
        ciclo("m", c, sim, sim, registro, sim.instante, ayudas=regla == "tara")

    return tara


def _una(pedido: tuple[str, Calibracion, int, int, float, float]) -> tuple[float, ...]:
    regla, calibracion, semilla, dias, deriva, crecimiento = pedido
    fallas = [Falla(TipoFalla.DERIVA, 0, gramos_por_dia=deriva)] if deriva else []
    sim = MacetaSimulada(calibracion, semilla, INICIO, fallas, crecimiento_dia=crecimiento)
    sed = estres = 0.0
    with Registro(":memory:") as registro:
        paso = _paso(regla, sim, registro)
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
    deriva: float = 0.0,
    crecimiento: float = 0.0,
    reglas: Sequence[str] = tuple(REGLAS),
) -> list[Medida]:
    """Mide litros, dias de sed (Ks medio bajo 0.9), horas con Ks < 1 y drenaje.

    El horario perfecto usa el consumo medio exacto de la maceta simulada, que en la vida real no se
    conoce. deriva y crecimiento van en gramos por dia. Usa todos los nucleos del equipo.
    """
    if not semillas:
        raise ErrorDeDatos("Pasa al menos una semilla.")
    if not 1 <= dias <= DIAS_MAXIMOS:
        raise ErrorDeDatos(f"dias debe estar entre 1 y {DIAS_MAXIMOS} y llegó {dias}.")
    if numero("crecimiento", crecimiento) < 0:
        raise ErrorDeDatos("crecimiento no puede ser negativo.")
    pedidos = [
        (regla, calibracion, s, dias, numero("deriva", deriva), crecimiento)
        for regla in reglas for s in semillas
    ]
    with ProcessPoolExecutor() as nucleos:
        corridas = list(nucleos.map(_una, pedidos))
    n = len(semillas)
    return [
        Medida(regla, *(mean(x) for x in zip(*corridas[i * n : (i + 1) * n])))
        for i, regla in enumerate(reglas)
    ]


def publicada(dias: int = 90, semillas: int = 10) -> dict[str, Any]:
    """Las cifras de web/comparacion.json. A las reglas sin balanza les da igual el caso."""
    quienes = range(1, semillas + 1)
    sin_balanza = comparar(MACETA_DE_EJEMPLO, quienes, dias, reglas=tuple(REGLAS)[2:])
    casos = []
    for caso, (titulo, deriva, crecimiento) in CASOS.items():
        con_balanza = comparar(
            MACETA_DE_EJEMPLO, quienes, dias, deriva, crecimiento, tuple(REGLAS)[:2]
        )
        filas = [
            {"nombre": REGLAS[m.regla], **{k: v if k == "regla" else round(v, 2) for k, v in asdict(m).items()}}
            for m in [*con_balanza, *sin_balanza]
        ]
        casos.append({"id": caso, "titulo": titulo, "filas": filas})
    return {"dias": dias, "semillas": semillas, "casos": casos}


def tabla(datos: dict[str, Any]) -> str:
    """Las cifras publicadas en tablas Markdown, una por caso."""
    partes = []
    for caso in datos["casos"]:
        lineas = [
            f"**{caso['titulo']}**", "",
            "| Regla | Litros | Días de sed | Horas con estrés | Litros drenados |", "|---|---|---|---|---|",
        ]
        lineas += [
            f"| {f['nombre']} | {f['litros']:.2f} | {f['dias_de_sed']:.1f} | {f['horas_con_estres']:.1f} "
            f"| {f['litros_drenados']:.2f} |"
            for f in caso["filas"]
        ]
        partes.append("\n".join(lineas) + "\n")
    return "\n".join(partes)
