"""Dashboard: descomposición de la variación de la facturación láctea exportada.

Correr: .venv/bin/streamlit run app/dashboard.py
Lee de Postgres con el usuario de solo lectura (DATABASE_URL_RO).
"""
from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import pandas as pd
import plotly.graph_objects as go
import psycopg
import streamlit as st

from src.consultas import celdas_periodos
from src.lmdi import EFECTOS, EFECTOS_DRILL, agrupar_otros, descomponer, drilldown
from src.tablero import (ATAJOS, DEFINICIONES, NOMBRES, destacadas, etiqueta_mes, etiqueta_periodo, excel,
                         meses_de, millones, num, periodos, texto_automatico)

# Colores (guía de visualización, par divergente validado): azul suma, rojo resta, gris totales.
AZUL, ROJO, GRIS = "#2370cd", "#dc3c3d", "#8a8a8a"
SERIES = ["#257de0", "#f47230", "#00b894"]  # categóricos 1-3, para los 3 efectos del drill-down
TINTA, TINTA_2, GRILLA, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
DESTACADO = "#fde68a"  # fondo de las celdas destacadas; va siempre con ★

st.set_page_config(page_title="Exportaciones lácteas: ¿por qué cambió la facturación?", layout="wide")


def url_ro() -> str:
    url = os.environ.get("DATABASE_URL_RO")
    if not url and (RAIZ / ".env").exists():
        for line in (RAIZ / ".env").read_text().splitlines():
            if line.startswith("DATABASE_URL_RO="):
                url = line.split("=", 1)[1].strip()
    return url or "postgresql://lacteos_ro:lacteos_ro@localhost:5433/lacteos"


@st.cache_data(ttl=3600)
def leer_meses() -> tuple[pd.DataFrame, dt.datetime | None, dict]:
    with psycopg.connect(url_ro()) as conn:
        meses = pd.DataFrame(conn.execute("SELECT mes, estado FROM meses ORDER BY mes").fetchall(),
                             columns=["mes", "estado"])
        ultima = conn.execute("SELECT max(cargado_en) FROM cargas").fetchone()[0]
        factores = dict(conn.execute(
            "SELECT producto, max(factor_litros) FROM productos GROUP BY producto").fetchall())
    return meses, ultima, factores


@st.cache_data(ttl=3600)
def leer_celdas(a: tuple, b: tuple) -> pd.DataFrame:
    with psycopg.connect(url_ro()) as conn:
        return celdas_periodos(conn, a, b)


def cascada(pasos: list[tuple[str, float, str, str]], titulo: str) -> go.Figure:
    """pasos: (etiqueta, valor, medida 'absolute'|'relative'|'total', definición para el tooltip)."""
    etiquetas = [p[0] for p in pasos]
    valores = [p[1] / 1e6 for p in pasos]
    medidas = [p[2] for p in pasos]
    textos = [f"{num(v, 1, True)} M" for v in valores]
    hover = [f"<b>{p[0]}</b><br>{t}<br><br>{p[3]}" for p, t in zip(pasos, textos)]
    fig = go.Figure(go.Waterfall(
        x=etiquetas, y=valores, measure=medidas, text=textos, textposition="outside",
        hovertext=hover, hoverinfo="text", cliponaxis=False,
        increasing=dict(marker=dict(color=AZUL)), decreasing=dict(marker=dict(color=ROJO)),
        totals=dict(marker=dict(color=GRIS)),
        connector=dict(line=dict(color=BASE, width=1)),
    ))
    # Cascada de efectos desde cero: arranca en 0 y termina en ΔV. Ninguna barra se distorsiona; la facturación
    # de A y B se muestra como números arriba del gráfico (ver docs/proceso/05_decisiones_fase3.md).
    fig.update_layout(
        title=dict(text=titulo, font=dict(color=TINTA, size=16)), height=440, showlegend=False,
        margin=dict(t=60, b=50, l=10, r=10), plot_bgcolor="white", paper_bgcolor="white",
        font=dict(color=TINTA_2), hoverlabel=dict(bgcolor="white", font_color=TINTA, align="left"),
        yaxis=dict(title="US$ millones", gridcolor=GRILLA, zeroline=True, zerolinecolor=BASE, zerolinewidth=1,
                   tickformat=",.0f"),
        xaxis=dict(tickfont=dict(color=TINTA), tickangle=0), separators=",.",
    )
    # margen para las etiquetas de afuera de las barras
    niveles = [0.0] + [sum(valores[:i + 1]) for i in range(len(valores) - 1)] + [valores[-1]]
    lo, hi = min(niveles), max(niveles)
    pad = 0.15 * max(hi - lo, 1e-9)
    fig.update_yaxes(range=[lo - pad, hi + pad])
    return fig


def totales(etiqueta_a: str, va: float, etiqueta_b: str, vb: float) -> None:
    """Facturación de A y de B como números, arriba de la cascada de efectos."""
    c1, c2, c3 = st.columns(3)
    c1.metric(etiqueta_a, f"US$ {num(va / 1e6)} M")
    c2.metric(etiqueta_b, f"US$ {num(vb / 1e6)} M")
    pct = f" ({num((vb / va - 1) * 100, 1, True)}%)" if va else ""
    c3.metric("Variación", f"{millones(vb - va)} M{pct}")


def tabla_fmt(df: pd.DataFrame, marcar: set | None = None):
    """Formatea en es-UY. US$ en millones, toneladas enteras, US$/t enteros. Resalta celdas destacadas."""
    cols_m = ["ΔV", "Volumen del producto", "Mezcla de destinos", "Precio"]
    sty = df.style.format({**{c: (lambda x: millones(x)) for c in cols_m if c in df},
                           **{c: (lambda x: x if isinstance(x, str) else "—" if pd.isna(x) else num(x, 0)) for c in
                              ["Toneladas A", "Toneladas B", "US$/t A", "US$/t B"] if c in df}}, na_rep="—")
    if marcar is not None and "★" in df:
        sty = sty.apply(lambda fila: [f"background-color: {DESTACADO}" if fila["★"] == "★" else ""] * len(fila),
                        axis=1)
    return sty


def columnas_tabla(d: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "ΔV": d["delta_v"], "Volumen del producto": d["volumen_producto"],
        "Mezcla de destinos": d["mezcla_destinos"], "Precio": d["precio"],
        "Toneladas A": d["q_a"], "Toneladas B": d["q_b"],
        # Streamlit muestra los nulos como "None" aunque el Styler los formatee: se ponen como texto.
        "US$/t A": d["usd_t_a"].astype(object).where(d["usd_t_a"].notna(), "—"),
        "US$/t B": d["usd_t_b"].astype(object).where(d["usd_t_b"].notna(), "—"),
    })


def metodo() -> None:
    """Pestaña explicativa: la fórmula y qué significa cada término, en lenguaje simple."""
    st.subheader("La idea")
    st.markdown(
        "La facturación es la suma, para cada producto y cada destino, de **toneladas × US\\$ por tonelada**. "
        "Las toneladas de cada combinación producto × destino se pueden escribir como una cadena de "
        "participaciones. Así la facturación queda como un producto de cuatro factores:")
    st.latex(r"V \;=\; \sum_{p,\,d}\; \underbrace{Q}_{\text{escala}} \times \underbrace{s_p}_{\text{mezcla de productos}}"
             r" \times \underbrace{s_{d|p}}_{\text{mezcla de destinos}} \times \underbrace{u_{pd}}_{\text{precio}}")
    st.markdown(
        "| Término | Qué es | Pregunta que contesta |\n"
        "|---|---|---|\n"
        "| **Q** | Toneladas totales exportadas: todos los lácteos, todos los destinos. | ¿Exportamos más o menos en total? |\n"
        "| **s<sub>p</sub>** | Participación del producto *p* en esas toneladas. | ¿Cambió **qué** exportamos? |\n"
        "| **s<sub>d\\|p</sub>** | Participación del destino *d* dentro de las toneladas del producto *p*. | "
        "Para cada producto, ¿cambió **a dónde** fue? |\n"
        "| **u<sub>pd</sub>** | US\\$ FOB por tonelada del producto *p* en el destino *d* (valor unitario). | "
        "Con todo lo demás igual, ¿cobramos más o menos por tonelada? |\n",
        unsafe_allow_html=True)
    st.caption("Q × s_p = toneladas del producto; × s_d|p = toneladas del producto en ese destino; "
               "× u_pd = US$ de esa combinación.")

    st.subheader("De la fórmula a las barras")
    st.markdown("La variación entre el período A y el B se reparte exactamente en cuatro efectos, uno por factor:")
    st.latex(r"\Delta V = V_B - V_A = \text{Escala} + \text{Mezcla de productos} + \text{Mezcla de destinos} + \text{Precio}")
    st.markdown("Cada efecto se calcula igual, cambiando solo el factor:")
    st.latex(r"\text{Efecto del factor } x \;=\; \sum_{p,\,d}\; \underbrace{L\!\left(V^{pd}_A,\,V^{pd}_B\right)}"
             r"_{\text{peso de la combinación en US\$}} \times \underbrace{\ln\frac{x_B}{x_A}}_{\text{cuánto cambió el factor}}")
    st.markdown(
        "- $\\ln(x_B/x_A)$ es, aproximadamente, el cambio porcentual del factor entre A y B.\n"
        "- $L(\\cdot)$ es la *media logarítmica*: un promedio entre lo que facturó la combinación en A y en B. "
        "Funciona como el peso en dólares de esa combinación.\n"
        "- Cada barra es entonces *cuánto cambió el factor × cuánto pesa en dólares*, sumado sobre todas las "
        "combinaciones. Como el logaritmo de un producto es la suma de los logaritmos, los cuatro efectos suman "
        "exactamente ΔV: no queda residuo sin explicar. El método se llama **LMDI-I aditivo** (Ang).")

    st.subheader("Qué dice cada barra")
    for k in EFECTOS:
        st.markdown(f"- **{NOMBRES[k]}:** {DEFINICIONES[k].format(unidad='kilo')}")

    st.subheader("Para leerlo bien")
    st.markdown(
        "- **El precio no es el US\\$/t promedio de todo lo exportado.** Ese promedio cambia por la suma de "
        "mezcla de productos, mezcla de destinos y precio. La barra de precio aísla solo el cambio de US\\$/t "
        "*dentro* de cada producto en cada destino.\n"
        "- **Las barras no se compensan entre sí.** Cada una se calcula por separado; una mezcla positiva no "
        "\"absorbe\" parte del precio.\n"
        "- **Producto primero.** La mezcla de destinos se mide dentro de cada producto: no compara destinos entre "
        "sí, sino cómo se repartió cada producto.\n"
        "- **Mezcla no es calidad del mercado.** Un destino con menor US\\$/t puede estar comprando otra "
        "especificación dentro del mismo código arancelario.\n"
        "- **Destinos ganados o perdidos.** Si un destino existe en un solo período, todo su ΔV va a mezcla de "
        "destinos (o a mezcla de productos si falta el producto entero).\n"
        "- **Al mirar un solo destino** en el detalle de un producto: *volumen del producto* (escala + mezcla "
        "de productos) es lo que le habría tocado si mantenía su porción del producto. El cambio real de "
        "toneladas de ese destino es **volumen del producto + mezcla de destinos**.\n"
        "- **Destinos chicos** (menos del umbral de las toneladas del producto en los dos períodos) se agrupan en "
        "«Otros» y se tratan como un solo destino.")


# ---------------------------------------------------------------- datos y controles
meses, ultima_carga, factores = leer_meses()
estado = dict(zip(meses.mes, meses.estado))
lista_meses = list(meses.mes)

st.title("Exportaciones lácteas de Uruguay: ¿por qué cambió la facturación?")
st.caption("Variación de la facturación entre dos períodos, descompuesta en escala, mezcla de productos, "
           "mezcla de destinos y precio.")

with st.sidebar:
    st.header("Períodos")
    incluir_incompleto = st.checkbox("Incluir el mes en curso (incompleto)", value=False)
    disponibles = [m for m in lista_meses if incluir_incompleto or estado[m] != "incompleto"]
    atajo = st.radio("Comparación", list(ATAJOS), format_func=ATAJOS.get, index=1)
    if atajo != "personalizado":
        ref = st.selectbox("Último mes del período", disponibles[::-1], format_func=lambda m: etiqueta_mes(m) + (
            " (provisorio)" if estado[m] == "provisorio" else " (incompleto)" if estado[m] == "incompleto" else ""))
        per_a, per_b = periodos(atajo, ref)
    else:
        st.markdown("**Período A (base)**")
        a0 = st.selectbox("Desde", disponibles, index=max(0, len(disponibles) - 24), format_func=etiqueta_mes, key="a0")
        a1 = st.selectbox("Hasta", [m for m in disponibles if m >= a0], format_func=etiqueta_mes, key="a1")
        st.markdown("**Período B**")
        b0 = st.selectbox("Desde", [m for m in disponibles if m > a1] or disponibles, format_func=etiqueta_mes, key="b0")
        b1 = st.selectbox("Hasta", [m for m in disponibles if m >= b0][::-1], format_func=etiqueta_mes, key="b1")
        per_a, per_b = (a0, a1), (b0, b1)

    st.header("Unidad")
    litros_ok = bool(factores) and all(v is not None for v in factores.values())
    unidad = st.radio("Cantidad en", ["Kilos", "Litros de leche equivalentes"], disabled=not litros_ok)
    if not litros_ok:
        st.caption("⚠ Litros equivalentes no disponible: faltan factores de conversión con fuente para todos los "
                   "productos. Además, LPD y manteca son coproductos de la misma leche.")

    with st.expander("Parámetros"):
        umbral = st.number_input("Agrupar en «Otros» destinos con menos de (% de las t del producto)",
                                 0.0, 10.0, 1.0, 0.5) / 100
        cobertura = st.slider("Destacar celdas que explican (% de Σ|ΔV|)", 50, 100, 80, 5) / 100
        maximo = st.number_input("Máximo de celdas destacadas", 1, 20, 5)

# ---------------------------------------------------------------- pestañas
tab_d, tab_m = st.tabs(["Descomposición", "Cómo se calcula"])
with tab_m:
    metodo()

with tab_d:
    # períodos incompletos o provisorios
    fuera = [m for m in meses_de(per_a) + meses_de(per_b) if m not in estado]
    if fuera:
        st.error(f"No hay datos para: {', '.join(etiqueta_mes(m) for m in fuera)}. Elegí otro período.")
        st.stop()
    prov = [m for m in meses_de(per_a) + meses_de(per_b) if estado[m] != "cerrado"]
    if prov:
        st.warning("⚠ El período incluye meses que todavía pueden cambiar: " + ", ".join(
            f"{etiqueta_mes(m)} ({estado[m]})" for m in prov) + ". Aduanas corrige los DUA hasta dos meses después.")

    factores_usados = {p: float(v) for p, v in factores.items()} if unidad.startswith("Litros") else None
    unidad_txt = "litro" if factores_usados else "kilo"

    celdas = agrupar_otros(leer_celdas(per_a, per_b).drop(columns="orden"), umbral)
    orden = (leer_celdas(per_a, per_b).groupby("producto")["orden"].min())
    res = descomponer(celdas, factores_usados)
    pp = res.por_producto.assign(orden=lambda d: d["producto"].map(orden)).sort_values("orden")

    # ---------------------------------------------------------------- cascada
    la, lb = etiqueta_periodo(per_a), etiqueta_periodo(per_b)
    a = res.agregado
    totales(f"Facturación {la}", a["v_a"], f"Facturación {lb}", a["v_b"])
    pasos = [(NOMBRES[k], a[k], "relative", DEFINICIONES[k].format(unidad=unidad_txt)) for k in EFECTOS]
    pasos += [("Variación total<br>(ΔV)", a["delta_v"], "total", "Facturación B − facturación A: la suma de los cuatro efectos.")]
    st.plotly_chart(cascada(pasos, f"De dónde salió la variación: {lb} contra {la}"), use_container_width=True)

    st.markdown(f"**{texto_automatico(res, unidad_txt)}**")

    # ---------------------------------------------------------------- tabla
    st.subheader("Por producto y destino")
    dest = destacadas(res.por_celda, cobertura, int(maximo))
    marcadas = set(zip(dest.producto, dest.destino))
    if len(dest):
        expl = dest["abs_dv"].sum() / res.por_celda["delta_v"].abs().sum()
        st.caption(f"★ Celdas destacadas: las {len(dest)} combinaciones producto × destino de mayor |ΔV|, que juntas "
                   f"explican el {num(expl * 100, 0)}% de la suma de |ΔV| de todas las celdas. "
                   "Volumen del producto = escala + mezcla de productos. US$ en millones.")

    tabla_p = columnas_tabla(pp).set_index(pp["producto"]).rename_axis("Producto")
    tabla_p.insert(0, "★", [("★" if any(p == q for q, _ in marcadas) else "") for p in tabla_p.index])
    sel = st.dataframe(tabla_fmt(tabla_p), use_container_width=True, on_select="rerun", selection_mode="single-row",
                       key="tabla_productos")
    st.caption("Elegí una fila para ver el detalle del producto abajo, o abrí cada producto para ver sus destinos.")

    for prod in pp["producto"]:
        sub = res.por_celda[res.por_celda["producto"] == prod].copy()
        sub = sub.reindex(sub["delta_v"].abs().sort_values(ascending=False).index)
        t = columnas_tabla(sub).set_index(sub["destino"]).rename_axis("Destino")
        t.insert(0, "★", ["★" if (prod, d) in marcadas else "" for d in t.index])
        n_m = (t["★"] == "★").sum()
        with st.expander(f"{prod}: ΔV {millones(pp.set_index('producto').loc[prod, 'delta_v'])} M"
                         + (f" · ★ {n_m} destacada{'s' if n_m > 1 else ''}" if n_m else ""), expanded=bool(n_m)):
            st.dataframe(tabla_fmt(t, marcadas), use_container_width=True, height=35 * (len(t) + 1) + 3)

    # ---------------------------------------------------------------- drill-down
    st.subheader("Detalle de un producto")
    filas = sel.selection.rows if sel and sel.selection else []
    por_defecto = pp.loc[pp["delta_v"].abs().idxmax(), "producto"]
    elegido_tabla = tabla_p.index[filas[0]] if filas else None
    productos = list(pp["producto"])
    prod = st.selectbox("Producto", productos,
                        index=productos.index(elegido_tabla or por_defecto), key=f"drill_{elegido_tabla}")
    d = drilldown(celdas, prod)
    da = d.agregado
    nombres_d = {"volumen_producto": "Volumen del producto", "mezcla_destinos": "Mezcla de destinos", "precio": "Precio"}
    defs_d = {"volumen_producto": "Cuánto explica el cambio de toneladas del producto, con su mezcla de destinos y "
                                  "valores unitarios constantes.",
              "mezcla_destinos": DEFINICIONES["mezcla_destinos"], "precio": DEFINICIONES["precio"].format(unidad="kilo")}
    pasos_d = [(nombres_d[k].replace(" de", "<br>de", 1).replace(" del", "<br>del", 1), da[k], "relative", defs_d[k])
                for k in EFECTOS_DRILL]
    pasos_d += [("Variación total<br>(ΔV)", da["delta_v"], "total", f"Facturación B − facturación A de {prod}.")]
    totales(f"{prod} {la}", da["v_a"], f"{prod} {lb}", da["v_b"])
    c1, c2 = st.columns([1, 1])
    c1.plotly_chart(cascada(pasos_d, f"{prod}: {lb} contra {la}"), use_container_width=True)

    pc = d.por_celda.reindex(d.por_celda["delta_v"].abs().sort_values().index)
    fig = go.Figure()
    for k, color in zip(EFECTOS_DRILL, SERIES):
        fig.add_bar(y=pc["destino"], x=pc[k] / 1e6, name=nombres_d[k], orientation="h", marker_color=color,
                    hovertemplate="<b>%{y}</b><br>" + nombres_d[k] + ": %{x:+.2f} M<extra></extra>")
    fig.update_layout(barmode="relative", title=dict(text=f"{prod}: efectos por destino (US$ M)", font=dict(color=TINTA, size=16)),
                      height=max(320, 34 * len(pc) + 120), plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(color=TINTA_2), bargap=0.35, margin=dict(t=60, b=40, l=10, r=10),
                      legend=dict(orientation="h", y=-0.12), hoverlabel=dict(bgcolor="white", font_color=TINTA),
                      xaxis=dict(gridcolor=GRILLA, zerolinecolor=BASE), yaxis=dict(tickfont=dict(color=TINTA)))
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    c2.plotly_chart(fig, use_container_width=True)

    # ---------------------------------------------------------------- descarga
    parametros = {"período A": la, "período B": lb, "unidad": unidad, "umbral Otros": umbral,
                  "cobertura destacadas": cobertura, "máximo destacadas": int(maximo),
                  "meses no cerrados en el período": ", ".join(f"{etiqueta_mes(m)} ({estado[m]})" for m in prov) or "ninguno",
                  "última carga": str(ultima_carga), "método": "LMDI-I aditivo, producto primero; ceros por límite exacto"}
    st.download_button("Descargar en Excel (tabla y efectos)", excel(res, parametros),
                       file_name=f"descomposicion_{per_b[1]:%Y%m}_{atajo}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # ---------------------------------------------------------------- pie
    st.divider()
    st.caption(
        "**Fuente:** Dirección Nacional de Aduanas, DUA de exportación (FTP público), capítulos NCM 0401–0406, régimen 40 "
        "subrégimen 41; validado contra los informes de INALE. Datos de exportadores no se cargan. "
        f"**Última carga:** {ultima_carga:%d/%m/%Y %H:%M} UTC. "
        "**Método:** LMDI-I aditivo (Ang), identidad V = Q × s_producto × s_destino|producto × valor unitario. "
        "El efecto precio es el cambio del **valor unitario** (US$ FOB por kilo) de cada producto en cada destino, no un "
        "precio de mercado. La fecha es la de **solicitud** del DUA, no la de embarque. Los destinos con menos del "
        f"{num(umbral * 100, 1)}% de las toneladas del producto en los dos períodos se agrupan en «Otros». Los destinos "
        "ganados o perdidos se asignan enteros a mezcla de destinos (límite exacto del tratamiento de ceros de Ang y Liu)."
    )
