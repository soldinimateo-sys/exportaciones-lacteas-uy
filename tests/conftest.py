import os
import psycopg
import pytest

from src.cargar import url_db, preparar

BASE_TEST = "lacteos_test"


@pytest.fixture
def conn():
    """Base de test limpia en el mismo servidor del docker-compose."""
    url = url_db()
    try:
        admin = psycopg.connect(url, autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("Postgres no disponible (docker-compose up -d)")
    admin.execute(f"DROP DATABASE IF EXISTS {BASE_TEST} WITH (FORCE)")
    admin.execute(f"CREATE DATABASE {BASE_TEST}")
    url_test = url.rsplit("/", 1)[0] + "/" + BASE_TEST
    c = psycopg.connect(url_test)
    preparar(c, ruta_rgpais=None)
    yield c
    c.close()
    admin.execute(f"DROP DATABASE IF EXISTS {BASE_TEST} WITH (FORCE)")
    admin.close()
