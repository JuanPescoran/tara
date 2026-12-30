import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from datetime import datetime
from enum import StrEnum

PESO_MAXIMO_G = 200_000.0
DISPONIBLE_MINIMO_G = 20.0


class ErrorDeDatos(ValueError):
    """Dato de entrada que no se puede usar; el mensaje dice cual y como corregirlo."""


def numero(nombre: str, valor: object) -> float:
    """Devuelve el valor como float finito o lanza ErrorDeDatos."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErrorDeDatos(f"{nombre} debe ser un número y llegó {valor!r}.")
    if not math.isfinite(valor):
        raise ErrorDeDatos(f"{nombre} debe ser un número finito y llegó {valor}.")
    return float(valor)


@dataclass(frozen=True)
class Calibracion:
    """Datos medidos de una maceta. Pesos en gramos, agua en mL, caudal en mL/s."""

    llena: float
    marchita: float
    tope_diario_ml: float
    caudal_ml_s: float
    p: float = 0.5
    lavado: float = 0.1

    def __post_init__(self) -> None:
        for campo in fields(self):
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
        if self.tope_diario_ml <= 0:
            raise ErrorDeDatos("tope_diario_ml debe ser mayor que 0.")
        if self.caudal_ml_s <= 0:
            raise ErrorDeDatos("caudal_ml_s debe ser mayor que 0: mide cuánto bombea en 10 s.")

    @property
    def disponible(self) -> float:
        """Agua entre maceta llena y limite seco."""
        return self.llena - self.marchita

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
        faltan = sorted({"llena", "marchita", "tope_diario_ml", "caudal_ml_s"} - set(datos))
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


class Accion(StrEnum):
    REGAR = "REGAR"
    ESPERAR = "ESPERAR"
    NO_SE = "NO_SE"


FALLA_DE_AGUA = "FALLA_DE_AGUA"
RIEGO_DUDOSO = "RIEGO_DUDOSO"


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
