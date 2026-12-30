"""Maceta simulada con semilla. No lee el reloj: el tiempo avanza al pedirlo."""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from tara import fao56
from tara.modelos import Calibracion, ErrorDeDatos, numero

PASO_MINUTOS = 10
FRACCION_EVAPORADA_AL_DIA = 0.2
VIDA_MEDIA_DRENAJE_MIN = 5.0


class TipoFalla(StrEnum):
    DEPOSITO_VACIO = "deposito_vacio"
    MANGUERA_SUELTA = "manguera_suelta"
    SENSOR_PEGADO = "sensor_pegado"
    SENSOR_CERO = "sensor_cero"
    CORTE_DE_LUZ = "corte_de_luz"
    MACETA_LEVANTADA = "maceta_levantada"
    DERIVA = "deriva"


@dataclass(frozen=True)
class Falla:
    """Falla activa desde un minuto de la corrida (incluido) hasta otro (excluido)."""

    tipo: TipoFalla
    desde_min: float
    hasta_min: float = math.inf
    gramos_por_dia: float = 3.0

    def __post_init__(self) -> None:
        numero("gramos_por_dia", self.gramos_por_dia)


class MacetaSimulada:
    """Balanza y bomba de una maceta simulada.

    El agua es la que hay sobre el peso marchito. Siempre se cumple
    inicial + entrada = agua + evaporada + drenada.
    """

    def __init__(
        self,
        calibracion: Calibracion,
        semilla: int,
        inicio: datetime,
        fallas: Sequence[Falla] = (),
        evaporacion_dia: float | None = None,
        ruido_g: float = 1.0,
        fraccion_inicial: float = 0.8,
        crecimiento_dia: float = 0.0,
    ) -> None:
        self.calibracion = calibracion
        self.semilla = semilla
        self.inicio = inicio
        self.instante = inicio
        self.fallas = tuple(fallas)
        self.evaporacion_dia = (
            FRACCION_EVAPORADA_AL_DIA * calibracion.disponible
            if evaporacion_dia is None
            else numero("evaporacion_dia", evaporacion_dia)
        )
        self.ruido_g = numero("ruido_g", ruido_g)
        self.crecimiento_dia = numero("crecimiento_dia", crecimiento_dia)
        if min(self.evaporacion_dia, self.ruido_g, self.crecimiento_dia) < 0:
            raise ErrorDeDatos("evaporacion_dia, ruido_g y crecimiento_dia no pueden ser negativos.")
        if not 0 <= numero("fraccion_inicial", fraccion_inicial) <= 1:
            raise ErrorDeDatos("fraccion_inicial debe estar entre 0 y 1.")
        self.inicial = self.agua = fraccion_inicial * calibracion.disponible
        self.entrada = self.evaporada = self.drenada = self.bombeada = 0.0
        self._ruido = random.Random(f"ruido-{semilla}")
        self._ultima = calibracion.marchita + self.agua

    def falla(self, tipo: TipoFalla) -> bool:
        """Indica si esa falla esta activa ahora."""
        minuto = (self.instante - self.inicio).total_seconds() / 60
        return any(f.tipo is tipo and f.desde_min <= minuto < f.hasta_min for f in self.fallas)

    def _desvio(self) -> float:
        minuto = (self.instante - self.inicio).total_seconds() / 60
        return sum(
            f.gramos_por_dia * (minuto - f.desde_min) / 1440
            for f in self.fallas
            if f.tipo is TipoFalla.DERIVA and f.desde_min <= minuto < f.hasta_min
        )

    def _clima(self) -> random.Random:
        return random.Random(f"clima-{self.semilla}-{(self.instante - self.inicio).days}")

    @property
    def _hora(self) -> float:
        return self.instante.hour + self.instante.minute / 60

    @property
    def luz(self) -> float:
        """Luz de 0 (noche) a 1 (mediodia)."""
        return max(0.0, math.sin(math.pi * (self._hora - 6) / 12))

    @property
    def humedad_aire(self) -> float:
        """Humedad relativa del aire en %, mas baja de dia y en dias que secan mas."""
        clima = self._clima()
        factor = clima.uniform(0.6, 1.4)
        base = 60 - 40 * (factor - 1) + clima.gauss(0, 8)
        return min(100.0, max(10.0, base - 20 * math.sin(2 * math.pi * (self._hora - 8) / 24)))

    @property
    def coeficiente_estres(self) -> float:
        """Ks de FAO-56 usando el p de la calibracion."""
        total = self.calibracion.disponible
        return fao56.ks(min(total, max(0.0, total - self.agua)), total, self.calibracion.p)

    @property
    def peso(self) -> float:
        """Peso real, sin ruido ni fallas. Lo que crece la planta tambien pesa."""
        dias = (self.instante - self.inicio) / timedelta(days=1)
        return self.calibracion.marchita + self.agua + self.crecimiento_dia * dias

    def avanzar(self, minutos: float = PASO_MINUTOS) -> None:
        """Evapora y drena durante esos minutos."""
        factor = self._clima().uniform(0.6, 1.4)
        ciclo = 1 + 0.8 * math.sin(2 * math.pi * (self._hora - 8) / 24)
        ritmo = self.evaporacion_dia * factor * ciclo * self.coeficiente_estres / 1440
        evapora = min(self.agua, ritmo * minutos)
        self.agua -= evapora
        self.evaporada += evapora
        exceso = max(0.0, self.agua - self.calibracion.disponible)
        drena = exceso * (1 - 0.5 ** (minutos / VIDA_MEDIA_DRENAJE_MIN))
        self.agua -= drena
        self.drenada += drena
        self.instante += timedelta(minutes=minutos)

    def leer(self) -> float:
        if self.falla(TipoFalla.SENSOR_CERO):
            return 0.0
        if self.falla(TipoFalla.SENSOR_PEGADO):
            return self._ultima
        if self.falla(TipoFalla.MACETA_LEVANTADA):
            return round(abs(self._ruido.gauss(0, self.ruido_g)), 1)
        self._ultima = round(self.peso + self._desvio() + self._ruido.gauss(0, self.ruido_g), 1)
        return self._ultima

    def bombear(self, segundos: float) -> None:
        if numero("segundos", segundos) < 0:
            raise ErrorDeDatos("segundos no puede ser negativo.")
        ml = segundos * self.calibracion.caudal_ml_s
        self.bombeada += ml
        if not (self.falla(TipoFalla.DEPOSITO_VACIO) or self.falla(TipoFalla.MANGUERA_SUELTA)):
            self.agua += ml
            self.entrada += ml
