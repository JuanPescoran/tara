"""Balance de agua en la zona de raices segun FAO-56 (capitulo 8)."""

from dataclasses import dataclass

from tara.modelos import ErrorDeDatos, numero


@dataclass(frozen=True)
class Dia:
    """Un dia del balance. Todo en mm, salvo ks."""

    agotamiento_inicial: float
    ks: float
    etc: float
    agotamiento_final: float
    percolacion: float


def taw(capacidad_campo: float, marchitez: float, raiz_m: float) -> float:
    """Agua total disponible en mm (ecuacion 82)."""
    cc = numero("capacidad_campo", capacidad_campo)
    pm = numero("marchitez", marchitez)
    if not 0 <= pm < cc <= 1:
        raise ErrorDeDatos("Debe cumplirse 0 <= marchitez < capacidad_campo <= 1 (m3/m3).")
    if numero("raiz_m", raiz_m) <= 0:
        raise ErrorDeDatos("raiz_m debe ser mayor que 0.")
    return 1000 * (cc - pm) * raiz_m


def ks(agotamiento: float, total: float, p: float) -> float:
    """Coeficiente de estres hidrico, de 1 (sin estres) a 0 (ecuacion 84)."""
    dr = numero("agotamiento", agotamiento)
    total = numero("total", total)
    p = numero("p", p)
    if total <= 0 or not 0 <= p < 1:
        raise ErrorDeDatos("total debe ser mayor que 0 y p estar entre 0 y menos de 1.")
    if not 0 <= dr <= total:
        raise ErrorDeDatos(f"agotamiento debe estar entre 0 y {total:g} y llegó {dr:g}.")
    return min(1.0, (total - dr) / ((1 - p) * total))


def balance_diario(
    agotamiento: float,
    etc: float,
    total: float,
    p: float,
    riego: float = 0.0,
    lluvia: float = 0.0,
) -> Dia:
    """Avanza un dia: ecuaciones 85, 86 y 88, sin escorrentia ni ascenso capilar."""
    for nombre, valor in (("etc", etc), ("riego", riego), ("lluvia", lluvia)):
        if numero(nombre, valor) < 0:
            raise ErrorDeDatos(f"{nombre} no puede ser negativo.")
    coeficiente = ks(agotamiento, total, p)
    real = min(coeficiente * etc, total - agotamiento)
    percolacion = max(0.0, riego + lluvia - real - agotamiento)
    final = min(total, max(0.0, agotamiento - riego - lluvia + real + percolacion))
    return Dia(agotamiento, coeficiente, real, final, percolacion)


def sin_riego(total: float, p: float, inicial: float, etc: float, dias: int) -> list[Dia]:
    """Serie de dias sin riego ni lluvia, como el ejemplo 37."""
    serie: list[Dia] = []
    for _ in range(dias):
        serie.append(balance_diario(inicial, etc, total, p))
        inicial = serie[-1].agotamiento_final
    return serie
