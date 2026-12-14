"""Tabla de control: INALE contra la base, para todos los meses con número de INALE (data/control/inale.csv).

La base tiene los datos corregidos por todas las modificaciones posteriores, así que un mes viejo puede diferir
un par de puntos de lo que INALE publicó en su momento (ver docs/decisiones-datos.md, entrada 11).
Salida: data/control/control_inale_base.csv
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings
import pandas as pd
warnings.filterwarnings("ignore", message=".*pandas only supports SQLAlchemy.*")
import psycopg
from src.cargar import url_db

inale = pd.read_csv("data/control/inale.csv").pivot_table(index=["anio", "mes", "producto"], columns="medida", values="valor").reset_index()
inale = inale[inale.producto != "Total"]
with psycopg.connect(url_db()) as conn:
    base_mes = pd.read_sql("SELECT extract(year FROM mes)::int anio, extract(month FROM mes)::int mes, producto, "
                           "sum(toneladas)::float t, sum(usd)::float usd FROM celdas_mes GROUP BY 1,2,3", conn)
    estados = pd.read_sql("SELECT extract(year FROM mes)::int anio, extract(month FROM mes)::int mes, estado FROM meses", conn)
filas = []
for _, r in inale.iterrows():
    b = base_mes[(base_mes.anio == r.anio) & (base_mes.producto == r.producto)]
    bm = b[b.mes == r.mes]; ba = b[b.mes <= r.mes]
    usd_inale_mes = r.toneladas_mes * r.usd_por_t_mes
    filas.append(dict(anio=int(r.anio), mes=int(r.mes), producto=r.producto,
                      estado=estados[(estados.anio == r.anio) & (estados.mes == r.mes)].estado.iloc[0],
                      t_inale=r.toneladas_mes, t_base=bm.t.sum(), dif_t_pct=(bm.t.sum() / r.toneladas_mes - 1) * 100,
                      musd_inale=usd_inale_mes / 1e6, musd_base=bm.usd.sum() / 1e6,
                      dif_usd_pct=(bm.usd.sum() / usd_inale_mes - 1) * 100,
                      t_acum_inale=r.toneladas_acum, t_acum_base=ba.t.sum(), dif_t_acum_pct=(ba.t.sum() / r.toneladas_acum - 1) * 100,
                      musd_acum_inale=r.usd_millones_acum, musd_acum_base=ba.usd.sum() / 1e6,
                      dif_usd_acum_pct=(ba.usd.sum() / 1e6 / r.usd_millones_acum - 1) * 100))
t = pd.DataFrame(filas).sort_values(["anio", "mes", "producto"])
t.to_csv("data/control/control_inale_base.csv", index=False)
print(t.round(1).to_string(index=False))
