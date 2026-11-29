"""Historial de vídeos y estadísticas (PostgreSQL)."""

import hashlib
import re
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from bot.catalogo.formatos import SERIE_DE_FORMATO, SERIES
from bot.config import VERSION_MONTAJE
from bot.db import conexion
from bot.utils import sin_asteriscos

CAMPOS_TEXTO = ("id_guion", "personaje", "formato", "tematica", "rival", "secuela_de", "universo", "titulo", "fuente",
                "wiki", "resumen", "montaje", "serie")
CAMPOS_STATS = ("views", "likes", "comentarios", "compartidos", "subs", "enganche", "pct_visto", "seg_vistos",
                "ret_3s", "curva")


def id_valido(video_id):
    return bool(video_id) and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(video_id)) is not None


def _fila_a_video(fila):
    """Fila -> diccionario del vídeo, solo con los campos que tienen valor."""
    v = {"video_id": fila["youtube_id"], "fecha": f"{fila['fecha']:%Y-%m-%d %H:%M:%S}"}
    if v["video_id"] is None:
        del v["video_id"]
    v.update({c: fila[c] for c in CAMPOS_TEXTO if fila[c] is not None})
    if fila["publica"] is not None:
        v["publica"] = f"{fila['publica'].astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC"
    if fila["episodio"] is not None:
        v["episodio"] = str(fila["episodio"])
    if fila["tendencia"] is not None:
        v["tendencia"] = str(fila["tendencia"])
    if fila["variantes"]:
        v["variantes"] = "; ".join(f"{k}={o}" for k, o in fila["variantes"].items())
        v.update({f"var_{k}": o for k, o in fila["variantes"].items()})
    v["escenas"] = fila["escenas"]
    return v


def leer_historial():
    """Vídeos en orden cronológico (de inserción)."""
    with conexion() as conn:
        filas = conn.execute("""
            SELECT v.*, COALESCE(ARRAY(SELECT texto FROM escenas e WHERE e.video_id = v.id ORDER BY orden),
                                 '{}') AS escenas
            FROM videos v ORDER BY v.id""").fetchall()
    return [_fila_a_video(f) for f in filas]


def guardar_en_historial(datos, plan, video_id, publica=None):
    """Guarda el vídeo y sus escenas en una transacción."""
    fecha = datetime.now().replace(microsecond=0)
    id_guion = hashlib.sha256(f"{datos['personaje']}_{datos['titulo_youtube']}_{fecha:%Y-%m-%d %H:%M:%S}"
                              .encode("utf-8")).hexdigest()
    with conexion() as conn:
        fila = conn.execute("""
            INSERT INTO videos (youtube_id, id_guion, fecha, publica, personaje, formato, tematica, rival, secuela_de,
                                titulo, fuente, wiki, resumen, montaje, serie, episodio, tendencia, variantes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id""",
            (video_id, id_guion, fecha, publica, datos["personaje"], plan.get("formato") or "desconocido",
             plan.get("tematica") or "comics", plan.get("rival"), plan.get("secuela_de"), datos["titulo_youtube"],
             datos.get("fuente"), plan.get("wiki"), datos.get("resumen"), VERSION_MONTAJE,
             datos.get("serie"), datos.get("episodio"), plan.get("tendencia"), Jsonb(plan.get("variantes") or {}))
        ).fetchone()
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO escenas (video_id, orden, texto) VALUES (%s, %s, %s)",
                            [(fila["id"], i, sin_asteriscos(e["texto"])) for i, e in enumerate(datos["escenas"], 1)])


def asignar_serie(datos, plan, videos):
    """Serie y número de episodio según el formato ("¿Quién gana? #12")."""
    serie = SERIE_DE_FORMATO.get(plan.get("formato")) if SERIES else None
    datos["titulo_youtube"] = re.sub(r"\s*\|[^|]*#\d+\s*$", "", datos["titulo_youtube"])  # por si el guion traía una
    if not serie:
        return datos
    previos = [int(v["episodio"]) for v in videos
               if v.get("serie") == serie and str(v.get("episodio", "")).strip().isdigit()]
    datos.update(serie=serie, episodio=max(previos, default=0) + 1)
    return datos


def cargar_stats():
    """{youtube_id: stats}, con ts y ret_ts como timestamp."""
    with conexion() as conn:
        filas = conn.execute("SELECT * FROM estadisticas").fetchall()
    stats = {}
    for f in filas:
        s = {c: f[c] for c in CAMPOS_STATS if f[c] is not None}
        if f["actualizado"] is not None:
            s["ts"] = f["actualizado"].timestamp()
        if f["retencion_actualizada"] is not None:
            s["ret_ts"] = f["retencion_actualizada"].timestamp()
        stats[f["youtube_id"]] = s
    return stats


def guardar_stats(stats):
    """Actualiza estadisticas y la fila de hoy en visitas_diarias."""
    def fecha(ts):
        return datetime.fromtimestamp(ts, timezone.utc) if ts else None

    filas = [(vid, *[Jsonb(s.get(c)) if c == "curva" and s.get(c) is not None else s.get(c) for c in CAMPOS_STATS],
              fecha(s.get("ts")), fecha(s.get("ret_ts")))
             for vid, s in stats.items()]
    columnas = ", ".join(CAMPOS_STATS)
    actualizar = ", ".join(f"{c} = EXCLUDED.{c}" for c in (*CAMPOS_STATS, "actualizado", "retencion_actualizada"))
    with conexion() as conn, conn.cursor() as cur:
        cur.executemany(f"""
            INSERT INTO estadisticas (youtube_id, {columnas}, actualizado, retencion_actualizada)
            VALUES (%s, {", ".join(["%s"] * len(CAMPOS_STATS))}, %s, %s)
            ON CONFLICT (youtube_id) DO UPDATE SET {actualizar}""", filas)
        cur.executemany("""
            INSERT INTO visitas_diarias (youtube_id, fecha, views, likes, comentarios)
            VALUES (%s, CURRENT_DATE, %s, %s, %s)
            ON CONFLICT (youtube_id, fecha) DO UPDATE
            SET views = EXCLUDED.views, likes = EXCLUDED.likes, comentarios = EXCLUDED.comentarios""",
            [(vid, s["views"], s.get("likes"), s.get("comentarios"))
             for vid, s in stats.items() if isinstance(s.get("views"), int)])


def aplicar_stats(videos, stats):
    for v in videos:
        s = stats.get(v.get("video_id", ""))
        if s and isinstance(s.get("views"), int):
            v["views"] = s["views"]
            v["likes"] = s.get("likes", 0)
            v["comentarios"] = s.get("comentarios", 0)
        if s and isinstance(s.get("pct_visto"), (int, float)):
            v["pct_visto"] = s["pct_visto"]
            v["seg_vistos"] = s.get("seg_vistos")
            v["ret_3s"] = s.get("ret_3s")
            v["curva"] = s.get("curva")
        if s and isinstance(s.get("enganche"), (int, float)):
            v["enganche"] = s["enganche"]
        if s and isinstance(s.get("subs"), (int, float)):
            v["subs"] = s["subs"]
            v["compartidos"] = s.get("compartidos", 0)


def edad_horas(v):
    """Horas desde que el vídeo es público (negativo si aún está programado)."""
    try:
        if v.get("publica"):
            publica = datetime.strptime(v["publica"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - publica).total_seconds() / 3600
        return (datetime.now() - datetime.strptime(v.get("fecha", ""), "%Y-%m-%d %H:%M:%S")).total_seconds() / 3600
    except Exception:
        return 9999.0
