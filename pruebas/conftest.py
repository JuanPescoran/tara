from datetime import datetime, timedelta

import pytest

from tara.modelos import Calibracion, Lectura

AHORA = datetime(2026, 3, 1, 12, 0)


def serie(gramos, ahora=AHORA, cada=10):
    n = len(gramos)
    return [Lectura(ahora - timedelta(minutes=cada * (n - 1 - i)), g) for i, g in enumerate(gramos)]


@pytest.fixture
def maceta():
    return Calibracion(llena=1500, marchita=1200, tope_diario_ml=400, caudal_ml_s=8)
