import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from tara.control import calibracion_vigente, ciclo, lecturas_para_decidir
from tara.estimacion import proximo_riego
from tara.modelos import Accion, Calibracion, ErrorDeDatos
from tara.registro import Registro
from tara.simulador import PASO_MINUTOS, Falla, MacetaSimulada, TipoFalla

INICIO = datetime(2026, 1, 5)
MACETA_DE_EJEMPLO = Calibracion(llena=1500, marchita=1200, tope_diario_ml=400, caudal_ml_s=8)
DIAS_MAXIMOS = 365
PASOS_POR_DIA = 24 * 60 // PASO_MINUTOS


@dataclass
class Corrida:
    """Lo que paso paso a paso en una simulacion."""

    fotogramas: list[dict[str, Any]] = field(default_factory=list)
    decisiones: list[dict[str, Any]] = field(default_factory=list)
    correcciones: list[dict[str, Any]] = field(default_factory=list)
    riegos: int = 0
    bombeado_ml: float = 0.0
    drenado_ml: float = 0.0
    proximo_riego: datetime | None = None


def _proximo(
    calibracion: Calibracion, registro: Registro, maceta: str, ahora: datetime
) -> datetime | None:
    riegos = registro.riegos(maceta)
    lecturas = lecturas_para_decidir(registro, maceta, riegos, ahora)
    return proximo_riego(calibracion_vigente(registro, maceta, calibracion), lecturas, riegos, ahora)


def simular(
    calibracion: Calibracion,
    semilla: int,
    dias: int,
    fallas: Sequence[Falla] = (),
    registro: Registro | None = None,
    inicio: datetime = INICIO,
    maceta: str = "simulada",
    crecimiento: float = 0.0,
) -> Corrida:
    """Corre Tara sobre una maceta simulada, una lectura cada 10 minutos."""
    if not 1 <= dias <= DIAS_MAXIMOS:
        raise ErrorDeDatos(f"dias debe estar entre 1 y {DIAS_MAXIMOS} y llegó {dias}.")
    if not 1971 <= inicio.year <= 9000:
        raise ErrorDeDatos(f"El inicio debe estar entre 1971 y 9000 y llegó {inicio.year}.")
    registro = registro or Registro(":memory:")
    previas = registro.lecturas(maceta, inicio)
    if previas or any(r.instante >= inicio for r in registro.riegos(maceta)):
        raise ErrorDeDatos(
            "El registro ya tiene datos de esas fechas: usa otro archivo o un --inicio posterior."
        )
    sim = MacetaSimulada(calibracion, semilla, inicio, fallas, crecimiento_dia=crecimiento)
    corrida = Corrida()
    anterior: tuple[str, str, str | None] | None = None
    for paso in range(dias * PASOS_POR_DIA):
        if paso:
            sim.avanzar()
        minuto = paso * PASO_MINUTOS
        lectura = None
        evento: dict[str, Any]
        if sim.falla(TipoFalla.CORTE_DE_LUZ):
            clave: tuple[str, str, str | None] = ("APAGADO", "sin_luz", None)
            evento = {"motivo": "Corte de luz: Tara está apagada.", "ml": 0, "segundos": 0,
                      "numeros": {}}
        else:
            decision = ciclo(maceta, calibracion, sim, sim, registro, sim.instante)
            lectura = registro.lecturas(maceta, sim.instante)[-1].gramos
            clave = (decision.accion, decision.codigo, decision.alerta)
            evento = {
                "motivo": decision.motivo,
                "ml": decision.ml,
                "segundos": decision.segundos,
                "numeros": {k: round(v, 1) for k, v in decision.numeros.items()},
            }
            if decision.accion is Accion.REGAR:
                corrida.riegos += 1
        if clave != anterior or clave[0] == Accion.REGAR:
            proximo = None
            if clave[0] != "APAGADO":
                proximo = _proximo(calibracion, registro, maceta, sim.instante)
            corrida.decisiones.append(
                {"t": minuto, "accion": clave[0], "codigo": clave[1], "alerta": clave[2], **evento,
                 "proximo_riego": proximo.isoformat(timespec="minutes") if proximo else None}
            )
        anterior = clave
        corrida.fotogramas.append(
            {"t": minuto, "agua": round(sim.agua, 1), "peso": round(sim.peso, 1), "lectura": lectura,
             "luz": round(sim.luz, 3)}
        )
    corrida.correcciones = [
        {"t": int((r.instante - inicio) / timedelta(minutes=1)), "gramos": r.gramos, "estado": r.estado}
        for r in registro.referencias(maceta, calibracion) if r.instante >= inicio
    ]
    corrida.proximo_riego = _proximo(calibracion, registro, maceta, sim.instante)
    corrida.bombeado_ml = sim.bombeada
    corrida.drenado_ml = sim.drenada
    return corrida


ESCENARIOS: dict[str, tuple[str, str, tuple[Falla, ...]]] = {
    "normal": ("Semana normal", "Sin fallas.", ()),
    "manguera_suelta": (
        "Manguera suelta",
        "La bomba funciona, pero el agua no cae en la maceta.",
        (Falla(TipoFalla.MANGUERA_SUELTA, 0),),
    ),
    "sensor_cero": (
        "Sensor en cero",
        "Desde el tercer día la balanza marca 0 g.",
        (Falla(TipoFalla.SENSOR_CERO, 48 * 60),),
    ),
    "sensor_pegado": (
        "Sensor pegado",
        "Desde el tercer día la balanza repite el mismo peso.",
        (Falla(TipoFalla.SENSOR_PEGADO, 48 * 60),),
    ),
    "viaje": (
        "Me voy 7 días",
        "Nadie toca la maceta; el tercer día se va la luz 6 horas.",
        (Falla(TipoFalla.CORTE_DE_LUZ, 58 * 60, 64 * 60),),
    ),
    "deriva": (
        "La balanza se corre",
        "La balanza marca 3 g de más cada día. Cada vez que la maceta drena, Tara la usa de pesa y se corrige.",
        (Falla(TipoFalla.DERIVA, 0, gramos_por_dia=3),),
    ),
    "crecimiento": (
        "La planta crece",
        "La planta pesa 2 g más cada día. Tara lo descuenta cuando la maceta drena.",
        (),
    ),
}

DIAS_DE_ESCENARIO = {"deriva": 35, "crecimiento": 35}
CRECIMIENTO = {"crecimiento": 2.0}


def grabar(
    destino: Path, semilla: int = 7, dias: int = 7, solo: Sequence[str] = tuple(ESCENARIOS)
) -> list[Path]:
    """Escribe una corrida por escenario y el indice. Formato en docs/corridas.md.

    dias vale para los escenarios que no fijan su propia duracion.
    """
    destino.mkdir(parents=True, exist_ok=True)
    rutas: list[Path] = []
    indice = []
    c = MACETA_DE_EJEMPLO
    for nombre in solo:
        titulo, descripcion, fallas = ESCENARIOS[nombre]
        duracion = DIAS_DE_ESCENARIO.get(nombre, dias)
        crecimiento = CRECIMIENTO.get(nombre, 0.0)
        corrida = simular(c, semilla, duracion, fallas, crecimiento=crecimiento)
        datos = {
            "version": 2,
            "id": nombre,
            "titulo": titulo,
            "descripcion": descripcion,
            "semilla": semilla,
            "inicio": INICIO.isoformat(timespec="minutes"),
            "paso_minutos": PASO_MINUTOS,
            "calibracion": {
                "llena": c.llena, "marchita": c.marchita, "p": c.p, "lavado": c.lavado,
                "tope_diario_ml": c.tope_diario_ml, "caudal_ml_s": c.caudal_ml_s,
            },
            "agua_de_riego": c.disponible - c.p * c.disponible,
            "crecimiento_dia": crecimiento,
            "fallas": [
                {"tipo": f.tipo, "desde_min": f.desde_min,
                 "hasta_min": min(f.hasta_min, duracion * 24 * 60)}
                for f in fallas
            ],
            "resumen": {
                "riegos": corrida.riegos,
                "bombeado_ml": round(corrida.bombeado_ml, 1),
                "drenado_ml": round(corrida.drenado_ml, 1),
            },
            "fotogramas": corrida.fotogramas,
            "decisiones": corrida.decisiones,
            "correcciones": corrida.correcciones,
        }
        ruta = destino / f"{nombre}.json"
        ruta.write_text(
            json.dumps(datos, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
            encoding="utf-8",
        )
        rutas.append(ruta)
        indice.append({"id": nombre, "titulo": titulo, "archivo": ruta.name})
    ruta = destino / "indice.json"
    ruta.write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8")
    return [*rutas, ruta]
