import json
from pathlib import Path

import pytest

from tara.comparacion import CASOS, REGLAS, comparar, publicada, tabla
from tara.corridas import MACETA_DE_EJEMPLO
from tara.modelos import ErrorDeDatos

RAIZ = Path(__file__).parent.parent
PUBLICADA = json.loads((RAIZ / "web" / "comparacion.json").read_text(encoding="utf-8"))


def fila(caso, regla):
    filas = next(c["filas"] for c in PUBLICADA["casos"] if c["id"] == caso)
    return next(f for f in filas if f["regla"] == regla)


def test_compara_las_reglas_y_se_repite():
    medidas = comparar(MACETA_DE_EJEMPLO, [1], 6)
    assert [m.regla for m in medidas] == list(REGLAS)
    assert medidas == comparar(MACETA_DE_EJEMPLO, [1], 6)
    with pytest.raises(ErrorDeDatos, match="crecimiento"):
        comparar(crecimiento=-1)


def test_el_readme_muestra_la_comparacion_publicada():
    assert tabla(PUBLICADA) in (RAIZ / "README.md").read_text(encoding="utf-8")


def test_la_comparacion_publicada_sostiene_lo_que_dice_la_pagina():
    assert [c["id"] for c in PUBLICADA["casos"]] == list(CASOS)
    for caso in CASOS:
        assert fila(caso, "tara")["dias_de_sed"] == 0
        assert fila(caso, "horario")["horas_con_estres"] <= fila(caso, "tara")["horas_con_estres"]
    assert fila("deriva", "sin_ayudas")["dias_de_sed"] > 30
    assert fila("normal", "horario_corto")["dias_de_sed"] > 30
    assert fila("normal", "horario_largo")["litros_drenados"] > 2 * fila("normal", "tara")["litros_drenados"]


@pytest.mark.larga
def test_la_comparacion_publicada_es_la_que_da_el_codigo():
    nueva = publicada(PUBLICADA["dias"], PUBLICADA["semillas"])
    for caso, publicado in zip(nueva["casos"], PUBLICADA["casos"], strict=True):
        for a, b in zip(caso["filas"], publicado["filas"], strict=True):
            for dato in ("litros", "dias_de_sed", "horas_con_estres", "litros_drenados"):
                assert a[dato] == pytest.approx(b[dato], rel=0.02, abs=0.1), (caso["id"], a["regla"], dato)
