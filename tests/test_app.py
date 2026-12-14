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


def consultar(sql, parametros=()):
    """Lee directo de la base de prueba para revisar qué guardó la app."""
    with psycopg.connect(os.environ["DATABASE_URL"]) as conexion:
        return conexion.execute(sql, parametros).fetchall()


def registrar(cliente, nombre="Ana", correo="ana@ejemplo.com", contrasena="secreta123"):
    return cliente.post("/registro", data={"nombre": nombre, "correo": correo, "contrasena": contrasena})


def entrar(cliente, correo="ana@ejemplo.com", contrasena="secreta123"):
    return cliente.post("/login", data={"correo": correo, "contrasena": contrasena})


# --- Salud ---------------------------------------------------------------------

def test_salud_responde_ok(cliente):
    respuesta = cliente.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"estado": "ok"}


# --- Cuentas -------------------------------------------------------------------

def test_registro_e_inicio_de_sesion(cliente):
    # Al registrarse entra directo a la pantalla Hoy.
    assert registrar(cliente).headers["Location"] == "/"
    assert "Hola, Ana" in cliente.get("/").get_data(as_text=True)

    # Después de salir, Hoy ya no se puede ver.
    cliente.post("/salir")
    assert cliente.get("/").headers["Location"] == "/login"

    # Y puede volver a entrar con su correo y contraseña.
    assert entrar(cliente).headers["Location"] == "/"
    assert cliente.get("/").status_code == 200


def test_la_contrasena_se_guarda_como_hash(cliente):
    registrar(cliente)
    [(password_hash,)] = consultar("SELECT password_hash FROM usuarios")
    assert "secreta123" not in password_hash
    assert password_hash.startswith("scrypt:")


def test_contrasena_incorrecta_rechazada(cliente):
    registrar(cliente)
    cliente.post("/salir")

    respuesta = entrar(cliente, contrasena="otra-cosa")
    assert respuesta.status_code == 401
    assert "Correo o contraseña incorrectos" in respuesta.get_data(as_text=True)
    assert cliente.get("/").headers["Location"] == "/login"  # sigue sin sesión


def test_no_se_puede_repetir_el_correo(cliente):
    registrar(cliente)
    cliente.post("/salir")

    respuesta = registrar(cliente, nombre="Otra Ana")
    assert respuesta.status_code == 400
    assert "Ya existe una cuenta con ese correo" in respuesta.get_data(as_text=True)
    assert consultar("SELECT count(*) FROM usuarios") == [(1,)]
