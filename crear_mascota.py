# -*- coding: utf-8 -*-
"""
Dibuja la mascota del canal (un robot presentador con cara de pantalla y capa de superhéroe) en capas PNG:

  mascota/base.png               cuerpo, cabeza y pantalla vacía
  mascota/ojos_<estado>.png      normal, cerrados (parpadeo), sorpresa (en los golpes), felices (pregunta final)
  mascota/boca_<n>.png           0 = cerrada ... 3 = muy abierta (sigue el volumen de la voz)
  mascota/preview.png            todas las combinaciones, para verla de un vistazo

Todas las capas tienen el mismo lienzo y la misma posición: el bot solo las superpone.
Se ejecuta una vez (python crear_mascota.py). Para cambiar de mascota basta con sustituir estos PNG por otros
del mismo tamaño (512x512) que respeten las mismas posiciones de ojos y boca.
"""

import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageChops

S = 1024        # se dibuja a 1024 px y se reduce a 512: bordes suaves sin dientes de sierra
FINAL = 512
CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mascota")

TINTA = (21, 21, 31, 255)
ROJO = (255, 31, 75, 255)            # el mismo rojo que la caja del karaoke
ROJO_OSCURO = (176, 14, 50, 255)
AMARILLO = (255, 234, 0, 255)        # el mismo amarillo que las palabras clave
GRIS = (236, 239, 247, 255)
GRIS_SOMBRA = (190, 197, 216, 255)
CUELLO = (58, 63, 85, 255)
PANTALLA = (12, 18, 44, 255)
CIAN = (64, 240, 255, 255)
CIAN_OSCURO = (18, 128, 150, 255)
ROSA = (255, 92, 147, 215)

GROSOR = 20                           # contorno de cómic
CABEZA = (170, 150, 854, 700)
RADIO_CABEZA = 130
CAJA_PANTALLA = (238, 214, 786, 634)
RADIO_PANTALLA = 92
OJO_IZQ, OJO_DER, Y_OJOS = 400, 624, 392
Y_BOCA = 540


def lienzo():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))


def mascara_pantalla():
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).rounded_rectangle(CAJA_PANTALLA, radius=RADIO_PANTALLA, fill=255)
    return m


def reducir(img):
    return img.resize((FINAL, FINAL), Image.Resampling.LANCZOS)


def dibujar_base():
    img = lienzo()
    d = ImageDraw.Draw(img)

    # Capa de superhéroe por detrás del cuerpo
    capa = [(300, 790), (724, 790), (900, S + 40), (124, S + 40)]
    d.polygon(capa, fill=ROJO_OSCURO, outline=TINTA)
    d.line(capa[:2], fill=TINTA, width=GROSOR)
    d.line([capa[1], capa[2]], fill=TINTA, width=GROSOR)
    d.line([capa[0], capa[3]], fill=TINTA, width=GROSOR)

    # Cuello
    d.rectangle((448, 664, 576, 770), fill=CUELLO, outline=TINTA, width=GROSOR)

    # Cuerpo con sombra a la derecha
    torso = (288, 740, 736, S + 120)
    d.rounded_rectangle(torso, radius=120, fill=ROJO, outline=TINTA, width=GROSOR)
    sombra = lienzo()
    ImageDraw.Draw(sombra).polygon([(640, 740), (760, 740), (760, S), (590, S)], fill=ROJO_OSCURO)
    mascara_torso = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara_torso).rounded_rectangle((torso[0] + GROSOR // 2, torso[1] + GROSOR // 2,
                                                     torso[2] - GROSOR // 2, torso[3]), radius=110, fill=255)
    sombra.putalpha(ImageChops.multiply(sombra.getchannel("A"), mascara_torso))
    img.alpha_composite(sombra)
    d = ImageDraw.Draw(img)

    # Rayo en el pecho
    rayo = [(560, 780), (452, 900), (512, 900), (470, 1010), (594, 872), (532, 872), (590, 780)]
    d.polygon(rayo, fill=AMARILLO)
    d.line(rayo + [rayo[0]], fill=TINTA, width=14, joint="curve")

    # Orejas (tornillos laterales)
    for cx in (148, 876):
        d.ellipse((cx - 64, 362, cx + 64, 490), fill=ROJO, outline=TINTA, width=GROSOR)
        d.ellipse((cx - 24, 402, cx + 24, 450), fill=ROJO_OSCURO, outline=TINTA, width=8)

    # Antena
    d.line((512, 158, 512, 70), fill=TINTA, width=20)
    d.ellipse((470, 14, 554, 98), fill=AMARILLO, outline=TINTA, width=16)
    d.ellipse((492, 34, 514, 56), fill=(255, 255, 255, 230))

    # Cabeza: gris con sombra abajo y contorno grueso
    d.rounded_rectangle(CABEZA, radius=RADIO_CABEZA, fill=GRIS_SOMBRA)
    x0, y0, x1, y1 = CABEZA
    d.rounded_rectangle((x0, y0, x1, y1 - 40), radius=RADIO_CABEZA, fill=GRIS)
    d.rounded_rectangle(CABEZA, radius=RADIO_CABEZA, outline=TINTA, width=GROSOR)
    # brillo en la esquina superior
    d.rounded_rectangle((214, 176, 330, 196), radius=10, fill=(255, 255, 255, 255))

    # Pantalla
    d.rounded_rectangle(CAJA_PANTALLA, radius=RADIO_PANTALLA, fill=PANTALLA, outline=TINTA, width=14)
    reflejo = lienzo()
    ImageDraw.Draw(reflejo).polygon([(250, 226), (430, 226), (290, 470), (250, 470)], fill=(255, 255, 255, 26))
    reflejo.putalpha(ImageChops.multiply(reflejo.getchannel("A"), mascara_pantalla()))
    img.alpha_composite(reflejo)

    # Mofletes (LED rosa)
    d = ImageDraw.Draw(img)
    for cx in (318, 706):
        d.rounded_rectangle((cx - 30, 488, cx + 30, 514), radius=13, fill=ROSA)
    return img


def con_brillo(dibujo):
    """Las formas de la cara se ven como LED: copia desenfocada debajo y recorte a la pantalla."""
    capa = lienzo()
    dibujo(ImageDraw.Draw(capa))
    halo = capa.filter(ImageFilter.GaussianBlur(16))
    halo.putalpha(halo.getchannel("A").point(lambda a: min(255, int(a * 1.7))))
    resultado = lienzo()
    resultado.alpha_composite(halo)
    resultado.alpha_composite(capa)
    resultado.putalpha(ImageChops.multiply(resultado.getchannel("A"), mascara_pantalla()))
    return resultado


def ojos(estado):
    def dibujo(d):
        for cx in (OJO_IZQ, OJO_DER):
            if estado == "normal":
                d.rounded_rectangle((cx - 40, Y_OJOS - 64, cx + 40, Y_OJOS + 64), radius=40, fill=CIAN)
            elif estado == "cerrados":
                d.rounded_rectangle((cx - 50, Y_OJOS + 6, cx + 50, Y_OJOS + 30), radius=12, fill=CIAN)
            elif estado == "sorpresa":
                d.ellipse((cx - 58, Y_OJOS - 72, cx + 58, Y_OJOS + 72), outline=CIAN, width=22)
                d.ellipse((cx - 18, Y_OJOS - 18, cx + 18, Y_OJOS + 18), fill=CIAN)
            elif estado == "felices":
                d.arc((cx - 56, Y_OJOS - 30, cx + 56, Y_OJOS + 76), start=200, end=340, fill=CIAN, width=24)
    return con_brillo(dibujo)


def boca(nivel):
    def dibujo(d):
        c = 512
        if nivel == 0:
            d.arc((c - 78, Y_BOCA - 56, c + 78, Y_BOCA + 30), start=25, end=155, fill=CIAN, width=20)
        elif nivel == 1:
            d.rounded_rectangle((c - 56, Y_BOCA - 16, c + 56, Y_BOCA + 26), radius=20, fill=CIAN)
        elif nivel == 2:
            d.ellipse((c - 68, Y_BOCA - 34, c + 68, Y_BOCA + 46), fill=CIAN)
            d.ellipse((c - 40, Y_BOCA + 8, c + 40, Y_BOCA + 38), fill=CIAN_OSCURO)
        else:
            d.ellipse((c - 80, Y_BOCA - 54, c + 80, Y_BOCA + 72), fill=CIAN)
            d.ellipse((c - 50, Y_BOCA + 10, c + 50, Y_BOCA + 60), fill=CIAN_OSCURO)
    return con_brillo(dibujo)


def burbuja():
    """Marco redondo tipo 'cámara del presentador': fondo con degradado y aro amarillo con contorno negro.
    Así el busto no queda cortado en mitad del vídeo."""
    fondo = lienzo()
    centro, radio = S // 2, S // 2 - 40   # deja sitio al aro (26 px) y a su contorno sin salirse del lienzo
    pasos = 60
    for k in range(pasos):  # degradado radial: centro morado azulado, borde casi negro
        r = radio * (1 - k / pasos)
        t = k / (pasos - 1)
        color = (int(16 + 44 * t), int(18 + 34 * t), int(40 + 70 * t), 255)
        ImageDraw.Draw(fondo).ellipse((centro - r, centro - r, centro + r, centro + r), fill=color)
    rayos = lienzo()
    d = ImageDraw.Draw(rayos)
    for k in range(12):  # rayos suaves de cómic detrás del robot
        a0, a1 = (k * 30) * math.pi / 180, (k * 30 + 12) * math.pi / 180
        d.polygon([(centro, centro), (centro + 900 * math.cos(a0), centro + 900 * math.sin(a0)),
                   (centro + 900 * math.cos(a1), centro + 900 * math.sin(a1))], fill=(255, 255, 255, 14))
    mascara = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara).ellipse((centro - radio, centro - radio, centro + radio, centro + radio), fill=255)
    rayos.putalpha(ImageChops.multiply(rayos.getchannel("A"), mascara))
    fondo.alpha_composite(rayos)
    fondo.putalpha(mascara)

    aro = lienzo()
    d = ImageDraw.Draw(aro)
    d.ellipse((centro - radio - 26, centro - radio - 26, centro + radio + 26, centro + radio + 26), outline=TINTA, width=16)
    d.ellipse((centro - radio - 14, centro - radio - 14, centro + radio + 14, centro + radio + 14), outline=AMARILLO, width=26)
    d.ellipse((centro - radio, centro - radio, centro + radio, centro + radio), outline=TINTA, width=10)
    return fondo, aro


ESTADOS_OJOS = ("normal", "cerrados", "sorpresa", "felices")
NIVELES_BOCA = (0, 1, 2, 3)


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
    # última fila: cómo se ve dentro de la burbuja (el bot la monta igual)
    for col, (e, n) in enumerate([("normal", 0), ("normal", 3), ("sorpresa", 2), ("felices", 1)]):
        combo = base.copy()
        combo.alpha_composite(capas_ojos[e])
        combo.alpha_composite(capas_boca[n])
        escena = fondo.copy()
        robot = combo.resize((int(S * 0.86), int(S * 0.86)), Image.Resampling.LANCZOS)
        capa = lienzo()
        capa.alpha_composite(robot, ((S - robot.width) // 2, int(S * 0.12)))
        capa.putalpha(ImageChops.multiply(capa.getchannel("A"), fondo.getchannel("A")))
        escena.alpha_composite(capa)
        escena.alpha_composite(aro)
        preview.alpha_composite(escena.resize((celda, celda), Image.Resampling.LANCZOS), (col * celda, len(ESTADOS_OJOS) * celda))
    preview.convert("RGB").save(os.path.join(CARPETA, "preview.png"))
    print(f"Mascota guardada en {CARPETA}")


if __name__ == "__main__":
    main()
