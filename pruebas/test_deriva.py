from datetime import date, timedelta

import pytest
from conftest import AHORA, serie

from tara.corridas import MACETA_DE_EJEMPLO, simular
from tara.decision import decidir
from tara.habito import motivo_de_duda
from tara.modelos import Accion, Calibracion, ErrorDeDatos, Lectura, Riego
from tara.simulador import Falla, TipoFalla


def riegos_cada(dias, desde_el_ultimo):
    ultimo = AHORA - timedelta(days=desde_el_ultimo)
    return [Riego(ultimo - timedelta(days=dias * i), 165) for i in (2, 1, 0)]


@pytest.mark.parametrize(("sin_regar", "codigo"), [(5.9, "humedad_suficiente"), (6.1, "deriva")])
def test_avisa_al_pasar_el_doble_del_intervalo_habitual(maceta, sin_regar, codigo):
    d = decidir(maceta, serie([1400, 1400.1, 1400]), riegos_cada(3, sin_regar), AHORA)
    assert d.codigo == codigo
    if codigo == "deriva":
        assert (d.accion, d.alerta) == (Accion.NO_SE, "REVISAR_BALANZA")
        assert "pésala a mano o recalibra" in d.motivo


def test_recalibrar_borra_el_habito(maceta):
    nueva = Calibracion(1500, 1200, 400, 8, calibrada_el=AHORA.date())
    assert motivo_de_duda(nueva, [], riegos_cada(3, 7), AHORA) is None


def test_si_el_peso_pide_agua_riega_igual(maceta):
    d = decidir(maceta, serie([1300, 1300.1, 1300]), riegos_cada(3, 9), AHORA)
    assert d.accion is Accion.REGAR


@pytest.mark.parametrize(("al_dia", "avisa"), [(31, False), (29, True)])
def test_avisa_si_el_consumo_cae_a_menos_de_la_mitad(maceta, al_dia, avisa):
    lecturas = []
    peso = 1480.0
    for hora in range(24 * 8, -1, -1):
        lecturas.append(Lectura(AHORA - timedelta(hours=hora), peso))
        peso -= (60 if hora > 48 else al_dia) / 24 / 4
    assert (motivo_de_duda(maceta, lecturas, [], AHORA) is not None) is avisa


@pytest.mark.parametrize(("edad", "alerta"), [(60, None), (61, "RECALIBRAR")])
def test_la_calibracion_vence_a_los_60_dias_sin_dejar_de_regar(edad, alerta):
    fecha = AHORA.date() - timedelta(days=edad)
    maceta = Calibracion(1500, 1200, 400, 8, calibrada_el=fecha)
    d = decidir(maceta, serie([1300, 1300.1, 1300]), [], AHORA)
    assert (d.accion, d.alerta) == (Accion.REGAR, alerta)


def test_la_fecha_de_calibracion_se_pide_y_se_revisa():
    datos = {"llena": 1500, "marchita": 1200, "tope_diario_ml": 400, "caudal_ml_s": 8}
    with pytest.raises(ErrorDeDatos, match="calibrada_el"):
        Calibracion.desde_dict(datos)
    with pytest.raises(ErrorDeDatos, match="calibrada_el"):
        Calibracion.desde_dict(datos | {"calibrada_el": "ayer"})
    assert Calibracion.desde_dict(datos | {"calibrada_el": "2026-01-05"}).calibrada_el == date(
        2026, 1, 5
    )


def test_una_deriva_de_3_gramos_al_dia_termina_en_aviso():
    falla = Falla(TipoFalla.DERIVA, 14 * 1440, gramos_por_dia=3)
    corrida = simular(MACETA_DE_EJEMPLO, 1, 90, [falla])
    avisos = [d["t"] for d in corrida.decisiones if d["codigo"] == "deriva"]
    assert avisos and (14 + 24) * 1440 < avisos[0] < (14 + 41) * 1440


def test_90_dias_sin_fallas_no_avisa_deriva():
    corrida = simular(MACETA_DE_EJEMPLO, 1, 90)
    assert "deriva" not in {d["codigo"] for d in corrida.decisiones}


def test_con_deriva_negativa_el_aviso_nombra_a_la_balanza():
    falla = Falla(TipoFalla.DERIVA, 14 * 1440, gramos_por_dia=-15)
    ultima = simular(MACETA_DE_EJEMPLO, 1, 40, [falla]).decisiones[-1]
    assert ultima["codigo"] == "falla_de_agua" and "balanza" in ultima["motivo"]
