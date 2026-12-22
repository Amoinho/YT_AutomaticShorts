"""Dibuja a Bruce, la mascota del canal, en varias poses: assets/mascota/pose_<nombre>.png, y el avatar y el banner del canal.

Solo hace falta ejecutarlo si se cambia el dibujo (el bot usa los PNG ya hechos).
Uso: pip install resvg-py && python scripts/crear_poses.py
"""

import io
import math
import os

import resvg_py
from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA = os.path.join(RAIZ, "assets", "mascota")
FUENTE = os.path.join(RAIZ, "assets", "fuentes", "Anton-Regular.ttf")

TINTA, CIELO = "#2a2340", "#36e6ff"
PELO, PELO_S, PELO_L = "#b9bccd", "#9397b0", "#dcdfea"       # plumón gris del polluelo
CAPA, CAPA_L = "#322d48", "#5a5478"                          # cabeza oscura
CARA, CARA_S = "#ffffff", "#e2e5f3"
MORADO, MORADO_S, MORADO_L = "#7a45ff", "#5526c9", "#ab8bff"
AMAR, ROJO, CIAN, ROSA = "#ffdf1a", "#ff4d6d", CIELO, "#ff9dbb"
G = 14   # contorno
X0, Y0, ANCHO, ALTO = -160, 40, 1320, 1180

RAYO = "M22 -60 L-38 10 L-6 10 L-26 62 L40 -14 L6 -14 Z"
CABEZA = "M500 165 C660 165 755 275 764 400 C774 545 660 628 500 628 C340 628 226 545 236 400 C245 275 340 165 500 165Z"
MASCARA = "M500 392 C482 306 424 264 362 272 C288 284 258 350 262 424 C270 526 380 596 500 596 C620 596 730 526 738 424 C742 350 712 284 638 272 C576 264 518 306 500 392Z"


def forma(d, relleno, grosor=G):
    return f'<path d="{d}" fill="{relleno}" stroke="{TINTA}" stroke-width="{grosor}" stroke-linejoin="round" stroke-linecap="round"/>'


def recorte(nombre, d, dentro):
    return f'<clipPath id="{nombre}"><path d="{d}"/></clipPath><g clip-path="url(#{nombre})">{dentro}</g>'


def pelusa(cx, cy, rx, ry, pera, mechones, largo):
    """Contorno ovalado (más ancho abajo) con mechoncitos de plumón."""
    def punto(a, extra=0.0):
        return cx + (rx + extra) * math.cos(a) * (1 + pera * math.sin(a)), cy + (ry + extra) * math.sin(a)
    d = "M%.1f %.1f" % punto(0)
    for k in range(mechones):
        paso = 2 * math.pi / mechones
        a0, a1 = k * paso, (k + 1) * paso
        lado = 1 if math.cos((a0 + a1) / 2) > 0 else -1
        if k % 3 != 1 or math.sin(a0) > 0.93:   # tramo liso
            d += " Q%.1f %.1f %.1f %.1f" % (*punto((a0 + a1) / 2, (rx + ry) / 2 * (1 / math.cos(paso / 2) - 1)), *punto(a1))
            continue
        cae = a0 + paso * (0.95 if lado > 0 else 0.05)   # la punta del mechón cae hacia abajo por los dos lados
        d += " Q%.1f %.1f %.1f %.1f" % (*punto((a0 + a1) / 2, largo * (0.9 if lado > 0 else 0.1)), *punto(cae, largo))
        d += " Q%.1f %.1f %.1f %.1f" % (*punto((a0 + a1) / 2, largo * (0.1 if lado > 0 else 0.9)), *punto(a1))
    return d + "Z"


CUERPO = pelusa(500, 840, 292, 282, 0.1, 36, 24)


def aleta(x, y, giro, espejo=False, largo=1.0):
    """Aleta corta y blandita que sale del hombro (x, y)."""
    d = "M-60 20 C-80 90 -72 188 -22 240 C-4 256 18 250 30 230 C66 170 72 90 56 20"
    return f'''<g transform="translate({x} {y}) rotate({giro}) scale({-1 if espejo else 1} {largo})">
      <path d="{d} C46 -50 -46 -50 -60 20Z" fill="{PELO}"/>
      <path d="M-66 110 C-68 180 -50 214 -22 240 C-4 256 18 250 30 230 C52 192 62 150 62 110 C30 140 -30 140 -66 110Z" fill="{PELO_L}"/>
      <path d="{d}" fill="none" stroke="{TINTA}" stroke-width="{G}" stroke-linecap="round" stroke-linejoin="round"/>
      </g>'''


def pata(cx):
    return forma(f"M{cx - 62} 1150 C{cx - 74} 1108 {cx - 40} 1086 {cx} 1086 C{cx + 40} 1086 {cx + 74} 1108 {cx + 62} 1150 "
                 f"C{cx + 50} 1172 {cx + 30} 1168 {cx + 21} 1154 C{cx + 12} 1174 {cx - 12} 1174 {cx - 21} 1154 C{cx - 30} 1168 {cx - 50} 1172 {cx - 62} 1150Z", CAPA_L)


def cuerpo():
    s = pata(405) + pata(595) + forma(CUERPO, PELO)
    marcas = "".join(f'<path d="M{x} {y} q9 13 19 1 q9 13 19 1" fill="none" stroke="{PELO_S}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>'
                     for x, y in ((400, 760), (560, 745), (470, 1010), (330, 960), (620, 975), (545, 1060), (395, 1055)))
    s += recorte("cue", CUERPO, f'''<path d="M200 540 H800 V622 C680 672 320 672 200 622Z" fill="{PELO_S}" opacity=".7"/>
      <ellipse cx="500" cy="900" rx="205" ry="192" fill="{PELO_L}"/><path d="M770 760 C770 920 700 1050 560 1130 L840 1150 L840 760Z" fill="{PELO_S}" opacity=".55"/>{marcas}''')
    return s + f'<path d="{CUERPO}" fill="none" stroke="{TINTA}" stroke-width="{G}" stroke-linejoin="round"/>'


def mando(x, y, giro=0, escala=1.0):
    return f'''<g transform="translate({x} {y}) rotate({giro}) scale({escala})">
      {forma("M-120 -62 C-60 -78 60 -78 120 -62 C168 -44 186 60 166 98 C146 126 112 104 86 58 L-86 58 C-112 104 -146 126 -166 98 C-186 60 -168 -44 -120 -62Z", MORADO)}
      <path d="M-104 -52 C-50 -64 50 -64 104 -52" fill="none" stroke="{MORADO_L}" stroke-width="11" stroke-linecap="round"/>
      <path d="M-104 -34 h24 v22 h22 v24 h-22 v22 h-24 v-22 h-22 v-24 h22Z" fill="#fff"/>
      <circle cx="92" cy="-34" r="14" fill="{AMAR}"/><circle cx="92" cy="14" r="14" fill="#4ade80"/><circle cx="67" cy="-10" r="14" fill="{CIAN}"/><circle cx="117" cy="-10" r="14" fill="{ROJO}"/>
      <path d="{RAYO}" transform="translate(0 -6) scale(.5)" fill="{AMAR}"/></g>'''


def ojo(cx, mira=(0, 0), grande=1.0):
    """Redondo, negro y brillante: el brillo es lo que lo hace tierno."""
    mx, my = mira
    return f'''<g transform="translate({cx + mx * .5} {436 + my * .5}) scale({grande})"><ellipse rx="45" ry="52" fill="{TINTA}"/>
      <path d="M-33 14 C-26 52 26 52 33 14 C18 28 -18 28 -33 14Z" fill="{MORADO_L}" opacity=".85"/>
      <ellipse cx="{-12 + mx * .4}" cy="{-19 + my * .4}" rx="17" ry="19" fill="#fff"/><circle cx="{17 + mx * .3}" cy="{13 + my * .3}" r="8" fill="#fff"/></g>'''


def ojo_feliz(cx):
    return f'<path d="M{cx - 42} 452 C{cx - 30} 392 {cx + 30} 392 {cx + 42} 452" fill="none" stroke="{TINTA}" stroke-width="20" stroke-linecap="round"/>'


def pico(boca):
    s = ""
    if boca == "abierta":
        d = "M456 484 C458 566 542 566 544 484Z"
        s = forma(d, "#8c2148", 11) + recorte("boca", d, f'<ellipse cx="500" cy="548" rx="32" ry="24" fill="{ROSA}"/>')
    elif boca == "o":
        s = f'<ellipse cx="500" cy="520" rx="23" ry="28" fill="#8c2148" stroke="{TINTA}" stroke-width="11"/>'
    elif boca == "sonrisa":
        s = f'<path d="M462 506 C476 538 524 538 538 506" fill="none" stroke="{TINTA}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
    else:
        s = f'<path d="M482 522 C492 514 508 514 520 520" fill="none" stroke="{TINTA}" stroke-width="10" stroke-linecap="round"/>'
    return s + forma("M448 480 C458 452 482 440 500 440 C518 440 542 452 552 480 C538 498 518 506 500 508 C482 506 462 498 448 480Z", CAPA_L, 11) \
        + '<path d="M476 466 C484 459 494 456 504 456" fill="none" stroke="#a6a1c4" stroke-width="9" stroke-linecap="round"/>'


def cabeza(ojos, boca, giro):
    s = f'<g transform="rotate({giro} 500 620)">'
    s += forma("M452 180 C440 140 446 104 466 78 C474 100 484 116 496 126 C500 96 518 70 546 58 C542 84 546 104 554 120 C568 108 584 102 602 104 C580 128 566 152 560 184Z", CAPA)
    s += forma(CABEZA, CAPA)
    s += recorte("cab", CABEZA, f'<path d="{MASCARA}" fill="{CARA}"/><path d="M262 424 C270 526 380 596 500 596 C620 596 730 526 738 424 C708 506 610 552 500 552 C390 552 292 506 262 424Z" fill="{CARA_S}"/>')
    s += f'<ellipse cx="322" cy="508" rx="36" ry="21" fill="{ROSA}" opacity=".85"/><ellipse cx="678" cy="508" rx="36" ry="21" fill="{ROSA}" opacity=".85"/>'
    arco = "M232 390 C214 76 786 76 768 390"
    s += f'<path d="{arco}" fill="none" stroke="{TINTA}" stroke-width="60"/><path d="{arco}" fill="none" stroke="{MORADO}" stroke-width="33"/>'
    s += f'<path d="M290 236 C334 182 396 162 448 158" fill="none" stroke="{MORADO_L}" stroke-width="9" stroke-linecap="round"/>'
    for x in (222, 778):
        s += f'''<rect x="{x - 54}" y="318" width="108" height="172" rx="50" fill="{MORADO}" stroke="{TINTA}" stroke-width="{G}"/>
          <rect x="{x - 32}" y="344" width="64" height="120" rx="32" fill="{MORADO_S}"/>
          <path d="{RAYO}" transform="translate({x} 404) scale(.62)" fill="{AMAR}"/>'''
    return s + "".join(ojos) + pico(boca) + "</g>"


IZQ, DER = (300, 725), (700, 725)
POSES = {
    "mando": lambda: cuerpo() + mando(500, 900) + aleta(*IZQ, -30, largo=.85) + aleta(*DER, 30, True, .85)
    + cabeza([ojo(385), ojo(615)], "sonrisa", -3),
    "pensando": lambda: aleta(272, 720, 22) + cuerpo() + cabeza([ojo(385, (14, -20)), ojo(615, (14, -20))], "duda", 6)
    + aleta(712, 770, 132, False, .8),
    "celebra": lambda: aleta(300, 730, 128, True) + aleta(700, 730, -128) + cuerpo() + cabeza([ojo_feliz(385), ojo_feliz(615)], "abierta", -4)
    + mando(952, 520, 14, .72),
    "sorpresa": lambda: cuerpo() + cabeza([ojo(385, (0, 0), 1.18), ojo(615, (0, 0), 1.18)], "o", 0)
    + aleta(276, 780, -166, True, .9) + aleta(724, 780, 166, False, .9),
    "senala": lambda: aleta(272, 720, 22) + cuerpo() + aleta(716, 720, -40, True, 1.0) + cabeza([ojo(385, (10, 12)), ojo_feliz(615)], "abierta", 4),
}


def dibujar(nombre, alto=1180):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{X0} {Y0} {ANCHO} {ALTO}" width="{ANCHO}" height="{ALTO}">{POSES[nombre]()}</svg>'
    img = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg)))).convert("RGBA")
    # borde blanco de pegatina: se despega de cualquier fondo de juego
    marco = Image.new("RGBA", (ANCHO + 40, ALTO + 40))
    marco.paste(img, (20, 20))
    alfa = marco.getchannel("A").filter(ImageFilter.MaxFilter(23)).filter(ImageFilter.GaussianBlur(2))
    salida = Image.new("RGBA", marco.size, (255, 255, 255, 0))
    salida.putalpha(alfa)
    salida.alpha_composite(marco)
    return salida.resize((round(salida.width * alto / salida.height), alto), Image.Resampling.LANCZOS)


def fondo_canal(ancho, alto, cx, cy):
    """Morado con rayos de luz y píxeles sueltos."""
    import random
    r = random.Random(7)
    img = Image.new("RGB", (ancho, alto), "#3a16a8")
    d = ImageDraw.Draw(img)
    for k in range(0, 360, 24):
        a, b, l = math.radians(k), math.radians(k + 12), ancho + alto
        d.polygon([(cx, cy), (cx + l * math.cos(a), cy + l * math.sin(a)), (cx + l * math.cos(b), cy + l * math.sin(b))], fill="#4a22c4")
    luz = Image.new("L", (ancho, alto), 0)
    lado = min(ancho, alto)
    ImageDraw.Draw(luz).ellipse((cx - lado * .5, cy - lado * .5, cx + lado * .5, cy + lado * .5), fill=150)
    img.paste(Image.new("RGB", img.size, "#8b5cff"), (0, 0), luz.filter(ImageFilter.GaussianBlur(lado // 7)))
    d = ImageDraw.Draw(img)
    for _ in range(ancho // 36):
        t, x, y = r.choice((10, 16, 24)), r.randrange(ancho), r.randrange(alto)
        if ancho > 1000 and abs(y - cy) < 230:   # sin estorbar al texto
            continue
        d.rectangle((x, y, x + t, y + t), fill=r.choice((AMAR, CIAN, ROJO, "#a98bff")))
    return img


def avatar():
    img = fondo_canal(800, 800, 400, 430)
    b = dibujar("mando", 1120)
    img.paste(b, (400 - b.width // 2, 78), b)
    return img


def banner():
    """2560x1440; en el móvil solo se ve el centro (1546x423)."""
    img = fondo_canal(2560, 1440, 1280, 720)
    d = ImageDraw.Draw(img)
    for texto, tam, y, color in (("BRUCEPINGÜIN", 190, 655, "#ffffff"), ("RETOS, DUELOS Y JUEGOS GRATIS", 74, 822, AMAR)):
        d.text((1420, y), texto, font=ImageFont.truetype(FUENTE, tam), fill=color, stroke_width=12, stroke_fill=TINTA, anchor="mm")
    b = dibujar("celebra", 405)
    img.paste(b, (470, 518), b)
    return img


def main():
    for nombre in POSES:
        dibujar(nombre, 800).save(os.path.join(CARPETA, f"pose_{nombre}.png"), optimize=True)
    canal = os.path.join(RAIZ, "assets", "canal")
    os.makedirs(canal, exist_ok=True)
    avatar().save(os.path.join(canal, "avatar.png"))
    banner().save(os.path.join(canal, "banner.png"))
    hoja = Image.new("RGB", (5 * 520, 540), "#5b7a99")
    for i, nombre in enumerate(POSES):
        p = dibujar(nombre, 520)
        hoja.paste(p, (i * 520 + 8, 10), p)
    hoja.save(os.path.join(CARPETA, "preview.png"))


if __name__ == "__main__":
    main()
