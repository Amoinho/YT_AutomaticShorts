# -*- coding: utf-8 -*-
"""Música de fondo y efectos de sonido (assets/musica y assets/sfx)."""

import logging
import os

from moviepy import AudioFileClip, concatenate_audioclips

from bot.config import DIR_MUSICA, DIR_SFX, rng

log = logging.getLogger(__name__)


EXTENSIONES_AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
CLAVES_WHOOSH = ("whoosh", "swoosh", "woosh", "swing", "swipe", "transition")


def listar_audios(carpeta):
    if not os.path.isdir(carpeta):
        return []
    return sorted(os.path.join(carpeta, n) for n in os.listdir(carpeta)
                  if os.path.isfile(os.path.join(carpeta, n)) and os.path.splitext(n)[1].lower() in EXTENSIONES_AUDIO)


def clasificar_sfx():
    impactos, whooshes = [], []
    for ruta in listar_audios(DIR_SFX):
        (whooshes if any(k in os.path.basename(ruta).lower() for k in CLAVES_WHOOSH) else impactos).append(ruta)
    return impactos, whooshes


def efecto_para_escena(i, duracion, impactos, whooshes):
    """Golpe en el gancho y un 'whoosh' suave en cada transición (marca el ritmo y retiene)."""
    try:
        if i == 0 and impactos:
            sfx = AudioFileClip(rng.choice(impactos))
            return sfx.subclipped(0, min(1.5, sfx.duration, duracion)).with_volume_scaled(0.38)
        if i > 0 and whooshes:
            sfx = AudioFileClip(rng.choice(whooshes))
            return sfx.subclipped(0, min(0.6, sfx.duration, duracion)).with_volume_scaled(0.22)
    except Exception:
        return None
    return None


def credito_musica(ruta):
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    titulo = nombre.split(" - ")[0].strip() or nombre
    if "kevin macleod" in nombre.lower():  # CC BY 4.0: la atribución es obligatoria
        return (f'🎵 "{titulo}" Kevin MacLeod (incompetech.com) · Licensed under Creative Commons: '
                f'By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/')
    return f"🎵 Música: {nombre}"


def preparar_musica(duracion):
    archivos = listar_audios(DIR_MUSICA)
    if not archivos:
        log.info("No hay música en 'assets/musica/'. El vídeo irá sin música de fondo.")
        return None, None
    ruta = rng.choice(archivos)
    try:
        musica = AudioFileClip(ruta)
        if musica.duration > 45:
            musica = musica.subclipped(rng.uniform(15, min(35, musica.duration - 20)), musica.duration)
        if musica.duration < duracion:
            musica = concatenate_audioclips([musica] * (int(duracion // musica.duration) + 1))
        musica = musica.subclipped(0, duracion).with_volume_scaled(0.14)
        log.info(f"Música: {os.path.basename(ruta)}")
        return musica, credito_musica(ruta)
    except Exception as e:
        log.warning(f"Error con la música: {e}")
        return None, None
