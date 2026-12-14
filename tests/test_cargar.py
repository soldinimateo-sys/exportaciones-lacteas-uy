"""Ingesta: un modificado reemplaza, un anulado borra, recargar el mismo archivo no duplica."""
import datetime as dt
import uuid
import zipfile
from pathlib import Path

from src.cargar import cargar, cargar_mes

HOY = dt.date(2026, 12, 13)


def fila(nro, ncm="0402211000", kg=1000.0, usd=3500.0, fecha="2024-03-05", pais="012", sub="41", regi="E", anio=2024):
    # Incluye campos del exportador como en la fuente real: el lector no debe leerlos.
    return f"""<ROW_DUASDIA NUM="1"><DDANO_PRESE>{anio}</DDANO_PRESE>
<DDNUME_CORRE_PUBLICO>{nro:06d}</DDNUME_CORRE_PUBLICO><DDFECH_INGSI>{fecha}</DDFECH_INGSI>
<DDTIPO_REGI>{regi}</DDTIPO_REGI><DDPAIS_ORIGE>858</DDPAIS_ORIGE><DDPART_NANDI>{ncm}</DDPART_NANDI>
<DDPUER_EMBAR>{pais}</DDPUER_EMBAR><DDVAD_INCR>  {usd:.2f}</DDVAD_INCR><DDTIPO_DOCUM>4</DDTIPO_DOCUM>
<DDLIBR_TRIBU>999999999999</DDLIBR_TRIBU><DDPESO_BRUTO>{kg * 1.05:.3f}</DDPESO_BRUTO>
<DDPESO_NETO>  {kg:.3f}</DDPESO_NETO><DDDNOMBRE>EXPORTADORA S.A.</DDDNOMBRE>
<DDCODI_REGI>{'40' if regi == 'E' else '10'}</DDCODI_REGI><DDTIPO_OPERA>{sub}</DDTIPO_OPERA></ROW_DUASDIA>"""


def mensual(dirpath: Path, mes: str, ing=(), mod=(), anu=()) -> Path:
    def duas(filas):
        return ('<?xml version="1.0" encoding="ISO-8859-1"?><ROOT><ROWSET_DUASDIA>' + "".join(filas)
                + "</ROWSET_DUASDIA></ROOT>")
    anulados = ("<?xml version='1.0' encoding='ISO-8859-1'?><ROOT><ROWSET_ANULADOS>"
                + "".join(f'<ROW NUM="1"><DFCODADU /><DFANOPRE>{a}</DFANOPRE><DFNUMCOR />'
                          f"<DDNUME_CORRE_PUBLICO>{n}</DDNUME_CORRE_PUBLICO></ROW>" for a, n in anu)
                + "</ROWSET_ANULADOS></ROOT>")
    p = dirpath / f"dm{mes}.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr(f"dming{mes}.xml", duas(ing).encode("latin-1"))
        z.writestr(f"dmmod{mes}.xml", duas(mod).encode("latin-1"))
        z.writestr(f"dmanu{mes}.xml", anulados.encode("latin-1"))
    return p


def filas_db(conn):
    return conn.execute("SELECT nro_dua, ncm, peso_neto_kg::float, valor_usd::float, pais_destino "
                        "FROM dua_items ORDER BY nro_dua, ncm").fetchall()


def test_modificado_reemplaza_todo_el_dua(conn, tmp_path):
    # DUA 1 con dos ítems; el mes siguiente se modifica y queda con un solo ítem distinto.
    mensual(tmp_path, "202403", ing=[fila(1), fila(1, ncm="0406101000", kg=200, usd=900), fila(2)])
    mensual(tmp_path, "202404", mod=[fila(1, kg=1500, usd=5000, pais="076")])
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)
    assert filas_db(conn) == [(1, "0402211000", 1500.0, 5000.0, "076"), (2, "0402211000", 1000.0, 3500.0, "012")]
    # el DUA modificado conserva su fecha (mes de marzo) aunque llegue en el archivo de abril
    assert conn.execute("SELECT mes FROM dua_items WHERE nro_dua = 1").fetchone()[0] == dt.date(2024, 3, 1)


def test_modificado_a_no_lacteo_borra(conn, tmp_path):
    mensual(tmp_path, "202403", ing=[fila(1)])
    mensual(tmp_path, "202404", mod=[fila(1, ncm="0202300094")])  # pasó a ser carne
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)
    assert filas_db(conn) == []


def test_anulado_borra(conn, tmp_path):
    mensual(tmp_path, "202403", ing=[fila(1), fila(2)], anu=[(2024, "000002")])
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)
    assert [r[0] for r in filas_db(conn)] == [1]
    log = conn.execute("SELECT filas_borradas FROM cargas WHERE tipo = 'anu'").fetchone()[0]
    assert log == 1


def test_anulado_de_otro_anio_no_borra(conn, tmp_path):
    mensual(tmp_path, "202403", ing=[fila(1)], anu=[(2023, "000001")])
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)
    assert len(filas_db(conn)) == 1


def test_recargar_no_duplica(conn, tmp_path):
    p = mensual(tmp_path, "202403", ing=[fila(1), fila(1, ncm="0406101000"), fila(2)])
    cargar_mes(conn, p, uuid.uuid4(), HOY)
    antes = filas_db(conn)
    cargar_mes(conn, p, uuid.uuid4(), HOY)
    assert filas_db(conn) == antes and len(antes) == 3


def test_recargar_desde_mes_viejo_respeta_modificados_posteriores(conn, tmp_path):
    mensual(tmp_path, "202403", ing=[fila(1)])
    mensual(tmp_path, "202404", mod=[fila(1, kg=1500)])
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)  # reprocesa marzo y abril
    assert filas_db(conn) == [(1, "0402211000", 1500.0, 3500.0, "012")]


def test_filtros_subregimen_importacion_y_fecha(conn, tmp_path):
    mensual(tmp_path, "202403", ing=[
        fila(1),
        fila(2, sub="N1", usd=12),                 # otro subrégimen: excluido y registrado
        fila(3, regi="I"),                          # importación
        fila(4, ncm="1901902000"),                  # dulce de leche: fuera del universo 0401-0406
        fila(5, fecha="2023-12-20", anio=2023),    # antes del rango
    ])
    cargar(conn, dt.date(2024, 3, 1), tmp_path, HOY)
    assert [r[0] for r in filas_db(conn)] == [1]
    n, usd, det, fch = conn.execute("SELECT filas_excluidas_subregimen, usd_excluido_subregimen::float, "
                                    "subregimenes_excluidos, filas_excluidas_fecha FROM cargas WHERE tipo='ing'").fetchone()
    assert (n, usd, fch) == (1, 12.0, 1) and det.startswith("N1:1")


def test_vista_celdas_y_estado_de_meses(conn, tmp_path):
    for mes in ("202409", "202410", "202411", "202412"):
        mensual(tmp_path, mes, ing=[fila(int(mes[-2:]), fecha=f"{mes[:4]}-{mes[4:]}-10"),
                                    fila(100 + int(mes[-2:]), ncm="0405901010", fecha=f"{mes[:4]}-{mes[4:]}-11")])
    cargar(conn, dt.date(2024, 9, 1), tmp_path, hoy=dt.date(2024, 12, 15))  # diciembre está en curso
    estados = dict(conn.execute("SELECT to_char(mes, 'YYYY-MM'), estado FROM meses").fetchall())
    assert estados == {"2024-09": "cerrado", "2024-10": "provisorio", "2024-11": "provisorio", "2024-12": "incompleto"}
    prods = conn.execute("SELECT DISTINCT producto FROM celdas_mes ORDER BY 1").fetchall()
    assert prods == [("LPE",), ("Manteca",)]  # el butter oil (0405.90) es manteca
