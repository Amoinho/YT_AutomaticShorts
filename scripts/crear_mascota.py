# -*- coding: utf-8 -*-
"""
Dibuja la mascota del canal: un pingüino gamer (tupé de punta, auriculares y sudadera con rayo) en capas PNG.

  assets/mascota/base.png               cuerpo, cabeza, cara blanca, aletas y mofletes (sin ojos ni pico)
  assets/mascota/ojos_<estado>.png      normal, cerrados (parpadeo), sorpresa (en los golpes), felices (pregunta final)
  assets/mascota/boca_<n>.png           el pico: 0 = cerrado ... 3 = muy abierto (sigue el volumen de la voz)
  assets/mascota/burbuja_fondo.png      fondo redondo (hielo) donde aparece en el vídeo
  assets/mascota/burbuja_aro.png        aro amarillo de la burbuja
  assets/mascota/preview.png            todas las combinaciones, para verla de un vistazo

Todas las capas tienen el mismo lienzo (512x512) y la misma posición: el bot solo las superpone.
Se ejecuta una vez (python scripts/crear_mascota.py). Para cambiar de mascota basta con sustituir estos PNG por otros del
mismo tamaño (por ejemplo, de un ilustrador) que respeten las posiciones de ojos y boca.
"""

import math
import os

from PIL import Image, ImageDraw, ImageChops

S = 1024        # se dibuja a 1024 px y se reduce a 512: bordes suaves sin dientes de sierra
FINAL = 512
# scripts/ -> raíz del proyecto -> assets/mascota
CARPETA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "mascota")

TINTA = (16, 12, 26, 255)
PLUMAS = (44, 50, 84, 255)           # negro azulado: así el contorno sigue viéndose
PLUMAS_SOMBRA = (30, 33, 58, 255)
PLUMAS_BRILLO = (86, 96, 150, 255)
CARA = (250, 251, 255, 255)
CARA_SOMBRA = (214, 222, 240, 255)
PICO = (255, 160, 28, 255)
PICO_SOMBRA = (226, 112, 10, 255)
MOFLETE = (255, 110, 150, 140)
SUDADERA = (92, 58, 214, 255)
SUDADERA_SOMBRA = (64, 38, 158, 255)
AMARILLO = (255, 234, 0, 255)        # el mismo amarillo que las palabras clave
ROJO = (255, 31, 75, 255)            # el mismo rojo que la caja del karaoke
ROJO_OSCURO = (150, 12, 44, 255)
BLANCO = (255, 255, 255, 255)
BOCA_DENTRO = (112, 20, 58, 255)
LENGUA = (255, 112, 156, 255)

GROSOR = 18                           # contorno de cómic
CABEZA = (236, 214, 788, 706)
OJO_IZQ, OJO_DER, Y_OJOS = 420, 604, 452
Y_BOCA = 566
# Encuadre dentro de la burbuja: tiene que coincidir con ESCALA_MASCOTA e Y_MASCOTA de tiktokauto_friki.py
ESCALA_EN_BURBUJA, Y_EN_BURBUJA = 1.0, 0.07


def lienzo():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))


def reducir(img):
    return img.resize((FINAL, FINAL), Image.Resampling.LANCZOS)


def recortar_a(capa, mascara):
    capa.putalpha(ImageChops.multiply(capa.getchannel("A"), mascara))
    return capa


def elipse_girada(cx, cy, rx, ry, angulo, n=48):
    a = math.radians(angulo)
    return [(cx + rx * math.cos(t) * math.cos(a) - ry * math.sin(t) * math.sin(a),
             cy + rx * math.cos(t) * math.sin(a) + ry * math.sin(t) * math.cos(a))
            for t in (2 * math.pi * k / n for k in range(n))]


def dibujar_base():
    img = lienzo()
    d = ImageDraw.Draw(img)

    # Aletas asomando por las mangas (detrás de la sudadera)
    for cx, ang in ((292, 28), (732, -28)):
        aleta = elipse_girada(cx, 900, 62, 150, ang)
        d.polygon(aleta, fill=PLUMAS)
        d.line(aleta + [aleta[0]], fill=TINTA, width=GROSOR, joint="curve")

    # Capucha y sudadera con sombra a la derecha
    d.ellipse((300, 610, 724, 780), fill=SUDADERA_SOMBRA, outline=TINTA, width=GROSOR)
    torso = (296, 686, 728, S + 160)
    d.rounded_rectangle(torso, radius=150, fill=SUDADERA, outline=TINTA, width=GROSOR)
    mascara_torso = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara_torso).rounded_rectangle((torso[0] + GROSOR // 2, torso[1] + GROSOR // 2,
                                                     torso[2] - GROSOR // 2, torso[3]), radius=140, fill=255)
    sombra = lienzo()
    ImageDraw.Draw(sombra).polygon([(640, 686), (760, 686), (760, S), (590, S)], fill=SUDADERA_SOMBRA)
    img.alpha_composite(recortar_a(sombra, mascara_torso))
    d = ImageDraw.Draw(img)
    rayo = [(560, 818), (470, 918), (518, 918), (482, 1016), (590, 890), (538, 890), (588, 818)]
    d.polygon(rayo, fill=AMARILLO)
    d.line(rayo + [rayo[0]], fill=TINTA, width=12, joint="curve")
    for x0, x1 in ((456, 444), (568, 580)):  # cordones de la capucha
        d.line((x0, 740, x1, 856), fill=TINTA, width=22)
        d.line((x0, 740, x1, 856), fill=BLANCO, width=10)
        d.rounded_rectangle((x1 - 11, 852, x1 + 11, 888), radius=5, fill=BLANCO, outline=TINTA, width=6)

    # Tupé de punta (detrás de la cabeza para que la base quede tapada)
    tupe = [(446, 250), (440, 64), (508, 176), (548, 30), (580, 180), (664, 84), (612, 262)]
    d.polygon(tupe, fill=PLUMAS)
    d.line(tupe, fill=TINTA, width=GROSOR, joint="curve")

    # Cabeza: plumas negras azuladas con brillo arriba
    d.ellipse(CABEZA, fill=PLUMAS_SOMBRA)
    x0, y0, x1, y1 = CABEZA
    d.ellipse((x0, y0, x1, y1 - 30), fill=PLUMAS)
    brillo = lienzo()
    ImageDraw.Draw(brillo).ellipse((330, 250, 470, 310), fill=PLUMAS_BRILLO)
    img.alpha_composite(brillo)
    d = ImageDraw.Draw(img)

    # Cara blanca en forma de corazón (dos lóbulos arriba y barbilla redonda)
    cara = lienzo()
    dc = ImageDraw.Draw(cara)
    for caja in ((304, 332, 528, 600), (496, 332, 720, 600), (318, 420, 706, 690)):
        dc.ellipse(caja, fill=CARA)
    sombra_cara = lienzo()
    ImageDraw.Draw(sombra_cara).ellipse((318, 640, 706, 760), fill=CARA_SOMBRA)
    cara.alpha_composite(recortar_a(sombra_cara, cara.getchannel("A")))
    mascara_cabeza = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara_cabeza).ellipse(CABEZA, fill=255)
    img.alpha_composite(recortar_a(cara, mascara_cabeza))
    d = ImageDraw.Draw(img)
    d.ellipse(CABEZA, outline=TINTA, width=GROSOR)

    # Mofletes
    for cx in (350, 674):
        d.ellipse((cx - 38, 548, cx + 38, 588), fill=MOFLETE)

    # Auriculares gamer: diadema por encima (por delante del tupé) y cascos a los lados
    diadema = (232, 160, 792, 720)
    d.arc(diadema, start=180, end=360, fill=TINTA, width=46)
    d.arc(diadema, start=180, end=360, fill=ROJO, width=24)
    for cx in (238, 786):
        d.rounded_rectangle((cx - 52, 372, cx + 52, 520), radius=42, fill=ROJO, outline=TINTA, width=GROSOR)
        d.rounded_rectangle((cx - 25, 402, cx + 25, 490), radius=18, fill=ROJO_OSCURO)
        d.rounded_rectangle((cx - 34, 388, cx - 20, 434), radius=7, fill=(255, 255, 255, 150))  # brillo
    return img


def ojos(estado):
    img = lienzo()
    d = ImageDraw.Draw(img)
    for cx in (OJO_IZQ, OJO_DER):
        y = Y_OJOS
        if estado == "normal":
            d.ellipse((cx - 34, y - 44, cx + 34, y + 44), fill=TINTA)
            d.ellipse((cx - 20, y - 30, cx, y - 10), fill=BLANCO)
            d.ellipse((cx + 8, y + 12, cx + 18, y + 22), fill=BLANCO)
        elif estado == "cerrados":
            d.arc((cx - 38, y - 30, cx + 38, y + 20), start=15, end=165, fill=TINTA, width=14)
        elif estado == "sorpresa":
            d.ellipse((cx - 46, y - 56, cx + 46, y + 56), fill=BLANCO, outline=TINTA, width=10)
            d.ellipse((cx - 20, y - 20, cx + 20, y + 20), fill=TINTA)
            d.ellipse((cx - 12, y - 14, cx - 3, y - 5), fill=BLANCO)
            d.arc((cx - 40, y - 104, cx + 40, y - 60), start=200, end=340, fill=TINTA, width=12)  # cejas arriba
        elif estado == "felices":
            d.arc((cx - 40, y - 22, cx + 40, y + 48), start=200, end=340, fill=TINTA, width=16)
    return img


def boca(nivel):
    """El pico: la parte de arriba sube y la de abajo baja según lo abierto (0 = cerrado)."""
    img = lienzo()
    d = ImageDraw.Draw(img)
    c, y = 512, Y_BOCA
    hueco = (0, 16, 32, 50)[nivel]
    arriba = y - hueco / 2
    abajo = y + hueco / 2
    if hueco:
        boca_caja = (c - 48, arriba - 6, c + 48, abajo + 8)
        d.ellipse(boca_caja, fill=BOCA_DENTRO)
        if nivel >= 2:  # lengua, recortada a la forma de la boca
            lengua = lienzo()
            ImageDraw.Draw(lengua).ellipse((c - 30, abajo - hueco * 0.45, c + 30, abajo + 14), fill=LENGUA)
            mascara = Image.new("L", (S, S), 0)
            ImageDraw.Draw(mascara).ellipse(boca_caja, fill=255)
            img.alpha_composite(recortar_a(lengua, mascara))
            d = ImageDraw.Draw(img)
    # mitad de abajo del pico (más pequeña) y mitad de arriba
    d.chord((c - 52, abajo - 26, c + 52, abajo + 26), start=0, end=180, fill=PICO_SOMBRA, outline=TINTA, width=9)
    d.chord((c - 70, arriba - 40, c + 70, arriba + 40), start=180, end=360, fill=PICO, outline=TINTA, width=9)
    d.ellipse((c - 40, arriba - 30, c - 18, arriba - 20), fill=(255, 255, 255, 140))  # brillo del pico
    return img


def burbuja():
    """Marco redondo tipo 'cámara del presentador': hielo con degradado, copitos y aro amarillo."""
    fondo = lienzo()
    centro, radio = S // 2, S // 2 - 40   # deja sitio al aro (26 px) y a su contorno sin salirse del lienzo
    pasos = 60
    for k in range(pasos):  # degradado radial: centro azul hielo, borde azul profundo
        r = radio * (1 - k / pasos)
        t = k / (pasos - 1)
        color = (int(18 + 120 * t), int(62 + 150 * t), int(130 + 112 * t), 255)
        ImageDraw.Draw(fondo).ellipse((centro - r, centro - r, centro + r, centro + r), fill=color)
    extras = lienzo()
    d = ImageDraw.Draw(extras)
    for k in range(12):  # rayos de luz suaves
        a0, a1 = (k * 30) * math.pi / 180, (k * 30 + 12) * math.pi / 180
        d.polygon([(centro, centro), (centro + 900 * math.cos(a0), centro + 900 * math.sin(a0)),
                   (centro + 900 * math.cos(a1), centro + 900 * math.sin(a1))], fill=(255, 255, 255, 16))
    for cx, cy, r in ((150, 330, 12), (196, 246, 8), (880, 420, 11), (836, 320, 7), (124, 470, 6), (900, 520, 8)):
        for a in range(3):  # copitos de nieve (tres rayas cruzadas)
            ang = math.radians(a * 60)
            d.line((cx - r * math.cos(ang), cy - r * math.sin(ang), cx + r * math.cos(ang), cy + r * math.sin(ang)),
                   fill=(255, 255, 255, 170), width=4)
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
