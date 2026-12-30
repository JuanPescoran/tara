import pytest

from tara import fao56
from tara.modelos import ErrorDeDatos


def test_ejemplo_37_de_fao56():
    total = fao56.taw(0.32, 0.12, 0.8)
    dias = fao56.sin_riego(total, 0.40, 55, 6, 10)
    assert total == pytest.approx(160)
    assert round(dias[-1].ks, 2) == 0.62
    assert round(dias[-1].agotamiento_final, 1) == 104.5
    assert [round(d.agotamiento_final, 1) for d in dias[:4]] == [61.0, 67.0, 72.8, 78.3]


def test_el_riego_de_mas_percola():
    dia = fao56.balance_diario(20, 5, 160, 0.4, riego=50)
    assert (dia.agotamiento_final, dia.percolacion) == (0, 25)


@pytest.mark.parametrize("args", [(-1, 160, 0.4), (161, 160, 0.4), (1, 0, 0.4), (1, 160, 1)])
def test_datos_fuera_de_rango(args):
    with pytest.raises(ErrorDeDatos):
        fao56.ks(*args)
