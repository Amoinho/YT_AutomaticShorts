"""Piezas gráficas: textos, píldoras, cuenta atrás, emojis y mascota. Todo en RGBA y con caché."""

import os
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from bot.config import DIR_FUENTES, DIR_MASCOTA
from bot.shorts.ajustes import DIR_EMOJIS
from bot.shorts.emojis import archivo

BLANCO, NEGRO, AMARILLO = (255, 255, 255), (12, 12, 18), (255, 222, 0)
VERDE, NARANJA, ROJO, GRIS = (45, 212, 92), (255, 138, 31), (255, 45, 74), (150, 155, 170)
NIVELES = [("FÁCIL", VERDE), ("MEDIO", AMARILLO), ("DIFÍCIL", NARANJA), ("EXPERTO", ROJO)]
CENTRO = 540


@lru_cache(maxsize=128)
def fuente(tamano):
    return ImageFont.truetype(os.path.join(DIR_FUENTES, "Anton-Regular.ttf"), tamano)


def _ancho(texto, tamano, borde):
    c = fuente(tamano).getbbox(texto, stroke_width=borde)
    return c[2] - c[0]


def partir(texto, tamano, ancho_max, borde=0):
    lineas = [""]
    for palabra in texto.split():
        prueba = f"{lineas[-1]} {palabra}".strip()
        if lineas[-1] and _ancho(prueba, tamano, borde) > ancho_max:
            lineas.append(palabra)
        else:
            lineas[-1] = prueba
    if len(lineas) == 2:   # las dos de ancho parecido: que no quede una palabra suelta
        p = texto.split()
        cortes = [(" ".join(p[:k]), " ".join(p[k:])) for k in range(1, len(p))]
        lineas = list(min(cortes, key=lambda c: max(_ancho(c[0], tamano, borde), _ancho(c[1], tamano, borde))))
    return lineas


@lru_cache(maxsize=256)
def texto(cadena, tamano, color=BLANCO, borde=None, ancho_max=900, max_lineas=2, alinear="center", resaltar=(), color2=AMARILLO):
    """Texto con contorno negro. Baja de tamaño hasta caber en `max_lineas`. `resaltar`: palabras en `color2`."""
    borde = max(3, tamano // 11) if borde is None else borde
    while True:
        lineas = partir(cadena, tamano, ancho_max, borde)
        if (len(lineas) <= max_lineas and all(_ancho(l, tamano, borde) <= ancho_max for l in lineas)) or tamano <= 26:
            break
        tamano -= 4
    f = fuente(tamano)
    alto_linea = int(tamano * 1.22)
    ancho = max(_ancho(l, tamano, borde) for l in lineas) + 2 * borde + 8
    img = Image.new("RGBA", (ancho, alto_linea * len(lineas) + 2 * borde + tamano // 3), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for n, linea in enumerate(lineas):
        w = f.getlength(linea)
        x = borde + 4 if alinear == "left" else (ancho - w) / 2
        y = borde + n * alto_linea
        if borde:
            d.text((x, y + max(2, tamano // 22)), linea, font=f, fill=NEGRO, stroke_width=borde, stroke_fill=NEGRO)
        for palabra in linea.split(" "):
            es2 = palabra.strip("¿?¡!.,:") in resaltar
            d.text((x, y), palabra, font=f, fill=color2 if es2 else color, stroke_width=borde, stroke_fill=NEGRO)
            x += f.getlength(palabra + " ")
    return img


@lru_cache(maxsize=128)
def pildora(cadena, tamano, fondo, color=NEGRO, margen=None, radio=None, ancho_max=940):
    """Texto sobre una caja redondeada."""
    interior = texto(cadena, tamano, color, borde=0, ancho_max=ancho_max, max_lineas=1)
    m = margen or tamano // 2
    c = interior.getbbox() or (0, 0, *interior.size)
    w, h = c[2] - c[0] + 2 * m, int(tamano * 1.5)
    img = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), (radio or h // 3) * 2, fill=fondo)
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    img.alpha_composite(interior.crop(c), (m, (h - (c[3] - c[1])) // 2))
    return img


@lru_cache(maxsize=1)
def degradado():
    """Oscurece un poco arriba y abajo para que los textos se lean sobre cualquier juego."""
    col = Image.new("L", (1, 1920))
    for y in range(1920):
        a = max(0.0, 1 - y / 560) * 165 + max(0.0, (y - 960) / 960) * 190
        col.putpixel((0, y), int(min(200, a)))
    img = Image.new("RGBA", (1080, 1920), (6, 6, 14, 0))
    img.putalpha(col.resize((1080, 1920)))
    return img


def reloj(resto, total, color, lado=190):
    """Cuenta atrás circular con el número dentro."""
    s = lado * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, s - 4, s - 4), fill=(12, 12, 18, 225))
    d.arc((22, 22, s - 22, s - 22), 0, 360, fill=(70, 72, 88), width=26)
    d.arc((22, 22, s - 22, s - 22), -90, -90 + 360 * max(0.0, resto / total), fill=color, width=26)
    img = img.resize((lado, lado), Image.Resampling.LANCZOS)
    n = texto(str(max(1, int(resto + 0.999))), int(lado * 0.46), BLANCO, borde=0)
    c = n.getbbox()
    n = n.crop(c)
    img.alpha_composite(n, ((lado - n.width) // 2, (lado - n.height) // 2))
    return img


@lru_cache(maxsize=64)
def emoji(e, lado):
    return Image.open(os.path.join(DIR_EMOJIS, archivo(e))).convert("RGBA").resize((lado, lado), Image.Resampling.LANCZOS)


@lru_cache(maxsize=4)
def mascota(lado, ojos="felices", boca="2"):
    base = Image.open(os.path.join(DIR_MASCOTA, "base.png")).convert("RGBA")
    for capa in (f"ojos_{ojos}.png", f"boca_{boca}.png"):
        c = Image.open(os.path.join(DIR_MASCOTA, capa)).convert("RGBA")
        base.alpha_composite(c.resize(base.size) if c.size != base.size else c)
    return base.resize((lado, lado), Image.Resampling.LANCZOS)


# ---- Animación ----
def rebote(t, dur=0.28):
    """Escala de una pieza que aparece con un pequeño rebote (0 -> 1,12 -> 1)."""
    if t <= 0:
        return 0.0
    if t >= dur:
        return 1.0
    x = t / dur
    return 1.12 * (1 - (1 - min(1.0, x / 0.65)) ** 3) if x < 0.65 else 1.12 - 0.12 * (x - 0.65) / 0.35


def pegar(lienzo, pieza, cx, cy, escala=1.0):
    """Pega `pieza` centrada en (cx, cy)."""
    if escala <= 0.02:
        return
    if abs(escala - 1) > 0.004:
        pieza = pieza.resize((max(1, int(pieza.width * escala)), max(1, int(pieza.height * escala))), Image.Resampling.BILINEAR)
    lienzo.paste(pieza, (int(cx - pieza.width / 2), int(cy - pieza.height / 2)), pieza)
