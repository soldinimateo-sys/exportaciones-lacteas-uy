"""Tests de la descomposición LMDI con datos sintéticos."""
import numpy as np
import pandas as pd
import pytest

from src.lmdi import EFECTOS, EFECTOS_DRILL, L, agrupar_otros, descomponer, drilldown

TOL = 1e-6


def celdas(filas):
    return pd.DataFrame(filas, columns=["producto", "destino", "q_a", "v_a", "q_b", "v_b"])


@pytest.fixture
def sintetico():
    rng = np.random.default_rng(7)
    filas = []
    for p in ["LPE", "LPD", "Quesos", "Manteca"]:
        for d in ["Argelia", "Brasil", "China", "México", "Rusia"]:
            qa, qb = rng.uniform(50, 5000, 2)
            filas.append((p, d, qa, qa * rng.uniform(2.5, 6.5), qb, qb * rng.uniform(2.5, 6.5)))
    # celdas que existen en un solo período (ceros)
    filas.append(("LPE", "Senegal", 0.0, 0.0, 300.0, 1100.0))
    filas.append(("Quesos", "Japón", 120.0, 700.0, 0.0, 0.0))
    return celdas(filas)


FACTORES = {"LPE": 7.6, "LPD": 11.0, "Quesos": 9.5, "Manteca": 21.0}


def test_media_logaritmica():
    assert L(5.0, 5.0) == pytest.approx(5.0)
    assert L(4.0, 2.0) == pytest.approx(2.0 / np.log(2.0))
    assert L(2.0, 4.0) == pytest.approx(L(4.0, 2.0))


@pytest.mark.parametrize("factores", [None, FACTORES])
def test_suma_de_efectos_da_delta_v(sintetico, factores):
    r = descomponer(sintetico, factores)
    assert sum(r.agregado[k] for k in EFECTOS) == pytest.approx(r.agregado["delta_v"], abs=TOL)
    pp = r.por_producto
    assert np.allclose(pp[EFECTOS].sum(axis=1), pp["delta_v"], atol=TOL)
    assert np.allclose(r.por_celda[EFECTOS].sum(axis=1), r.por_celda["delta_v"], atol=TOL)


def test_precio_y_mezcla_de_destinos_no_dependen_de_f(sintetico):
    kg, lt = descomponer(sintetico), descomponer(sintetico, FACTORES)
    for k in ("precio", "mezcla_destinos"):
        assert np.allclose(kg.por_celda[k], lt.por_celda[k], atol=TOL)


def test_volumen_del_producto_no_depende_de_f(sintetico):
    kg, lt = descomponer(sintetico), descomponer(sintetico, FACTORES)
    assert np.allclose(kg.por_producto["volumen_producto"], lt.por_producto["volumen_producto"], atol=TOL)
    # pero escala y mezcla de productos por separado sí cambian
    assert not np.isclose(kg.agregado["escala"], lt.agregado["escala"])


def test_faltan_factores_no_permite_litros(sintetico):
    with pytest.raises(ValueError, match="faltan factores"):
        descomponer(sintetico, {"LPE": 7.6})


def test_drilldown_suma_su_delta_v_y_coincide_con_4_efectos(sintetico):
    r4 = descomponer(sintetico).por_producto.set_index("producto")
    for p in ["LPE", "LPD", "Quesos", "Manteca"]:
        d = drilldown(sintetico, p)
        assert sum(d.agregado[k] for k in EFECTOS_DRILL) == pytest.approx(d.agregado["delta_v"], abs=TOL)
        assert d.agregado["delta_v"] == pytest.approx(r4.loc[p, "delta_v"], abs=TOL)
        for k in EFECTOS_DRILL:
            assert d.agregado[k] == pytest.approx(r4.loc[p, k], abs=1e-4)


def test_ejemplo_de_control():
    # LPE 100 t a 4 y queso 20 t a 5; en B, LPE 80 t y el resto igual. En kilos: escala −83,6,
    # mezcla de productos +3,6, total −80.
    c = celdas([("LPE", "X", 100, 400, 80, 320), ("Quesos", "X", 20, 100, 20, 100)])
    r = descomponer(c)
    assert r.agregado["delta_v"] == pytest.approx(-80)
    assert round(r.agregado["escala"], 1) == -83.6
    assert round(r.agregado["mezcla_productos"], 1) == 3.6
    assert r.agregado["mezcla_destinos"] == pytest.approx(0, abs=TOL)
    assert r.agregado["precio"] == pytest.approx(0, abs=TOL)


def test_agrupar_otros():
    c = celdas([
        ("LPE", "Argelia", 980, 1, 950, 1),
        ("LPE", "Chico", 5, 1, 5, 1),        # < 1% en los dos períodos → Otros
        ("LPE", "Crece", 5, 1, 40, 1),       # < 1% en A pero ≥ 1% en B → se mantiene
        ("LPE", "Chico2", 5, 1, 0, 0),       # → Otros
        ("Quesos", "Chico", 50, 1, 50, 1),   # en quesos es grande → se mantiene
    ])
    g = agrupar_otros(c, 0.01)
    lpe = g[g.producto == "LPE"].set_index("destino")
    assert set(lpe.index) == {"Argelia", "Crece", "Otros"}
    assert lpe.loc["Otros", "q_a"] == 10 and lpe.loc["Otros", "q_b"] == 5
    assert "Chico" in set(g[g.producto == "Quesos"].destino)
    assert g[["q_a", "q_b"]].sum().tolist() == c[["q_a", "q_b"]].sum().tolist()


# --- Ceros: límite exacto (ε → 0) ---

def lmdi_eps_ingenuo(c, eps):
    """Implementación independiente y literal de Ang y Liu: reemplaza 0 por ε en Q y V."""
    q = {p: np.where(c[f"q_{p}"] > 0, c[f"q_{p}"], eps) for p in "ab"}
    v = {p: np.where(c[f"v_{p}"] > 0, c[f"v_{p}"], eps) for p in "ab"}
    x = {}
    for p in "ab":
        qp = pd.Series(q[p]).groupby(c["producto"].to_numpy()).transform("sum").to_numpy()
        x[p] = dict(Q=q[p].sum(), s_p=qp / q[p].sum(), s_dp=q[p] / qp, p=v[p] / q[p])
    w = L(v["b"], v["a"])
    return {k: float((w * np.log(x["b"][kk] / x["a"][kk])).sum())
            for k, kk in zip(EFECTOS, ("Q", "s_p", "s_dp", "p"))}


def test_destino_nuevo_sin_cambio_de_precio_no_tiene_efecto_precio():
    # Argelia igual en A y B; Senegal aparece en B al mismo precio. Ningún precio cambió.
    c = celdas([("LPE", "Argelia", 1000, 4.0e6, 1000, 4.0e6), ("LPE", "Senegal", 0, 0, 100, 0.4e6)])
    r = descomponer(c)
    assert r.agregado["precio"] == pytest.approx(0, abs=TOL)
    assert r.agregado["delta_v"] == pytest.approx(0.4e6)
    senegal = r.por_celda.set_index("destino").loc["Senegal"]
    assert senegal["mezcla_destinos"] == pytest.approx(0.4e6) and senegal["un_periodo"]
    # con ε fijo = 1e-10 aparecería un efecto precio espurio
    assert abs(lmdi_eps_ingenuo(c, 1e-10)["precio"]) > 0.05e6


def test_limite_exacto_es_el_limite_de_eps(sintetico):
    exacto = descomponer(sintetico).agregado
    err = {e: max(abs(lmdi_eps_ingenuo(sintetico, e)[k] - exacto[k]) for k in EFECTOS) for e in (1e-10, 1e-100, 1e-300)}
    assert err[1e-300] < err[1e-100] < err[1e-10]           # se acerca a medida que ε → 0
    assert err[1e-300] < 0.02 * abs(exacto["delta_v"]) + 50  # y queda cerca


def test_producto_que_falta_entero_va_a_mezcla_de_productos():
    c = celdas([("LPE", "Argelia", 100, 400, 100, 400), ("Quesos", "Brasil", 0, 0, 20, 100)])
    r = descomponer(c)
    lpe = r.por_celda.set_index("producto").loc["LPE"]
    assert lpe["delta_v"] == 0 and lpe["precio"] == pytest.approx(0, abs=TOL)
    q = r.por_celda.set_index("producto").loc["Quesos"]
    assert q["mezcla_productos"] == pytest.approx(100) and q["mezcla_destinos"] == 0 and q["precio"] == 0
    assert sum(r.agregado[k] for k in EFECTOS) == pytest.approx(r.agregado["delta_v"], abs=TOL)
    d = drilldown(c, "Quesos")
    assert d.agregado["volumen_producto"] == pytest.approx(100)
