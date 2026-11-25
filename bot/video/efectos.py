# -*- coding: utf-8 -*-
"""Efectos visuales: cámara dinámica, golpes en palabras clave, onomatopeyas de cómic, líneas de velocidad e insignia de serie."""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoClip

from bot.config import ALTO, ANCHO, DUR_ZOOM_CORTE, FPS, FUENTE_H, FUENTE_W, rng, ZOOM_CORTE
from bot.video.mascota import MASCOTA_POS
from bot.video.tipografia import AMARILLO, BLANCO, COLOR_CAJA_KARAOKE, fuente, ruta_fuente_comic


# Golpes visuales en las palabras clave (*palabra*): zoom rápido + temblor + destello
GOLPES = True
DUR_GOLPE, ZOOM_GOLPE, TEMBLOR_GOLPE, DESTELLO_GOLPE = 0.28, 0.09, 14, 0.35
SEPARACION_GOLPES, MAX_GOLPES_ESCENA = 1.2, 3
# Onomatopeyas de cómic (¡BOOM!, ¡ZAS!...) con líneas de velocidad en el primer golpe de algunas escenas.
# Nunca en el gancho (ahí manda el titular) ni en la pregunta final.
ONOMATOPEYAS = True
PROB_ONOMATOPEYA = 0.45
PALABRAS_ONOMATOPEYA = ["¡BOOM!", "¡ZAS!", "¡POW!", "¡CRACK!", "¡BAM!", "¡WHAM!", "¡KABOOM!", "¡PUM!"]
PALABRAS_ONOMATOPEYA_JUEGOS = ["¡K.O.!", "¡COMBO!", "¡CRÍTICO!", "¡BOOM!", "¡PUM!", "¡WOW!"]
DUR_ONOMATOPEYA, DUR_LINEAS = 0.65, 0.3
ZONA_ONOMATOPEYA = (200, 470, 470, 620)   # dónde cae su centro (x mín, x máx, y mín, y máx): sobre los subtítulos


def repartir_cortes(duracion, n, inicios_subtitulos, iman=0.35):
    """Divide la escena en n tramos iguales y pega cada corte al subtítulo más cercano (cortar justo cuando
    entra una palabra nueva se nota más rítmico). Devuelve [(inicio, fin), ...]."""
    cortes = []
    for k in range(1, n):
        t = duracion * k / n
        cerca = [x for x in inicios_subtitulos if abs(x - t) <= iman]
        cortes.append(min(cerca, key=lambda x: abs(x - t)) if cerca else t)
    bordes = [0.0] + cortes + [duracion]
    for k in range(1, len(bordes)):  # ningún tramo de menos de 0,6 s
        bordes[k] = min(max(bordes[k], bordes[k - 1] + 0.6), duracion)
    return [(a, b) for a, b in zip(bordes, bordes[1:]) if b - a > 0.05]


def filtrar_golpes(tiempos, duracion, es_apertura):
    """Como mucho MAX_GOLPES_ESCENA por escena y separados: si todo golpea, nada destaca."""
    elegidos = []
    for t in sorted(tiempos):
        if (es_apertura and t < 0.35) or t > duracion - 0.15:
            continue  # en la apertura ya suena el golpe inicial
        if elegidos and t - elegidos[-1] < SEPARACION_GOLPES:
            continue
        elegidos.append(t)
    return elegidos[:MAX_GOLPES_ESCENA]


def aplicar_golpes(clip, golpes):
    """Zoom de golpe que vuelve suave, temblor que se apaga y destello blanco breve en cada golpe.
    Fuera de los golpes devuelve el fotograma tal cual (no frena el render)."""
    def efecto(get_frame, t):
        frame = get_frame(t)
        pasados = [t - g for g in golpes if 0 <= t - g < DUR_GOLPE]
        if not pasados:
            return frame
        d = min(pasados)
        k = 1.0 - d / DUR_GOLPE                       # 1 justo en el golpe -> 0 al acabar
        h, w = frame.shape[:2]
        temblor = TEMBLOR_GOLPE * k
        zoom = 1.0 + ZOOM_GOLPE * k * k + 2.2 * temblor / w   # margen para que el temblor no deje bordes negros
        vw, vh = w / zoom, h / zoom
        n = int(t * FPS)
        x0 = min(max((w - vw) / 2 + temblor * np.sin(n * 2.7), 0), w - vw)
        y0 = min(max((h - vh) / 2 + temblor * np.cos(n * 1.9), 0), h - vh)
        salida = np.asarray(Image.fromarray(frame).transform((w, h), Image.Transform.EXTENT,
                                                             data=(x0, y0, x0 + vw, y0 + vh),
                                                             resample=Image.Resampling.BILINEAR))
        if d < 0.1:
            a = DESTELLO_GOLPE * (1 - d / 0.1)
            salida = (salida * (1 - a) + 255 * a).astype(np.uint8)
        return salida

    return clip.transform(efecto)


MOVIMIENTOS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "zoom_in_left", "zoom_in_right"]


def crear_clip_visual(ruta_imagen, duracion, aplicar_trans, movimiento=None):
    """Imagen con movimiento de cámara (zoom o paneo). Con aplicar_trans entra con un zoom que vuelve rápido:
    el corte se nota con fuerza y, a diferencia del deslizamiento de antes, nunca enseña bordes negros."""
    img = Image.open(ruta_imagen).convert("RGB")
    if img.size != (FUENTE_W, FUENTE_H):
        img = img.resize((FUENTE_W, FUENTE_H), Image.Resampling.LANCZOS)
    src_w, src_h = img.size
    tipo = movimiento or rng.choice(MOVIMIENTOS)
    intensidad = rng.uniform(0.12, 0.22)

    def frame_func(t):
        progreso = min(t / max(duracion, 0.1), 1.0)
        zoom, x_pct, y_pct = 1.0, 0.5, 0.5
        if tipo == "zoom_in":
            zoom = 1.0 + intensidad * progreso
        elif tipo == "zoom_out":
            zoom = (1.0 + intensidad) - intensidad * progreso
        elif tipo == "pan_left":
            zoom, x_pct = 1.0 + intensidad, 1.0 - progreso
        elif tipo == "pan_right":
            zoom, x_pct = 1.0 + intensidad, progreso
        elif tipo == "pan_up":
            zoom, y_pct = 1.0 + intensidad, 1.0 - progreso
        elif tipo == "pan_down":
            zoom, y_pct = 1.0 + intensidad, progreso
        elif tipo == "zoom_in_left":
            zoom, x_pct = 1.0 + intensidad * progreso, 0.2
        elif tipo == "zoom_in_right":
            zoom, x_pct = 1.0 + intensidad * progreso, 0.8
        if aplicar_trans and t < DUR_ZOOM_CORTE:
            zoom *= 1.0 + ZOOM_CORTE * (1.0 - t / DUR_ZOOM_CORTE) ** 2
        vw, vh = src_w / zoom, src_h / zoom
        x0, y0 = (src_w - vw) * x_pct, (src_h - vh) * y_pct
        return np.asarray(img.transform((ANCHO, ALTO), Image.Transform.EXTENT, data=(x0, y0, x0 + vw, y0 + vh),
                                        resample=Image.Resampling.BILINEAR))

    return VideoClip(frame_function=frame_func, duration=duracion)


def crear_onomatopeya(texto, ruta):
    """'¡BOOM!' de cómic: letras amarillas con contorno negro y sombra roja sobre un estallido blanco, algo girado."""
    ruta_font = ruta_fuente_comic()
    medida = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    tamano = 120
    while True:
        font = ImageFont.truetype(ruta_font, tamano) if ruta_font else fuente(tamano)
        x0, y0, x1, y1 = medida.textbbox((0, 0), texto, font=font, stroke_width=9)
        if x1 - x0 <= 320 or tamano <= 60:
            break
        tamano -= 6
    tw, th = x1 - x0, y1 - y0
    rx, ry = tw * 0.5 + 44, th * 0.5 + 56
    lado = int(2 * max(rx, ry) * 1.1 + 30)
    img = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = lado / 2
    puntas = 14
    estallido = []
    for k in range(puntas * 2):
        a = math.pi * k / puntas + rng.uniform(-0.06, 0.06)
        f = rng.uniform(0.96, 1.1) if k % 2 == 0 else rng.uniform(0.66, 0.74)
        estallido.append((c + rx * f * math.cos(a), c + ry * f * math.sin(a)))
    d.polygon(estallido, fill=(255, 255, 255, 255))
    d.line(estallido + [estallido[0]], fill=(0, 0, 0, 255), width=7, joint="curve")
    tx, ty = c - tw / 2 - x0, c - th / 2 - y0
    d.text((tx + 7, ty + 7), texto, font=font, fill=COLOR_CAJA_KARAOKE, stroke_width=9, stroke_fill=COLOR_CAJA_KARAOKE)
    d.text((tx, ty), texto, font=font, fill=AMARILLO, stroke_width=9, stroke_fill="black")
    img.rotate(rng.uniform(-12, 12), resample=Image.Resampling.BICUBIC, expand=True).save(ruta)
    return ruta


@lru_cache(maxsize=1)
def lineas_velocidad():
    """Líneas de velocidad radiales de cómic con el centro despejado (se dibujan una vez por vídeo)."""
    img = Image.new("RGBA", (ANCHO, ALTO), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = ANCHO / 2, ALTO * 0.45
    for k in range(64):
        a = 2 * math.pi * k / 64 + rng.uniform(-0.03, 0.03)
        r0, abertura = rng.uniform(330, 430), rng.uniform(0.008, 0.02)
        d.polygon([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
                   (cx + 1500 * math.cos(a - abertura), cy + 1500 * math.sin(a - abertura)),
                   (cx + 1500 * math.cos(a + abertura), cy + 1500 * math.sin(a + abertura))], fill=(255, 255, 255, 150))
    return np.array(img.convert("RGB")), np.asarray(img.getchannel("A"), dtype=np.float32) / 255.0


def crear_clip_lineas(duracion):
    rgb, alfa = lineas_velocidad()
    clip = VideoClip(frame_function=lambda t: rgb, duration=duracion)
    mascara = VideoClip(frame_function=lambda t: alfa * max(0.0, 1.0 - t / duracion) ** 1.5,
                        is_mask=True, duration=duracion)
    return clip.with_mask(mascara)


def crear_clip_pop(ruta, duracion, dur_pop=0.16, dur_salida=0.16):
    """Imagen que aparece creciendo con rebote, se queda y se desvanece al final. Fotogramas precalculados."""
    img = Image.open(ruta).convert("RGBA")
    w, h = img.size
    cache = {}

    def fotograma(t):
        x = min(1.0, t / dur_pop)
        e = 1.0 if x >= 1.0 else round(0.35 + 0.65 * x + 0.35 * math.sin(math.pi * x), 2)  # 0,35 → ~1,09 → 1
        if e not in cache:
            esc = img.resize((max(1, int(w * e)), max(1, int(h * e))), Image.Resampling.BILINEAR)
            if e >= 1.0:
                ox, oy = (esc.width - w) // 2, (esc.height - h) // 2
                lienzo = esc.crop((ox, oy, ox + w, oy + h))
            else:
                lienzo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                lienzo.alpha_composite(esc, ((w - esc.width) // 2, (h - esc.height) // 2))
            cache[e] = (np.array(lienzo.convert("RGB")), np.asarray(lienzo.getchannel("A"), dtype=np.float32) / 255.0)
        return cache[e]

    def opacidad(t):  # dur_salida = 0: se queda hasta el final sin desvanecerse
        return 1.0 if dur_salida <= 0 else min(1.0, max(0.0, (duracion - t) / dur_salida))

    clip = VideoClip(frame_function=lambda t: fotograma(t)[0], duration=duracion)
    mascara = VideoClip(frame_function=lambda t: fotograma(t)[1] * opacidad(t), is_mask=True, duration=duracion)
    return clip.with_mask(mascara)


INSIGNIA_POS = (24, 150)   # arriba a la izquierda, frente a la mascota (que va a la derecha)


def crear_insignia_serie(serie, episodio, ruta="cache/insignia_serie.png"):
    """Etiqueta de la serie ('¿QUIÉN GANA? #12'): caja roja del canal, texto blanco y el número en amarillo."""
    nombre, numero = serie.upper(), f"#{episodio}"
    medida = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    for tamano in range(38, 20, -2):  # que no llegue a la burbuja de la mascota
        font = fuente(tamano)
        espacio = medida.textlength(" ", font=font)
        ancho = medida.textlength(nombre, font=font) + espacio + medida.textlength(numero, font=font)
        if ancho + 40 <= MASCOTA_POS[0] - INSIGNIA_POS[0] - 24:
            break
    ascenso, descenso = font.getmetrics()
    w, h = int(ancho + 40), ascenso + descenso + 18
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, w + 4, h + 4), radius=h // 2, fill=COLOR_CAJA_KARAOKE, outline="black", width=4)
    x, y = 24, 4 + 9
    d.text((x, y), nombre, font=font, fill=BLANCO, stroke_width=2, stroke_fill="black")
    d.text((x + medida.textlength(nombre, font=font) + espacio, y), numero, font=font, fill=AMARILLO,
           stroke_width=2, stroke_fill="black")
    img.save(ruta)
    return ruta
