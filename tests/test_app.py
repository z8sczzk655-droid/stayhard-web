"""Pruebas de la app web contra un PostgreSQL real (la base de prueba)."""

import os

import psycopg
import pytest

# Las pruebas usan SIEMPRE una base de prueba. En GitHub Actions llega en
# DATABASE_URL; en tu Mac, si no hay variable, se usa stayhard_test.
os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/stayhard_test")
os.environ.setdefault("SECRET_KEY", "clave-solo-para-pruebas")

# Seguro contra accidentes: estas pruebas vacían las tablas, así que se niegan
# a correr contra una base cuyo nombre no termine en _test.
NOMBRE_BD = psycopg.conninfo.conninfo_to_dict(os.environ["DATABASE_URL"]).get("dbname", "")
if not NOMBRE_BD.endswith("_test"):
    pytest.exit(f"DATABASE_URL apunta a '{NOMBRE_BD}', que no es una base de prueba (_test)", returncode=1)

from app import app  # noqa: E402  (se importa después de fijar las variables)


@pytest.fixture(autouse=True)
def tablas_vacias():
    """Antes de cada prueba se vacían las tablas y los id vuelven a empezar en 1."""
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conexion:
        conexion.execute("TRUNCATE usuarios, habitos, registros RESTART IDENTITY CASCADE")


@pytest.fixture
def cliente():
    """Un navegador de mentira para hacer peticiones a la app."""
    app.config["TESTING"] = True
    return app.test_client()


def test_salud_responde_ok(cliente):
    respuesta = cliente.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"estado": "ok"}
