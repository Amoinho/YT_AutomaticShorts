# -*- coding: utf-8 -*-
"""Subida del Short a YouTube: título, descripción, etiquetas y publicación (al momento o programada)."""

import logging
import re

from bot.catalogo.consultas import nombre_es, tematica_de
from bot.config import NOMBRE_CANAL
from bot.utils import sin_asteriscos

log = logging.getLogger(__name__)


def pregunta_final(datos):
    preguntas = re.findall(r"¿[^¿?]+\?", sin_asteriscos(datos["escenas"][-1]["texto"]))
    return preguntas[-1] if preguntas else ""


def subir_a_youtube(youtube, ruta_video, datos, plan, credito=None, publicar_en=None):
    """Sube el vídeo. Con publicar_en (datetime UTC) se sube en privado y YouTube lo hace público a esa hora;
    sin él, se publica al momento. Devuelve (éxito, video_id)."""
    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        log.warning("Faltan las librerías de YouTube.")
        return False, None

    personaje, universo = datos["personaje"], datos.get("universo") or "Marvel"
    es_juego = (datos.get("tematica") or tematica_de(personaje)) == "videojuegos"
    rival = plan.get("rival")
    hashtag = "#" + re.sub(r"[^0-9A-Za-zÁÉÍÓÚáéíóúÑñ]", "", nombre_es(personaje))
    pregunta = pregunta_final(datos)
    if es_juego:
        hashtag_saga = "#" + re.sub(r"[^0-9A-Za-zÁÉÍÓÚáéíóúÑñ]", "", universo)
        hashtags = f"#shorts #videojuegos #gaming {hashtag}" + (f" {hashtag_saga}" if hashtag_saga.lower() != hashtag.lower() else "")
    else:
        hashtags = f"#shorts #{universo.lower()} #comics {hashtag} #superheroes"
    descripcion = "\n\n".join(x for x in [
        datos.get("descripcion_youtube"),
        f"👉 {pregunta} ¡Te leo en comentarios!" if pregunta else "¿Qué opinas? ¡Te leo en comentarios!",
        (f"📺 Serie «{datos['serie']}» · episodio {datos['episodio']}. Suscríbete para no perderte el siguiente."
         if datos.get("serie") else None),
        f"Suscríbete a {NOMBRE_CANAL} para más secretos de cómics y videojuegos cada día.",
        credito,
        hashtags,
    ] if x)

    if es_juego:
        candidatos_tags = [personaje, nombre_es(personaje), universo, f"curiosidades de {nombre_es(personaje)}",
                           f"secretos de {universo}", "videojuegos", "gaming", "curiosidades de videojuegos",
                           "secretos de videojuegos", "videojuegos en español", NOMBRE_CANAL, "shorts"]
    else:
        candidatos_tags = [personaje, nombre_es(personaje), f"{personaje} comics", f"curiosidades de {nombre_es(personaje)}",
                           rival, f"{personaje} vs {rival}" if rival else None, universo, f"{universo} comics",
                           "comics en español", "superhéroes", "curiosidades de cómics", NOMBRE_CANAL, "shorts"]
    tags, total = [], 0
    for tag in candidatos_tags:
        if tag and tag not in tags and total + len(tag) + 2 <= 480:
            tags.append(tag)
            total += len(tag) + 2

    estado = {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    if publicar_en:
        estado.update(privacyStatus="private", publishAt=publicar_en.strftime("%Y-%m-%dT%H:%M:%S.000Z"))

    try:
        log.info(f"Subiendo a YouTube ({NOMBRE_CANAL})...")
        request = youtube.videos().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": datos["titulo_youtube"][:100],
                    "description": descripcion[:4900],
                    "tags": tags,
                    "defaultLanguage": "es",
                    "defaultAudioLanguage": "es",
                    "categoryId": "20" if es_juego else "24",  # 20 = Videojuegos, 24 = Entretenimiento
                },
                "status": estado,
            },
            media_body=MediaFileUpload(ruta_video, chunksize=-1, resumable=True),
        )
        response = request.execute(num_retries=3)
        video_id = response.get("id")
        if publicar_en:
            log.info(f"Subido y programado para el {publicar_en:%Y-%m-%d a las %H:%M} UTC: https://youtube.com/shorts/{video_id}")
        else:
            log.info(f"Publicado en YouTube: https://youtube.com/shorts/{video_id}")
        return True, video_id
    except Exception as e:
        log.warning(f"Error subiendo a YouTube: {e}")
        return False, None
