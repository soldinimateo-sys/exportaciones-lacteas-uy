"""Perfil exploratorio de un XML mensual (ing o mod): regímenes y lácteos. No lee datos del exportador."""
import sys, collections
import xml.etree.ElementTree as ET

KEEP = {"DDANO_PRESE","DDNUME_CORRE_PUBLICO","DDFECH_INGSI","DDTIPO_REGI","DDPART_NANDI","DDPUER_EMBAR",
        "DDPESO_NETO","DDPESO_BRUTO","DDVAD_INCR","DDCODI_REGI","DDTIPO_OPERA","DDQUNICOM","DDTUNICOM","DDUNID_FIDES","DDPAIS_ORIGE"}

def iter_rows(path):
    row = {}
    for ev, el in ET.iterparse(path, events=("end",)):
        t = el.tag
        if t in KEEP:
            row[t] = (el.text or "").strip()
        elif t == "ROW_DUASDIA":
            yield row; row = {}; el.clear()

def producto(ncm):
    if ncm.startswith(("040221","040229")): return "LPE"
    if ncm.startswith("040210"): return "LPD"
    if ncm.startswith("0406"): return "Quesos"
    if ncm.startswith("040510"): return "Manteca"
    if ncm[:4] in ("0401","0402","0403","0404","0405"): return "Otros"
    return None

path = sys.argv[1]
reg_all = collections.Counter(); reg_dairy = collections.Counter()
agg = collections.defaultdict(lambda: [0.0, 0.0, 0]); ncm_agg = collections.defaultdict(lambda: [0.0,0.0,0])
fechas = collections.Counter(); duas=set(); fides=collections.Counter(); orig=collections.Counter()
for r in iter_rows(path):
    reg_all[(r["DDTIPO_REGI"], r.get("DDCODI_REGI"), r.get("DDTIPO_OPERA"))] += 1
    if r["DDTIPO_REGI"] != "E": continue
    p = producto(r["DDPART_NANDI"])
    if not p: continue
    key = (r.get("DDCODI_REGI"), r.get("DDTIPO_OPERA"))
    v, w = float(r["DDVAD_INCR"]), float(r["DDPESO_NETO"])
    reg_dairy[key] += 1
    a = agg[(key, p)]; a[0]+=v; a[1]+=w; a[2]+=1
    b = ncm_agg[r["DDPART_NANDI"]]; b[0]+=v; b[1]+=w; b[2]+=1
    fechas[r["DDFECH_INGSI"][:7]] += 1; duas.add((r["DDANO_PRESE"], r["DDNUME_CORRE_PUBLICO"]))
    fides[r.get("DDUNID_FIDES")] += 1; orig[r.get("DDPAIS_ORIGE")] += 1

print("Top (tipo_regi, codi_regi, tipo_opera) en todo el archivo:")
for k, n in reg_all.most_common(25): print("  ", k, n)
print("\nLácteos de exportación por (regimen, subregimen):", dict(reg_dairy))
print("Meses de DDFECH_INGSI en lácteos:", dict(fechas), " DUAs:", len(duas), " UNID_FIDES:", dict(fides), " PAIS_ORIGE:", dict(orig))
print("\nregimen/sub  producto   US$       t     US$/kg  filas")
for (key, p), (v, w, n) in sorted(agg.items()):
    print(f"  {key} {p:8s} {v:12,.0f} {w/1000:9,.1f} {v/w if w else 0:6.2f} {n}")
print("\nPor NCM:")
for k,(v,w,n) in sorted(ncm_agg.items()):
    print(f"  {k} {v:12,.0f} {w/1000:9,.1f} {v/w if w else 0:6.2f} {n}")
