"""Lógica del dashboard: períodos, formato, celdas destacadas, texto automático y Excel."""
import datetime as dt
import io

import pandas as pd
import pytest

from src.lmdi import descomponer
from src.tablero import destacadas, etiqueta_periodo, excel, num, periodos, texto_automatico

D = dt.date


def test_periodos():
    assert periodos("mes", D(2026, 9, 1)) == ((D(2025, 9, 1), D(2025, 9, 1)), (D(2026, 9, 1), D(2026, 9, 1)))
    assert periodos("acumulado", D(2026, 9, 1)) == ((D(2025, 1, 1), D(2025, 9, 1)), (D(2026, 1, 1), D(2026, 9, 1)))
    assert periodos("12m", D(2026, 9, 1)) == ((D(2024, 10, 1), D(2025, 9, 1)), (D(2025, 10, 1), D(2026, 9, 1)))
    assert periodos("12m", D(2026, 12, 1))[1] == (D(2026, 1, 1), D(2026, 12, 1))


def test_etiquetas_y_numeros():
    assert etiqueta_periodo((D(2026, 1, 1), D(2026, 9, 1))) == "ene–sep 2026"
    assert etiqueta_periodo((D(2025, 10, 1), D(2026, 9, 1))) == "oct 2025–sep 2026"
    assert num(-12345.678, 1) == "−12.345,7" and num(8.0, 0, True) == "+8" and num(-0.01, 1) == "0,0"


def celdas(filas):
    return pd.DataFrame(filas, columns=["producto", "destino", "q_a", "v_a", "q_b", "v_b"])


def test_destacadas_cobertura_y_maximo():
    pc = pd.DataFrame({"producto": list("abcdefg"), "destino": "x",
                       "delta_v": [50, -30, 10, 5, 3, 1, 1]})  # Σ|ΔV| = 100
    d = destacadas(pc, 0.8, 5)
    assert list(d.producto) == ["a", "b"]           # 50 + 30 = 80% → alcanza con 2
    assert list(destacadas(pc, 0.95, 5).producto) == ["a", "b", "c", "d"]  # 95%
    assert len(destacadas(pc, 1.0, 5)) == 5         # tope


def test_texto_automatico_del_ejemplo_de_control():
    # ejemplo de la especificación, escalado a US$ millones
    c = celdas([("LPE", "X", 100, 400e6, 80, 320e6), ("Quesos", "X", 20, 100e6, 20, 100e6)])
    t = texto_automatico(descomponer(c))
    assert t.startswith("La facturación bajó US$ 80,0 M (−16,0%), de US$ 500,0 M a US$ 420,0 M.")
    assert "Volumen del producto: −80,0 M, sobre todo LPE (−80,0 M)." in t
    assert "por composición entre productos subió el valor promedio por kilo (+3,6 M)" in t
    assert "Precio: 0,0 M." in t and "mejoró" not in t and "empeoró" not in t


def test_excel_tiene_las_hojas_y_cierra():
    c = celdas([("LPE", "X", 100, 400, 80, 320), ("Quesos", "Y", 20, 100, 25, 130)])
    r = descomponer(c)
    hojas = pd.read_excel(io.BytesIO(excel(r, {"período A": "a"})), sheet_name=None)
    assert set(hojas) == {"Parámetros", "Efectos", "Por producto", "Producto x destino"}
    pd_ = hojas["Producto x destino"]
    assert pd_[["escala_usd", "mezcla_productos_usd", "mezcla_destinos_usd", "precio_usd"]].sum(axis=1).sum() == \
        pytest.approx(pd_["dv_usd"].sum())
