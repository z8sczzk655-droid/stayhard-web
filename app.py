"""Stay Hard: app web para seguir hábitos diarios.

Flask para las rutas y PostgreSQL (psycopg 3) con SQL escrito a mano.
"""

import hashlib
import os
from datetime import datetime
from functools import wraps
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from dotenv import load_dotenv
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   session, url_for)
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash

from rachas import calcular_rachas, ultimos_7_dias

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
    # El navegador guarda CSS, ícono y manifest por un año en vez de volver a
    # pedirlos en cada pantalla: un viaje menos al servidor en cada toque.
    SEND_FILE_MAX_AGE_DEFAULT=365 * 24 * 60 * 60,
)


# --- Archivos estáticos ----------------------------------------------------------

def huella_estaticos():
    """Huella corta del contenido de static/: cambia en cuanto cambia cualquier archivo."""
    huella = hashlib.sha256()
    for archivo in sorted(Path(app.static_folder).rglob("*")):
        if archivo.is_file():
            huella.update(archivo.name.encode())
            huella.update(archivo.read_bytes())
    return huella.hexdigest()[:10]


VERSION_ESTATICOS = huella_estaticos()


@app.url_defaults
def agregar_version(endpoint, valores):
    """url_for('static', ...) agrega ?v=<huella>. Al cambiar el CSS cambia la
    dirección, así que el navegador descarga el nuevo en vez de usar el guardado.
    En desarrollo (python app.py) la huella se recalcula en cada página para ver
    los cambios del CSS sin reiniciar."""
    if endpoint == "static":
        valores.setdefault("v", huella_estaticos() if app.debug else VERSION_ESTATICOS)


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
    # La sesión dura 31 días. Sin esto, la app agregada a inicio en el iPhone
    # pediría iniciar sesión cada vez que se cierra.
    session.permanent = True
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


# --- Hábitos -------------------------------------------------------------------

COLORES = ["rojo", "naranja", "amarillo", "verde", "azul", "morado"]
DIAS_SEMANA = [  # (número, inicial, nombre); 1 = lunes, igual que date.isoweekday()
    ("1", "L", "lunes"), ("2", "M", "martes"), ("3", "M", "miércoles"), ("4", "J", "jueves"),
    ("5", "V", "viernes"), ("6", "S", "sábado"), ("7", "D", "domingo"),
]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
FRASE = "La motivación va y viene. La disciplina se queda."

# Las plantillas pueden usar estas listas directamente.
app.jinja_env.globals.update(COLORES=COLORES, DIAS_SEMANA=DIAS_SEMANA)


@app.template_filter("fecha_larga")
def fecha_larga(fecha):
    """date(2026, 12, 13) -> "domingo 13 de diciembre", sin depender del idioma del servidor."""
    return f"{DIAS_SEMANA[fecha.weekday()][2]} {fecha.day} de {MESES[fecha.month - 1]}"


def buscar_habito(habito_id):
    """Busca un hábito SOLO entre los del usuario en sesión. Si no es suyo, 404."""
    habito = bd().execute(
        "SELECT id, nombre, emoji, color, dias FROM habitos"
        " WHERE id = %s AND usuario_id = %s AND NOT archivado",
        (habito_id, session["usuario_id"]),
    ).fetchone()
    if habito is None:
        abort(404)
    return habito


def habitos_con_fechas():
    """Hábitos activos del usuario en sesión, cada uno con las fechas en que se marcó."""
    usuario_id = session["usuario_id"]
    habitos = bd().execute(
        "SELECT id, nombre, emoji, color, dias FROM habitos"
        " WHERE usuario_id = %s AND NOT archivado ORDER BY creado_en, id",
        (usuario_id,),
    ).fetchall()
    registros = bd().execute(
        "SELECT r.habito_id, r.fecha FROM registros r"
        " JOIN habitos h ON h.id = r.habito_id WHERE h.usuario_id = %s",
        (usuario_id,),
    ).fetchall()

    fechas = {}
    for registro in registros:
        fechas.setdefault(registro["habito_id"], set()).add(registro["fecha"])
    for habito in habitos:
        habito["fechas"] = fechas.get(habito["id"], set())
    return habitos


def leer_formulario_habito():
    """Lee y valida el formulario de hábito. Regresa (datos, error)."""
    datos = {
        "nombre": request.form.get("nombre", "").strip(),
        "emoji": request.form.get("emoji", "").strip(),
        "color": request.form.get("color", ""),
        # Solo días del 1 al 7, sin repetir y en orden: ["5", "1", "3"] -> "135"
        "dias": "".join(sorted(set(request.form.getlist("dias")) & set("1234567"))),
    }
    if not datos["nombre"]:
        return datos, "Ponle nombre al hábito."
    if len(datos["nombre"]) > 60:
        return datos, "El nombre es demasiado largo."
    if len(datos["emoji"]) > 8:
        return datos, "En el emoji solo cabe un emoji."
    if datos["color"] not in COLORES:
        return datos, "Elige uno de los colores."
    if not datos["dias"]:
        return datos, "Elige al menos un día."
    return datos, None


# --- Rutas: hábitos ------------------------------------------------------------

@app.get("/")
@login_requerido
def inicio():
    """Pantalla Hoy: los hábitos que tocan hoy, como tarjetas para marcar."""
    fecha = hoy()
    todos = habitos_con_fechas()
    de_hoy = [h for h in todos if str(fecha.isoweekday()) in h["dias"]]
    for habito in de_hoy:
        habito["hecho"] = fecha in habito["fechas"]
        habito["racha"], habito["mejor"] = calcular_rachas(habito["fechas"], habito["dias"], fecha)
    hechos = sum(1 for h in de_hoy if h["hecho"])
    # El hábito que se acaba de marcar (si hay) anima su palomita una sola vez.
    recien = session.pop("recien_marcado", None)
    return render_template("hoy.html", fecha=fecha, habitos=de_hoy, hechos=hechos,
                           total_habitos=len(todos), frase=FRASE, recien=recien)


@app.route("/habitos/nuevo", methods=["GET", "POST"])
@login_requerido
def nuevo_habito():
    if request.method == "GET":
        return render_template("habito_form.html", habito={"color": "rojo", "dias": "1234567"})

    datos, error = leer_formulario_habito()
    if error:
        return render_template("habito_form.html", habito=datos, error=error), 400

    bd().execute(
        "INSERT INTO habitos (usuario_id, nombre, emoji, color, dias) VALUES (%s, %s, %s, %s, %s)",
        (session["usuario_id"], datos["nombre"], datos["emoji"] or None, datos["color"], datos["dias"]),
    )
    if str(hoy().isoweekday()) in datos["dias"]:
        flash("Hábito creado. ¡A darle!")
    else:
        flash("Hábito creado. Hoy no te toca: aparecerá los días que elegiste.")
    return redirect(url_for("inicio"))


@app.route("/habitos/<int:habito_id>/editar", methods=["GET", "POST"])
@login_requerido
def editar_habito(habito_id):
    habito = buscar_habito(habito_id)  # 404 si no es del usuario
    if request.method == "GET":
        return render_template("habito_form.html", habito=habito)

    datos, error = leer_formulario_habito()
    if error:
        return render_template("habito_form.html", habito=datos | {"id": habito_id}, error=error), 400

    bd().execute(
        "UPDATE habitos SET nombre = %s, emoji = %s, color = %s, dias = %s"
        " WHERE id = %s AND usuario_id = %s",
        (datos["nombre"], datos["emoji"] or None, datos["color"], datos["dias"],
         habito_id, session["usuario_id"]),
    )
    flash("Cambios guardados.")
    return redirect(url_for("inicio"))


@app.post("/habitos/<int:habito_id>/archivar")
@login_requerido
def archivar_habito(habito_id):
    buscar_habito(habito_id)  # 404 si no es del usuario
    bd().execute(
        "UPDATE habitos SET archivado = TRUE WHERE id = %s AND usuario_id = %s",
        (habito_id, session["usuario_id"]),
    )
    flash("Hábito archivado.")
    return redirect(url_for("inicio"))


@app.post("/habitos/<int:habito_id>/marcar")
@login_requerido
def marcar(habito_id):
    buscar_habito(habito_id)  # 404 si no es del usuario
    # ON CONFLICT DO NOTHING: si ya estaba marcado hoy, no se duplica.
    bd().execute(
        "INSERT INTO registros (habito_id, fecha) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (habito_id, hoy()),
    )
    session["recien_marcado"] = habito_id
    return redirect(url_for("inicio"))


@app.post("/habitos/<int:habito_id>/desmarcar")
@login_requerido
def desmarcar(habito_id):
    buscar_habito(habito_id)  # 404 si no es del usuario
    bd().execute("DELETE FROM registros WHERE habito_id = %s AND fecha = %s", (habito_id, hoy()))
    return redirect(url_for("inicio"))


@app.get("/semana")
@login_requerido
def semana():
    """Cuadrícula de los últimos 7 días de cada hábito, con sus rachas."""
    fecha = hoy()
    habitos = habitos_con_fechas()
    for habito in habitos:
        habito["semana"] = ultimos_7_dias(habito["fechas"], habito["dias"], fecha)
        habito["racha"], habito["mejor"] = calcular_rachas(habito["fechas"], habito["dias"], fecha)
    return render_template("semana.html", habitos=habitos, fecha=fecha)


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
