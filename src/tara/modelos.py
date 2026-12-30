import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from enum import StrEnum

PESO_MAXIMO_G = 200_000.0
DISPONIBLE_MINIMO_G = 20.0
TOPE_MAXIMO_ML = 1_000_000.0
CAUDAL_MINIMO_ML_S = 0.01
CAUDAL_MAXIMO_ML_S = 500.0
DOSIS_MINIMA_ML = 10.0
FRACCION_DE_DOSIS_MINIMA = 0.05
BOMBEO_MAXIMO_S = 1800.0


class ErrorDeDatos(ValueError):
    """Dato de entrada que no se puede usar; el mensaje dice cual y como corregirlo."""


def numero(nombre: str, valor: object) -> float:
    """Devuelve el valor como float finito o lanza ErrorDeDatos."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErrorDeDatos(f"{nombre} debe ser un número y llegó {valor!r}.")
    try:
        real = float(valor)
    except OverflowError as error:
        raise ErrorDeDatos(f"{nombre} es demasiado grande: revisa la unidad.") from error
    if not math.isfinite(real):
        raise ErrorDeDatos(f"{nombre} debe ser un número finito y llegó {real}.")
    return real


@dataclass(frozen=True)
class Calibracion:
    """Datos medidos de una maceta. Pesos en gramos, agua en mL, caudal en mL/s."""

    llena: float
    marchita: float
    tope_diario_ml: float
    caudal_ml_s: float
    p: float = 0.5
    lavado: float = 0.1
    calibrada_el: date | None = None

    def __post_init__(self) -> None:
        if isinstance(self.calibrada_el, str):
            try:
                object.__setattr__(self, "calibrada_el", date.fromisoformat(self.calibrada_el))
            except ValueError:
                raise ErrorDeDatos(
                    f"calibrada_el debe ser una fecha como 2026-01-05 y llegó {self.calibrada_el!r}."
                ) from None
        if self.calibrada_el is not None and type(self.calibrada_el) is not date:
            raise ErrorDeDatos("calibrada_el debe ser una fecha, como 2026-01-05.")
        for campo in fields(self):
            if campo.name == "calibrada_el":
                continue
            object.__setattr__(self, campo.name, numero(campo.name, getattr(self, campo.name)))
        if self.marchita <= 0:
            raise ErrorDeDatos("marchita debe ser mayor que 0 g: pesa la maceta con su tierra.")
        if self.llena > PESO_MAXIMO_G:
            raise ErrorDeDatos(f"llena no puede pasar de {PESO_MAXIMO_G:.0f} g: revisa la unidad.")
        if self.llena - self.marchita < DISPONIBLE_MINIMO_G:
            raise ErrorDeDatos(
                f"llena ({self.llena:g} g) debe superar a marchita ({self.marchita:g} g) "
                f"en al menos {DISPONIBLE_MINIMO_G:g} g: vuelve a pesar."
            )
        if not 0.1 <= self.p <= 0.9:
            raise ErrorDeDatos(f"p debe estar entre 0.1 y 0.9 y llegó {self.p:g}.")
        if not 0 <= self.lavado <= 0.3:
            raise ErrorDeDatos(f"lavado debe estar entre 0 y 0.3 y llegó {self.lavado:g}.")
        if not self.dosis_minima <= self.tope_diario_ml <= TOPE_MAXIMO_ML:
            raise ErrorDeDatos(
                f"tope_diario_ml debe estar entre {self.dosis_minima:g} (la menor dosis que se "
                f"puede comprobar en esta maceta) y {TOPE_MAXIMO_ML:.0f}."
            )
        if not CAUDAL_MINIMO_ML_S <= self.caudal_ml_s <= CAUDAL_MAXIMO_ML_S:
            raise ErrorDeDatos(
                f"caudal_ml_s debe estar entre {CAUDAL_MINIMO_ML_S:g} y {CAUDAL_MAXIMO_ML_S:g}: "
                "mide cuántos mL bombea en 10 s y divide entre 10."
            )
        mayor = min(
            self.tope_diario_ml,
            (self.llena - self.peso_minimo_posible) * (1 + self.lavado),
        )
        if mayor > self.caudal_ml_s * BOMBEO_MAXIMO_S + 1e-6:
            raise ErrorDeDatos(
                f"caudal_ml_s {self.caudal_ml_s:g} tardaría más de 30 minutos en dar la mayor dosis "
                f"de esta maceta ({mayor:.0f} mL): usa una bomba de al menos "
                f"{mayor / BOMBEO_MAXIMO_S:.3f} mL/s o baja tope_diario_ml."
            )

    @property
    def disponible(self) -> float:
        """Agua entre maceta llena y limite seco."""
        return self.llena - self.marchita

    @property
    def dosis_minima(self) -> float:
        """Menor riego que la balanza puede distinguir del ruido y la evaporacion."""
        return max(DOSIS_MINIMA_ML, FRACCION_DE_DOSIS_MINIMA * self.disponible)

    @property
    def peso_minimo_posible(self) -> float:
        """Por debajo de este peso la lectura no puede ser de la maceta apoyada."""
        return max(self.marchita - 0.5 * self.disponible, 0.5 * self.marchita)

    @property
    def peso_maximo_posible(self) -> float:
        """Por encima de este peso la lectura no puede ser de la maceta sola."""
        return self.llena + 0.5 * self.disponible

    def posible(self, gramos: float) -> bool:
        """Indica si el peso puede ser de esta maceta."""
        return self.peso_minimo_posible <= gramos <= self.peso_maximo_posible

    @classmethod
    def desde_dict(cls, datos: Mapping[str, object]) -> "Calibracion":
        """Construye la calibracion desde un objeto JSON y nombra lo que falta o sobra."""
        if not isinstance(datos, Mapping):
            raise ErrorDeDatos("La calibración debe ser un objeto JSON con llena, marchita, etc.")
        conocidos = {c.name for c in fields(cls)}
        sobran = sorted(set(datos) - conocidos)
        obligatorios = {"llena", "marchita", "tope_diario_ml", "caudal_ml_s", "calibrada_el"}
        faltan = sorted(obligatorios - {k for k, v in datos.items() if v is not None})
        if sobran:
            raise ErrorDeDatos(f"La calibración tiene datos que no conozco: {', '.join(sobran)}.")
        if faltan:
            raise ErrorDeDatos(f"A la calibración le faltan: {', '.join(faltan)}.")
        return cls(**datos)  # type: ignore[arg-type]


def leer_calibracion(texto: str) -> Calibracion:
    """Lee una calibracion escrita en JSON."""
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ErrorDeDatos(f"La calibración no es JSON válido (línea {error.lineno}).") from error
    except (ValueError, RecursionError) as error:
        raise ErrorDeDatos(
            "La calibración no es un JSON que pueda leer: tiene un número o un anidado enorme."
        ) from error
    return Calibracion.desde_dict(datos)


@dataclass(frozen=True)
class Lectura:
    """Peso en gramos medido en un instante."""

    instante: datetime
    gramos: float


class Estado(StrEnum):
    INTENCION = "intencion"
    HECHO = "hecho"
    COMPROBADO = "comprobado"
    FALLA = "falla"
    DUDOSO = "dudoso"
    CONFIRMADO = "confirmado"


@dataclass(frozen=True)
class Riego:
    """Riego pedido a la bomba y en que quedo."""

    instante: datetime
    ml: float
    estado: Estado = Estado.COMPROBADO
    peso_antes: float | None = None
    pico: float | None = None

    def __post_init__(self) -> None:
        try:
            object.__setattr__(self, "estado", Estado(self.estado))
        except ValueError:
            raise ErrorDeDatos(
                f"El estado de un riego no puede ser {self.estado!r}: usa {', '.join(Estado)}."
            ) from None


class EstadoDeReferencia(StrEnum):
    APLICADA = "aplicada"
    RARA = "rara"
    DESHECHA = "deshecha"


@dataclass(frozen=True)
class Referencia:
    """Gramos de mas o de menos que marco la maceta recien drenada, y que se hizo con ellos."""

    instante: datetime
    gramos: float
    estado: EstadoDeReferencia


class Accion(StrEnum):
    REGAR = "REGAR"
    ESPERAR = "ESPERAR"
    NO_SE = "NO_SE"


FALLA_DE_AGUA = "FALLA_DE_AGUA"
RIEGO_DUDOSO = "RIEGO_DUDOSO"
REVISAR_BALANZA = "REVISAR_BALANZA"
RECALIBRAR = "RECALIBRAR"


@dataclass(frozen=True)
class Decision:
    """Resultado de decidir: accion, motivo en una frase y numeros usados."""

    accion: Accion
    codigo: str
    motivo: str
    numeros: dict[str, float] = field(default_factory=dict)
    ml: float = 0.0
    segundos: float = 0.0
    alerta: str | None = None
