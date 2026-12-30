import re
from datetime import datetime

import pytest
from placa_simulada import FIRMWARE, PlacaSimulada

from tara.control import ciclo
from tara.corridas import MACETA_DE_EJEMPLO
from tara.modelos import ErrorDeDatos, Estado
from tara.registro import Registro
from tara.serie import ErrorDePlaca, Placa, armar, leer_linea
from tara.simulador import MacetaSimulada

INICIO = datetime(2026, 1, 5)


def test_una_linea_alterada_no_pasa():
    linea = armar("P 1350.4")
    assert linea == b"P 1350.4*6D\n" and leer_linea(linea) == "P 1350.4"
    for i in range(len(linea) - 1):
        rota = bytearray(linea)
        rota[i] ^= 1
        assert leer_linea(bytes(rota)) != "P 1350.4"
    assert [leer_linea(x) for x in (b"", b"\xff*00", b"P 1350")] == [None] * 3


@pytest.mark.parametrize("gramos", [0.0, 1350.4, -12.3])
def test_pesa_por_el_puerto(gramos):
    assert Placa(PlacaSimulada(lambda: gramos)).leer() == pytest.approx(gramos, abs=0.05)


def test_la_placa_apaga_la_bomba_aunque_la_computadora_desaparezca():
    apagadas = []
    placa = PlacaSimulada(al_apagar=apagadas.append)
    placa.write(armar("B 20620"))
    placa.fw.vuelta(placa, placa)
    assert placa.bombeando
    placa.pasar(600_000)
    assert not placa.bombeando and apagadas == [20620]


def test_arranca_con_la_bomba_apagada_y_rechaza_lo_que_no_debe():
    placa = PlacaSimulada()
    assert not placa.bombeando and placa.encendidas == 0
    atender = placa.fw.atender
    assert atender(armar("B 120001").decode()) == "E largo"
    assert atender("B 100*00\n") == atender(armar("B -5").decode()) == atender(armar("B 0").decode()) == "E orden"
    assert atender(armar("B 5000").decode()) == "I 5000"
    assert atender(armar("B 5000").decode()) == "E ocupada"
    assert placa.encendidas == 1


def test_bombear_espera_a_que_pare():
    apagadas = []
    placa = PlacaSimulada(al_apagar=apagadas.append)
    Placa(placa).bombear(20.62)
    assert apagadas == [20620] and not placa.bombeando
    Placa(placa).bombear(0)
    assert placa.encendidas == 1
    with pytest.raises(ErrorDeDatos, match="negativo"):
        Placa(placa).bombear(-1)


@pytest.mark.parametrize("perdida", [1, 2])
def test_si_se_pierde_una_respuesta_no_se_repite_la_orden(perdida):
    placa = PlacaSimulada()
    leer, llamadas = placa.readline, []

    def con_perdida():
        llamadas.append(1)
        linea = leer()
        return b"" if len(llamadas) == perdida else linea

    placa.readline = con_perdida
    with pytest.raises(ErrorDePlaca, match="mira la maceta"):
        Placa(placa).bombear(5)
    assert placa.encendidas == 1


def test_el_peso_se_vuelve_a_pedir_y_al_final_se_rinde():
    placa = PlacaSimulada()
    leer, llamadas = placa.readline, []

    def cortada():
        llamadas.append(1)
        return leer()[:4] if len(llamadas) < 3 else leer()

    placa.readline = cortada
    assert Placa(placa).leer() == pytest.approx(1350)
    placa = PlacaSimulada()
    placa.responde_hx711 = False
    with pytest.raises(ErrorDePlaca, match="E balanza"):
        Placa(placa).leer()


def test_el_firmware_cabe_en_90_lineas_y_deja_la_bomba_apagada_antes_que_nada():
    texto = FIRMWARE.read_text(encoding="utf-8")
    assert len(texto.splitlines()) <= 92
    assert texto.index("bomba = machine.Pin") < min(m.start() for m in re.finditer("bomba.value", texto))


def test_una_semana_completa_a_traves_del_firmware():
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO)
    placa = PlacaSimulada(sim.leer, lambda ms: sim.bombear(ms / 1000))
    with Registro(":memory:") as registro:
        for paso in range(7 * 144):
            if paso:
                sim.avanzar()
            ciclo("m", MACETA_DE_EJEMPLO, Placa(placa), Placa(placa), registro, sim.instante)
        riegos = registro.riegos("m")
        assert len(riegos) >= 2 and {r.estado for r in riegos} == {Estado.COMPROBADO}
        assert registro.referencias("m")
    assert sim.bombeada == pytest.approx(sum(r.ml for r in riegos), abs=0.1)
