"""Lógica del dashboard que no depende de Streamlit: períodos, texto automático, celdas destacadas y Excel."""
from __future__ import annotations

import datetime as dt
import io

import pandas as pd

from src.lmdi import EFECTOS, Resultado

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
ATAJOS = {
    "mes": "Mes contra el mismo mes del año anterior",
    "acumulado": "Acumulado del año contra el mismo período",
    "12m": "12 meses móviles contra los 12 anteriores",
    "personalizado": "Personalizado",
}
NOMBRES = {
    "escala": "Escala",
    "mezcla_productos": "Mezcla de productos",
    "mezcla_destinos": "Mezcla de destinos",
    "precio": "Precio",
    "volumen_producto": "Volumen del producto",
    "delta_v": "ΔV",
}
DEFINICIONES = {
    "escala": "Cuánto explica que se exportara más o menos cantidad total, con la composición y los valores "
              "unitarios de cada celda constantes.",
    "mezcla_productos": "Cuánto explica el cambio de composición entre productos de distinto valor por {unidad}: "
                        "sube si gana peso un producto de mayor valor promedio.",
    "mezcla_destinos": "Cuánto explica el cambio de destinos dentro de cada producto, incluidos los destinos "
                       "ganados o perdidos.",
    "precio": "Cuánto explica el cambio del valor unitario (US$ por {unidad}) de cada producto en cada destino. "
              "Es valor unitario, no precio de mercado.",
}


# --- meses y períodos ---

def sumar_meses(m: dt.date, n: int) -> dt.date:
    k = m.year * 12 + (m.month - 1) + n
    return dt.date(k // 12, k % 12 + 1, 1)


def periodos(atajo: str, ref: dt.date) -> tuple[tuple[dt.date, dt.date], tuple[dt.date, dt.date]]:
    """Períodos A (base) y B (comparado) para un atajo, con `ref` = último mes de B."""
    if atajo == "mes":
        b = (ref, ref)
    elif atajo == "acumulado":
        b = (dt.date(ref.year, 1, 1), ref)
    elif atajo == "12m":
        b = (sumar_meses(ref, -11), ref)
    else:
        raise ValueError(atajo)
    a = (sumar_meses(b[0], -12), sumar_meses(b[1], -12))
    return a, b


def etiqueta_mes(m: dt.date) -> str:
    return f"{MESES[m.month - 1]} {m.year}"


def etiqueta_periodo(p: tuple[dt.date, dt.date]) -> str:
    a, b = p
    if a == b:
        return etiqueta_mes(a)
    if a.year == b.year:
        return f"{MESES[a.month - 1]}–{MESES[b.month - 1]} {b.year}"
    return f"{etiqueta_mes(a)}–{etiqueta_mes(b)}"


def meses_de(p: tuple[dt.date, dt.date]) -> list[dt.date]:
    out, m = [], p[0]
    while m <= p[1]:
        out.append(m)
        m = sumar_meses(m, 1)
    return out


# --- formato ---

def num(x: float, dec: int = 1, signo: bool = False) -> str:
    """Número con formato es-UY: coma decimal, punto de miles y signo menos tipográfico."""
    s = f"{abs(x):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if x < 0 and s.strip("0,.") != "":
        return "−" + s
    return ("+" + s) if signo and s.strip("0,.") != "" else s


def millones(x: float, signo: bool = True) -> str:
    return num(x / 1e6, 1, signo)


# --- celdas destacadas ---

def destacadas(por_celda: pd.DataFrame, cobertura: float = 0.8, maximo: int = 5) -> pd.DataFrame:
    """Celdas producto × destino de mayor |ΔV| que juntas explican `cobertura` de Σ|ΔV|, con un máximo."""
    c = por_celda.assign(abs_dv=por_celda["delta_v"].abs()).sort_values("abs_dv", ascending=False)
    total = c["abs_dv"].sum()
    if total == 0:
        return c.head(0)
    acum = c["abs_dv"].cumsum() / total
    n = int((acum < cobertura).sum()) + 1  # la primera que alcanza la cobertura entra
    return c.head(min(n, maximo)).assign(cobertura_acum=acum.head(min(n, maximo)))


# --- texto automático (plantilla, sin IA) ---

def _principal(por_producto: pd.DataFrame, col: str, total: float) -> str:
    """'sobre todo LPE (−8,0 M)': el producto que más aporta en el sentido del total."""
    if abs(total) < 1e-9:
        return ""
    mismo = por_producto[por_producto[col] * total > 0]
    if mismo.empty:
        return ""
    fila = mismo.loc[mismo[col].abs().idxmax()]
    return f", sobre todo {fila['producto']} ({millones(fila[col])} M)"


def texto_automatico(r: Resultado, unidad: str = "kilo") -> str:
    a = r.agregado
    dv, va = a["delta_v"], a["v_a"]
    verbo = "subió" if dv > 0 else "bajó" if dv < 0 else "no cambió"
    pct = f" ({num(dv / va * 100, 1, True)}%)" if va else ""
    pp = r.por_producto
    vol = a["escala"] + a["mezcla_productos"]
    partes = [
        f"La facturación {verbo} US$ {num(abs(dv) / 1e6)} M{pct}, de US$ {num(va / 1e6)} M a US$ {num(a['v_b'] / 1e6)} M.",
        f"Volumen del producto: {millones(vol)} M{_principal(pp, 'volumen_producto', vol)}.",
    ]
    mp = a["mezcla_productos"]
    if abs(mp) >= 0.05e6:
        sentido = "subió" if mp > 0 else "bajó"
        partes.append(f"Dentro de ese volumen, por composición entre productos {sentido} el valor promedio por "
                      f"{unidad} ({millones(mp)} M).")
    partes.append(f"Precio: {millones(a['precio'])} M{_principal(pp, 'precio', a['precio'])}.")
    partes.append(f"Destinos: {millones(a['mezcla_destinos'])} M"
                  f"{_principal(pp, 'mezcla_destinos', a['mezcla_destinos'])}.")
    return " ".join(partes)


# --- Excel ---

def excel(r: Resultado, parametros: dict) -> bytes:
    buf = io.BytesIO()
    agregado = pd.DataFrame(
        [("Facturación A", r.agregado["v_a"]), *[(NOMBRES[k], r.agregado[k]) for k in EFECTOS],
         ("Facturación B", r.agregado["v_b"]), ("ΔV", r.agregado["delta_v"])],
        columns=["concepto", "usd"])
    cols = {"producto": "producto", "delta_v": "dv_usd", "volumen_producto": "volumen_producto_usd",
            "escala": "escala_usd", "mezcla_productos": "mezcla_productos_usd",
            "mezcla_destinos": "mezcla_destinos_usd", "precio": "precio_usd", "q_a": "toneladas_a",
            "q_b": "toneladas_b", "v_a": "usd_a", "v_b": "usd_b", "usd_t_a": "usd_por_t_a", "usd_t_b": "usd_por_t_b"}
    orden_celda = ["producto", "destino", *[c for c in cols if c != "producto"]]
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(list(parametros.items()), columns=["parámetro", "valor"]).to_excel(
            xw, sheet_name="Parámetros", index=False)
        agregado.to_excel(xw, sheet_name="Efectos", index=False)
        r.por_producto[list(cols)].rename(columns=cols).to_excel(xw, sheet_name="Por producto", index=False)
        r.por_celda[orden_celda].rename(columns=cols).to_excel(xw, sheet_name="Producto x destino", index=False)
    return buf.getvalue()
