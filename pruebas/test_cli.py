import json
import threading
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from tara.cli import principal
from tara.corridas import grabar
from tara.panel import crear_servidor


def test_graba_las_siete_corridas_y_son_reproducibles(tmp_path):
    grabar(tmp_path / "a")
    grabar(tmp_path / "b", solo=["normal", "viaje"])
    indice = json.loads((tmp_path / "a" / "indice.json").read_text(encoding="utf-8"))
    assert [i["id"] for i in indice] == [
        "normal", "manguera_suelta", "sensor_cero", "sensor_pegado", "viaje", "deriva", "crecimiento"
    ]
    corridas = {}
    for i in indice:
        texto = (tmp_path / "a" / i["archivo"]).read_text(encoding="utf-8")
        if i["id"] in ("normal", "viaje"):
            assert texto == (tmp_path / "b" / i["archivo"]).read_text(encoding="utf-8")
        corridas[i["id"]] = json.loads(texto)
    duraciones = {n: len(c["fotogramas"]) // 144 for n, c in corridas.items()}
    assert duraciones.pop("deriva") == duraciones.pop("crecimiento") == 35 and set(duraciones.values()) == {7}
    for nombre, al_dia in (("deriva", 3), ("crecimiento", 2)):
        ultima = corridas[nombre]["correcciones"][-1]
        assert ultima["estado"] == "aplicada"
        assert ultima["gramos"] == pytest.approx(al_dia * ultima["t"] / 1440, abs=6)
        assert min(f["agua"] for f in corridas[nombre]["fotogramas"]) > 100
    codigos = {n: [d["codigo"] for d in c["decisiones"]] for n, c in corridas.items()}
    assert "regar" in codigos["normal"]
    assert codigos["manguera_suelta"][-1] == "falla_de_agua"
    assert codigos["sensor_cero"][-1] == "peso_imposible"
    assert codigos["sensor_pegado"][-1] == "sensor_pegado"
    assert "sin_luz" in codigos["viaje"]
    despues = [d for d in corridas["sensor_cero"]["decisiones"] if d["t"] >= 48 * 60]
    assert all(d["ml"] == 0 for d in despues)


@pytest.mark.parametrize(
    "argumentos",
    [
        ["simular", "--dias", "0"],
        ["simular", "--falla", "fuga"],
        ["simular", "--falla", "sensor_cero:-1"],
        ["simular", "--falla", "sensor_cero:1:0"],
        ["simular", "--calibracion", "no-existe.json"],
        ["comparar", "--semillas", "a"],
        ["comparar", "--dias", "0"],
        ["comparar", "--deriva", "nan"],
        ["simular", "--crecimiento", "-1"],
        ["correcciones", "m", "--registro", "no-existe.db"],
        ["confirmar", "m", "--registro", "no-existe.db"],
        ["servir", "--web", "no-existe"],
    ],
)
def test_errores_dichos_en_espanol(argumentos, capsys):
    try:
        codigo = principal(argumentos)
    except SystemExit as salida:
        codigo = salida.code
    assert codigo == 2
    assert capsys.readouterr().err.startswith("Error")


def test_simular_guarda_y_confirmar_libera(tmp_path, capsys):
    registro = str(tmp_path / "t.db")
    base = ["simular", "--dias", "4", "--registro", registro]
    assert principal([*base, "--falla", "deposito_vacio"]) == 0
    assert "FALLA_DE_AGUA" in capsys.readouterr().out
    assert principal(base) == 2
    assert "--inicio" in capsys.readouterr().err
    assert principal(["confirmar", "otra", "--registro", registro]) == 2
    assert principal(["confirmar", "simulada", "--registro", registro]) == 0
    assert "Riegos confirmados: 1" in capsys.readouterr().out
    assert principal(["simular", "--dias", "4"]) == 0
    assert "Próximo riego estimado" in capsys.readouterr().out


def test_el_panel_sirve_solo_en_local(tmp_path, monkeypatch):
    monkeypatch.setattr("tara.panel.grabar", lambda destino: grabar(destino, dias=1, solo=["normal"]))
    (tmp_path / "index.html").write_text("hola", encoding="utf-8")
    with crear_servidor(tmp_path, 0) as servidor:
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{servidor.server_address[1]}"
        assert servidor.server_address[0] == "127.0.0.1"
        assert urlopen(base + "/").read() == b"hola"
        assert json.load(urlopen(base + "/corridas/indice.json"))
        with pytest.raises(HTTPError):
            urlopen(base + "/corridas/")
        servidor.shutdown()
