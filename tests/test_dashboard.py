"""Corre el dashboard completo sin interfaz (AppTest) contra la base local, si está disponible."""
import psycopg
import pytest

from src.cargar import url_db


def base_disponible():
    try:
        with psycopg.connect(url_db(), connect_timeout=2) as c:
            return c.execute("SELECT count(*) FROM dua_items").fetchone()[0] > 0
    except Exception:
        return False


@pytest.mark.skipif(not base_disponible(), reason="sin base cargada")
@pytest.mark.parametrize("atajo", ["mes", "acumulado", "12m", "personalizado"])
def test_dashboard_corre_sin_errores(atajo):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("../app/dashboard.py", default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value(atajo).run()
    assert not at.exception, at.exception
    assert any("La facturación" in m.value for m in at.markdown)


@pytest.mark.skipif(not base_disponible(), reason="sin base cargada")
def test_pestana_metodo():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("../app/dashboard.py", default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert [t.label for t in at.tabs] == ["Descomposición", "Cómo se calcula"]
    metodo = at.tabs[1]
    assert len(metodo.latex) == 3
    assert any("no es el US" in m.value for m in metodo.markdown)
