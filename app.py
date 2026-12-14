"""Stay Hard: app web para seguir hábitos diarios.

Flask para las rutas y PostgreSQL (psycopg 3) con SQL escrito a mano.
"""

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from dotenv import load_dotenv
from flask import Flask, g, jsonify
from psycopg.rows import dict_row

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


# --- Rutas ---------------------------------------------------------------------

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
