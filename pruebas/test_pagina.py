import json
import re
from pathlib import Path

from tara.corridas import grabar

WEB = Path(__file__).parent.parent / "web"


def test_la_comparacion_sostiene_lo_que_dice_la_pagina(tmp_path):
    grabar(tmp_path)
    datos = json.loads((tmp_path / "comparacion.json").read_text(encoding="utf-8"))
    tara, perfecto, corto, largo, _ = datos["filas"]
    assert abs(tara["litros"] - perfecto["litros"]) < 0.05 * perfecto["litros"]
    assert tara["dias_de_sed"] == perfecto["dias_de_sed"] == 0
    assert perfecto["horas_con_estres"] < tara["horas_con_estres"]
    assert corto["dias_de_sed"] > tara["dias_de_sed"]
    assert largo["litros"] > tara["litros"] and largo["litros_drenados"] > tara["litros_drenados"]


def test_la_pagina_no_pide_nada_a_internet_ni_pinta_html():
    for archivo in [*WEB.glob("*.html"), *WEB.glob("*.css"), *WEB.glob("*.js")]:
        texto = archivo.read_text(encoding="utf-8")
        assert not re.search(r"(src|href)=\"https?:|url\(\s*['\"]?https?:|fetch\(\s*['\"]https?:", texto)
        assert "innerHTML" not in texto
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "Content-Security-Policy" in html and "unsafe-inline" not in html
    assert not re.search(r"<script(?![^>]*\bsrc=)|\sstyle=|\son\w+=", html)
