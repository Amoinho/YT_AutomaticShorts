# -*- coding: utf-8 -*-
"""
Dibuja la mascota del canal: un ajolote friki (sudadera con rayo y auriculares al cuello) en capas PNG.

  mascota/base.png               cuerpo, cabeza, branquias y mofletes (sin ojos ni boca)
  mascota/ojos_<estado>.png      normal, cerrados (parpadeo), sorpresa (en los golpes), felices (pregunta final)
  mascota/boca_<n>.png           0 = sonrisa cerrada ... 3 = muy abierta (sigue el volumen de la voz)
  mascota/burbuja_fondo.png      fondo redondo (agua) donde aparece en el vídeo
  mascota/burbuja_aro.png        aro amarillo de la burbuja
  mascota/preview.png            todas las combinaciones, para verla de un vistazo

Por qué un ajolote: es un icono mexicano (México = 32 % del público del canal) y ningún canal de cómics lo usa.
Todas las capas tienen el mismo lienzo (512x512) y la misma posición: el bot solo las superpone.
Se ejecuta una vez (python crear_mascota.py). Para cambiar de mascota basta con sustituir estos PNG por otros del
mismo tamaño (por ejemplo, de un ilustrador) que respeten las posiciones de ojos y boca.
"""

import math
import os

from PIL import Image, ImageDraw, ImageChops

S = 1024        # se dibuja a 1024 px y se reduce a 512: bordes suaves sin dientes de sierra
FINAL = 512
CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mascota")

TINTA = (34, 16, 40, 255)
PIEL = (255, 164, 204, 255)
PIEL_SOMBRA = (238, 120, 174, 255)
PECAS = (242, 118, 172, 255)
BRANQUIA = (255, 74, 138, 255)
BRANQUIA_CLARA = (255, 136, 182, 255)
MOFLETE = (255, 92, 150, 150)
SUDADERA = (92, 58, 214, 255)
SUDADERA_SOMBRA = (64, 38, 158, 255)
AMARILLO = (255, 234, 0, 255)        # el mismo amarillo que las palabras clave
ROJO = (255, 31, 75, 255)            # el mismo rojo que la caja del karaoke
ROJO_OSCURO = (150, 12, 44, 255)
BLANCO = (255, 255, 255, 255)
BOCA_DENTRO = (112, 20, 58, 255)
LENGUA = (255, 112, 156, 255)

GROSOR = 18                           # contorno de cómic
CABEZA = (214, 236, 810, 696)
RADIO_CABEZA = 220
OJO_IZQ, OJO_DER, Y_OJOS = 404, 620, 440
Y_BOCA = 574
# Encuadre dentro de la burbuja: tiene que coincidir con ESCALA_MASCOTA e Y_MASCOTA de tiktokauto_friki.py
ESCALA_EN_BURBUJA, Y_EN_BURBUJA = 1.0, 0.07

# Branquias del lado izquierdo (base, punto de control, punta); el lado derecho es su reflejo
BRANQUIAS = [
    ((300, 340), (200, 250), (130, 172)),
    ((262, 436), (160, 404), (84, 366)),
    ((280, 532), (186, 566), (108, 610)),
]


def lienzo():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))


def reducir(img):
    return img.resize((FINAL, FINAL), Image.Resampling.LANCZOS)


def recortar_a(capa, mascara):
    capa.putalpha(ImageChops.multiply(capa.getchannel("A"), mascara))
    return capa


def curva(p0, p1, p2, n=26):
    """Bézier cuadrática: puntos de la branquia desde la cabeza hasta la punta."""
    pts = []
    for k in range(n):
        t = k / (n - 1)
        pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    return pts


def dibujar_branquias(d, color, extra):
    """Tallo que se estrecha + flecos (bolitas) a los dos lados del tramo exterior. 'extra' engorda todo:
    primero se dibuja en negro engordado (contorno) y encima en color, así el contorno queda unido."""
    for espejo in (False, True):
        for base, ctrl, punta in BRANQUIAS:
            if espejo:
                base, ctrl, punta = [(S - x, y) for x, y in (base, ctrl, punta)]
            pts = curva(base, ctrl, punta)
            for k, (x, y) in enumerate(pts):
                r = 30 - 12 * k / (len(pts) - 1) + extra
                d.ellipse((x - r, y - r, x + r, y + r), fill=color)
            for k in range(7, len(pts), 3):
                (x0, y0), (x1, y1) = pts[k - 1], pts[k]
                largo = math.hypot(x1 - x0, y1 - y0) or 1.0
                nx, ny = -(y1 - y0) / largo, (x1 - x0) / largo
                t = k / (len(pts) - 1)
                separacion, r = 36 - 10 * t, 21 - 6 * t + extra
                for s in (1, -1):
                    cx, cy = x1 + s * nx * separacion, y1 + s * ny * separacion
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
            r = 24 + extra
            d.ellipse((punta[0] - r, punta[1] - r, punta[0] + r, punta[1] + r), fill=color)


def dibujar_base():
    img = lienzo()
    d = ImageDraw.Draw(img)

    # Branquias (detrás de la cabeza): contorno, color y un brillo en el tallo
    dibujar_branquias(d, TINTA, 10)
    dibujar_branquias(d, BRANQUIA, 0)
    for espejo in (False, True):
        for base, ctrl, punta in BRANQUIAS:
            if espejo:
                base, ctrl, punta = [(S - x, y) for x, y in (base, ctrl, punta)]
            pts = curva(base, ctrl, punta)[4:-4]
            d.line(pts, fill=BRANQUIA_CLARA, width=12, joint="curve")

    # Capucha (detrás del cuello) y sudadera con sombra a la derecha
    d.ellipse((300, 600, 724, 770), fill=SUDADERA_SOMBRA, outline=TINTA, width=GROSOR)
    torso = (282, 676, 742, S + 160)
    d.rounded_rectangle(torso, radius=150, fill=SUDADERA, outline=TINTA, width=GROSOR)
    mascara_torso = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara_torso).rounded_rectangle((torso[0] + GROSOR // 2, torso[1] + GROSOR // 2,
                                                     torso[2] - GROSOR // 2, torso[3]), radius=140, fill=255)
    sombra = lienzo()
    ImageDraw.Draw(sombra).polygon([(650, 676), (760, 676), (760, S), (600, S)], fill=SUDADERA_SOMBRA)
    img.alpha_composite(recortar_a(sombra, mascara_torso))
    d = ImageDraw.Draw(img)

    # Rayo amarillo en el pecho
    rayo = [(560, 812), (470, 912), (518, 912), (482, 1010), (590, 884), (538, 884), (588, 812)]
    d.polygon(rayo, fill=AMARILLO)
    d.line(rayo + [rayo[0]], fill=TINTA, width=12, joint="curve")

    # Cordones de la capucha
    for x0, x1 in ((452, 440), (572, 584)):
        d.line((x0, 730, x1, 850), fill=TINTA, width=22)
        d.line((x0, 730, x1, 850), fill=BLANCO, width=10)
        d.rounded_rectangle((x1 - 11, 846, x1 + 11, 882), radius=5, fill=BLANCO, outline=TINTA, width=6)

    # Cabeza: rosa con sombra abajo, brillo arriba y pecas
    d.rounded_rectangle(CABEZA, radius=RADIO_CABEZA, fill=PIEL_SOMBRA)
    x0, y0, x1, y1 = CABEZA
    d.rounded_rectangle((x0, y0, x1, y1 - 38), radius=RADIO_CABEZA, fill=PIEL)
    brillo = lienzo()
    ImageDraw.Draw(brillo).ellipse((300, 270, 470, 340), fill=(255, 255, 255, 110))
    img.alpha_composite(brillo)
    d = ImageDraw.Draw(img)
    for cx, cy, r in ((520, 282, 11), (566, 300, 8), (476, 304, 8), (610, 328, 6), (430, 330, 6)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=PECAS)
    d.rounded_rectangle(CABEZA, radius=RADIO_CABEZA, outline=TINTA, width=GROSOR)

    # Mofletes
    for cx in (318, 706):
        d.ellipse((cx - 40, 534, cx + 40, 576), fill=MOFLETE)

    # Auriculares gamer puestos: diadema por encima de la cabeza y cascos en los lados (las branquias asoman)
    diadema = (222, 168, 802, 702)
    d.arc(diadema, start=180, end=360, fill=TINTA, width=46)
    d.arc(diadema, start=180, end=360, fill=ROJO, width=24)
    for cx in (224, 800):
        d.rounded_rectangle((cx - 50, 372, cx + 50, 512), radius=40, fill=ROJO, outline=TINTA, width=GROSOR)
        d.rounded_rectangle((cx - 24, 400, cx + 24, 484), radius=18, fill=ROJO_OSCURO)
        d.rounded_rectangle((cx - 32, 386, cx - 18, 430), radius=7, fill=(255, 255, 255, 150))  # brillo
    return img


def ojos(estado):
    img = lienzo()
    d = ImageDraw.Draw(img)
    for cx in (OJO_IZQ, OJO_DER):
        y = Y_OJOS
        if estado == "normal":
            d.ellipse((cx - 36, y - 44, cx + 36, y + 44), fill=TINTA)
            d.ellipse((cx - 22, y - 30, cx - 2, y - 10), fill=BLANCO)
            d.ellipse((cx + 8, y + 12, cx + 18, y + 22), fill=BLANCO)
        elif estado == "cerrados":
            d.arc((cx - 40, y - 30, cx + 40, y + 20), start=15, end=165, fill=TINTA, width=14)
        elif estado == "sorpresa":
            d.ellipse((cx - 50, y - 60, cx + 50, y + 60), fill=BLANCO, outline=TINTA, width=10)
            d.ellipse((cx - 22, y - 22, cx + 22, y + 22), fill=TINTA)
            d.ellipse((cx - 14, y - 16, cx - 4, y - 6), fill=BLANCO)
            d.arc((cx - 44, y - 112, cx + 44, y - 64), start=200, end=340, fill=TINTA, width=12)  # cejas arriba
        elif estado == "felices":
            d.arc((cx - 42, y - 22, cx + 42, y + 50), start=200, end=340, fill=TINTA, width=16)
    return img


def boca(nivel):
    img = lienzo()
    d = ImageDraw.Draw(img)
    c, y = 512, Y_BOCA
    if nivel == 0:  # la sonrisa ancha de ajolote con un colmillito (toque gamberro)
        d.arc((c - 92, y - 62, c + 92, y + 20), start=20, end=160, fill=TINTA, width=14)
        colmillo = [(c + 26, y + 12), (c + 50, y + 8), (c + 39, y + 34)]
        d.polygon(colmillo, fill=BLANCO)
        d.line(colmillo + [colmillo[0]], fill=TINTA, width=6, joint="curve")
        return img
    medidas = {1: (46, 18, 24), 2: (60, 30, 44), 3: (70, 42, 64)}  # semiancho, arriba, abajo
    w, arriba, abajo = medidas[nivel]
    caja = (c - w, y - arriba, c + w, y + abajo)
    d.ellipse(caja, fill=BOCA_DENTRO)
    if nivel >= 2:  # lengua, recortada a la forma de la boca
        lengua = lienzo()
        ImageDraw.Draw(lengua).ellipse((c - w * 0.62, y + abajo * 0.25, c + w * 0.62, y + abajo * 1.05), fill=LENGUA)
        mascara = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mascara).ellipse(caja, fill=255)
        img.alpha_composite(recortar_a(lengua, mascara))
        d = ImageDraw.Draw(img)
    d.ellipse(caja, outline=TINTA, width=10)
    return img


def burbuja():
    """Marco redondo tipo 'cámara del presentador': agua con degradado, burbujitas y aro amarillo."""
    fondo = lienzo()
    centro, radio = S // 2, S // 2 - 40   # deja sitio al aro (26 px) y a su contorno sin salirse del lienzo
    pasos = 60
    for k in range(pasos):  # degradado radial: centro turquesa, borde azul profundo
        r = radio * (1 - k / pasos)
        t = k / (pasos - 1)
        color = (int(8 + 22 * t), int(42 + 92 * t), int(70 + 80 * t), 255)
        ImageDraw.Draw(fondo).ellipse((centro - r, centro - r, centro + r, centro + r), fill=color)
    extras = lienzo()
    d = ImageDraw.Draw(extras)
    for k in range(12):  # rayos de luz suaves
        a0, a1 = (k * 30) * math.pi / 180, (k * 30 + 12) * math.pi / 180
        d.polygon([(centro, centro), (centro + 900 * math.cos(a0), centro + 900 * math.sin(a0)),
                   (centro + 900 * math.cos(a1), centro + 900 * math.sin(a1))], fill=(255, 255, 255, 12))
    for cx, cy, r in ((150, 330, 16), (190, 250, 9), (880, 420, 14), (840, 330, 8), (120, 470, 7), (900, 520, 9)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 120), width=4)
    mascara = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara).ellipse((centro - radio, centro - radio, centro + radio, centro + radio), fill=255)
    fondo.alpha_composite(recortar_a(extras, mascara))
    fondo.putalpha(mascara)

    aro = lienzo()
    d = ImageDraw.Draw(aro)
    d.ellipse((centro - radio - 26, centro - radio - 26, centro + radio + 26, centro + radio + 26), outline=TINTA, width=16)
    d.ellipse((centro - radio - 14, centro - radio - 14, centro + radio + 14, centro + radio + 14), outline=AMARILLO, width=26)
    d.ellipse((centro - radio, centro - radio, centro + radio, centro + radio), outline=TINTA, width=10)
    return fondo, aro


ESTADOS_OJOS = ("normal", "cerrados", "sorpresa", "felices")
NIVELES_BOCA = (0, 1, 2, 3)


def en_burbuja(combo, fondo, aro):
    """Igual que lo monta el bot: mascota escalada y bajada dentro de la burbuja, recortada al círculo."""
    escena = fondo.copy()
    lado = int(S * ESCALA_EN_BURBUJA)
    mascota = combo.resize((lado, lado), Image.Resampling.LANCZOS)
    capa = lienzo()
    x, y = (S - lado) // 2, int(S * Y_EN_BURBUJA)
    caja = (max(0, -x), max(0, -y), min(lado, S - x), min(lado, S - y))
    capa.alpha_composite(mascota.crop(caja), (max(0, x), max(0, y)))
    escena.alpha_composite(recortar_a(capa, fondo.getchannel("A")))
    escena.alpha_composite(aro)
    return escena


def main():
    os.makedirs(CARPETA, exist_ok=True)
    base = dibujar_base()
    reducir(base).save(os.path.join(CARPETA, "base.png"))
    capas_ojos = {e: ojos(e) for e in ESTADOS_OJOS}
    capas_boca = {n: boca(n) for n in NIVELES_BOCA}
    for e, img in capas_ojos.items():
        reducir(img).save(os.path.join(CARPETA, f"ojos_{e}.png"))
    for n, img in capas_boca.items():
        reducir(img).save(os.path.join(CARPETA, f"boca_{n}.png"))
    fondo, aro = burbuja()
    reducir(fondo).save(os.path.join(CARPETA, "burbuja_fondo.png"))
    reducir(aro).save(os.path.join(CARPETA, "burbuja_aro.png"))

    celda = 256
    preview = Image.new("RGBA", (celda * len(NIVELES_BOCA), celda * (len(ESTADOS_OJOS) + 1)), (52, 56, 72, 255))
    for fila, e in enumerate(ESTADOS_OJOS):
        for col, n in enumerate(NIVELES_BOCA):
            combo = base.copy()
            combo.alpha_composite(capas_ojos[e])
            combo.alpha_composite(capas_boca[n])
            preview.alpha_composite(combo.resize((celda, celda), Image.Resampling.LANCZOS), (col * celda, fila * celda))
    # última fila: cómo se ve dentro de la burbuja en el vídeo
    for col, (e, n) in enumerate([("normal", 0), ("normal", 3), ("sorpresa", 2), ("felices", 1)]):
        combo = base.copy()
        combo.alpha_composite(capas_ojos[e])
        combo.alpha_composite(capas_boca[n])
        preview.alpha_composite(en_burbuja(combo, fondo, aro).resize((celda, celda), Image.Resampling.LANCZOS),
                                (col * celda, len(ESTADOS_OJOS) * celda))
    preview.convert("RGB").save(os.path.join(CARPETA, "preview.png"))
    print(f"Mascota guardada en {CARPETA}")


if __name__ == "__main__":
    main()
