# -*- coding: utf-8 -*-
"""Subtítulos dinámicos de 1-2 palabras con karaoke y rótulo superior."""

import re

import numpy as np
from PIL import Image, ImageDraw
from moviepy import VideoClip

from bot.catalogo.consultas import nombre_es, PALABRAS_GENERICAS
from bot.config import ALTO_ROTULO, ANCHO
from bot.utils import limpiar_texto, normalizar_texto
from bot.video.tipografia import AMARILLO, BLANCO, COLOR_CAJA_KARAOKE, fuente


# Subtítulos karaoke: la palabra que se está diciendo lleva una caja de color detrás
KARAOKE = True


def dividir_en_chunks_dinamicos(texto):
    palabras = texto.split()
    if not palabras:
        return [texto]

    conectores_cortos = {
        "el", "la", "los", "las", "un", "una", "unos", "unas",
        "de", "del", "al", "a", "en", "con", "por", "para", "sin",
        "su", "sus", "mi", "tu", "se", "le", "les", "lo", "me", "te", "nos",
        "no", "ni", "sí", "si", "que", "qué", "y", "e", "o", "u",
        "pero", "como", "más", "muy", "tan", "ya", "fue", "era", "son", "es",
    }

    chunks, i, n = [], 0, len(palabras)
    while i < n:
        p_actual = palabras[i]
        limpia_actual = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p_actual).lower()
        if i == n - 1:
            chunks.append(p_actual)
            break
        p_sig = palabras[i + 1]
        limpia_sig = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p_sig).lower()

        if ("*" in p_actual or len(limpia_actual) >= 8) and limpia_actual not in conectores_cortos:
            chunks.append(p_actual)
            i += 1
        elif limpia_actual in conectores_cortos:
            chunks.append(f"{p_actual} {p_sig}")
            i += 2
        elif "*" in p_sig or len(limpia_sig) >= 9:
            chunks.append(p_actual)
            i += 1
        else:
            chunks.append(f"{p_actual} {p_sig}")
            i += 2
    return chunks or [texto]


def cargar_fuente(texto, max_width=570, es_apertura=False):
    draw = ImageDraw.Draw(Image.new("RGB", (ANCHO, 200)))
    texto_mayus = texto.upper()
    palabras_sueltas = texto_mayus.split() or [texto_mayus]
    for tamano in range(92 if es_apertura else 80, 36, -2):
        font = fuente(tamano)
        bbox_total = draw.textbbox((0, 0), texto_mayus, font=font, stroke_width=6)
        if bbox_total[2] - bbox_total[0] > max_width:
            continue
        if all((draw.textbbox((0, 0), p, font=font, stroke_width=6)[2]) <= max_width for p in palabras_sueltas):
            return font
    return fuente(36)


def crear_subtitulo_rich_text(texto_crudo, indice, es_apertura=False, activa=None):
    """Dibuja el subtítulo. 'activa' = índice de la palabra que se está diciendo (karaoke): lleva caja detrás.
    La maquetación no depende de 'activa', así que las palabras no se mueven al cambiar de una a otra."""
    max_ancho_seguro = 570
    font = cargar_fuente(texto_crudo.replace("*", ""), max_width=max_ancho_seguro, es_apertura=es_apertura)
    tokens = [{"text": w.replace("*", "").upper(), "color": AMARILLO if "*" in w else BLANCO}
              for w in texto_crudo.split() if w.replace("*", "")]

    img = Image.new("RGBA", (ANCHO, 350), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    space_width = draw.textlength(" ", font=font)

    lines, current_line, current_w = [], [], 0
    for t in tokens:
        w = draw.textlength(t["text"], font=font)
        if current_w + w <= max_ancho_seguro or not current_line:
            current_line.append(t)
            current_w += w + space_width
        else:
            lines.append(current_line)
            current_line, current_w = [t], w + space_width
    if current_line:
        lines.append(current_line)

    alturas = []
    for line in lines:
        bbox = draw.textbbox((0, 0), " ".join(t["text"] for t in line), font=font, stroke_width=6)
        alturas.append(bbox[3] - bbox[1])
    y = (350 - (sum(alturas) + (len(lines) - 1) * 14)) // 2

    k = 0
    for i, line in enumerate(lines):
        x = (ANCHO - draw.textlength(" ".join(t["text"] for t in line), font=font)) / 2
        for t in line:
            if k == activa:
                x0, y0, x1, y1 = draw.textbbox((x, y), t["text"], font=font, stroke_width=6)
                draw.rounded_rectangle((x0 - 10, y0 - 6, x1 + 10, y1 + 6), radius=16, fill=COLOR_CAJA_KARAOKE)
            draw.text((x, y), t["text"], font=font, fill=t["color"], stroke_width=6, stroke_fill="black")
            x += draw.textlength(t["text"], font=font) + space_width
            k += 1
        y += alturas[i] + 14

    ruta = f"cache/subtitulo_{indice}.png"
    img.save(ruta)
    return ruta


def palabras_subtitulo(chunk):
    """Las mismas palabras (y en el mismo orden) que dibuja crear_subtitulo_rich_text."""
    return [w for w in chunk.split() if w.replace("*", "")]


def tiempos_palabras(palabras, t_inicio, t_dur, marcas):
    """Segundo (dentro de la escena) en que empieza cada palabra del subtítulo. Usa las marcas de Edge-TTS
    si cuadran con el número de palabras; si no (números, siglas...), reparte por longitud."""
    if not palabras:
        return []
    t_fin = t_inicio + t_dur
    dentro = [m["start"] for m in (marcas or []) if t_inicio - 0.05 <= m["start"] < t_fin - 0.02]
    if len(dentro) == len(palabras):
        return [t_inicio] + [max(t_inicio, x) for x in dentro[1:]]
    largos = [max(len(re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p)), 1) for p in palabras]
    inicios, acumulado = [], 0
    for largo in largos:
        inicios.append(t_inicio + t_dur * acumulado / sum(largos))
        acumulado += largo
    return inicios


def crear_clip_subtitulo(estados, duracion, dur_pop=0.12):
    """Subtítulo con efecto 'pop' al aparecer. 'estados' = ruta PNG o lista de (ruta PNG, segundo en que empieza),
    una por palabra activa (karaoke). Los fotogramas se precalculan para que el render no se frene."""
    if isinstance(estados, str):
        estados = [(estados, 0.0)]
    imagenes = [(Image.open(r).convert("RGBA"), t) for r, t in estados]
    finales = [(np.array(im.convert("RGB")), np.asarray(im.getchannel("A"), dtype=np.float32) / 255.0)
               for im, _ in imagenes]
    img = imagenes[0][0]
    w, h = img.size
    cache = {}

    def fotograma(t):
        if t >= dur_pop or (len(imagenes) > 1 and t >= imagenes[1][1]):
            k = max(j for j, (_, inicio) in enumerate(imagenes) if j == 0 or t >= inicio)
            return finales[k]
        escala = round(1.12 - (t / dur_pop) * 0.12, 3)
        if escala not in cache:
            nw, nh = int(w * escala), int(h * escala)
            grande = img.resize((nw, nh), Image.Resampling.BILINEAR)
            x0, y0 = (nw - w) // 2, (nh - h) // 2
            recorte = grande.crop((x0, y0, x0 + w, y0 + h))
            cache[escala] = (np.array(recorte.convert("RGB")),
                             np.asarray(recorte.getchannel("A"), dtype=np.float32) / 255.0)
        return cache[escala]

    clip = VideoClip(frame_function=lambda t: fotograma(t)[0], duration=duracion)
    mascara = VideoClip(frame_function=lambda t: fotograma(t)[1], is_mask=True, duration=duracion)
    return clip.with_mask(mascara)


def crear_rotulo(texto, personaje, ruta="cache/rotulo.png"):
    """Titular fijo arriba (p. ej. '¿Y SI HULK PIERDE EL CONTROL?'): es lo primero que se ve al deslizar."""
    crudo = limpiar_texto(texto)
    if not crudo:
        return None
    hay_marcas = "*" in crudo
    nombre_tokens = {w for n in (personaje, nombre_es(personaje)) for w in normalizar_texto(n).split()
                     if w not in PALABRAS_GENERICAS}
    tokens = []
    for w in crudo.split():
        limpio = w.replace("*", "").upper()
        if not limpio:
            continue
        resaltar = ("*" in w) if hay_marcas else (normalizar_texto(w) in nombre_tokens)
        tokens.append((limpio, AMARILLO if resaltar else BLANCO))
    if not tokens:
        return None

    img = Image.new("RGBA", (ANCHO, ALTO_ROTULO), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    ancho_max = 600

    def repartir(font):
        espacio = draw.textlength(" ", font=font)
        lineas, actual, ancho_actual = [], [], 0.0
        for txt, color in tokens:
            w = draw.textlength(txt, font=font)
            if actual and ancho_actual + espacio + w > ancho_max:
                lineas.append(actual)
                actual, ancho_actual = [(txt, color)], w
            else:
                ancho_actual = w if not actual else ancho_actual + espacio + w
                actual.append((txt, color))
        if actual:
            lineas.append(actual)
        return lineas, espacio

    tamano = 66
    while True:
        font = fuente(tamano)
        lineas, espacio = repartir(font)
        anchos = [sum(draw.textlength(t, font=font) for t, _ in l) + espacio * (len(l) - 1) for l in lineas]
        if (len(lineas) <= 2 and max(anchos) <= ancho_max) or tamano <= 34:
            break
        tamano -= 2

    ascenso, descenso = font.getmetrics()
    alto_linea = ascenso + descenso
    interlinea = int(tamano * 0.08)
    pad_x, pad_y = 26, 14
    caja_w = int(max(anchos)) + 2 * pad_x
    caja_h = len(lineas) * alto_linea + (len(lineas) - 1) * interlinea + 2 * pad_y
    x0, y0 = (ANCHO - caja_w) // 2, max(0, (ALTO_ROTULO - caja_h) // 2)
    draw.rounded_rectangle((x0, y0, x0 + caja_w, y0 + caja_h), radius=24,
                           fill=(0, 0, 0, 190), outline=(255, 234, 0, 255), width=4)
    y = y0 + pad_y
    for linea, ancho_linea in zip(lineas, anchos):
        x = (ANCHO - ancho_linea) / 2
        for txt, color in linea:
            draw.text((x, y), txt, font=font, fill=color, stroke_width=3, stroke_fill="black")
            x += draw.textlength(txt, font=font) + espacio
        y += alto_linea + interlinea
    img.save(ruta)
    return ruta
