-- Esquema inicial: sustituye historial/historial_friki.txt, historial/estadisticas.json e historial/demanda.json.
-- Lo aplica bot/db.py (aplicar_migraciones) en orden, una sola vez, dentro de una transacción.

CREATE TABLE videos (
    id          SERIAL PRIMARY KEY,
    youtube_id  TEXT UNIQUE,
    id_guion    TEXT,
    fecha       TIMESTAMP NOT NULL,        -- cuándo se generó (hora de la máquina; en GitHub Actions, UTC)
    publica     TIMESTAMPTZ,               -- hora programada de publicación (NULL = se publicó al momento)
    personaje   TEXT NOT NULL,
    formato     TEXT NOT NULL,
    tematica    TEXT NOT NULL CHECK (tematica IN ('comics', 'videojuegos')),
    rival       TEXT,
    secuela_de  TEXT,
    universo    TEXT,
    titulo      TEXT,
    fuente      TEXT,
    wiki        TEXT,                      -- secciones de Wikipedia usadas, separadas por " || "
    resumen     TEXT,
    montaje     TEXT,                      -- versión del montaje (VERSION_MONTAJE)
    serie       TEXT,
    episodio    INT,
    tendencia   NUMERIC,                   -- ratio de tendencia si se eligió por estar de moda
    variantes   JSONB NOT NULL DEFAULT '{}'  -- test A/B: {"largo": "medio", "cta": "encuesta", ...}
);

CREATE INDEX videos_publica_idx ON videos (publica);

CREATE TABLE escenas (
    video_id  INT REFERENCES videos (id) ON DELETE CASCADE,
    orden     SMALLINT,
    texto     TEXT NOT NULL,
    PRIMARY KEY (video_id, orden)
);

-- Última foto de cada vídeo (YouTube Data API + Analytics)
CREATE TABLE estadisticas (
    youtube_id             TEXT PRIMARY KEY REFERENCES videos (youtube_id) ON DELETE CASCADE,
    views                  INT,
    likes                  INT,
    comentarios            INT,
    compartidos            INT,
    subs                   INT,
    enganche               DOUBLE PRECISION,   -- % que no desliza al empezar (engagedViews / views)
    pct_visto              DOUBLE PRECISION,
    seg_vistos             DOUBLE PRECISION,
    ret_3s                 DOUBLE PRECISION,
    curva                  JSONB,              -- retención cada 10 % del vídeo
    actualizado            TIMESTAMPTZ,        -- última lectura de visitas
    retencion_actualizada  TIMESTAMPTZ         -- última lectura de retención
);

-- Serie temporal: una fila por vídeo y día (permite ver cómo crece cada vídeo)
CREATE TABLE visitas_diarias (
    youtube_id   TEXT REFERENCES videos (youtube_id) ON DELETE CASCADE,
    fecha        DATE,
    views        INT,
    likes        INT,
    comentarios  INT,
    PRIMARY KEY (youtube_id, fecha)
);

-- Estado del bot que se guarda como documento (p. ej. la demanda de Wikipedia, que se recalcula entera cada día)
CREATE TABLE estado (
    clave        TEXT PRIMARY KEY,
    valor        JSONB NOT NULL,
    actualizado  TIMESTAMPTZ NOT NULL DEFAULT now()
);
