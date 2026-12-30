from typing import Protocol


class Balanza(Protocol):
    def leer(self) -> float:
        """Peso actual de la maceta en gramos."""
        ...


class Bomba(Protocol):
    def bombear(self, segundos: float) -> None:
        """Bombea durante esos segundos y vuelve cuando la bomba se detuvo."""
        ...
