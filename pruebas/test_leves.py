import pytest

from tara.corridas import ESCENARIOS, MACETA_DE_EJEMPLO, simular


@pytest.mark.parametrize("nombre", ["sensor_pegado", "sensor_cero"])
def test_sin_fecha_de_proximo_riego_cuando_no_sabe(nombre):
    corrida = simular(MACETA_DE_EJEMPLO, 7, 7, ESCENARIOS[nombre][2])
    assert all(d["proximo_riego"] is None for d in corrida.decisiones if d["accion"] == "NO_SE")
