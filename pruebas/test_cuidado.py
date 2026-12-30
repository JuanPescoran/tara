from datetime import timedelta

import pytest
from placa_simulada import PlacaSimulada

from tara.cli import principal
from tara.corridas import INICIO, MACETA_DE_EJEMPLO
from tara.cuidado import cuidar
from tara.modelos import ErrorDeDatos, Estado
from tara.registro import Registro
from tara.serie import Placa
from tara.simulador import MacetaSimulada


def test_cuida_varios_dias_y_sigue_si_la_placa_falla_un_rato():
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO)
    placa = PlacaSimulada(sim.leer, lambda ms: sim.bombear(ms / 1000))
    dichas = []

    def dormir(segundos):
        sim.avanzar(segundos / 60)
        horas = (sim.instante - INICIO) / timedelta(hours=1)
        placa.responde_hx711 = not 30 <= horas < 31

    with Registro(":memory:") as registro:
        cuidar("albahaca", MACETA_DE_EJEMPLO, Placa(placa), registro, 10, 5 * 144,
               lambda: sim.instante, dormir, dichas.append)
        riegos = registro.riegos("albahaca")
    assert sum("Error: La placa no dio el peso" in d for d in dichas) == 6
    assert len(riegos) >= 1 and {r.estado for r in riegos} == {Estado.COMPROBADO}
    assert any("REGAR" in d for d in dichas)


def test_si_la_bomba_no_contesta_queda_dudoso_y_no_se_repite():
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO, fraccion_inicial=0.45)
    placa = PlacaSimulada(sim.leer, lambda ms: sim.bombear(ms / 1000))
    leer = placa.readline
    placa.readline = lambda: b"" if placa.encendidas else leer()
    with Registro(":memory:") as registro:
        cuidar("m", MACETA_DE_EJEMPLO, Placa(placa), registro, 10, 4, lambda: sim.instante,
               lambda s: sim.avanzar(s / 60), lambda _: None)
        placa.readline = leer
        dichas = []
        cuidar("m", MACETA_DE_EJEMPLO, Placa(placa), registro, 10, 20, lambda: sim.instante,
               lambda s: sim.avanzar(s / 60), dichas.append)
        assert [r.estado for r in registro.riegos("m")] == [Estado.DUDOSO]
    assert placa.encendidas == 1 and "RIEGO_DUDOSO" in dichas[-1]


def test_cada_cuanto_tiene_limites():
    with pytest.raises(ErrorDeDatos, match="entre 1 y 30"):
        cuidar("m", MACETA_DE_EJEMPLO, None, None, 45)


def test_sin_placa_se_dice_que_falta(tmp_path, capsys):
    ruta = tmp_path / "maceta.json"
    ruta.write_text(
        '{"llena": 1500, "marchita": 1200, "tope_diario_ml": 400, "caudal_ml_s": 8, "calibrada_el": "2026-12-30"}',
        encoding="utf-8",
    )
    orden = ["cuidar", "m", "--puerto", "no-hay", "--calibracion", str(ruta), "--registro", str(tmp_path / "t.db")]
    assert principal(orden) == 2
    assert "pyserial" in capsys.readouterr().err
