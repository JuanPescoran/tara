import os
import subprocess
import sys
from datetime import datetime, timedelta

import pytest

from tara.control import ciclo
from tara.decision import decidir
from tara.estimacion import proximo_riego
from tara.modelos import Accion, Calibracion, ErrorDeDatos, Estado, Lectura, Riego
from tara.registro import Registro
from tara.simulador import Falla, MacetaSimulada, TipoFalla

INICIO = datetime(2026, 1, 5)
MACETA = Calibracion(1500, 1200, tope_diario_ml=400, caudal_ml_s=8)


def correr(sim, registro, pasos, desde=0):
    decisiones = []
    for i in range(desde, desde + pasos):
        if i:
            sim.avanzar()
        decisiones.append(ciclo("m", MACETA, sim, sim, registro, sim.instante))
    return decisiones


def hasta_regar(sim, registro):
    for i in range(1000):
        if correr(sim, registro, 1, i)[0].accion is Accion.REGAR:
            return i
    raise AssertionError("nunca regó")


def test_riega_y_comprueba_que_llego():
    with Registro(":memory:") as registro:
        correr(MacetaSimulada(MACETA, 1, INICIO), registro, 7 * 144)
        riegos = registro.riegos("m")
    assert len(riegos) >= 2
    assert {r.estado for r in riegos} == {Estado.COMPROBADO}


@pytest.mark.parametrize("tipo", [TipoFalla.DEPOSITO_VACIO, TipoFalla.MANGUERA_SUELTA])
def test_falla_de_agua_una_sola_vez_hasta_confirmar(tipo):
    sim = MacetaSimulada(MACETA, 1, INICIO, [Falla(tipo, 0)])
    with Registro(":memory:") as registro:
        decisiones = correr(sim, registro, 5 * 144)
        assert [r.estado for r in registro.riegos("m")] == [Estado.FALLA]
        assert decisiones[-1].alerta == "FALLA_DE_AGUA"
        sim.fallas = ()
        assert registro.confirmar("m") == 1
        assert Accion.REGAR in [d.accion for d in correr(sim, registro, 144, 5 * 144)]


class Apagon(Exception):
    pass


def test_corte_entre_la_intencion_y_el_final(tmp_path):
    ruta = str(tmp_path / "tara.db")
    sim = MacetaSimulada(MACETA, 1, INICIO)
    bombear = sim.bombear

    def cortar(segundos):
        bombear(segundos / 2)
        raise Apagon

    sim.bombear = cortar
    with Registro(ruta) as registro, pytest.raises(Apagon):
        hasta_regar(sim, registro)
    sim.bombear = bombear
    bombeada = sim.bombeada
    with Registro(ruta) as registro:
        paso = int((sim.instante - INICIO) / timedelta(minutes=10))
        decisiones = correr(sim, registro, 3 * 144, paso + 1)
        assert [r.estado for r in registro.riegos("m")] == [Estado.DUDOSO]
    assert sim.bombeada == bombeada
    assert all(d.alerta == "RIEGO_DUDOSO" for d in decisiones)


def test_proceso_matado_con_la_bomba_abierta(tmp_path):
    ruta = str(tmp_path / "tara.db")
    hijo = f"""
import os
from datetime import datetime
from tara.registro import Registro
with Registro({ruta!r}) as r:
    r.anotar_intencion("m", datetime(2026, 1, 5), 165, 1350, 400)
    os._exit(1)
"""
    subprocess.run([sys.executable, "-c", hijo], check=False, env=os.environ | {"PYTHONPATH": "src"})
    with Registro(ruta) as registro:
        assert [r.estado for r in registro.riegos("m")] == [Estado.INTENCION]
        assert not registro.anotar_intencion("m", INICIO + timedelta(days=2), 100, 1350, 400)


def test_la_intencion_no_se_duplica_ni_pasa_el_tope(tmp_path):
    ruta = str(tmp_path / "tara.db")
    with Registro(ruta) as a, Registro(ruta) as b:
        assert a.anotar_intencion("m", INICIO, 300, 1300, 400)
        assert not b.anotar_intencion("m", INICIO, 50, 1300, 400)
        a.cambiar_estado("m", INICIO, Estado.INTENCION, Estado.COMPROBADO)
        assert not b.anotar_intencion("m", INICIO + timedelta(minutes=10), 50, 1300, 400)
        assert not b.anotar_intencion("m", INICIO + timedelta(hours=1), 101, 1300, 400)
        assert b.anotar_intencion("m", INICIO + timedelta(hours=1), 100, 1300, 400)


def test_estima_el_proximo_riego():
    sim = MacetaSimulada(MACETA, 1, INICIO)
    with Registro(":memory:") as registro:
        correr(sim, registro, 3 * 144)
        lecturas = registro.lecturas("m", INICIO)
        riegos = registro.riegos("m")
        fecha = proximo_riego(MACETA, lecturas, riegos, sim.instante)
        assert fecha is not None and sim.instante <= fecha < sim.instante + timedelta(days=6)
        assert proximo_riego(MACETA, lecturas[-100:], riegos, sim.instante) is None
        falla = [*riegos, Riego(sim.instante, 10, Estado.FALLA)]
        assert proximo_riego(MACETA, lecturas, falla, sim.instante) is None


def test_una_balanza_que_no_da_un_numero_se_dice():
    sim = MacetaSimulada(MACETA, 1, INICIO)
    sim.leer = lambda: None
    with Registro(":memory:") as registro, pytest.raises(ErrorDeDatos, match="balanza"):
        ciclo("m", MACETA, sim, sim, registro, INICIO)


@pytest.mark.parametrize(("horas", "cabe"), [(23, False), (25, True)])
def test_el_tope_cuenta_24_horas_aunque_cruce_la_medianoche(horas, cabe):
    antes = datetime(2026, 1, 5, 23, 50)
    ahora = antes + timedelta(hours=horas)
    with Registro(":memory:") as registro:
        assert registro.anotar_intencion("m", antes, 400, 1300, 400)
        registro.cambiar_estado("m", antes, Estado.INTENCION, Estado.COMPROBADO)
        assert registro.anotar_intencion("m", ahora, 100, 1300, 400) is cabe
    lecturas = [Lectura(ahora - timedelta(minutes=m), 1300 + m / 100) for m in (20, 10, 0)]
    decision = decidir(MACETA, lecturas, [Riego(antes, 400)], ahora)
    assert (decision.accion is Accion.REGAR) is cabe


def test_una_lectura_del_futuro_se_descarta_y_se_registra():
    sim = MacetaSimulada(MACETA, 1, INICIO)
    with Registro(":memory:") as registro:
        ciclo("m", MACETA, sim, sim, registro, datetime(2036, 1, 1))
        decisiones = correr(sim, registro, 5 * 144)
        assert "reloj" not in {d.codigo for d in decisiones}
        assert Accion.REGAR in {d.accion for d in decisiones}
        assert [x.instante.year for x in registro.descartadas("m")] == [2036]


def test_un_riego_con_reloj_adelantado_se_puede_confirmar():
    with Registro(":memory:") as registro:
        assert registro.anotar_intencion("m", datetime(2036, 1, 1), 165, 1350, 400)
        registro.cambiar_estado("m", datetime(2036, 1, 1), Estado.INTENCION, Estado.COMPROBADO)
        sim = MacetaSimulada(MACETA, 1, INICIO)
        decision = correr(sim, registro, 1)[0]
        assert decision.codigo == "reloj" and "01/01/2036" in decision.motivo
        assert registro.confirmar("m", INICIO) == 1
        assert Accion.REGAR in {d.accion for d in correr(sim, registro, 5 * 144, 1)}


def test_una_bomba_lenta_se_comprueba_desde_que_para():
    lenta = Calibracion(1500, 1200, tope_diario_ml=400, caudal_ml_s=0.25)
    sim = MacetaSimulada(lenta, 1, INICIO)
    bombear = sim.bombear

    def bombear_con_tiempo(segundos):
        for _ in range(int(segundos // 600)):
            sim.avanzar()
        bombear(segundos)

    sim.bombear = bombear_con_tiempo
    with Registro(":memory:") as registro:
        for i in range(5 * 144):
            if i:
                sim.avanzar()
            ciclo("m", lenta, sim, sim, registro, sim.instante)
        estados = [r.estado for r in registro.riegos("m")]
    assert len(estados) >= 2 and set(estados) == {Estado.COMPROBADO}
