-- Sistema v6 (bot/shorts): qué juegos o acertijos salieron en cada vídeo, para no repetirlos, y la temática friki.
-- Compatible con el código anterior: la columna nueva tiene valor por defecto.

ALTER TABLE videos ADD COLUMN juegos JSONB NOT NULL DEFAULT '[]';

ALTER TABLE videos DROP CONSTRAINT videos_tematica_check;
ALTER TABLE videos ADD CONSTRAINT videos_tematica_check CHECK (tematica IN ('comics', 'videojuegos', 'frikadas'));
