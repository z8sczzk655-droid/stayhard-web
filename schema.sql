-- Tablas de Stay Hard. La app ejecuta este archivo cada vez que arranca;
-- gracias a IF NOT EXISTS, correrlo de nuevo no cambia nada.

CREATE TABLE IF NOT EXISTS usuarios (
    id            SERIAL PRIMARY KEY,
    nombre        TEXT NOT NULL,
    correo        TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    creado_en     TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS habitos (
    id          SERIAL PRIMARY KEY,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    nombre      TEXT NOT NULL,
    emoji       TEXT,
    color       TEXT NOT NULL DEFAULT 'rojo',
    dias        TEXT NOT NULL DEFAULT '1234567',   -- 1 = lunes ... 7 = domingo
    archivado   BOOLEAN NOT NULL DEFAULT FALSE,
    creado_en   TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS registros (
    id         SERIAL PRIMARY KEY,
    habito_id  INTEGER NOT NULL REFERENCES habitos(id) ON DELETE CASCADE,
    fecha      DATE NOT NULL,
    UNIQUE (habito_id, fecha)                      -- un registro por hábito por día
);
