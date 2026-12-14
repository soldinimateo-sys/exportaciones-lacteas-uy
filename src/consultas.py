"""Consultas a la base para armar las celdas producto × destino de dos períodos."""
from __future__ import annotations

import datetime as dt

import pandas as pd
import psycopg

SQL_CELDAS = """
SELECT producto, pais_nombre AS destino,
       sum(toneladas) FILTER (WHERE mes BETWEEN %(a0)s AND %(a1)s)::float AS q_a,
       sum(usd)       FILTER (WHERE mes BETWEEN %(a0)s AND %(a1)s)::float AS v_a,
       sum(toneladas) FILTER (WHERE mes BETWEEN %(b0)s AND %(b1)s)::float AS q_b,
       sum(usd)       FILTER (WHERE mes BETWEEN %(b0)s AND %(b1)s)::float AS v_b,
       min(orden) AS orden
FROM celdas_mes
WHERE mes BETWEEN %(a0)s AND %(a1)s OR mes BETWEEN %(b0)s AND %(b1)s
GROUP BY producto, pais_nombre
ORDER BY orden, producto, destino
"""


def celdas_periodos(conn: psycopg.Connection, a: tuple[dt.date, dt.date], b: tuple[dt.date, dt.date]) -> pd.DataFrame:
    """Celdas producto × destino con toneladas y US$ en A y en B. Los meses son el primer día de cada mes."""
    with conn.cursor() as cur:
        cur.execute(SQL_CELDAS, dict(a0=a[0], a1=a[1], b0=b[0], b1=b[1]))
        cols = [d.name for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    return df.fillna({"q_a": 0.0, "v_a": 0.0, "q_b": 0.0, "v_b": 0.0})
