from datetime import timedelta

import pytest
from conftest import AHORA, serie
from hypothesis import given
from hypothesis import strategies as st

from tara import referencia
from tara.control import calibracion_vigente, ciclo, deshacer_correccion
from tara.corridas import INICIO, MACETA_DE_EJEMPLO
from tara.modelos import Calibracion, Estado, EstadoDeReferencia, Referencia, Riego
from tara.registro import Registro
from tara.simulador import Falla, MacetaSimulada, TipoFalla

APLICADA, RARA, DESHECHA = EstadoDeReferencia


def riego(pico, estado=Estado.COMPROBADO, hace=70):
    return Riego(AHORA - timedelta(minutes=hace), 165, estado, 1350, pico)


def anotadas(*gramos, estado=APLICADA):
    return [Referencia(AHORA + timedelta(days=i), g, estado) for i, g in enumerate(gramos)]


def test_mide_solo_si_llego_a_un_maximo_y_bajo_hasta_quedarse_quieta(maceta):
    quieta = serie([1512, 1504, 1503, 1503.5, 1503, 1502.5])
    assert referencia.peso_drenada(maceta, riego(1520), quieta, AHORA) == 1503
    sin_drenar = [riego(1510), riego(None), riego(1520, Estado.FALLA), riego(1520, hace=50)]
    assert [referencia.peso_drenada(maceta, r, quieta, AHORA) for r in sin_drenar] == [None] * 4
    moviendose = serie([1512, 1504, 1512, 1504, 1500, 1495])
    assert referencia.peso_drenada(maceta, riego(1520), moviendose, AHORA) is None
    assert referencia.peso_drenada(maceta, riego(1520), quieta[:2], AHORA) is None


@pytest.mark.parametrize(("peso", "estado"), [(1545, APLICADA), (1546, RARA), (1455, APLICADA), (1454, RARA)])
def test_un_salto_mayor_al_15_por_ciento_no_se_corrige_solo(maceta, peso, estado):
    nueva = referencia.juzgar(maceta, [], peso, AHORA)
    assert (nueva.gramos, nueva.estado) == (peso - 1500, estado)


def test_una_rara_no_mueve_los_pesos_y_se_dice(maceta):
    lista = [*anotadas(10, 20), *anotadas(90, estado=RARA)]
    assert referencia.correccion(lista) == 20
    assert "70 g más de lo esperado" in referencia.duda(maceta, lista)
    assert referencia.duda(maceta, anotadas(10, 20)) is None


def test_pide_una_pesada_a_mano_cuando_ya_corrigio_la_mitad(maceta):
    assert referencia.pide_pesada(maceta, anotadas(150)) is None
    assert "-151 g" in referencia.pide_pesada(maceta, anotadas(-151))


@given(st.floats(-150, 150))
def test_propiedad_corregir_mueve_los_dos_pesos_y_no_el_agua_disponible(gramos):
    movida = referencia.corregida(MACETA_DE_EJEMPLO, gramos)
    assert movida.disponible == pytest.approx(MACETA_DE_EJEMPLO.disponible)
    assert movida.llena - MACETA_DE_EJEMPLO.llena == pytest.approx(gramos)


def test_agrega_mas_agua_mientras_los_riegos_no_drenen():
    riegos = [Riego(AHORA + timedelta(days=i), 165) for i in range(6)]
    primera = Referencia(riegos[0].instante, 3, APLICADA)
    assert [referencia.agua_de_mas(riegos[:n], []) for n in (0, 1, 6)] == [0.25, 0.5, 0.75]
    assert [referencia.agua_de_mas(riegos[:n], [primera]) for n in (1, 2, 3, 6)] == [0, 0.25, 0.5, 0.75]
    assert referencia.agua_de_mas(riegos, [Referencia(AHORA, 0, DESHECHA)]) == 0


def test_una_correccion_imposible_no_se_aplica():
    justa = Calibracion(40, 20, tope_diario_ml=20, caudal_ml_s=1)
    assert referencia.corregida(justa, -30) is None
    imposible = referencia.juzgar(justa, anotadas(-18), 19, AHORA)
    assert (imposible.gramos, imposible.estado) == (-21, RARA)
    assert "dejan de tener sentido" in referencia.duda(justa, [*anotadas(-18), imposible])


def correr(sim, registro, dias, a_mano=MACETA_DE_EJEMPLO):
    decisiones = []
    for paso in range(dias * 144):
        if paso:
            sim.avanzar()
        decisiones.append(ciclo("m", a_mano, sim, sim, registro, sim.instante))
    return decisiones


@pytest.mark.parametrize(("deriva", "crecimiento"), [(3, 0), (-3, 0), (0, 2)])
def test_sigue_a_la_balanza_que_se_corre_y_a_la_planta_que_crece(deriva, crecimiento):
    fallas = [Falla(TipoFalla.DERIVA, 0, gramos_por_dia=deriva)] if deriva else []
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 2, INICIO, fallas, crecimiento_dia=crecimiento)
    with Registro(":memory:") as registro:
        correr(sim, registro, 16)
        ultima = registro.referencias("m")[-1]
    dias = (ultima.instante - INICIO) / timedelta(days=1)
    assert ultima.estado is APLICADA
    assert ultima.gramos == pytest.approx((deriva + crecimiento) * dias, abs=5)


def test_deshacer_vuelve_a_los_pesos_a_mano_hasta_que_cambien():
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO)
    with Registro(":memory:") as registro:
        registro.anotar_referencia("m", MACETA_DE_EJEMPLO, Referencia(INICIO - timedelta(days=1), 12, APLICADA))
        assert calibracion_vigente(registro, "m", MACETA_DE_EJEMPLO).llena == 1512
        deshacer_correccion(registro, "m", MACETA_DE_EJEMPLO, INICIO)
        correr(sim, registro, 5)
        assert calibracion_vigente(registro, "m", MACETA_DE_EJEMPLO) == MACETA_DE_EJEMPLO
        assert registro.referencias("m")[-1].estado is DESHECHA
        nueva = Calibracion(1501, 1201, tope_diario_ml=400, caudal_ml_s=8)
        assert registro.referencias("m", nueva) == []


def test_la_duda_queda_abierta_hasta_regar_o_confirmar():
    falla = Falla(TipoFalla.DERIVA, 0, gramos_por_dia=15)
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO, [falla])
    with Registro(":memory:") as registro:
        decisiones = correr(sim, registro, 16)
        primera = next(i for i, d in enumerate(decisiones) if d.codigo == "deriva")
        assert {d.codigo for d in decisiones[primera:]} <= {"deriva", "peso_imposible"}
        assert registro.duda("m", MACETA_DE_EJEMPLO)
        registro.confirmar("m")
        assert registro.duda("m", MACETA_DE_EJEMPLO) is None


@pytest.mark.parametrize(("piedra", "corrige"), [(40, True), (100, False)])
def test_alguien_pone_una_piedra_en_la_maceta(piedra, corrige):
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 2, INICIO)
    leer = sim.leer
    sim.leer = lambda: leer() + (piedra if sim.instante >= INICIO + timedelta(days=6) else 0)
    with Registro(":memory:") as registro:
        decisiones = correr(sim, registro, 13)
        ultima = registro.referencias("m")[-1]
    avisos = [i / 144 for i, d in enumerate(decisiones) if d.alerta == "REVISAR_BALANZA"]
    if corrige:
        assert ultima.estado is APLICADA and ultima.gramos == pytest.approx(piedra, abs=4)
        assert sim.agua > 100
    else:
        assert 6 <= avisos[0] < 7 and decisiones[-1].alerta == "REVISAR_BALANZA"


def test_un_registro_de_la_primera_version_se_abre(tmp_path):
    import sqlite3

    ruta = str(tmp_path / "viejo.db")
    db = sqlite3.connect(ruta)
    db.execute(
        "CREATE TABLE riegos (id INTEGER PRIMARY KEY, maceta TEXT NOT NULL, t REAL NOT NULL, "
        "instante TEXT NOT NULL, ml REAL NOT NULL, estado TEXT NOT NULL, peso_antes REAL)"
    )
    db.execute("INSERT INTO riegos VALUES (1, 'm', 1767571200, '2026-01-05T00:00:00', 165, 'comprobado', 1350)")
    db.commit()
    db.close()
    with Registro(ruta) as registro:
        assert registro.riegos("m") == [Riego(INICIO, 165, Estado.COMPROBADO, 1350)]


def test_riega_un_poco_antes_solo_si_conoce_el_ritmo(maceta):
    from tara.decision import decidir
    from tara.modelos import Accion

    un_dia = [1351 + 2.5 * (180 - i) / 6 for i in range(181)]
    lecturas = serie(un_dia)
    assert decidir(maceta, lecturas, [], AHORA).accion is Accion.REGAR
    assert decidir(maceta, lecturas, [], AHORA, anticipar=False).accion is Accion.ESPERAR
    assert decidir(maceta, lecturas[-60:], [], AHORA).accion is Accion.ESPERAR


@pytest.mark.larga
@pytest.mark.parametrize(("deriva", "dias"), [(3, 90), (-3, 90), (-15, 60)])
def test_meses_con_la_balanza_corriendose_y_sin_sed(deriva, dias):
    sim = MacetaSimulada(MACETA_DE_EJEMPLO, 1, INICIO, [Falla(TipoFalla.DERIVA, 0, gramos_por_dia=deriva)])
    seco = 0.4 * MACETA_DE_EJEMPLO.disponible
    with Registro(":memory:") as registro:
        for paso in range(dias * 144):
            if paso:
                sim.avanzar()
            ciclo("m", MACETA_DE_EJEMPLO, sim, sim, registro, sim.instante)
            assert sim.agua > seco
