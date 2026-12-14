"""Extrae de los PDF de INALE (data/control/*.pdf) las tablas de facturación, volumen y precio por producto.

El título del PDF es el mes de publicación; los datos corresponden al mes anterior ("Mes de abril 2026").
Salida: data/control/inale.csv (formato largo).
"""
import re, glob, csv, pathlib
import pdfplumber

MESES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
PRODUCTOS = {"Leche en polvo entera": "LPE", "Leche en polvo descremada": "LPD", "Quesos": "Quesos",
             "Manteca": "Manteca", "Total Exportado": "Total"}
NUM = r"(-?[\d.]+)"

def num(s):  # formato es-UY: punto de miles
    return float(s.replace(".", ""))

def parse_pdf(path):
    pages = [p.extract_text() for p in pdfplumber.open(path).pages]
    m = re.search(r"Mes de (\w+) (\d{4})", pages[0])
    anio, mes = int(m.group(2)), MESES[m.group(1).lower()]
    out = []
    secciones = {1: ("usd_millones_mes", "usd_millones_acum"), 2: ("toneladas_mes", "toneladas_acum"),
                 3: ("usd_por_t_mes", None)}
    for idx, (col_mes, col_acum) in secciones.items():
        for line in pages[idx].splitlines():
            for nombre, prod in PRODUCTOS.items():
                mm = re.match(rf"^{nombre} {NUM} {NUM}%? {NUM}%$", line)
                if not mm:
                    continue
                a, b, var = mm.groups()
                out.append(dict(anio=anio, mes=mes, producto=prod, medida=col_mes, valor=num(a)))
                if col_acum:
                    out.append(dict(anio=anio, mes=mes, producto=prod, medida=col_acum, valor=num(b)))
                    out.append(dict(anio=anio, mes=mes, producto=prod, medida=col_acum.replace("acum", "var_acum_interanual_pct"), valor=float(var)))
                else:  # tabla de precios: 2da col = var vs diciembre, 3ra = var acum interanual
                    out.append(dict(anio=anio, mes=mes, producto=prod, medida="usd_por_t_var_vs_dic_pct", valor=float(b)))
                    out.append(dict(anio=anio, mes=mes, producto=prod, medida="usd_por_t_var_acum_interanual_pct", valor=float(var)))
    return path, out

rows = []
for f in sorted(glob.glob("data/control/*.pdf")):
    path, out = parse_pdf(f)
    for r in out:
        r["fuente"] = pathlib.Path(path).name
    rows += out
with open("data/control/inale.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["anio", "mes", "producto", "medida", "valor", "fuente"])
    w.writeheader(); w.writerows(rows)
print(f"{len(rows)} filas -> data/control/inale.csv")
