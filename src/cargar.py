"""Ingesta de los DUA mensuales en Postgres.

Orden de Aduanas, mes a mes y en orden cronológico:
  ingresados  -> se borran las filas previas de cada DUA del archivo y se insertan las nuevas
  modificados -> ídem (se borran todas las filas del DUA y se insertan las del archivo)
  anulados    -> se borran las filas del DUA

Cada mes se aplica en una transacción. Recargar un archivo no duplica. Los modificados cruzan meses, así que
recargar un mes viejo exige volver a aplicar los posteriores: por eso `cargar` siempre procesa desde --desde
hasta el último mensual disponible.

Uso:
  python -m src.cargar --desde 2024-01            # carga desde enero 2024 hasta el último mensual en data/raw/dm
  python -m src.cargar --desde 2026-11 --descargar  # cron diario: baja y recarga mes anterior y actual
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import os
import re
import uuid
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

import psycopg

from src.dua_xml import iter_anulados, iter_items, PREFIJOS_LACTEOS

RAIZ = Path(__file__).resolve().parent.parent
DIR_DM = RAIZ / "data" / "raw" / "dm"
INICIO_RANGO = dt.date(2024, 1, 1)
SUBREGIMEN = "41"

PRODUCTOS = [  # (ncm_prefijo, producto, orden) — ver docs/decisiones-datos.md, entradas 9, 10 y 12
    ("040221", "LPE", 1), ("040229", "LPE", 1),
    ("040210", "LPD", 2),
    ("0406", "Quesos", 3),
    ("040510", "Manteca", 4), ("040590", "Manteca", 4),
    ("0401", "Otros lácteos", 5), ("0402", "Otros lácteos", 5), ("0403", "Otros lácteos", 5),
    ("0404", "Otros lácteos", 5), ("0405", "Otros lácteos", 5),
]


def url_db() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        env = RAIZ / ".env"
        if env.exists():
            for line in env.read_text().splitlines():
                if line.startswith("DATABASE_URL="):
                    url = line.split("=", 1)[1].strip()
    return url or "postgresql://lacteos:lacteos@localhost:5433/lacteos"


def preparar(conn: psycopg.Connection, ruta_rgpais: Path | None = None) -> None:
    conn.execute((RAIZ / "db" / "schema.sql").read_text())
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO productos (ncm_prefijo, producto, orden) VALUES (%s, %s, %s) "
            "ON CONFLICT (ncm_prefijo) DO UPDATE SET producto = EXCLUDED.producto, orden = EXCLUDED.orden",
            PRODUCTOS)
        ruta_rgpais = ruta_rgpais or RAIZ / "data" / "raw" / "datos_basicos" / "rgpais.zip"
        if ruta_rgpais.exists():
            cur.executemany(
                "INSERT INTO paises (codigo, nombre, iso2) VALUES (%s, %s, %s) "
                "ON CONFLICT (codigo) DO UPDATE SET nombre = EXCLUDED.nombre, iso2 = EXCLUDED.iso2",
                leer_paises(ruta_rgpais))
    conn.commit()


def leer_paises(ruta_zip: Path) -> list[tuple[str, str, str]]:
    """Tabla rgpais de Datos Básicos. Se queda con la versión vigente de cada código."""
    with zipfile.ZipFile(ruta_zip) as z, z.open(z.namelist()[0]) as fh:
        vigentes: dict[str, tuple[str, str, str]] = {}
        for el in ET.parse(fh).getroot().iter("ROW"):
            d = {c.tag: (c.text or "").strip() for c in el}
            cod = d["RGPAIS"]
            if cod not in vigentes or d["RGPAISFCFI"] >= vigentes[cod][0]:
                vigentes[cod] = (d["RGPAISFCFI"], d["RGPAISDSC"].title(), d.get("RGPAISISO", ""))
    return [(c, v[1], v[2]) for c, v in vigentes.items()]


def mes_de_archivo(p: Path) -> dt.date:
    m = re.match(r"dm(\d{4})(\d{2})\.zip$", p.name)
    return dt.date(int(m.group(1)), int(m.group(2)), 1)


def _leer(zip_path: Path, tipo: str):
    """Agrupa las filas del archivo por DUA y separa lo que se carga de lo que se excluye."""
    claves: dict[tuple[int, int], list] = {}
    excl_sub = collections.Counter(); usd_sub = collections.Counter()
    excl_fecha = 0
    for clave, item in iter_items(str(zip_path), tipo, prefijos=PREFIJOS_LACTEOS):
        lista = claves.setdefault(clave, [])
        if item is None:
            continue
        if item.codi_regi != "40" or item.tipo_opera != SUBREGIMEN:
            excl_sub[item.tipo_opera or "?"] += 1; usd_sub[item.tipo_opera or "?"] += item.valor
            continue
        if item.fecha < INICIO_RANGO:
            excl_fecha += 1
            continue
        lista.append(item)
    detalle = "; ".join(f"{k}:{n} (US$ {usd_sub[k]:,.0f})" for k, n in sorted(excl_sub.items())) or None
    return claves, sum(excl_sub.values()), sum(usd_sub.values()), detalle, excl_fecha


def _borrar_claves(cur, claves) -> int:
    cur.execute("CREATE TEMP TABLE IF NOT EXISTS tmp_claves (anio smallint, nro_dua integer) ON COMMIT DROP")
    cur.execute("TRUNCATE tmp_claves")
    with cur.copy("COPY tmp_claves (anio, nro_dua) FROM STDIN") as cp:
        for k in claves:
            cp.write_row(k)
    cur.execute("DELETE FROM dua_items d USING tmp_claves k WHERE d.anio = k.anio AND d.nro_dua = k.nro_dua")
    return cur.rowcount


def cargar_mes(conn: psycopg.Connection, zip_path: Path, corrida: uuid.UUID, hoy: dt.date | None = None) -> list[dict]:
    hoy = hoy or dt.date.today()
    mes = mes_de_archivo(zip_path)
    completo = mes < hoy.replace(day=1)
    log = []
    with conn.transaction(), conn.cursor() as cur:
        for tipo in ("ing", "mod"):
            claves, n_sub, usd_sub, det_sub, n_fecha = _leer(zip_path, tipo)
            reemplazadas = _borrar_claves(cur, claves.keys())
            filas = [(it.anio, it.nro_dua, it.fecha, it.fecha.replace(day=1), it.ncm, it.pais_destino,
                      it.peso_neto_kg, it.valor, f"{zip_path.name}:{tipo}")
                     for items in claves.values() for it in items]
            with cur.copy("COPY dua_items (anio, nro_dua, fecha, mes, ncm, pais_destino, peso_neto_kg, valor_usd, "
                          "archivo_origen) FROM STDIN") as cp:
                for f in filas:
                    cp.write_row(f)
            log.append(dict(tipo=tipo, duas_en_archivo=len(claves), filas_insertadas=len(filas),
                            filas_reemplazadas=reemplazadas, filas_borradas=0,
                            filas_excluidas_subregimen=n_sub, usd_excluido_subregimen=round(usd_sub, 2),
                            subregimenes_excluidos=det_sub, filas_excluidas_fecha=n_fecha))
        anulados = list(iter_anulados(str(zip_path)))
        borradas = _borrar_claves(cur, anulados)
        log.append(dict(tipo="anu", duas_en_archivo=len(anulados), filas_insertadas=0, filas_reemplazadas=0,
                        filas_borradas=borradas, filas_excluidas_subregimen=0, usd_excluido_subregimen=0,
                        subregimenes_excluidos=None, filas_excluidas_fecha=0))
        for r in log:
            cur.execute(
                "INSERT INTO cargas (corrida, archivo, mes_archivo, tipo, duas_en_archivo, filas_insertadas, "
                "filas_reemplazadas, filas_borradas, filas_excluidas_subregimen, usd_excluido_subregimen, "
                "subregimenes_excluidos, filas_excluidas_fecha, archivo_completo) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (corrida, zip_path.name, mes, r["tipo"], r["duas_en_archivo"], r["filas_insertadas"],
                 r["filas_reemplazadas"], r["filas_borradas"], r["filas_excluidas_subregimen"],
                 r["usd_excluido_subregimen"], r["subregimenes_excluidos"], r["filas_excluidas_fecha"], completo))
    return log


def cargar(conn: psycopg.Connection, desde: dt.date, dir_dm: Path = DIR_DM, hoy: dt.date | None = None) -> None:
    zips = sorted((p for p in dir_dm.glob("dm[0-9]*.zip") if mes_de_archivo(p) >= desde), key=mes_de_archivo)
    if not zips:
        raise SystemExit(f"no hay mensuales en {dir_dm} desde {desde:%Y-%m}")
    corrida = uuid.uuid4()
    for z in zips:
        log = cargar_mes(conn, z, corrida, hoy)
        resumen = ", ".join(f"{r['tipo']}: +{r['filas_insertadas']} ~{r['filas_reemplazadas']} -{r['filas_borradas']}"
                            for r in log)
        print(f"{z.name}  {resumen}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--desde", default="2024-01", help="aaaa-mm (se procesa desde acá hasta el último mensual)")
    ap.add_argument("--descargar", action="store_true", help="bajar antes del FTP")
    a = ap.parse_args()
    desde = dt.date.fromisoformat(a.desde + "-01")
    if a.descargar:
        from src.descarga import descargar_basicos, descargar_mensuales
        descargar_basicos()
        descargar_mensuales(desde)
    with psycopg.connect(url_db()) as conn:
        preparar(conn)
        cargar(conn, desde)


if __name__ == "__main__":
    main()
