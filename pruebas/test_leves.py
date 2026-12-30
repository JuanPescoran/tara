from datetime import timedelta

from conftest import AHORA, serie
import pytest

from tara.cli import principal
from tara.control import ciclo
from tara.corridas import ESCENARIOS, INICIO, MACETA_DE_EJEMPLO, simular
from tara.decision import decidir
from tara.modelos import ErrorDeDatos, Lectura, leer_calibracion
from tara.registro import Registro
from tara.simulador import MacetaSimulada


@pytest.mark.parametrize("nombre", ["sensor_pegado", "sensor_cero"])
def test_sin_fecha_de_proximo_riego_cuando_no_sabe(nombre):
    corrida = simular(MACETA_DE_EJEMPLO, 7, 7, ESCENARIOS[nombre][2])
    assert all(d["proximo_riego"] is None for d in corrida.decisiones if d["accion"] == "NO_SE")


@pytest.mark.parametrize(
    "texto",
    ["[" * 100_000 + "]" * 100_000, '{"llena": ' + "1" * 5000 + "}"],
    ids=["muy_anidado", "entero_enorme"],
)
def test_un_json_extremo_da_un_error_en_espanol(texto):
    with pytest.raises(ErrorDeDatos, match="JSON"):
        leer_calibracion(texto)


def test_una_balanza_con_un_numero_enorme_se_dice():
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO)
    sim.leer = lambda: 10**400
    with Registro(":memory:") as registro, pytest.raises(ErrorDeDatos, match="balanza"):
        ciclo("m", MACETA_DE_EJEMPLO, sim, sim, registro, INICIO)


def test_veces_horario_absurdo_se_rechaza(capsys):
    assert principal(["comparar", "--veces-horario", "1e308", "--dias", "1"]) == 2
    assert "veces_horario" in capsys.readouterr().err


def test_pegado_solo_si_se_observo_sin_huecos(maceta):
    viejo = Lectura(AHORA - timedelta(days=3), 1400)
    d = decidir(maceta, [viejo, *serie([1400, 1400, 1400])], [], AHORA)
    assert d.codigo == "humedad_suficiente"


def test_dos_pesos_en_el_mismo_instante_no_dependen_del_orden(maceta):
    lecturas = [*serie([1300, 1300, 1300]), Lectura(AHORA, 1400)]
    assert decidir(maceta, lecturas, [], AHORA) == decidir(maceta, lecturas[::-1], [], AHORA)


def test_la_bomba_simulada_no_acepta_tiempo_negativo():
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO)
    with pytest.raises(ErrorDeDatos, match="segundos"):
        sim.bombear(-100)
