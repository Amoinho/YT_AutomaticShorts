"""Subida a YouTube."""

import logging
import re

from bot.config import NOMBRE_CANAL

log = logging.getLogger(__name__)

HASHTAGS = {"videojuegos": "#shorts #videojuegos #gaming #gamer #steam", "frikadas": "#shorts #quiz #friki #trivia #emojis"}
MAX_TAGS = 480   # YouTube admite 500 caracteres entre todas


def descripcion(guion, credito=None):
    return "\n\n".join(x for x in [
        guion.descripcion,
        f"📺 {guion.tema} · episodio {guion.episodio}. Suscríbete a {NOMBRE_CANAL}: juegos, retos y frikadas cada día.",
        "Vídeo: tráileres y capturas oficiales de cada juego en Steam; pertenecen a sus creadores.",
        credito,
        HASHTAGS[guion.tematica],
    ] if x)


def etiquetas(guion):
    tags, total = [], 0
    for tag in [*guion.tags, "videojuegos", "gaming", "videojuegos en español", NOMBRE_CANAL, "shorts"]:
        tag = re.sub(r"[<>\",]", "", tag)
        if tag and tag not in tags and total + len(tag) + 2 <= MAX_TAGS:
            tags.append(tag)
            total += len(tag) + 2
    return tags


def subir_a_youtube(youtube, ruta_video, guion, credito=None, publicar_en=None):
    """Con publicar_en se sube en privado y YouTube lo publica a esa hora. Devuelve (ok, video_id)."""
    from googleapiclient.http import MediaFileUpload

    estado = {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    if publicar_en:
        estado.update(privacyStatus="private", publishAt=publicar_en.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    try:
        log.info(f"Subiendo a YouTube ({NOMBRE_CANAL})...")
        request = youtube.videos().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": guion.titulo[:100],
                    "description": descripcion(guion, credito).replace("<", "").replace(">", "")[:4900],
                    "tags": etiquetas(guion),
                    "defaultLanguage": "es",
                    "defaultAudioLanguage": "es",
                    "categoryId": "20" if guion.tematica == "videojuegos" else "24",  # 20 = Videojuegos, 24 = Entretenimiento
                },
                "status": estado,
            },
            media_body=MediaFileUpload(ruta_video, chunksize=-1, resumable=True),
        )
        video_id = request.execute(num_retries=3).get("id")
        cuando = f"programado para el {publicar_en:%Y-%m-%d a las %H:%M} UTC" if publicar_en else "publicado"
        log.info(f"Subido y {cuando}: https://youtube.com/shorts/{video_id}")
        return True, video_id
    except Exception as e:
        log.warning(f"Error subiendo a YouTube: {e}")
        return False, None
