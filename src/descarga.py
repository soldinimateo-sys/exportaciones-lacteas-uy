"""Descarga de los DUA mensuales (dmaaaamm.zip) y de las tablas de Datos Básicos desde el FTP de Aduanas.

Los mensuales del mes en curso y del anterior se vuelven a bajar siempre (Aduanas los reescribe a diario y el
del mes anterior se cierra días después). Los demás se bajan solo si faltan.
"""
from __future__ import annotations

import argparse
import datetime as dt
import ftplib
import os
from pathlib import Path

HOST = "ftp.aduanas.gub.uy"
DIR_DUA = "/DUA Diarios XML"
DIR_BASICOS = "/Datos Basicos"
RAIZ = Path(__file__).resolve().parent.parent
DESTINO_DM = RAIZ / "data" / "raw" / "dm"
DESTINO_BASICOS = RAIZ / "data" / "raw" / "datos_basicos"


def conectar() -> ftplib.FTP:
    ftp = ftplib.FTP(HOST, timeout=120)
    ftp.login()  # anónimo
    ftp.set_pasv(True)
    return ftp


def _bajar(ftp: ftplib.FTP, remoto: str, local: Path) -> int:
    local.parent.mkdir(parents=True, exist_ok=True)
    tmp = local.with_suffix(local.suffix + ".part")
    with open(tmp, "wb") as fh:
        ftp.retrbinary(f"RETR {remoto}", fh.write, blocksize=1 << 16)
    os.replace(tmp, local)
    return local.stat().st_size


def meses_entre(desde: dt.date, hasta: dt.date) -> list[dt.date]:
    out, m = [], desde.replace(day=1)
    while m <= hasta:
        out.append(m)
        m = (m.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return out


def descargar_mensuales(desde: dt.date, hoy: dt.date | None = None, forzar: bool = False) -> list[Path]:
    hoy = hoy or dt.date.today()
    actual = hoy.replace(day=1)
    anterior = (actual - dt.timedelta(days=1)).replace(day=1)
    ftp = conectar()
    archivos = []
    try:
        for mes in meses_entre(desde, actual):
            nombre = f"dm{mes:%Y%m}.zip"
            local = DESTINO_DM / nombre
            if local.exists() and not forzar and mes < anterior:
                archivos.append(local)
                continue
            try:
                tam = _bajar(ftp, f"{DIR_DUA}/{mes:%Y}/{nombre}", local)
                print(f"bajado {nombre} ({tam / 1e6:.1f} MB)", flush=True)
                archivos.append(local)
            except ftplib.error_perm as e:
                print(f"no disponible {nombre}: {e}", flush=True)
    finally:
        ftp.quit()
    return archivos


def descargar_basicos(tablas=("rgpais",)) -> None:
    ftp = conectar()
    try:
        for t in tablas:
            _bajar(ftp, f"{DIR_BASICOS}/{t}.zip", DESTINO_BASICOS / f"{t}.zip")
            print(f"bajado {t}.zip", flush=True)
    finally:
        ftp.quit()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--desde", default="2024-01", help="aaaa-mm")
    ap.add_argument("--forzar", action="store_true", help="volver a bajar todo")
    a = ap.parse_args()
    descargar_basicos()
    descargar_mensuales(dt.date.fromisoformat(a.desde + "-01"), forzar=a.forzar)
