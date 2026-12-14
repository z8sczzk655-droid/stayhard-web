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

from app import VERSION_ESTATICOS, app, hoy  # noqa: E402  (se importa después de fijar las variables)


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


def crear_habito(cliente, nombre="Correr", emoji="🏃", color="rojo", dias="1234567"):
    datos = {"nombre": nombre, "emoji": emoji, "color": color, "dias": list(dias)}
    return cliente.post("/habitos/nuevo", data=datos)


# --- Salud ---------------------------------------------------------------------

def test_salud_responde_ok(cliente):
    respuesta = cliente.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"estado": "ok"}


# --- Archivos estáticos --------------------------------------------------------

def test_estaticos_con_version_y_guardados_en_el_navegador(cliente):
    # La página pide el CSS con su versión en la dirección...
    pagina = cliente.get("/login").get_data(as_text=True)
    assert f"/static/estilos.css?v={VERSION_ESTATICOS}" in pagina

    # ...y el navegador puede guardarlo un año sin volver a preguntar.
    respuesta = cliente.get(f"/static/estilos.css?v={VERSION_ESTATICOS}")
    assert respuesta.status_code == 200
    assert respuesta.cache_control.max_age == 365 * 24 * 60 * 60
    respuesta.close()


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


# --- Hábitos -------------------------------------------------------------------

def test_crear_habito(cliente):
    registrar(cliente)
    assert crear_habito(cliente, dias="135", color="azul").headers["Location"] == "/"
    assert consultar("SELECT usuario_id, nombre, emoji, color, dias, archivado FROM habitos") == [
        (1, "Correr", "🏃", "azul", "135", False)
    ]

    # Un hábito de todos los días siempre aparece en Hoy.
    crear_habito(cliente, nombre="Leer 10 páginas")
    assert "Leer 10 páginas" in cliente.get("/").get_data(as_text=True)


def test_formulario_de_habito_invalido(cliente):
    registrar(cliente)
    sin_dias = cliente.post("/habitos/nuevo", data={"nombre": "Correr", "color": "rojo"})
    assert sin_dias.status_code == 400
    assert "Elige al menos un día" in sin_dias.get_data(as_text=True)

    color_inventado = crear_habito(cliente, color="dorado")
    assert color_inventado.status_code == 400
    assert consultar("SELECT count(*) FROM habitos") == [(0,)]


def test_marcar_y_desmarcar_hoy(cliente):
    registrar(cliente)
    crear_habito(cliente)

    cliente.post("/habitos/1/marcar")
    assert consultar("SELECT habito_id, fecha FROM registros") == [(1, hoy())]
    assert "1 de 1" in cliente.get("/").get_data(as_text=True)

    cliente.post("/habitos/1/marcar")  # marcar dos veces no duplica
    assert consultar("SELECT count(*) FROM registros") == [(1,)]

    cliente.post("/habitos/1/desmarcar")
    assert consultar("SELECT count(*) FROM registros") == [(0,)]
    assert "0 de 1" in cliente.get("/").get_data(as_text=True)


def test_la_palomita_se_anima_solo_una_vez(cliente):
    registrar(cliente)
    crear_habito(cliente)

    cliente.post("/habitos/1/marcar")
    assert " recien" in cliente.get("/").get_data(as_text=True)      # justo después de marcar
    assert " recien" not in cliente.get("/").get_data(as_text=True)  # al recargar, ya no


def test_editar_y_archivar(cliente):
    registrar(cliente)
    crear_habito(cliente)

    cambios = {"nombre": "Correr 5 km", "emoji": "", "color": "verde", "dias": ["6", "7"]}
    assert cliente.post("/habitos/1/editar", data=cambios).headers["Location"] == "/"
    assert consultar("SELECT nombre, emoji, color, dias FROM habitos") == [("Correr 5 km", None, "verde", "67")]

    cliente.post("/habitos/1/archivar")
    assert consultar("SELECT archivado FROM habitos") == [(True,)]
    assert "Correr 5 km" not in cliente.get("/").get_data(as_text=True)


def test_un_usuario_no_ve_ni_toca_los_habitos_de_otro(cliente):
    # Ana crea su hábito y lo marca.
    registrar(cliente)
    crear_habito(cliente, nombre="Diario de Ana")
    cliente.post("/habitos/1/marcar")
    cliente.post("/salir")

    # Beto no lo ve en su pantalla...
    registrar(cliente, nombre="Beto", correo="beto@ejemplo.com")
    assert "Diario de Ana" not in cliente.get("/").get_data(as_text=True)

    # ...y aunque adivine el id, todo le responde 404.
    cambios = {"nombre": "Hackeado", "color": "rojo", "dias": ["1"]}
    assert cliente.get("/habitos/1/editar").status_code == 404
    assert cliente.post("/habitos/1/editar", data=cambios).status_code == 404
    assert cliente.post("/habitos/1/marcar").status_code == 404
    assert cliente.post("/habitos/1/desmarcar").status_code == 404
    assert cliente.post("/habitos/1/archivar").status_code == 404

    # El hábito de Ana y su registro siguen intactos.
    assert consultar("SELECT nombre, archivado FROM habitos") == [("Diario de Ana", False)]
    assert consultar("SELECT count(*) FROM registros") == [(1,)]


def test_semana(cliente):
    registrar(cliente)
    crear_habito(cliente, nombre="Meditar")
    cliente.post("/habitos/1/marcar")

    pagina = cliente.get("/semana").get_data(as_text=True)
    assert "Meditar" in pagina
    assert 'class="hecho es-hoy"' in pagina  # hoy aparece como hecho

    # Otra cuenta no ve este hábito en su semana.
    cliente.post("/salir")
    registrar(cliente, nombre="Beto", correo="beto@ejemplo.com")
    assert "Meditar" not in cliente.get("/semana").get_data(as_text=True)
