# Stay Hard

[![Pruebas](https://github.com/z8sczzk655-droid/stayhard-web/actions/workflows/ci.yml/badge.svg)](https://github.com/z8sczzk655-droid/stayhard-web/actions/workflows/ci.yml)

App web para seguir hábitos diarios: creas tus hábitos, los marcas cada día con un toque y ves crecer tu racha.
Oscura, minimalista y pensada para el celular; se puede agregar a la pantalla de inicio del iPhone como una app.

**Pruébala:** https://stayhard.onrender.com
_(plan gratuito de Render: si nadie la usó en 15 minutos, la primera carga tarda unos 50 segundos en despertar)_

<img src="docs/captura.png" alt="Pantalla Hoy de Stay Hard en un iPhone: progreso 2 de 3 y tarjetas de hábitos con su racha" width="300">

## Qué hace

- **Cuentas:** registro, inicio y cierre de sesión. Cada persona solo ve y modifica sus propios hábitos.
- **Hábitos:** nombre, emoji opcional, uno de 6 colores y los días de la semana en que aplican.
- **Hoy:** tarjetas grandes; un toque marca o desmarca el hábito. Arriba, el progreso del día ("3 de 5").
- **Rachas:** racha actual y mejor racha de cada hábito, contando solo los días en que aplica.
- **Semana:** cuadrícula de los últimos 7 días (hecho, no hecho o no aplicaba).

## Tecnologías

| Pieza | Para qué |
|---|---|
| Python 3.12 + Flask | rutas y plantillas (Jinja) |
| PostgreSQL + psycopg 3 | base de datos, con SQL escrito a mano (sin ORM) |
| werkzeug.security | hash de contraseñas (scrypt) |
| pytest | pruebas contra un PostgreSQL real |
| GitHub Actions | corre las pruebas en cada push |
| Render + Neon | app y base de datos publicadas, en planes gratuitos |
| HTML + CSS propio | sin JavaScript ni librerías de interfaz |

## Cómo se conectan las piezas

```mermaid
flowchart LR
    U["Celular o compu"] -->|HTTPS| R["Render<br/>gunicorn + Flask"]
    R -->|SQL con psycopg| N[("Neon<br/>PostgreSQL")]
    D["Mi Mac"] -->|git push| G["GitHub"]
    G -->|en cada push| A["GitHub Actions<br/>pytest + PostgreSQL de prueba"]
    A -->|si las pruebas pasan| R
```

## Correrla en tu computadora

Necesitas Python 3.12 y PostgreSQL (en Mac, [Postgres.app](https://postgresapp.com)).

```bash
git clone https://github.com/z8sczzk655-droid/stayhard-web.git
cd stayhard-web
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

createdb stayhard        # base para usar la app
createdb stayhard_test   # base para las pruebas

cp .env.example .env     # y cambia SECRET_KEY por una clave propia
python app.py            # abre http://localhost:8000
```

La app crea sus tablas al arrancar: `schema.sql` usa `CREATE TABLE IF NOT EXISTS`.

## Pruebas

```bash
pytest -v
```

- `tests/test_rachas.py` prueba el cálculo de rachas. Es una función pura, así que no necesita base de datos.
- `tests/test_app.py` usa la app real contra `stayhard_test`: registro e inicio de sesión, contraseña incorrecta, crear, editar, marcar y desmarcar hábitos, y que **un usuario no pueda ver ni tocar los hábitos de otro** (la app responde 404).
- Antes de cada prueba se vacían las tablas (`TRUNCATE ... RESTART IDENTITY CASCADE`). Como seguro, las pruebas se niegan a correr si `DATABASE_URL` apunta a una base cuyo nombre no termine en `_test`.

## Pipeline (GitHub Actions)

`.github/workflows/ci.yml` corre en cada push y pull request a `main`:

1. **pruebas:** levanta un PostgreSQL 16 temporal (espera a que responda con `pg_isready`), instala Python 3.12 y las dependencias (con caché de pip) y corre `pytest -v`. Si una prueba falla, el pipeline sale en rojo y no se publica nada.
2. **publicar:** solo en push a `main` y solo si las pruebas pasaron. Si existe el secreto `RENDER_DEPLOY_HOOK`, avisa a Render; si no, deja un aviso, porque Render ya publica solo con *Auto-Deploy: After CI Checks Pass*.

## Publicación

- **Neon:** PostgreSQL gratuito. Su URL de conexión va en la variable `DATABASE_URL` de Render.
- **Render** (Web Service gratuito): Build `pip install -r requirements.txt`, Start `gunicorn app:app`, Health Check `/salud`, variables `DATABASE_URL` y `SECRET_KEY`. El archivo `.python-version` fija Python 3.12.
- Con *Auto-Deploy: After CI Checks Pass*, cada push a `main` que pasa las pruebas se publica solo.

En el plan gratuito, Render apaga la app tras 15 minutos sin visitas; la primera visita después tarda unos segundos.

## Seguridad

- SQL siempre con parámetros (`%s`), nunca armado con texto del usuario: evita la inyección SQL.
- Toda consulta de hábitos y registros filtra por el usuario de la sesión; si el hábito no es suyo, la app responde 404.
- Contraseñas guardadas solo como hash (scrypt con sal).
- Cookie de sesión firmada con `SECRET_KEY`, `HttpOnly`, `SameSite=Lax` y `Secure` en producción. Toda acción que cambia datos es `POST`.
- Ningún secreto en el repositorio: `.env` está en `.gitignore` y `.env.example` solo trae valores de ejemplo.

## Estructura

```
app.py               rutas, sesión y conexión a la base de datos
rachas.py            cálculo de rachas y de la semana (funciones puras)
schema.sql           tablas
templates/           páginas (Jinja)
static/              estilos.css, manifest.json, icono.png
tests/               pruebas con pytest
.github/workflows/   pipeline de GitHub Actions
docs/                captura de pantalla del README
```

## Próximos pasos

1. Zona horaria por usuario (hoy toda la app usa la de Ciudad de México para decidir qué día es "hoy").
2. Recuperar la contraseña por correo y limitar los intentos de inicio de sesión.
3. Recordatorios con notificaciones y estadísticas por mes.
