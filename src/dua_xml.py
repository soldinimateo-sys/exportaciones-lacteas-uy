"""Lectura de los XML de DUA de la DNA (archivos mensuales dmaaaamm.zip).

Cada zip mensual contiene dmingaaaamm.xml (ingresados), dmmodaaaamm.xml (modificados) y
dmanuaaaamm.xml (anulados). Se lee en streaming (iterparse) directo desde el zip.

Nunca se leen los campos del exportador (DDDNOMBRE, DDLIBR_TRIBU, DDTIPO_DOCUM): no están en CAMPOS.
"""
from __future__ import annotations

import datetime as dt
import re
import zipfile
from dataclasses import dataclass
from typing import Iterator
import xml.etree.ElementTree as ET

CAMPOS = {
    "DDANO_PRESE", "DDNUME_CORRE_PUBLICO", "DDFECH_INGSI", "DDTIPO_REGI", "DDCODI_REGI",
    "DDTIPO_OPERA", "DDPART_NANDI", "DDPUER_EMBAR", "DDPESO_NETO", "DDVAD_INCR",
}

# Capítulos NCM que se conservan al vuelo: lácteos 0401-0406 y, para chequear el "Total" de INALE,
# otros productos de base láctea (1901 preparaciones, 2105 helados, 3501 caseína, 3502 albúminas).
PREFIJOS_LACTEOS = ("0401", "0402", "0403", "0404", "0405", "0406")
PREFIJOS_CHEQUEO = ("1901", "2105", "3501", "3502")


@dataclass(frozen=True)
class Item:
    anio: int
    nro_dua: int
    fecha: dt.date
    codi_regi: str
    tipo_opera: str
    ncm: str
    pais_destino: str
    peso_neto_kg: float
    valor: float


def _miembro(z: zipfile.ZipFile, tipo: str) -> str | None:
    for n in z.namelist():
        if re.match(rf"dm{tipo}\d{{6}}\.xml$", n.lower()):
            return n
    return None


def iter_items(zip_path: str, tipo: str, prefijos=PREFIJOS_LACTEOS + PREFIJOS_CHEQUEO) -> Iterator[tuple[tuple[int, int], Item | None]]:
    """Recorre ingresados ('ing') o modificados ('mod').

    Devuelve (clave_dua, item) por cada fila. item es None si la fila no es exportación con NCM de interés:
    igual se devuelve la clave porque un ingreso o modificación reemplaza el DUA completo.
    """
    with zipfile.ZipFile(zip_path) as z:
        nombre = _miembro(z, tipo)
        if nombre is None:
            return
        with z.open(nombre) as fh:
            row: dict[str, str] = {}
            for _, el in ET.iterparse(fh, events=("end",)):
                tag = el.tag
                if tag in CAMPOS:
                    row[tag] = (el.text or "").strip()
                elif tag == "ROW_DUASDIA":
                    clave = (int(row["DDANO_PRESE"]), int(row["DDNUME_CORRE_PUBLICO"]))
                    ncm = row.get("DDPART_NANDI", "")
                    item = None
                    if row.get("DDTIPO_REGI") == "E" and ncm.startswith(prefijos):
                        item = Item(
                            anio=clave[0], nro_dua=clave[1],
                            fecha=dt.date.fromisoformat(row["DDFECH_INGSI"][:10]),
                            codi_regi=row.get("DDCODI_REGI", ""), tipo_opera=row.get("DDTIPO_OPERA", ""),
                            ncm=ncm, pais_destino=row.get("DDPUER_EMBAR", ""),
                            peso_neto_kg=float(row.get("DDPESO_NETO") or 0),
                            valor=float(row.get("DDVAD_INCR") or 0),
                        )
                    yield clave, item
                    row = {}
                    el.clear()
                elif tag.startswith("ROWSET"):
                    el.clear()


def iter_anulados(zip_path: str) -> Iterator[tuple[int, int]]:
    with zipfile.ZipFile(zip_path) as z:
        nombre = _miembro(z, "anu")
        if nombre is None:
            return
        with z.open(nombre) as fh:
            row: dict[str, str] = {}
            for _, el in ET.iterparse(fh, events=("end",)):
                if el.tag in ("DFANOPRE", "DDNUME_CORRE_PUBLICO"):
                    row[el.tag] = (el.text or "").strip()
                elif el.tag == "ROW":
                    if row.get("DFANOPRE") and row.get("DDNUME_CORRE_PUBLICO"):
                        yield int(row["DFANOPRE"]), int(row["DDNUME_CORRE_PUBLICO"])
                    row = {}
                    el.clear()


def aplicar_mes(estado: dict, zip_path: str) -> dict:
    """Aplica un mes al estado {clave_dua: [items]} en el orden de Aduanas: Ing, Mod, Anu.

    Ing: reemplaza el DUA si ya existe. Mod: borra todas sus filas e inserta las nuevas. Anu: borra el DUA.
    Un DUA cuyas filas nuevas no son de interés queda borrado (pudo cambiar de NCM o de régimen).
    """
    stats = {}
    for tipo in ("ing", "mod"):
        nuevos: dict = {}
        for clave, item in iter_items(zip_path, tipo):
            lista = nuevos.setdefault(clave, [])
            if item is not None:
                lista.append(item)
        reemplazados = sum(1 for k in nuevos if k in estado)
        for k, items in nuevos.items():
            if items:
                estado[k] = items
            else:
                estado.pop(k, None)
        stats[tipo] = dict(duas=len(nuevos), duas_interes=sum(1 for v in nuevos.values() if v), reemplazados=reemplazados)
    borrados = 0
    for clave in iter_anulados(zip_path):
        if estado.pop(clave, None) is not None:
            borrados += 1
    stats["anu_borrados"] = borrados
    return stats
