# -*- coding: utf-8 -*-
"""Búsqueda, puntuación, recorte y tratamiento de imágenes (Bing vía DDGS, IA de respaldo e imagen de emergencia)."""

import logging
import asyncio
import hashlib
import re
import urllib.parse
from functools import lru_cache

import requests
from PIL import Image, ImageDraw, ImageFilter

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from bot.catalogo.consultas import es_personaje_ambiguo, nombre_es
from bot.catalogo.juegos import JUEGOS
from bot.catalogo.personajes import NICHO, PERSONAJES
from bot.config import FUENTE_H, FUENTE_W, rng
from bot.utils import limpiar_texto, normalizar_texto, recortar
from bot.video.tipografia import fuente

log = logging.getLogger(__name__)


BUENAS = ["official", "artwork", "illustration", "comic art", "comic", "poster", "promotional", "promo",
          "movie still", "film still", "scene", "concept art", "character art", "screencap", "wallpaper",
          "cover", "panel"]
BANCOS_IMAGENES = ["shutterstock", "istockphoto", "istock", "alamy", "dreamstime", "depositphotos", "123rf",
                   "gettyimages", "stock adobe", "adobestock", "bigstockphoto", "canstockphoto", "vecteezy", "freepik"]
MALAS = ["phone", "smartphone", "screenshot", "screen shot", "comic store", "comic shop", "shelf", "shelves",
         "person holding", "holding comic", "bookstore", "store", "shopping", "advertisement", "advertising",
         "banner", "tracking", "restaurant", "hotel", "football", "soccer", "basketball", "hockey", "calendar",
         "schedule", "weather", "cosplay", "toy", "funko", "lego", "action figure", "figurine", "statue",
         "t shirt", "shirt", "merch", "costume", "mug", "energy drink", "drink", "beverage", "bottle", "packaging",
         "product", "ebay", "etsy", "amazon", "walmart", "for sale", "price", "sticker", "poster print",
         "character sheet", "dnd", "louis vuitton", "handbag", "fashion", "template", "printable", "coloring"]
BUENAS_JUEGOS = ["official", "artwork", "key art", "concept art", "render", "screenshot", "gameplay", "wallpaper",
                 "cover art", "box art", "poster", "promotional", "trailer", "video game", "game", "character art"]
# En videojuegos las capturas del juego son justo lo que queremos: no se penalizan
MALAS_JUEGOS = [m for m in MALAS if m not in ("screenshot", "screen shot")]
PALABRAS_VACIAS_BUSQUEDA = {"the", "and", "with", "from", "comic", "comics", "art", "artwork", "panel", "cover",
                            "movie", "still", "scene", "official", "character", "versus", "image"}


def imagen_valida(ruta):
    try:
        with Image.open(ruta) as img:
            img.load()
            if img.width < 250 or img.height < 250 or img.width * img.height < 100000:
                return False
        return True
    except Exception:
        return False


def hash_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        img.thumbnail((64, 64))
        return hashlib.sha256(img.tobytes()).hexdigest()
    except Exception:
        return None


def calcular_bordes(img):
    try:
        gris = img.convert("L").resize((120, 120))
        datos = list(gris.filter(ImageFilter.FIND_EDGES).getdata())
        return sum(datos) / len(datos) if datos else 0
    except Exception:
        return 0


def porcentaje_negro(img):
    try:
        datos = list(img.resize((80, 80)).convert("RGB").getdata())
        if not datos:
            return 0
        return sum(1 for r, g, b in datos if (0.299 * r + 0.587 * g + 0.114 * b) < 22) / len(datos)
    except Exception:
        return 0


def recorte_inteligente(img, objetivo_ancho=FUENTE_W, objetivo_alto=FUENTE_H):
    ancho, alto = img.size
    ratio_objetivo = objetivo_ancho / objetivo_alto
    ratio_actual = ancho / alto

    if ratio_actual > 1.6:
        fondo = img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
        fondo = fondo.filter(ImageFilter.GaussianBlur(radius=25)).convert("RGBA")
        fondo.alpha_composite(Image.new("RGBA", fondo.size, (0, 0, 0, 150)))
        fondo = fondo.convert("RGB")
        nuevo_h_orig = int(objetivo_ancho / ratio_actual)
        img_redim = img.resize((objetivo_ancho, nuevo_h_orig), Image.Resampling.LANCZOS)
        fondo.paste(img_redim, (0, (objetivo_alto - nuevo_h_orig) // 2))
        return fondo

    if ratio_actual <= ratio_objetivo:
        nuevo_alto = int(ancho / ratio_objetivo)
        if nuevo_alto >= alto:
            return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
        mejor, mejor_score = None, -999999
        for y in [0, int((alto - nuevo_alto) * 0.15), int((alto - nuevo_alto) * 0.30)]:
            recorte = img.crop((0, y, ancho, y + nuevo_alto))
            score = calcular_bordes(recorte) - (porcentaje_negro(recorte) * 60)
            if score > mejor_score:
                mejor_score, mejor = score, recorte
        if mejor is None:
            mejor = img.crop((0, 0, ancho, nuevo_alto))
        return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    nuevo_ancho = int(alto * ratio_objetivo)
    if nuevo_ancho >= ancho:
        return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    margen = ancho - nuevo_ancho
    pasos = 10
    mejor, mejor_score = None, -999999
    for i in range(pasos + 1):
        x = int((margen / pasos) * i)
        recorte = img.crop((x, 0, x + nuevo_ancho, alto))
        mitad_y = alto // 2
        edges_top = calcular_bordes(recorte.crop((0, 0, nuevo_ancho, mitad_y)))
        edges_bottom = calcular_bordes(recorte.crop((0, mitad_y, nuevo_ancho, alto)))
        score_base = (edges_top * 2.0) + (edges_bottom * 0.5) - (porcentaje_negro(recorte) * 60)
        distancia = abs(x + (nuevo_ancho / 2) - ancho / 2) / (ancho / 2)
        score_final = score_base * (1.0 - (distancia ** 2) * 0.4)
        if (edges_top + edges_bottom) < 5:
            score_final -= 50
        if score_final > mejor_score:
            mejor_score, mejor = score_final, recorte

    if mejor is None:
        mejor = img.crop((margen // 2, 0, margen // 2 + nuevo_ancho, alto))
    return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)


def saturacion_media(ruta):
    """0 = blanco y negro, ~0.5 = portada muy colorida."""
    try:
        with Image.open(ruta) as img:
            s = img.convert("RGB").resize((64, 64)).convert("HSV").getchannel("S")
            return sum(s.getdata()) / (64 * 64 * 255)
    except Exception:
        return 1.0


def preparar_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        if img.width < 250 or img.height < 250:
            return False
        recorte_inteligente(img).save(ruta, "JPEG", quality=92)
        return True
    except Exception:
        return False


# Nombres de personajes que también son palabras corrientes en inglés: no sirven para detectar "otro personaje"
NOMBRES_COMUNES = {"storm", "vision", "cable", "rogue", "raven", "robin", "falcon", "bane", "flash", "the flash",
                   "sentry", "nebula", "legion", "nightmare", "rhino", "sandman", "deadman", "chemo", "parallax",
                   "ragman", "arcade", "proteus", "blade", "groot", "la cosa", "la mole", "the thing", "penguin",
                   "joker", "riddler", "catwoman", "supergirl", "cyborg", "lobo", "drax", "hela", "loki", "thor",
                   "beast", "bestia", "maestro", "lizard", "lagarto", "vulture", "buitre", "electro", "spawn",
                   "invincible", "iceman", "black cat", "gata negra", "abomination", "batgirl"}


@lru_cache(maxsize=1)
def nombres_personajes():
    nombres = {normalizar_texto(n) for c, info in PERSONAJES.items() for n in (c, info[2]) if n}
    nombres |= {normalizar_texto(n) for n in NICHO}
    return {n for n in nombres if len(n) >= 5 and n not in NOMBRES_COMUNES}


def puntuacion_imagen(resultado, personaje, consulta, tematica="comics"):
    texto = normalizar_texto(" ".join(str(resultado.get(c, "")) for c in ["title", "url", "source", "image"]))
    con_espacios = f" {texto} "
    nombres = {normalizar_texto(personaje), normalizar_texto(nombre_es(personaje))}
    if personaje in JUEGOS:
        nombres.add(normalizar_texto(JUEGOS[personaje][0]))  # la franquicia también identifica la imagen
    nombres.discard("")
    buenas, malas = (BUENAS_JUEGOS, MALAS_JUEGOS) if tematica == "videojuegos" else (BUENAS, MALAS)
    score = 65 if any(n and n in texto for n in nombres) else 0

    # Coincidencias con la búsqueda concreta (así también puntúan las imágenes del rival o de la escena)
    palabras_nombre = {w for n in nombres for w in n.split()}
    claves = {w for w in normalizar_texto(consulta).split()
              if len(w) >= 3 and w not in PALABRAS_VACIAS_BUSQUEDA and w not in palabras_nombre}
    score += min(36, 12 * sum(1 for w in claves if f" {w} " in con_espacios))

    score += 7 * sum(1 for p in buenas if p in texto)
    score -= 30 * sum(1 for p in malas if f" {p} " in con_espacios)
    if tematica != "videojuegos":
        # Sale otro personaje que no está en la búsqueda (la boda de Mystique en un vídeo de Spider-Man): mala señal
        buscado = f" {normalizar_texto(consulta)} {' '.join(nombres)} "
        if any(f" {n} " in con_espacios and f" {n} " not in buscado for n in nombres_personajes()):
            score -= 35
    if any(f" {p} " in con_espacios for p in BANCOS_IMAGENES):
        score -= 100  # fotos de stock: marca de agua y casi nunca son de cómic
    try:
        w, h = int(resultado.get("width") or 0), int(resultado.get("height") or 0)
        if w and h:
            if h >= 1000:
                score += 8
            if max(w, h) < 500:
                score -= 20
            if h > w:
                score += 5
    except (TypeError, ValueError):
        pass
    return score


def consultas_juego(personaje, c, es_apertura):
    p = limpiar_texto(personaje)
    franquicia = JUEGOS[personaje][0] if personaje in JUEGOS else ""
    # Nombres cortos ("Link", "Ellie", "Doom") se confunden con otras cosas: siempre con su saga
    p_busqueda = p if normalizar_texto(franquicia) in normalizar_texto(p) else f"{p} {franquicia}".strip()
    if es_apertura:
        lista = [f"{c} official art" if c else None, f'"{p_busqueda}" official artwork', c, f'"{p_busqueda}" key art']
    else:
        lista = [c, f"{c} game" if c else None, f'"{p_busqueda}" {c}' if c and normalizar_texto(p) not in normalizar_texto(c) else None,
                 f"{c} screenshot" if c else None, f'"{p_busqueda}" artwork']
    return [q for q in lista if q]


def crear_consultas_busqueda(personaje, consulta, es_apertura, tematica="comics"):
    p = limpiar_texto(personaje)
    p_busqueda = f"{p} comic superhero" if es_personaje_ambiguo(p) else p
    c = limpiar_texto(consulta)
    lista = []
    if tematica == "videojuegos":
        lista = consultas_juego(personaje, c, es_apertura)
    elif es_apertura:
        # El primer fotograma decide si la gente desliza: portadas de cómic = imagen potente y fiel al personaje
        if c:
            lista.append(re.sub(r"(?i)\s+comics?(\s+(art|panel|cover))?$", "", c) + " comic cover")
        lista += [f'"{p_busqueda}" comic cover', c, f'"{p_busqueda}" official character art',
                  f'"{p_busqueda}" comic character art']
    elif c:
        lista += [c, f"{c} comic art"]
        if normalizar_texto(p) not in normalizar_texto(c):
            lista.append(f'"{p}" {c}')
    if not es_apertura and tematica != "videojuegos":
        if c:
            lista.append(f"{c} movie still")
        lista.append(f'"{p_busqueda}" character artwork')

    resultado, vistas = [], set()
    for q in lista:
        clave = normalizar_texto(q)
        if clave and clave not in vistas:
            vistas.add(clave)
            resultado.append(q)
    return resultado


_cache_busquedas = {}


async def buscar_imagen_dinamica(personaje, consulta, ruta_destino, hashes_usados, urls_usadas, es_apertura=False,
                                 tematica="comics"):
    log.debug(f"Imagen: {recortar(consulta, 60)}")
    # Fuera del gancho hace falta el nombre o varias palabras de la búsqueda (con menos pasaban fotos de stock
    # sin el personaje); si ninguna llega, se genera con IA o se reutiliza otra.
    minimo_score = 45 if es_apertura else 30
    candidatos, vistas = [], set()
    try:
        buscador = DDGS()
    except Exception as e:
        log.warning(f"DDGS no disponible: {e}")
        return False

    for q in crear_consultas_busqueda(personaje, consulta, es_apertura, tematica):
        if q in _cache_busquedas:
            resultados = _cache_busquedas[q]
        else:
            try:
                await asyncio.sleep(0.6)
                try:
                    resultados = list(buscador.images(q, region="us-en", safesearch="moderate", max_results=25, backend="bing"))
                except TypeError:
                    resultados = list(buscador.images(q, max_results=25))
            except Exception:
                continue
            _cache_busquedas[q] = resultados
        for r in resultados:
            url = r.get("image")
            if url and url not in urls_usadas and url not in vistas:
                vistas.add(url)
                candidatos.append((puntuacion_imagen(r, personaje, consulta, tematica), r))
        if sum(1 for s, _ in candidatos if s >= minimo_score) >= 12:
            break  # ya hay donde elegir: no gastamos más búsquedas (y evitamos bloqueos)

    candidatos.sort(key=lambda item: item[0], reverse=True)
    for probados, (score, r) in enumerate(candidatos):
        if score < minimo_score or probados >= 25:
            break
        url = r.get("image")
        try:
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10, allow_redirects=True)
            if respuesta.status_code != 200 or len(respuesta.content) < 7000:
                continue
            if "text/html" in respuesta.headers.get("Content-Type", "").lower():
                continue
            with open(ruta_destino, "wb") as f:
                f.write(respuesta.content)
            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino):
                continue
            if es_apertura and saturacion_media(ruta_destino) < 0.15:
                continue  # bocetos en blanco y negro: en el primer fotograma no frenan el scroll
            hash_actual = hash_imagen(ruta_destino)
            if not hash_actual or hash_actual in hashes_usados:
                continue
            hashes_usados.add(hash_actual)
            urls_usadas.add(url)
            log.debug(f"Imagen aceptada (score {score})")
            return True
        except Exception:
            continue
    return False


async def generar_imagen_ia(personaje, consulta, ruta_destino, hashes_usados, tematica="comics"):
    if tematica == "videojuegos":
        saga = JUEGOS[personaje][0] if personaje in JUEGOS else "video game"
        prompts = [
            f"{limpiar_texto(consulta)}, {personaje}, {saga}, video game key art, cinematic lighting, highly detailed, vertical composition",
            f"{personaje} {saga} video game official art, high quality",
        ]
    else:
        prompts = [
            f"{limpiar_texto(consulta)}, {personaje}, dramatic comic book art, cinematic lighting, highly detailed, vertical composition",
            f"{personaje} comic book panel, marvel dc style, high quality",
        ]
    for intento, prompt in enumerate(prompts, start=1):
        try:
            log.debug(f"IA: Generando imagen (intento {intento}/{len(prompts)})")
            url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
                   + f"?width={FUENTE_W}&height={FUENTE_H}&nologo=true&model=flux&seed={rng.randint(1, 999999)}")
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=40)
            if respuesta.status_code != 200 or len(respuesta.content) < 10000:
                continue
            with open(ruta_destino, "wb") as f:
                f.write(respuesta.content)
            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino):
                continue
            hash_actual = hash_imagen(ruta_destino)
            if hash_actual and hash_actual not in hashes_usados:
                hashes_usados.add(hash_actual)
                log.info("Imagen IA aceptada.")
                return True
        except Exception:
            await asyncio.sleep(2)
    return False


def reutilizar_imagen(previas, ruta_destino):
    """Mejor repetir una imagen buena del vídeo (con otro movimiento de cámara) que poner un cartel."""
    if not previas:
        return False
    try:
        Image.open(rng.choice(previas)).convert("RGB").save(ruta_destino, "JPEG", quality=92)
        log.debug("Reutilizando una imagen anterior del vídeo.")
        return True
    except Exception:
        return False


def generar_imagen_emergencia(personaje, ruta_destino):
    try:
        img = Image.new("RGB", (FUENTE_W, FUENTE_H), color=(20, 24, 30))
        draw = ImageDraw.Draw(img)
        font = fuente(100)
        y = FUENTE_H // 2 - 160
        for linea in f"ARCHIVOS\nSECRETOS:\n{personaje.upper()}".split("\n"):
            w = draw.textbbox((0, 0), linea, font=font)[2]
            draw.text(((FUENTE_W - w) / 2, y), linea, font=font, fill=(80, 90, 100))
            y += 125
        img.save(ruta_destino, "JPEG", quality=90)
    except Exception:
        Image.new("RGB", (FUENTE_W, FUENTE_H), color=(0, 0, 0)).save(ruta_destino, "JPEG")
    return True
