# -*- coding: utf-8 -*-
"""Fuentes (Anton para subtítulos, Bangers para onomatopeyas) y colores del montaje."""

import os
from functools import lru_cache

from PIL import ImageFont

from bot.config import DIR_FUENTES


AMARILLO, BLANCO = "#FFEA00", "#FFFFFF"


COLOR_CAJA_KARAOKE = "#FF1F4B"


FUENTE_COMIC = os.path.join(DIR_FUENTES, "Bangers-Regular.ttf")   # licencia OFL (assets/fuentes/OFL_Bangers.txt)


RUTAS_FUENTES = [
    os.path.join(DIR_FUENTES, "Anton-Regular.ttf"),   # incluida en el repo (estilo Impact, licencia OFL)
    "impact.ttf",
    "C:/Windows/Fonts/impact.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


@lru_cache(maxsize=1)
def ruta_fuente():
    for ruta in RUTAS_FUENTES:
        try:
            ImageFont.truetype(ruta, 20)
            return ruta
        except Exception:
            continue
    return None


@lru_cache(maxsize=128)
def fuente(tamano):
    ruta = ruta_fuente()
    if ruta:
        return ImageFont.truetype(ruta, tamano)
    try:
        return ImageFont.load_default(tamano)
    except TypeError:
        return ImageFont.load_default()


@lru_cache(maxsize=1)
def ruta_fuente_comic():
    try:
        ImageFont.truetype(FUENTE_COMIC, 20)
        return FUENTE_COMIC
    except Exception:
        return ruta_fuente()
