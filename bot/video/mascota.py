# -*- coding: utf-8 -*-
"""Mascota animada del canal (sprites en assets/mascota, se dibujan con scripts/crear_mascota.py)."""

import math
import os
from functools import lru_cache

import numpy as np
from PIL import Image
from moviepy import VideoClip

from bot.config import ANCHO, DIR_MASCOTA, FPS


# Mascota del canal: un pingüino gamer (tupé de punta, auriculares y sudadera con rayo), en una
# burbuja de hielo arriba a la derecha (lejos de los botones de YouTube). Entra con un rebote justo al acabar el gancho
# (cuando más gente se va), mueve la boca con la voz, parpadea, se sorprende y da un saltito en cada golpe y pone
# ojos felices en la pregunta final. Capas en mascota/*.png (se dibujan con crear_mascota.py).
MASCOTA = True
MASCOTA_DIAMETRO = 200
MASCOTA_POS = (ANCHO - MASCOTA_DIAMETRO - 26, 128)
# Tamaño de la mascota dentro de la burbuja y cuánto baja (igual que ESCALA_EN_BURBUJA/Y_EN_BURBUJA de crear_mascota.py)
ESCALA_MASCOTA, Y_MASCOTA = 1.0, 0.07
ESTADOS_OJOS_MASCOTA = ("normal", "cerrados", "sorpresa", "felices")


@lru_cache(maxsize=1)
def sprites_mascota():
    """Capas de mascota/ (ojos x boca) ya combinadas a su tamaño final, más la burbuja. None si faltan los PNG."""
    carpeta = DIR_MASCOTA

    def cargar(nombre):
        return Image.open(os.path.join(carpeta, nombre)).convert("RGBA")

    try:
        base, fondo, aro = cargar("base.png"), cargar("burbuja_fondo.png"), cargar("burbuja_aro.png")
        capas_ojos = {e: cargar(f"ojos_{e}.png") for e in ESTADOS_OJOS_MASCOTA}
        capas_boca = [cargar(f"boca_{n}.png") for n in range(4)]
    except Exception as e:
        print(f"   [!] Mascota desactivada: faltan sus imágenes ({e}). Créalas con: python crear_mascota.py")
        return None
    lado = int(MASCOTA_DIAMETRO * ESCALA_MASCOTA)
    poses = {}
    for e, ojos in capas_ojos.items():
        for n, boca in enumerate(capas_boca):
            img = base.copy()
            img.alpha_composite(ojos)
            img.alpha_composite(boca)
            poses[(e, n)] = img.resize((lado, lado), Image.Resampling.LANCZOS)
    d = (MASCOTA_DIAMETRO, MASCOTA_DIAMETRO)
    return poses, fondo.resize(d, Image.Resampling.LANCZOS), aro.resize(d, Image.Resampling.LANCZOS)


_cache_mascota = {}


def fotograma_mascota(sprites, ojos, boca, dy, escala):
    """Mascota dentro de la burbuja, desplazada dy píxeles (botecitos) y escalada (entrada). Se cachea: se repite mucho."""
    clave = (ojos, boca, dy, escala)
    if clave not in _cache_mascota:
        poses, fondo, aro = sprites
        d = fondo.width
        pose = poses[(ojos, boca)]
        x, y = (d - pose.width) // 2, int(d * Y_MASCOTA) + dy
        lienzo = fondo.copy()
        caja = (max(0, -x), max(0, -y), min(pose.width, d - x), min(pose.height, d - y))
        if caja[2] > caja[0] and caja[3] > caja[1]:
            lienzo.alpha_composite(pose.crop(caja), (max(0, x), max(0, y)))
        lienzo.putalpha(fondo.getchannel("A"))  # lo que asoma fuera de la burbuja no se ve
        lienzo.alpha_composite(aro)
        if escala != 1.0:
            nd = max(1, int(d * escala))
            esc = lienzo.resize((nd, nd), Image.Resampling.BILINEAR)
            if nd >= d:
                o = (nd - d) // 2
                lienzo = esc.crop((o, o, o + d, o + d))
            else:
                lienzo = Image.new("RGBA", (d, d), (0, 0, 0, 0))
                lienzo.alpha_composite(esc, ((d - nd) // 2, (d - nd) // 2))
        _cache_mascota[clave] = (np.array(lienzo.convert("RGB")), np.asarray(lienzo.getchannel("A"), dtype=np.uint8))
    return _cache_mascota[clave]


def crear_clip_mascota(duracion, envolvente, golpes, t_global, parpadeos, entrada=False, final=False):
    """Clip de la mascota para una escena: boca según el volumen de la voz (cambia cada 2 fotogramas, como en los
    dibujos animados), parpadeos, ojos de sorpresa y saltito en los golpes, ojos felices en la pregunta final."""
    sprites = sprites_mascota()
    if sprites is None:
        return None
    niveles = np.digitize(envolvente, [0.12, 0.38, 0.68])
    niveles = niveles[(np.arange(len(niveles)) // 2) * 2]

    def estado(t):
        k = min(len(niveles) - 1, max(0, int(t * FPS)))
        tg = t_global + t
        if any(0 <= t - g < 0.45 for g in golpes):
            ojos = "sorpresa"
        elif final and t > duracion - 1.3:
            ojos = "felices"
        elif any(0 <= tg - p < 0.13 for p in parpadeos):
            ojos = "cerrados"
        else:
            ojos = "normal"
        salto = max((math.sin(math.pi * (t - g) / 0.32) for g in golpes if 0 <= t - g < 0.32), default=0.0)
        dy = 3.0 * math.sin(2 * math.pi * 0.7 * tg) - 5.0 * float(envolvente[k]) - 12.0 * salto
        escala = 1.0
        if entrada and t < 0.3:
            x = t / 0.3
            escala = round(0.2 + 0.8 * x + 0.3 * math.sin(math.pi * x), 2)  # aparece con rebote
        return ojos, int(niveles[k]), int(round(dy / 2.0) * 2), escala

    clip = VideoClip(frame_function=lambda t: fotograma_mascota(sprites, *estado(t))[0], duration=duracion)
    mascara = VideoClip(frame_function=lambda t: fotograma_mascota(sprites, *estado(t))[1].astype(np.float32) / 255.0,
                        is_mask=True, duration=duracion)
    return clip.with_mask(mascara).with_position(MASCOTA_POS)
