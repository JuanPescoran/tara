import math
from datetime import datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tara import fao56
from tara.modelos import Calibracion
from tara.simulador import Falla, MacetaSimulada, TipoFalla

INICIO = datetime(2026, 1, 5)
MACETA = Calibracion(1500, 1200, tope_diario_ml=400, caudal_ml_s=8)


@settings(deadline=None)
@given(
    st.integers(0, 10**6),
    st.lists(st.tuples(st.integers(1, 2000), st.floats(0, 100)), max_size=30),
    st.floats(0, 1000),
)
def test_propiedad_el_agua_se_conserva(semilla, pasos, evaporacion):
    sim = MacetaSimulada(MACETA, semilla, INICIO, evaporacion_dia=evaporacion)
    for minutos, segundos in pasos:
        sim.bombear(segundos)
        sim.avanzar(minutos)
        assert sim.agua >= 0
    queda = sim.agua + sim.evaporada + sim.drenada
    assert math.isclose(sim.inicial + sim.entrada, queda, abs_tol=1e-6)


def test_la_semilla_fija_la_corrida():
    def correr(semilla):
        sim = MacetaSimulada(MACETA, semilla, INICIO)
        pesos = []
        for _ in range(200):
            sim.avanzar()
            pesos.append(sim.leer())
        return pesos

    assert correr(3) == correr(3) != correr(4)


def test_de_noche_evapora_menos_y_con_poca_agua_tambien():
    def evaporado(hora, fraccion):
        sim = MacetaSimulada(MACETA, 1, INICIO.replace(hour=hora), fraccion_inicial=fraccion)
        sim.avanzar(60)
        return sim.evaporada

    assert evaporado(2, 1) < evaporado(13, 1)
    assert evaporado(13, 0.1) < evaporado(13, 1)


@pytest.mark.parametrize("tipo", [TipoFalla.DEPOSITO_VACIO, TipoFalla.MANGUERA_SUELTA])
def test_sin_agua_en_la_maceta(tipo):
    sim = MacetaSimulada(MACETA, 1, INICIO, [Falla(tipo, 0)])
    sim.bombear(10)
    assert (sim.entrada, sim.bombeada) == (0, 80)


def test_el_estres_coincide_con_fao56():
    """Sin riego, a 6 g/dia sobre 160 g, el dia 10 queda a menos de 2 mm del ejemplo 37."""
    maceta = Calibracion(1160, 1000, tope_diario_ml=100, caudal_ml_s=1, p=0.4)
    sim = MacetaSimulada(maceta, 1, INICIO, evaporacion_dia=6, fraccion_inicial=(160 - 55) / 160)
    sim._clima = lambda: type("Fijo", (), {"uniform": lambda *a: 1.0})()
    for _ in range(10 * 144):
        sim.avanzar()
    ultimo = fao56.sin_riego(160, 0.4, 55, 6, 10)[-1]
    assert 160 - sim.agua == pytest.approx(ultimo.agotamiento_final, abs=2)
