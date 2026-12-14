"""Descomposición LMDI-I aditiva de la variación de la facturación entre dos períodos.

Celdas c = (producto p, destino d), con cantidad Q_pd y facturación V_pd en los períodos A y B.

Identidad (producto primero, 4 factores):
    V_pd = Q × s_p × s_d|p × p_pd
    Q = Σ Q_pd^u        cantidad total, en la unidad elegida (Q_pd^u = f_p × Q_pd)
    s_p = Q_p / Q        participación del producto en la cantidad total
    s_d|p = Q_pd / Q_p   participación del destino dentro del producto
    p_pd = V_pd / Q_pd^u valor unitario de la celda

LMDI-I aditivo:
    L(a, b) = (a − b) / (ln a − ln b), con L(a, a) = a
    efecto_k = Σ_c L(V_c^B, V_c^A) × ln(x_k,c^B / x_k,c^A)
La suma de los cuatro efectos es exactamente ΔV (descomposición sin residuo).

Ceros: una celda que existe en un solo período (Q = V = 0 en el otro) no tiene precio ni participación en ese
período. Ang y Liu (2007) reemplazan 0 por ε y hacen ε → 0. Se usa directamente ese límite, que es exacto:
  - si el producto existe en los dos períodos, todo el ΔV de la celda va a mezcla de destinos;
  - si el producto entero falta en un período, todo el ΔV va a mezcla de productos.
Con ε fijo (por ejemplo 1e-10) el ajuste converge muy despacio y le asigna al efecto precio una parte de los
destinos ganados o perdidos, porque inventa un precio ε/ε = 1 para el período sin ventas. Ver
docs/decisiones-datos.md, sección Método. ε solo se usa como resguardo en celdas con cantidad pero sin valor
(o al revés), que no deberían existir.

Unidades: f_p = 1 (kilos; da lo mismo kilos que toneladas, porque un factor común se cancela) o el factor de
litros equivalentes de cada producto. Si falta el factor de algún producto, la opción de litros no está disponible.
Precio y mezcla de destinos no dependen de f_p; escala y mezcla de productos sí, pero su suma (volumen del
producto) no.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

EPS = 1e-10
EFECTOS = ["escala", "mezcla_productos", "mezcla_destinos", "precio"]
EFECTOS_DRILL = ["volumen_producto", "mezcla_destinos", "precio"]
OTROS = "Otros"


def L(a, b):
    """Media logarítmica, vectorizada. L(a, a) = a."""
    a = np.asarray(a, dtype=float); b = np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (a - b) / (np.log(a) - np.log(b))
    return np.where(np.isclose(a, b, rtol=1e-12, atol=0), a, out)


def agrupar_otros(celdas: pd.DataFrame, umbral: float = 0.01) -> pd.DataFrame:
    """Agrupa en "Otros" los destinos de cada producto con menos de `umbral` de las toneladas del producto
    en los dos períodos.

    `celdas`: columnas producto, destino, q_a, v_a, q_b, v_b (una fila por producto × destino).
    Un destino que supera el umbral en al menos un período se mantiene.
    """
    c = celdas.copy()
    tot = c.groupby("producto")[["q_a", "q_b"]].transform("sum")
    with np.errstate(divide="ignore", invalid="ignore"):
        sh_a = np.where(tot.q_a > 0, c.q_a / tot.q_a, 0.0)
        sh_b = np.where(tot.q_b > 0, c.q_b / tot.q_b, 0.0)
    chico = (sh_a < umbral) & (sh_b < umbral)
    c.loc[chico, "destino"] = OTROS
    return c.groupby(["producto", "destino"], as_index=False, sort=False)[["q_a", "v_a", "q_b", "v_b"]].sum()


def _factores(productos, factores: dict | None) -> np.ndarray:
    if factores is None:
        return np.ones(len(productos))
    faltan = sorted(set(productos) - {p for p, f in factores.items() if f is not None})
    if faltan:
        raise ValueError(f"faltan factores de litros para: {faltan}")
    return np.array([float(factores[p]) for p in productos])


@dataclass
class Resultado:
    agregado: dict
    por_celda: pd.DataFrame
    por_producto: pd.DataFrame


def _logs(c: pd.DataFrame, f: np.ndarray, eps: float, por_producto: bool) -> dict:
    """Logaritmos de los factores en A y B. Los totales usan las cantidades reales (límite ε → 0)."""
    r = {}
    for per in ("a", "b"):
        q_real = c[f"q_{per}"].to_numpy(float) * f
        q = np.where(q_real > 0, q_real, eps)
        v = np.where(c[f"v_{per}"] > 0, c[f"v_{per}"].to_numpy(float), eps)
        q_p = pd.Series(q_real).groupby(c["producto"].to_numpy()).transform("sum").to_numpy()
        q_p = np.where(q_p > 0, q_p, eps)
        if por_producto:  # drill-down: V = Q_p × s_d|p × p
            r[per] = dict(v=v, Qp=q_p, s_dp=q / q_p, p=v / q)
        else:             # V = Q × s_p × s_d|p × p
            Q = q_real.sum()
            r[per] = dict(v=v, Q=np.full(len(c), Q), s_p=q_p / Q, s_dp=q / q_p, p=v / q)
    return r


def _un_periodo(c: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Celdas que existen en un solo período, y si su producto falta entero en ese otro período."""
    nada_a = (c.q_a <= 0) & (c.v_a <= 0)
    nada_b = (c.q_b <= 0) & (c.v_b <= 0)
    un_periodo = (nada_a ^ nada_b).to_numpy()
    prod_q = c.groupby("producto")[["q_a", "q_b"]].transform("sum")
    falta_producto = ((nada_a & (prod_q.q_a <= 0)) | (nada_b & (prod_q.q_b <= 0))).to_numpy()
    return un_periodo, falta_producto


def _efectos(c: pd.DataFrame, f: np.ndarray, eps: float, nombres: list[str], claves: tuple[str, ...],
             efecto_destino: str, efecto_producto: str, por_producto: bool) -> pd.DataFrame:
    r = _logs(c, f, eps, por_producto)
    w = L(r["b"]["v"], r["a"]["v"])
    dv = (c["v_b"] - c["v_a"]).to_numpy(float)
    un_periodo, falta_producto = _un_periodo(c)
    for k, x in zip(nombres, claves):
        e = w * np.log(r["b"][x] / r["a"][x])
        e = np.where(un_periodo, 0.0, e)  # límite exacto para las celdas de un solo período
        if k == efecto_destino:
            e = e + np.where(un_periodo & ~falta_producto, dv, 0.0)
        if k == efecto_producto:
            e = e + np.where(un_periodo & falta_producto, dv, 0.0)
        c[k] = e
    c["delta_v"] = dv
    c["un_periodo"] = un_periodo
    with np.errstate(divide="ignore", invalid="ignore"):
        c["usd_t_a"] = np.where(c.q_a > 0, c.v_a / c.q_a, np.nan)
        c["usd_t_b"] = np.where(c.q_b > 0, c.v_b / c.q_b, np.nan)
    return c


def _agregado(c: pd.DataFrame, nombres: list[str]) -> dict:
    a = {"v_a": float(c.v_a.sum()), "v_b": float(c.v_b.sum()), "delta_v": float(c.delta_v.sum()),
         **{k: float(c[k].sum()) for k in nombres}}
    a["residuo"] = a["delta_v"] - sum(a[k] for k in nombres)
    return a


def descomponer(celdas: pd.DataFrame, factores: dict | None = None, eps: float = EPS) -> Resultado:
    """Descomposición de 4 efectos.

    `celdas`: columnas producto, destino, q_a, v_a, q_b, v_b. Cantidades en toneladas, valores en US$.
    `factores`: None (kilos) o {producto: litros por kg}.
    """
    c = celdas.reset_index(drop=True).copy()
    f = _factores(c["producto"], factores)
    c = _efectos(c, f, eps, EFECTOS, ("Q", "s_p", "s_dp", "p"), "mezcla_destinos", "mezcla_productos", False)
    c["volumen_producto"] = c["escala"] + c["mezcla_productos"]
    cols = ["delta_v", *EFECTOS, "volumen_producto", "q_a", "q_b", "v_a", "v_b"]
    pp = c.groupby("producto", as_index=False, sort=False)[cols].sum()
    pp["usd_t_a"] = pp.v_a / pp.q_a.where(pp.q_a > 0)
    pp["usd_t_b"] = pp.v_b / pp.q_b.where(pp.q_b > 0)
    return Resultado(_agregado(c, EFECTOS), c, pp)


def drilldown(celdas: pd.DataFrame, producto: str, eps: float = EPS) -> Resultado:
    """Descomposición de un producto en 3 efectos: V_pd = Q_p × s_d|p × p_pd.

    No depende de la unidad (f_p es constante dentro del producto). Los efectos coinciden con la suma por
    destino de la descomposición de 4 efectos: volumen_producto = escala + mezcla de productos.
    """
    c = celdas[celdas["producto"] == producto].reset_index(drop=True).copy()
    c = _efectos(c, np.ones(len(c)), eps, EFECTOS_DRILL, ("Qp", "s_dp", "p"), "mezcla_destinos",
                 "volumen_producto", True)
    agregado = _agregado(c, EFECTOS_DRILL)
    pp = pd.DataFrame([{"producto": producto, **{k: agregado[k] for k in ("delta_v", *EFECTOS_DRILL)}}])
    return Resultado(agregado, c, pp)
