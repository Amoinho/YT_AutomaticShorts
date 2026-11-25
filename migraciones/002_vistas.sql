-- Vistas para consultar la base de datos a mano (consola de Neon, SQL Editor): no las usa el bot.

-- Un vídeo por fila con su guion completo y cómo le ha ido
CREATE VIEW guiones AS
SELECT v.id,
       v.youtube_id,
       'https://youtube.com/shorts/' || v.youtube_id                       AS enlace,
       v.fecha,
       v.publica,
       v.personaje,
       v.formato,
       v.titulo,
       (SELECT string_agg(e.orden || '. ' || e.texto, E'\n' ORDER BY e.orden)
          FROM escenas e WHERE e.video_id = v.id)                         AS guion,
       s.views,
       s.likes,
       round((s.enganche * 100)::numeric, 1)                              AS enganche_pct,
       round(s.pct_visto::numeric, 1)                                     AS pct_visto
FROM videos v
LEFT JOIN estadisticas s ON s.youtube_id = v.youtube_id;

-- Qué formatos funcionan mejor (mediana, que no se deja arrastrar por un vídeo viral)
CREATE VIEW rendimiento_formatos AS
SELECT v.formato,
       count(*)                                                           AS videos,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY s.views)               AS mediana_views,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY s.enganche) * 100)::numeric, 1) AS mediana_enganche_pct
FROM videos v
JOIN estadisticas s ON s.youtube_id = v.youtube_id
WHERE s.views IS NOT NULL
GROUP BY v.formato
ORDER BY mediana_views DESC;
