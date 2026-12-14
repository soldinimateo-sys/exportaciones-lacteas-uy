"""Conciliación INALE contra DUA (fase 0, tarea 5).

Lee data/control/inale.csv y data/interim/snapshots.csv.gz (salida de reproducir_historia.py).
Compara por producto y mes (y acumulado del año) las toneladas y la facturación, bajo varias definiciones:
  - LPE con y sin crema en polvo (0402.21.30, 0402.29.30)
  - Manteca con y sin aceite de manteca / butter oil (0405.90)
  - solo subrégimen 41 contra todo el régimen 40
  - datos corregidos (estado final) contra lo que se sabía al publicar INALE (snapshot del mes de publicación)
Salida: data/control/conciliacion_fase0.csv y tablas por pantalla.
"""
import pandas as pd

pd.set_option("display.width", 250)
CREMA_POLVO = ("0402213000", "0402293000")


def clasificar(ncm: str, crema_en_lpe: bool, butteroil_en_manteca: bool) -> str | None:
    if ncm.startswith(("040221", "040229")):
        if ncm in CREMA_POLVO and not crema_en_lpe:
            return "Otros lácteos"
        return "LPE"
    if ncm.startswith("040210"):
        return "LPD"
    if ncm.startswith("0406"):
        return "Quesos"
    if ncm.startswith("040510"):
        return "Manteca"
    if ncm.startswith("040590") and butteroil_en_manteca:
        return "Manteca"
    if ncm[:4] in ("0401", "0402", "0403", "0404", "0405"):
        return "Otros lácteos"
    return "Chequeo " + ncm[:4]


snap = pd.read_csv("data/interim/snapshots.csv.gz", dtype={"snapshot": str, "ncm": str, "codi_regi": str, "tipo_opera": str})
final = snap["snapshot"].max()
inale = pd.read_csv("data/control/inale.csv")
inale_w = inale.pivot_table(index=["anio", "mes", "producto"], columns="medida", values="valor").reset_index()
inale_w["mes_str"] = inale_w.apply(lambda r: f"{int(r.anio)}-{int(r.mes):02d}", axis=1)
# facturación mensual de INALE con más precisión: toneladas × US$/t (la tabla de facturación viene redondeada a millones)
inale_w["usd_mes_inale"] = (inale_w["toneladas_mes"] * inale_w["usd_por_t_mes"]).fillna(inale_w["usd_millones_mes"] * 1e6)

meses_control = sorted(inale_w["mes_str"].unique())


def snapshot_publicacion(mes: str) -> str:  # INALE publica el mes m en el mes m+1
    p = pd.Period(mes, "M") + 1
    return p.strftime("%Y%m")


def agregar(df, crema, butter, solo41):
    d = df.copy()
    if solo41:
        d = d[d["tipo_opera"] == "41"]
    d = d[d["codi_regi"] == "40"]
    d["producto"] = d["ncm"].map(lambda n: clasificar(n, crema, butter))
    return d.groupby(["mes", "producto"], as_index=False)[["kg", "valor"]].sum()


variantes = {
    "elegida (41, LPE con crema, manteca con butter oil)": (True, True, True),
    "base (41, LPE con crema, manteca sin butter oil)": (True, False, True),
    "LPE sin crema en polvo": (False, False, True),
    "manteca con butter oil": (True, True, True),
    "todo el régimen 40 (sin filtrar 41)": (True, False, False),
}
filas = []
for nombre, (crema, butter, solo41) in variantes.items():
    for estado_lbl in ("corregido", "al_publicar"):
        for mes in meses_control:
            snap_lbl = final if estado_lbl == "corregido" else snapshot_publicacion(mes)
            s = snap[snap["snapshot"] == snap_lbl]
            anio = mes[:4]
            # mensual
            agg_m = agregar(s[s["mes"] == mes], crema, butter, solo41).set_index("producto")
            # acumulado del año
            agg_a = agregar(s[(s["mes"] >= f"{anio}-01") & (s["mes"] <= mes)], crema, butter, solo41).groupby("producto")[["kg", "valor"]].sum()
            iw = inale_w[inale_w["mes_str"] == mes].set_index("producto")
            for prod in ["LPE", "LPD", "Quesos", "Manteca", "Total"]:
                if prod == "Total":
                    lact = [p for p in agg_m.index if not p.startswith("Chequeo")]
                    dua_t_m, dua_v_m = agg_m.loc[lact, "kg"].sum() / 1e3, agg_m.loc[lact, "valor"].sum()
                    lact_a = [p for p in agg_a.index if not p.startswith("Chequeo")]
                    dua_t_a, dua_v_a = agg_a.loc[lact_a, "kg"].sum() / 1e3, agg_a.loc[lact_a, "valor"].sum()
                else:
                    dua_t_m = agg_m["kg"].get(prod, 0) / 1e3; dua_v_m = agg_m["valor"].get(prod, 0)
                    dua_t_a = agg_a["kg"].get(prod, 0) / 1e3; dua_v_a = agg_a["valor"].get(prod, 0)
                r = iw.loc[prod]
                filas.append(dict(variante=nombre, estado=estado_lbl, mes=mes, producto=prod,
                                  t_inale_mes=r["toneladas_mes"], t_dua_mes=dua_t_m,
                                  usd_inale_mes=r["usd_mes_inale"], usd_dua_mes=dua_v_m,
                                  t_inale_acum=r["toneladas_acum"], t_dua_acum=dua_t_a,
                                  usd_inale_acum=r["usd_millones_acum"] * 1e6, usd_dua_acum=dua_v_a))

c = pd.DataFrame(filas)
for x in ("t", "usd"):
    for per in ("mes", "acum"):
        c[f"dif_{x}_{per}_pct"] = (c[f"{x}_dua_{per}"] / c[f"{x}_inale_{per}"] - 1) * 100
c.to_csv("data/control/conciliacion_fase0.csv", index=False)


def mostrar(df, cols):
    out = df[cols].copy()
    for col in out.columns:
        if col.startswith(("t_",)):
            out[col] = out[col].round(0)
        elif col.startswith("usd_"):
            out[col] = (out[col] / 1e6).round(2)
        elif col.startswith("dif_"):
            out[col] = out[col].round(1)
    print(out.to_string(index=False))


cols_mes = ["mes", "producto", "t_inale_mes", "t_dua_mes", "dif_t_mes_pct", "usd_inale_mes", "usd_dua_mes", "dif_usd_mes_pct"]
cols_acum = ["mes", "producto", "t_inale_acum", "t_dua_acum", "dif_t_acum_pct", "usd_inale_acum", "usd_dua_acum", "dif_usd_acum_pct"]
for estado_lbl, titulo in (("al_publicar", "como se sabía al publicar INALE (snapshot del mes siguiente)"),
                           ("corregido", f"datos corregidos (snapshot final {final})")):
    e = c[(c.variante.str.startswith("elegida")) & (c.estado == estado_lbl) & (c.producto != "Total")]
    print(f"\n=== DEFINICIÓN ELEGIDA, {titulo} — MES (US$ en millones) ===")
    mostrar(e, cols_mes)
    print(f"\n=== DEFINICIÓN ELEGIDA, {titulo} — ACUMULADO DEL AÑO ===")
    mostrar(e, cols_acum)
print("\n=== Variantes (corregido): |dif| promedio en % sobre los 2 meses, mes y acumulado ===")
v = c[(c.estado == "corregido")]
for prod in ["LPE", "Manteca", "Total"]:
    vv = v[v.producto == prod].groupby("variante")[["dif_t_mes_pct", "dif_usd_mes_pct", "dif_t_acum_pct", "dif_usd_acum_pct"]].agg(lambda s: s.abs().mean()).round(2)
    print(f"\n-- {prod}"); print(vv.to_string())

# --- Total de INALE: qué universo de NCM lo explica (al publicar, solo 41) ---
print("\n=== Total de INALE contra universos de NCM (al publicar, subrégimen 41) — US$ millones ===")
universos = {"0401-0406": ("04",), "0401-0406 + 1901": ("04", "1901"), "0401-0406 + 1901 + 3502": ("04", "1901", "3502")}
for mes in meses_control:
    s_ = snap[(snap.snapshot == snapshot_publicacion(mes)) & (snap.codi_regi == "40") & (snap.tipo_opera == "41")]
    tot = inale_w[(inale_w.mes_str == mes) & (inale_w.producto == "Total")].iloc[0]
    for k, pref in universos.items():
        vm = s_[(s_.mes == mes) & s_.ncm.str.startswith(pref)].valor.sum() / 1e6
        va = s_[(s_.mes >= mes[:4] + "-01") & (s_.mes <= mes) & s_.ncm.str.startswith(pref)].valor.sum() / 1e6
        print(f"  {mes} {k:26s} mes {vm:7.2f} vs {tot.usd_millones_mes:5.0f} ({vm / tot.usd_millones_mes - 1:+6.1%})"
              f"   acum {va:7.2f} vs {tot.usd_millones_acum:5.0f} ({va / tot.usd_millones_acum - 1:+6.1%})")

# --- Log de lo que queda afuera por subrégimen (lácteos 0401-0406, régimen 40, estado final) ---
fuera = snap[(snap.snapshot == final) & (snap.codi_regi == "40") & (snap.tipo_opera != "41") & snap.ncm.str[:2].eq("04")].copy()
fuera["anio"] = fuera.mes.str[:4]
fuera = fuera.groupby(["anio", "tipo_opera"], as_index=False)[["kg", "valor", "filas"]].sum()
fuera.to_csv("data/control/excluidos_subregimen.csv", index=False)
dentro = snap[(snap.snapshot == final) & (snap.codi_regi == "40") & (snap.tipo_opera == "41") & snap.ncm.str[:2].eq("04")]
print(f"\n=== Excluido por subrégimen != 41 (lácteos, estado final) — data/control/excluidos_subregimen.csv ===")
print(fuera.round(0).to_string(index=False))
print(f"  total excluido US$ {fuera.valor.sum():,.0f} = {fuera.valor.sum() / dentro.valor.sum():.5%} del subrégimen 41")
cp = snap[(snap.snapshot == final) & snap.ncm.isin(CREMA_POLVO)]
print(f"\nCrema en polvo (0402.21.30, 0402.29.30) en todo el período: {len(cp)} combinaciones, US$ {cp.valor.sum():,.0f}")
