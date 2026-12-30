from datetime import timedelta

import pytest
from conftest import AHORA, serie
from hypothesis import given
from hypothesis import strategies as st

from tara.decision import decidir, usado_en_24_horas
from tara.modelos import Accion, Calibracion, ErrorDeDatos, Estado, Lectura, Riego


@pytest.mark.parametrize(("lavado", "ml"), [(0.10, 165), (0.15, 172.5)])
def test_ejemplo_universidad_de_california(lavado, ml):
    maceta = Calibracion(1500, 1200, tope_diario_ml=1000, caudal_ml_s=10, lavado=lavado)
    d = decidir(maceta, serie([1350, 1350.0, 1350]), [], AHORA)
    assert (d.accion, d.ml, d.numeros["disponible_g"]) == (Accion.REGAR, ml, 300)
    assert d.segundos == pytest.approx(ml / 10)


def test_antes_del_umbral_espera(maceta):
    assert decidir(maceta, serie([1351, 1351, 1351]), [], AHORA).accion is Accion.ESPERAR


def test_el_tope_recorta_y_luego_espera(maceta):
    previo = Riego(AHORA - timedelta(hours=5), 300)
    d = decidir(maceta, serie([1300, 1300.5, 1300]), [previo], AHORA)
    assert (d.accion, d.ml) == (Accion.REGAR, 100)
    d = decidir(maceta, serie([1300, 1300.5, 1300]), [Riego(previo.instante, 395)], AHORA)
    assert (d.accion, d.codigo) == (Accion.ESPERAR, "tope_diario")


@pytest.mark.parametrize(
    ("lecturas", "codigo"),
    [
        ([], "sin_lecturas"),
        (serie([1300, 1300]), "pocas_lecturas"),
        (serie([1300, 1300.1, 1300], AHORA - timedelta(hours=3)), "lectura_vieja"),
        (serie([1300, 1340, 1300]), "dispersion"),
        (serie([0, 0, 0]), "peso_imposible"),
        (serie([1300, 1300, 4]), "peso_imposible"),
        (serie([float("nan")] * 3), "peso_imposible"),
        (serie([float("inf")] * 3), "peso_imposible"),
        (serie([-5, -5, -5]), "peso_imposible"),
        (serie([1300] * 145), "sensor_pegado"),
        ([Lectura(AHORA, 1300)] * 3, "pocas_lecturas"),
        (serie([1300, 1300, 1300], AHORA + timedelta(hours=1)), "sin_lecturas"),
    ],
)
def test_cuando_no_sabe_no_riega(maceta, lecturas, codigo):
    d = decidir(maceta, lecturas, [], AHORA)
    assert (d.accion, d.codigo, d.ml, d.segundos) == (Accion.NO_SE, codigo, 0, 0)


def test_pegado_recien_a_las_24_horas(maceta):
    assert decidir(maceta, serie([1400] * 144), [], AHORA).accion is Accion.ESPERAR


@pytest.mark.parametrize(
    ("despues", "codigo"),
    [(1452, "humedad_suficiente"), (1399, "humedad_suficiente"), (1398, "falla_de_agua")],
)
def test_el_agua_debe_subir_el_60_por_ciento(maceta, despues, codigo):
    riego = Riego(AHORA - timedelta(minutes=40), 165, Estado.HECHO, peso_antes=1300)
    lecturas = serie([despues, despues + 0.1, despues, despues])
    assert decidir(maceta, lecturas, [riego], AHORA).codigo == codigo


@pytest.mark.parametrize(
    ("estado", "alerta"),
    [(Estado.FALLA, "FALLA_DE_AGUA"), (Estado.INTENCION, "RIEGO_DUDOSO"),
     (Estado.DUDOSO, "RIEGO_DUDOSO")],
)
def test_bloquea_hasta_que_confirmen(maceta, estado, alerta):
    riego = Riego(AHORA - timedelta(days=9), 165, estado)
    d = decidir(maceta, serie([1300, 1300.1, 1300]), [riego], AHORA)
    assert d.accion is not Accion.REGAR and d.alerta == alerta
    confirmado = Riego(riego.instante, 165, Estado.CONFIRMADO)
    assert decidir(maceta, serie([1300, 1300.1, 1300]), [confirmado], AHORA).accion is Accion.REGAR


def test_no_usa_pesos_de_antes_del_riego(maceta):
    riego = Riego(AHORA - timedelta(minutes=5), 165, Estado.COMPROBADO)
    assert decidir(maceta, serie([1300] * 6), [riego], AHORA).codigo == "pocas_lecturas"


@pytest.mark.parametrize(
    "cambio",
    [{"llena": 1200}, {"marchita": 0}, {"p": 0.95}, {"lavado": -0.1}, {"tope_diario_ml": 0},
     {"caudal_ml_s": 0}, {"llena": float("nan")}, {"llena": "1500"}, {"p": True}],
)
def test_calibracion_incoherente(cambio):
    datos = {"llena": 1500, "marchita": 1200, "tope_diario_ml": 400, "caudal_ml_s": 8, "calibrada_el": "2026-01-05"} | cambio
    with pytest.raises(ErrorDeDatos, match=next(iter(cambio))):
        Calibracion.desde_dict(datos)


def test_datos_mal_formados(maceta):
    with pytest.raises(ErrorDeDatos, match="faltan"):
        Calibracion.desde_dict({"llena": 1})
    with pytest.raises(ErrorDeDatos, match="zona"):
        decidir(maceta, serie([1300]), [], AHORA.astimezone())
    with pytest.raises(ErrorDeDatos, match="peso"):
        decidir(maceta, [Lectura(AHORA, None)], [], AHORA)
    with pytest.raises(ErrorDeDatos, match="ml"):
        decidir(maceta, [], [Riego(AHORA, -1)], AHORA)


@pytest.mark.parametrize(
    "cambio",
    [{"tope_diario_ml": 14}, {"caudal_ml_s": 1e-300}, {"caudal_ml_s": 501}, {"llena": 10**400}],
)
def test_valores_absurdos_se_rechazan(cambio):
    datos = {"llena": 1500, "marchita": 1200, "tope_diario_ml": 400, "caudal_ml_s": 8, "calibrada_el": "2026-01-05"} | cambio
    with pytest.raises(ErrorDeDatos, match=next(iter(cambio))):
        Calibracion.desde_dict(datos)


def test_un_estado_escrito_como_texto_tambien_bloquea(maceta):
    riego = Riego(AHORA - timedelta(days=2), 10, "falla")
    assert decidir(maceta, serie([1300, 1300.1, 1300]), [riego], AHORA).alerta == "FALLA_DE_AGUA"
    with pytest.raises(ErrorDeDatos, match="estado"):
        Riego(AHORA, 10, "roto")
    with pytest.raises(ErrorDeDatos, match="grande"):
        decidir(maceta, serie([10**400]), [], AHORA)


def test_maceta_grande_no_riega_dosis_que_no_puede_comprobar():
    grande = Calibracion(20000, 15000, tope_diario_ml=400, caudal_ml_s=50)
    previo = [Riego(AHORA - timedelta(hours=3), 200)]
    assert decidir(grande, serie([17000, 17000.5, 17000]), previo, AHORA).codigo == "tope_diario"


pesos = st.floats(allow_nan=True, allow_infinity=True) | st.floats(1000, 1700)


@given(
    st.lists(pesos, max_size=8),
    st.lists(st.tuples(st.integers(0, 3000), st.floats(0, 500), st.sampled_from(list(Estado))), max_size=5),
    st.floats(15, 2000),
)
def test_propiedad_nunca_pasa_el_tope_ni_riega_sin_saber(gramos, riegos, tope):
    maceta = Calibracion(1500, 1200, tope_diario_ml=tope, caudal_ml_s=8)
    historial = [Riego(AHORA - timedelta(minutes=m), ml, e, 1300) for m, ml, e in riegos]
    d = decidir(maceta, serie(gramos), historial, AHORA)
    if d.accion is Accion.REGAR:
        assert d.ml + usado_en_24_horas(historial, AHORA) <= tope + 1e-6
    else:
        assert d.ml == 0 and d.segundos == 0


@given(st.integers(3, 300))
def test_propiedad_sensor_en_cero_nunca_riega(n):
    maceta = Calibracion(1000, 100, tope_diario_ml=999, caudal_ml_s=8)
    for cero in (0, 0.0, 1.5, 49):
        assert decidir(maceta, serie([cero] * n), [], AHORA).accion is Accion.NO_SE


def test_el_agua_que_llega_despues_de_30_minutos_no_cuenta(maceta):
    riego = Riego(AHORA - timedelta(minutes=40), 165, Estado.HECHO, peso_antes=1300)
    lecturas = serie([1300, 1300.1, 1300, 1465])
    assert decidir(maceta, lecturas, [riego], AHORA).alerta == "FALLA_DE_AGUA"


def test_la_lectura_futura_no_bloquea(maceta):
    lecturas = [*serie([1300, 1300.1, 1300]), Lectura(AHORA + timedelta(days=1), 1500)]
    d = decidir(maceta, lecturas, [], AHORA)
    assert (d.accion, d.numeros["lecturas_descartadas"]) == (Accion.REGAR, 1)


def test_rechaza_una_bomba_que_tardaria_mas_de_30_minutos():
    with pytest.raises(ErrorDeDatos, match="caudal_ml_s.*30 minutos"):
        Calibracion(1500, 1200, tope_diario_ml=400, caudal_ml_s=0.1)
    Calibracion(1500, 1200, tope_diario_ml=400, caudal_ml_s=400 / 1800)


@pytest.mark.parametrize(("minutos", "codigo"), [(50, "comprobando"), (60, "falla_de_agua")])
def test_el_plazo_crece_con_la_duracion_de_la_bomba(minutos, codigo):
    lenta = Calibracion(1500, 1200, tope_diario_ml=400, caudal_ml_s=0.25)
    riego = Riego(AHORA - timedelta(minutes=minutos), 375, Estado.HECHO, peso_antes=1300)
    assert decidir(lenta, serie([1300, 1300.1, 1300]), [riego], AHORA).codigo == codigo
