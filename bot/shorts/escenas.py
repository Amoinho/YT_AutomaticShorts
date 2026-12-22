"""Escenas del vídeo. Cada una sabe su duración, sus sonidos y cómo se dibuja en cada instante.

La zona de arriba (y < 130), la de abajo (y > 1500) y la derecha de la mitad inferior las tapa la interfaz de Shorts.
"""

import math
from dataclasses import dataclass, field
from functools import lru_cache

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from bot.shorts import dibujo as d
from bot.shorts.ajustes import ALTO, ANCHO
from bot.shorts.ffmpeg import LectorVideo

T_REVELAR = 1.5    # lo que se ve la respuesta
CX = d.CENTRO


def miles(n):
    return f"{n:,.0f}"   # 1,234,567: así se escribe en México y buena parte de Latinoamérica


@dataclass
class Escena:
    duracion: float
    titulo: str                                      # cabecera fija del vídeo
    resaltar: tuple = ()
    voces: list = field(default_factory=list)        # [(segundo, frase)]

    def sonidos(self):
        """[(segundo, nombre, volumen)] (nombres de bot/shorts/audio.py)."""
        return []

    def abrir(self):
        pass

    def cerrar(self):
        pass

    def cabecera(self, img, y=150, tamano=92):
        """Título fijo del vídeo. Devuelve dónde acaba, para poner lo siguiente debajo."""
        pieza = d.texto(self.titulo, tamano, resaltar=self.resaltar, ancho_max=960)
        d.pegar(img, pieza, CX, y + pieza.height / 2)
        return y + pieza.height


class _ConClip:
    def abrir(self):
        self.lector = LectorVideo(self.clip, ANCHO, ALTO)

    def cerrar(self):
        self.lector.cerrar()

    def fondo(self):
        return Image.fromarray(self.lector.siguiente())

    def fondo_desenfocado(self, brillo):
        mini = self.fondo().resize((68, 120), Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(1.2))
        return mini.point(lambda v: v * brillo).resize((ANCHO, ALTO), Image.Resampling.BICUBIC)


def _bruce(img, cx, suelo, alto, t, t_rev=-1.0):
    """La mascota con los pies en `suelo`: piensa mientras corre el tiempo y salta al salir la respuesta."""
    if t_rev < 0:
        pieza, y, escala = d.mascota("pensando", alto), 5 * math.sin(t * 4), 1.0
    else:
        pieza, escala = d.mascota("celebra", alto), d.rebote(t_rev + 0.1)
        y = -0.16 * alto * abs(math.sin(t_rev * 7)) * max(0.0, 1 - t_rev / 1.1)
    d.pegar(img, pieza, cx, suelo - alto / 2 + y, escala)


def _lista_rondas(img, respuestas, actual, revelada, t_rev):
    """Marcador lateral: los números sin rellenar hacen que apetezca llegar al último."""
    for i in range(len(respuestas)):
        y = 560 + i * 84
        hecho = i < actual or (i == actual and revelada)
        nivel = d.NIVELES[min(3, i)][1]
        d.pegar(img, d.pildora(str(i + 1), 44, nivel if hecho or i == actual else (60, 62, 76, 210),
                               d.NEGRO if hecho or i == actual else d.GRIS, margen=22), 80, y)
        if hecho:
            pieza = d.texto(respuestas[i], 40, ancho_max=430, max_lineas=1, alinear="left")
            e = d.rebote(t_rev) if i == actual else 1.0
            d.pegar(img, pieza, 122 + pieza.width / 2, y, e)


@dataclass
class Adivina(_ConClip, Escena):
    """Gameplay pixelado o con un zoom enorme que se aclara al revelar el juego."""
    clip: str = ""
    captura: str = ""          # para el modo zoom
    respuestas: tuple = ()
    n: int = 0
    modo: str = "pixel"

    @property
    def t_pregunta(self):
        return self.duracion - T_REVELAR

    def sonidos(self):
        t = self.t_pregunta
        return [(max(0.0, t - k), "tic", 0.5) for k in (3, 2, 1) if t - k >= -0.01] + [(t, "acierto", 0.75)]

    def abrir(self):
        super().abrir()
        self.foto = Image.open(self.captura).convert("RGB") if self.captura else None

    def fotograma(self, t):
        nivel, color = d.NIVELES[min(3, self.n)]
        revelada = t >= self.t_pregunta
        t_rev = t - self.t_pregunta
        img = self.fondo()
        x = min(1.0, t / self.t_pregunta)
        if not revelada:
            if self.modo == "zoom" and self.foto:
                # empieza muy cerca y se aleja hasta un tercio de la captura
                ancho = self.foto.width * ((0.035, 0.03, 0.025, 0.02)[min(3, self.n)] + 0.16 * x ** 1.7)
                alto = ancho * ALTO / ANCHO
                if alto > self.foto.height * 0.96:
                    alto = self.foto.height * 0.96
                    ancho = alto * ANCHO / ALTO
                cx, cy = self.foto.width * 0.5, self.foto.height * 0.52
                img = self.foto.resize((ANCHO, ALTO), Image.Resampling.BICUBIC,
                                       box=(cx - ancho / 2, cy - alto / 2, cx + ancho / 2, cy + alto / 2))
            else:
                # columnas de píxeles: suben a saltos, como si la imagen fuese cargando
                desde, hasta = ((18, 62), (15, 50), (12, 40), (10, 32))[min(3, self.n)]
                cols = int(desde + (hasta - desde) * (int(x * 6) / 6) ** 1.3)
                img = img.resize((cols, round(cols * ALTO / ANCHO)), Image.Resampling.BOX)
                img = img.resize((ANCHO, ALTO), Image.Resampling.NEAREST)
        elif t_rev < 0.16:
            img = Image.blend(img, Image.new("RGB", img.size, "white"), 0.85 * (1 - t_rev / 0.16))
        img.paste(d.degradado(), (0, 0), d.degradado())
        d.pegar(img, d.pildora(f"NIVEL {self.n + 1} · {nivel}", 50, color), CX, self.cabecera(img) + 44)
        _lista_rondas(img, self.respuestas, self.n, revelada, t_rev)
        _bruce(img, 880, 960, 370, t, t_rev)
        if revelada:
            d.pegar(img, d.texto(self.respuestas[self.n].upper(), 124, d.BLANCO, ancho_max=940), CX, 1300, d.rebote(t_rev))
        else:
            resto = self.t_pregunta - t
            latido = 1 + 0.07 * max(0.0, 1 - (1 - resto % 1) * 5) if t > 0.2 else 1
            d.pegar(img, d.reloj(resto, self.t_pregunta, color, 230), CX, 1290, latido)
        return img


@dataclass
class Duelo(Escena):
    """Dos juegos, uno encima del otro. ¿Cuál gana? Al revelar, el que pierde se apaga."""
    clips: tuple = ()
    nombres: tuple = ()
    valores: tuple = ()
    sufijo: str = ""           # " %" en el duelo de notas
    n: int = 0
    total: int = 5
    pie: str = ""

    ALTO_MITAD = ALTO // 2

    @property
    def t_pregunta(self):
        return self.duracion - T_REVELAR - 0.2

    def sonidos(self):
        t = self.t_pregunta
        return [(max(0.0, t - k), "tic", 0.5) for k in (3, 2, 1) if t - k >= -0.01] + [(t, "contador", 0.4), (t + 0.5, "acierto", 0.75)]

    def abrir(self):
        self.lectores = [LectorVideo(c, ANCHO, self.ALTO_MITAD) for c in self.clips]

    def cerrar(self):
        for x in self.lectores:
            x.cerrar()

    def fotograma(self, t):
        t_rev = t - self.t_pregunta
        gana = 0 if self.valores[0] > self.valores[1] else 1
        img = Image.new("RGB", (ANCHO, ALTO))
        for k, lector in enumerate(self.lectores):
            mitad = Image.fromarray(lector.siguiente())
            if t_rev > 0.5 and k != gana:
                mitad = ImageEnhance.Brightness(ImageOps.grayscale(mitad).convert("RGB")).enhance(0.42)
            img.paste(mitad, (0, k * self.ALTO_MITAD))
        img.paste(d.degradado(), (0, 0), d.degradado())
        d.pegar(img, d.pildora(f"RONDA {self.n + 1} DE {self.total}", 40, d.AMARILLO), CX, self.cabecera(img, tamano=84) + 36)
        linea = d.pildora(" ", 12, d.BLANCO, margen=600, radio=1)
        d.pegar(img, linea.resize((ANCHO, 10)), CX, self.ALTO_MITAD)
        for k in (0, 1):
            y_nombre, y_valor = ((700, 815), (1130, 1245))[k]
            color = d.BLANCO
            if t_rev > 0.5:
                color = d.VERDE if k == gana else d.GRIS
            d.pegar(img, d.texto(self.nombres[k], 78, d.BLANCO, ancho_max=860, max_lineas=1), CX, y_nombre)
            if t_rev >= 0:
                parte = min(1.0, t_rev / 0.5)
                d.pegar(img, d.texto(miles(self.valores[k] * (1 - (1 - parte) ** 3)) + self.sufijo, 118, color, max_lineas=1),
                        CX, y_valor, 1.0 if t_rev < 0.5 or k != gana else 1 + 0.16 * max(0.0, 1 - (t_rev - 0.5) * 4))
        _bruce(img, 945, self.ALTO_MITAD + 4, 215, t, t_rev - 0.5)
        if t_rev < 0:
            d.pegar(img, d.reloj(-t_rev, self.t_pregunta, d.AMARILLO, 200), CX, self.ALTO_MITAD)
        else:
            d.pegar(img, d.pildora("VS", 74, d.AMARILLO, margen=34), CX, self.ALTO_MITAD)
        d.pegar(img, d.texto(self.pie, 32, (215, 218, 230), ancho_max=800, max_lineas=1), CX, 1440)
        return img


# un color por ronda: el cambio de fondo marca el ritmo
COLORES_FONDO = [((108, 43, 217), (37, 16, 92)), ((14, 116, 220), (8, 38, 104)), ((214, 40, 120), (84, 10, 62)),
                 ((222, 92, 18), (98, 24, 10)), ((190, 24, 48), (52, 6, 30))]


@lru_cache(maxsize=8)
def _color_fondo(n):
    """Degradado vertical a pantalla completa."""
    arriba, abajo = COLORES_FONDO[n % len(COLORES_FONDO)]
    col = Image.new("RGB", (1, 64))
    for y in range(64):
        col.putpixel((0, y), tuple(int(a + (b - a) * y / 63) for a, b in zip(arriba, abajo)))
    return col.resize((ANCHO, ALTO), Image.Resampling.BICUBIC)


@dataclass
class Emojis(_ConClip, Escena):
    clip: str = ""
    emojis: tuple = ()
    respuestas: tuple = ()
    n: int = 0

    @property
    def t_pregunta(self):
        return self.duracion - T_REVELAR

    sonidos = Adivina.sonidos

    def fotograma(self, t):
        nivel, color = d.NIVELES[min(3, self.n)]
        t_rev = t - self.t_pregunta
        img = Image.blend(self.fondo_desenfocado(0.9), _color_fondo(self.n), 0.62)
        d.pegar(img, d.pildora(f"NIVEL {self.n + 1} · {nivel}", 50, color), CX, self.cabecera(img) + 44)
        _lista_rondas(img, self.respuestas, self.n, t_rev >= 0, t_rev)
        _bruce(img, 880, 915, 350, t, t_rev)
        lado = 250 if len(self.emojis) > 2 else 290
        for k, e in enumerate(self.emojis):
            # en el primer vídeo del bucle ya se ven todos: el primer fotograma tiene que enganchar
            escala = 1.0 if self.n == 0 else d.rebote(t - 0.12 * k)
            d.pegar(img, d.emoji(e, lado), CX + (k - (len(self.emojis) - 1) / 2) * (lado + 34), 1065, escala)
        if t_rev >= 0:
            d.pegar(img, d.texto(self.respuestas[self.n].upper(), 124, d.BLANCO, ancho_max=940), CX, 1345, d.rebote(t_rev))
        else:
            d.pegar(img, d.reloj(-t_rev, self.t_pregunta, color, 200), CX, 1345)
        return img


@dataclass
class Ficha(_ConClip, Escena):
    """Un juego de una lista: gameplay a pantalla completa y sus datos reales."""
    clip: str = ""
    nombre: str = ""
    puesto: int = 0            # 0 = vídeo de un solo juego
    precio: str = ""
    antes: str = ""
    etiqueta: str = ""         # "-90 %", "GRATIS"...
    datos: tuple = ()
    descripcion: str = ""
    pie: str = ""

    def sonidos(self):
        return [(0.0, "golpe" if self.puesto <= 1 else "barrido", 0.5), (0.45, "pop", 0.4)]

    def fotograma(self, t):
        img = self.fondo()
        if self.puesto > 1 and t < 0.12:
            img = Image.blend(img, Image.new("RGB", img.size, "white"), 0.6 * (1 - t / 0.12))
        img.paste(d.degradado(), (0, 0), d.degradado())
        fin_cabecera = self.cabecera(img)
        nombre = d.texto(self.nombre, 96, ancho_max=930)
        arriba = 1125 - nombre.height   # crece hacia arriba: con dos líneas no pisa el precio
        d.pegar(img, nombre, CX, arriba + nombre.height / 2)
        d.pegar(img, d.mascota("sorpresa", 300), 890, arriba - 145 + 5 * math.sin(t * 4), d.rebote(t + 0.1))
        if self.puesto:
            d.pegar(img, d.pildora(f"#{self.puesto}", 96, d.AMARILLO, margen=34), CX, arriba - 70, d.rebote(t + 0.1))
        y = 1185
        piezas = []
        if self.etiqueta:
            piezas.append(d.pildora(self.etiqueta, 72, d.VERDE))
        if self.antes:
            tachado = d.texto(self.antes, 56, (205, 208, 220), max_lineas=1).copy()
            d.ImageDraw.Draw(tachado).line((4, tachado.height * 0.56, tachado.width - 4, tachado.height * 0.44), fill=d.ROJO, width=9)
            piezas.append(tachado)
        if self.precio:
            piezas.append(d.texto(self.precio, 84, d.BLANCO, max_lineas=1))
        self._fila(img, piezas, y, d.rebote(t - 0.35))
        self._fila(img, [d.pildora(x, 40, (20, 22, 34, 225), d.BLANCO) for x in self.datos], y + 108, d.rebote(t - 0.6))
        if self.descripcion:
            d.pegar(img, d.texto(self.descripcion, 44, ancho_max=880, max_lineas=3), CX, y + 235, 1.0 if t > 0.8 else d.rebote(t - 0.75, 0.2))
        if self.pie:
            d.pegar(img, d.texto(self.pie, 30, (205, 208, 220), ancho_max=800, max_lineas=1), CX, fin_cabecera + 22)
        return img

    @staticmethod
    def _fila(img, piezas, y, escala, hueco=26):
        ancho = sum(p.width for p in piezas) + hueco * (len(piezas) - 1)
        x = CX - ancho / 2
        for p in piezas:
            d.pegar(img, p, x + p.width / 2, y, escala)
            x += p.width + hueco


@dataclass
class Cierre(_ConClip, Escena):
    clip: str = ""
    pregunta: str = ""
    llamada: str = ""

    def sonidos(self):
        return [(0.0, "barrido", 0.4)]

    def fotograma(self, t):
        img = self.fondo_desenfocado(0.6)
        salto = abs(((t * 1.6) % 1) - 0.5) * 2
        d.pegar(img, d.mascota("senala", 600), CX, 1000 - 26 * (1 - salto ** 2), d.rebote(t + 0.06))
        d.pegar(img, d.texto(self.pregunta, 124, resaltar=self.resaltar, ancho_max=940), CX, 520, d.rebote(t + 0.05))
        d.pegar(img, d.pildora(self.llamada, 56, d.AMARILLO), CX, 1370, d.rebote(t - 0.2))
        return img
