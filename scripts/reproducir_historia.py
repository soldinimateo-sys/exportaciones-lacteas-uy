"""Reproduce la historia de DUA de exportación (lácteos y chequeo) aplicando los mensuales en orden.

Salidas (data/interim/, gitignored):
  items_final.csv.gz  estado final, una fila por ítem (sin datos del exportador)
  snapshots.csv.gz    después de procesar cada mes: totales por mes de fecha × NCM × régimen × subrégimen
  log_meses.csv       estadísticas de cada mes aplicado
"""
import sys, glob, os, time, csv, gzip, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.dua_xml import aplicar_mes

os.makedirs("data/interim", exist_ok=True)
zips = sorted(glob.glob("data/raw/dm/dm[0-9][0-9][0-9][0-9][0-9][0-9].zip"))
estado = {}
snap_rows, log_rows = [], []
for z in zips:
    t0 = time.time()
    etiqueta = os.path.basename(z)[2:8]
    st = aplicar_mes(estado, z)
    agg = collections.defaultdict(lambda: [0.0, 0.0, 0])
    for items in estado.values():
        for it in items:
            a = agg[(it.fecha.strftime("%Y-%m"), it.ncm, it.codi_regi, it.tipo_opera)]
            a[0] += it.peso_neto_kg; a[1] += it.valor; a[2] += 1
    for (mes, ncm, reg, sub), (kg, usd, n) in agg.items():
        snap_rows.append((etiqueta, mes, ncm, reg, sub, round(kg, 3), round(usd, 2), n))
    log_rows.append(dict(mes_archivo=etiqueta, ing_duas=st["ing"]["duas"], ing_interes=st["ing"]["duas_interes"],
                         ing_reemplazados=st["ing"]["reemplazados"], mod_duas=st["mod"]["duas"],
                         mod_interes=st["mod"]["duas_interes"], mod_reemplazados=st["mod"]["reemplazados"],
                         anu_borrados=st["anu_borrados"], duas_en_estado=len(estado), segundos=round(time.time() - t0, 1)))
    print(log_rows[-1], flush=True)

with gzip.open("data/interim/snapshots.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh); w.writerow(["snapshot", "mes", "ncm", "codi_regi", "tipo_opera", "kg", "valor", "filas"]); w.writerows(snap_rows)
with gzip.open("data/interim/items_final.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh); w.writerow(["anio", "nro_dua", "fecha", "codi_regi", "tipo_opera", "ncm", "pais_destino", "peso_neto_kg", "valor"])
    for items in estado.values():
        for it in items:
            w.writerow([it.anio, it.nro_dua, it.fecha, it.codi_regi, it.tipo_opera, it.ncm, it.pais_destino, it.peso_neto_kg, it.valor])
with open("data/interim/log_meses.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(log_rows[0])); w.writeheader(); w.writerows(log_rows)
print("OK")
