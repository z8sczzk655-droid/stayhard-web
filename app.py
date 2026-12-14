"""Stay Hard: app web para seguir hábitos diarios.

Flask para las rutas y PostgreSQL (psycopg 3) con SQL escrito a mano.
"""

import os
from datetime import datetime
from functools import wraps
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash

# En tu Mac las variables salen del archivo .env; en Render, del panel.
load_dotenv()


def variable_requerida(nombre):
    """Lee una variable de entorno obligatoria o falla con un mensaje claro."""
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre} (revisa tu .env)")
    return valor


# La conexión a la base de datos sale SOLO de esta variable.
DATABASE_URL = variable_requerida("DATABASE_URL")

# "Hoy" se calcula en esta zona horaria. Render corre en UTC: sin esto, en
# México un hábito marcado a las 7 de la noche quedaría en el día siguiente.
ZONA_HORARIA = ZoneInfo(os.environ.get("ZONA_HORARIA", "America/Mexico_City"))

app = Flask(__name__)
app.config.update(
    SECRET_KEY=variable_requerida("SECRET_KEY"),
    SESSION_COOKIE_HTTPONLY=True,   # JavaScript no puede leer la cookie de sesión
    SESSION_COOKIE_SAMESITE="Lax",  # otros sitios no pueden mandar formularios con tu sesión
    # Render define RENDER=true: ahí la cookie solo viaja por HTTPS.
    SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),
)


# --- Base de datos -------------------------------------------------------------

def crear_tablas():
    """Ejecuta schema.sql. Usa CREATE TABLE IF NOT EXISTS, así que es seguro siempre."""
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(DATABASE_URL, autocommit=True) as conexion:
        conexion.execute(sql)


def bd():
    """Conexión de la petición actual; se abre la primera vez que se pide."""
    if "bd" not in g:
        # autocommit: cada INSERT, UPDATE o DELETE se guarda en el momento.
        # dict_row: cada fila llega como diccionario (fila["nombre"]).
        g.bd = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row)
    return g.bd


@app.teardown_appcontext
def cerrar_bd(_error):
    """Al terminar cada petición se cierra su conexión."""
    conexion = g.pop("bd", None)
    if conexion is not None:
        conexion.close()


def hoy():
    """La fecha de hoy en la zona horaria de la app."""
    return datetime.now(ZONA_HORARIA).date()


# --- Sesión --------------------------------------------------------------------

def login_requerido(vista):
    """Decorador: si nadie ha iniciado sesión, manda a la pantalla de login."""
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if "usuario_id" not in session:
            return redirect(url_for("login"))
        return vista(*args, **kwargs)
    return envoltura


def iniciar_sesion(usuario):
    """Guarda quién es el usuario en la cookie de sesión (firmada con SECRET_KEY)."""
    session.clear()
    session["usuario_id"] = usuario["id"]
    session["nombre"] = usuario["nombre"]


# --- Rutas: cuentas ------------------------------------------------------------

@app.route("/registro", methods=["GET", "POST"])
def registro():
    if "usuario_id" in session:
        return redirect(url_for("inicio"))
    if request.method == "GET":
        return render_template("registro.html")

    nombre = request.form.get("nombre", "").strip()
    correo = request.form.get("correo", "").strip().lower()
    contrasena = request.form.get("contrasena", "")

    error = None
    if not nombre or not correo or not contrasena:
        error = "Llena todos los campos."
    elif len(nombre) > 60:
        error = "El nombre es demasiado largo."
    elif "@" not in correo:
        error = "Escribe un correo válido."
    elif len(contrasena) < 8:
        error = "La contraseña debe tener al menos 8 caracteres."
    else:
        try:
            # La contraseña se guarda SOLO como hash (scrypt con sal aleatoria).
            usuario = bd().execute(
                "INSERT INTO usuarios (nombre, correo, password_hash) VALUES (%s, %s, %s)"
                " RETURNING id, nombre",
                (nombre, correo, generate_password_hash(contrasena)),
            ).fetchone()
        except psycopg.errors.UniqueViolation:
            # La columna correo es UNIQUE: la base de datos rechaza los repetidos.
            error = "Ya existe una cuenta con ese correo."
        else:
            iniciar_sesion(usuario)
            return redirect(url_for("inicio"))

    return render_template("registro.html", error=error, nombre=nombre, correo=correo), 400


@app.route("/login", methods=["GET", "POST"])
def login():
    if "usuario_id" in session:
        return redirect(url_for("inicio"))
    if request.method == "GET":
        return render_template("login.html")

    correo = request.form.get("correo", "").strip().lower()
    contrasena = request.form.get("contrasena", "")
    usuario = bd().execute(
        "SELECT id, nombre, password_hash FROM usuarios WHERE correo = %s", (correo,)
    ).fetchone()

    if usuario and check_password_hash(usuario["password_hash"], contrasena):
        iniciar_sesion(usuario)
        return redirect(url_for("inicio"))

    # El mismo mensaje si el correo no existe o si la contraseña está mal,
    # para no revelar qué correos tienen cuenta.
    return render_template("login.html", error="Correo o contraseña incorrectos.", correo=correo), 401


@app.post("/salir")
def salir():
    session.clear()
    return redirect(url_for("login"))


# --- Rutas: hábitos ------------------------------------------------------------

@app.get("/")
@login_requerido
def inicio():
    """Pantalla Hoy."""
    return render_template("hoy.html")


# --- Rutas: salud --------------------------------------------------------------

@app.get("/salud")
def salud():
    """Render la consulta para saber si la app y la base de datos responden."""
    bd().execute("SELECT 1")
    return jsonify(estado="ok")


# Al arrancar la app (con gunicorn o python app.py) se crean las tablas que falten.
crear_tablas()

if __name__ == "__main__":
    # Solo para desarrollo en tu Mac. Puerto 8000 porque macOS ocupa el 5000 (AirPlay).
    app.run(debug=True, port=8000)
