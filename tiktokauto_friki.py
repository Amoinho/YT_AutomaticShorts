import os
import json
import asyncio
import urllib.parse
import requests
import random
import hashlib
import edge_tts
import textwrap
import re
import math

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageFilter
)

from groq import Groq

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    concatenate_videoclips,
    CompositeVideoClip,
    CompositeAudioClip
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

GROQ_API_KEY = os.getenv(
    "GROQ_API_KEY",
    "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"
)

client = Groq(
    api_key=GROQ_API_KEY
)

MODELO_ELEGIDO = "openai/gpt-oss-120b"


# ============================================================
# ESTRUCTURA DEL SHORT
# ============================================================

# SIEMPRE:
#
# 1 apertura
# +
# 5 curiosidades
#
# TOTAL = 6 escenas

TOTAL_ESCENAS = 6


# ============================================================
# CARPETAS
# ============================================================

os.makedirs(
    "historial",
    exist_ok=True
)

os.makedirs(
    "cache",
    exist_ok=True
)

os.makedirs(
    "video",
    exist_ok=True
)

# ESTA CARPETA SOLO DEBE CONTENER
# MÚSICA QUE HAYAS DESCARGADO DE UNA
# FUENTE CUYA LICENCIA PERMITA YOUTUBE.
#
# RECOMENDADO:
# YouTube Studio > Biblioteca de audio
#
# El bot NO descargará música de iTunes,
# YouTube, Spotify ni vídeos de terceros.

os.makedirs(
    "musica_libre",
    exist_ok=True
)


# ============================================================
# TEXTO
# ============================================================

def normalizar_texto(texto):

    if not texto:
        return ""

    texto = str(texto).lower()

    reemplazos = {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ü": "u",
        "ñ": "n"
    }

    for a, b in reemplazos.items():
        texto = texto.replace(a, b)

    texto = re.sub(
        r"[^a-z0-9\s]",
        " ",
        texto
    )

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    return texto.strip()


def limpiar_texto(texto):

    if not texto:
        return ""

    texto = str(texto)

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    return texto.strip()


def palabras_importantes(texto):

    texto = normalizar_texto(
        texto
    )

    ignorar = {

        "the",
        "and",
        "for",
        "with",
        "from",

        "this",
        "that",
        "they",
        "them",
        "their",

        "comic",
        "comics",
        "comicbook",
        "book",
        "books",

        "art",
        "artwork",
        "illustration",
        "illustrations",

        "image",
        "images",
        "picture",
        "pictures",

        "character",
        "characters",

        "official",
        "promo",
        "promotional",

        "marvel",
        "dc",

        "superhero",
        "superheroes",

        "hero",
        "heroes",
        "villain",
        "villains",

        "wallpaper",
        "wallpapers",

        "hd",
        "4k"
    }

    resultado = []

    for palabra in texto.split():

        if len(palabra) < 3:
            continue

        if palabra in ignorar:
            continue

        if palabra not in resultado:
            resultado.append(
                palabra
            )

    return resultado


# ============================================================
# HISTORIAL
# ============================================================

def cargar_historial():

    ruta = (
        "historial/historial_friki.txt"
    )

    if not os.path.exists(
        ruta
    ):
        return ""

    try:

        with open(
            ruta,
            "r",
            encoding="utf-8"
        ) as f:

            return f.read()

    except Exception as e:

        print(
            f"[!] Error leyendo historial: {e}"
        )

        return ""


def extraer_personajes_historial(
    historial
):

    personajes = []

    if not historial:
        return personajes

    for linea in historial.splitlines():

        linea = linea.strip()

        if not linea:
            continue

        if " - " in linea:

            personaje = (
                linea.split(
                    " - ",
                    1
                )[0].strip()
            )

            if personaje:
                personajes.append(
                    personaje
                )

    return personajes


# ============================================================
# MÚSICA
#
# MUY IMPORTANTE:
#
# Ya NO usamos iTunes.
# Ya NO usamos previews aleatorias.
# Ya NO buscamos música por Internet.
#
# Solo se utilizan archivos locales que tú hayas
# descargado de la Biblioteca de audio de YouTube
# o de otra fuente cuya licencia tengas comprobada.
#
# Si no hay música:
# -> el vídeo sale SIN música.
#
# Mejor sin música que recibir otro Content ID.
# ============================================================

EXTENSIONES_MUSICA = {
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".ogg",
    ".flac"
}


def obtener_musica_libre():

    archivos = []

    if not os.path.exists(
        "musica_libre"
    ):
        return None

    for nombre in os.listdir(
        "musica_libre"
    ):

        ruta = os.path.join(
            "musica_libre",
            nombre
        )

        if not os.path.isfile(
            ruta
        ):
            continue

        extension = (
            os.path.splitext(
                nombre
            )[1].lower()
        )

        if extension in EXTENSIONES_MUSICA:

            archivos.append(
                ruta
            )

    if not archivos:

        print(
            "   ℹ️ No hay música en "
            "'musica_libre/'."
        )

        print(
            "   ℹ️ El vídeo se generará "
            "sin música para evitar copyright."
        )

        return None

    random.shuffle(
        archivos
    )

    seleccionada = archivos[0]

    print(
        "   🎵 Música libre seleccionada:"
    )

    print(
        "      "
        + os.path.basename(
            seleccionada
        )
    )

    return seleccionada


# ============================================================
# YOUTUBE
# ============================================================

def subir_a_youtube(
    ruta_video,
    titulo,
    descripcion
):

    try:

        import pickle

        from googleapiclient.discovery import build

        from googleapiclient.http import (
            MediaFileUpload
        )

        from google_auth_oauthlib.flow import (
            InstalledAppFlow
        )

        from google.auth.transport.requests import (
            Request
        )

    except ImportError:

        print(
            "[!] Faltan librerías de YouTube."
        )

        return False

    SCOPES = [
        "https://www.googleapis.com/auth/youtube.upload"
    ]

    credentials = None

    if os.path.exists(
        "token_youtube.pickle"
    ):

        with open(
            "token_youtube.pickle",
            "rb"
        ) as f:

            credentials = pickle.load(
                f
            )

    if (
        not credentials
        or not credentials.valid
    ):

        if (
            credentials
            and credentials.expired
            and credentials.refresh_token
        ):

            credentials.refresh(
                Request()
            )

        else:

            if not os.path.exists(
                "client_secrets.json"
            ):

                print(
                    "[!] Falta "
                    "client_secrets.json"
                )

                return False

            flow = (
                InstalledAppFlow
                .from_client_secrets_file(
                    "client_secrets.json",
                    SCOPES
                )
            )

            credentials = (
                flow.run_local_server(
                    port=0
                )
            )

        with open(
            "token_youtube.pickle",
            "wb"
        ) as f:

            pickle.dump(
                credentials,
                f
            )

    youtube = build(
        "youtube",
        "v3",
        credentials=credentials
    )

    try:

        print(
            "   [+] Subiendo a YouTube..."
        )

        request = youtube.videos().insert(

            part="snippet,status",

            body={

                "snippet": {

                    "title": titulo,

                    "description": (
                        descripcion
                        + "\n\n"
                        + "#Shorts #Marvel #DC "
                        + "#Comics #Curiosidades"
                    ),

                    "categoryId": "24"
                },

                "status": {

                    "privacyStatus":
                    "public",

                    "selfDeclaredMadeForKids":
                    False
                }
            },

            media_body=MediaFileUpload(
                ruta_video,
                chunksize=-1,
                resumable=True
            )
        )

        response = request.execute()

        print(
            "🎉 ¡PUBLICADO EN YOUTUBE!"
        )

        print(
            "https://youtube.com/shorts/"
            + response["id"]
        )

        return True

    except Exception as e:

        print(
            f"   [!] Error YouTube: {e}"
        )

        return False


# ============================================================
# IMÁGENES
# ============================================================

def imagen_valida(
    ruta
):

    try:

        with Image.open(
            ruta
        ) as img:

            img.load()

            if img.width < 250:
                return False

            if img.height < 250:
                return False

            if img.width * img.height < 100000:
                return False

        return True

    except Exception:

        return False


def hash_imagen(
    ruta
):

    try:

        img = Image.open(
            ruta
        ).convert(
            "RGB"
        )

        img.thumbnail(
            (64, 64)
        )

        return hashlib.sha256(
            img.tobytes()
        ).hexdigest()

    except Exception:

        return None


# ============================================================
# CALIDAD BÁSICA
# ============================================================

def calcular_bordes(
    img
):

    try:

        gris = img.convert(
            "L"
        )

        gris = gris.resize(
            (120, 120)
        )

        bordes = gris.filter(
            ImageFilter.FIND_EDGES
        )

        datos = list(
            bordes.getdata()
        )

        if not datos:
            return 0

        return sum(datos) / len(
            datos
        )

    except Exception:

        return 0


def porcentaje_negro(
    img
):

    try:

        mini = img.resize(
            (80, 80)
        ).convert(
            "RGB"
        )

        datos = list(
            mini.getdata()
        )

        if not datos:
            return 0

        negros = 0

        for r, g, b in datos:

            brillo = (
                0.299 * r
                + 0.587 * g
                + 0.114 * b
            )

            if brillo < 22:

                negros += 1

        return (
            negros
            /
            len(datos)
        )

    except Exception:

        return 0


# ============================================================
# RECORTE INTELIGENTE
#
# NO mete la imagen en una caja.
#
# Si hace falta recortar:
#
# 1. calcula varios recortes posibles
# 2. mira dónde hay más detalle
# 3. evita zonas totalmente negras
# 4. elige el mejor encuadre
#
# Esto permite que una imagen de cine/comic horizontal
# se convierta en vertical sin destrozarla.
# ============================================================

def recorte_inteligente(
    img,
    objetivo_ancho=720,
    objetivo_alto=1280
):

    ancho, alto = img.size

    ratio_objetivo = (
        objetivo_ancho
        /
        objetivo_alto
    )

    ratio_actual = (
        ancho
        /
        alto
    )

    # ========================================================
    # YA ES VERTICAL
    # ========================================================

    if ratio_actual <= ratio_objetivo:

        nuevo_alto = int(
            ancho
            /
            ratio_objetivo
        )

        if nuevo_alto >= alto:

            return img.resize(
                (
                    objetivo_ancho,
                    objetivo_alto
                ),
                Image.Resampling.LANCZOS
            )

        centro_y = alto // 2

        posiciones = [

            0,

            max(
                0,
                centro_y
                - nuevo_alto // 2
            ),

            max(
                0,
                alto
                - nuevo_alto
            )
        ]

        mejor = None
        mejor_score = -999999

        for y in posiciones:

            y = min(
                y,
                alto - nuevo_alto
            )

            recorte = img.crop(
                (
                    0,
                    y,
                    ancho,
                    y + nuevo_alto
                )
            )

            score = (
                calcular_bordes(
                    recorte
                )
                -
                (
                    porcentaje_negro(
                        recorte
                    )
                    * 60
                )
            )

            if score > mejor_score:

                mejor_score = score

                mejor = recorte

        return mejor.resize(
            (
                objetivo_ancho,
                objetivo_alto
            ),
            Image.Resampling.LANCZOS
        )

    # ========================================================
    # IMAGEN HORIZONTAL
    # ========================================================

    nuevo_ancho = int(
        alto
        *
        ratio_objetivo
    )

    if nuevo_ancho >= ancho:

        return img.resize(
            (
                objetivo_ancho,
                objetivo_alto
            ),
            Image.Resampling.LANCZOS
        )

    margen = (
        ancho
        - nuevo_ancho
    )

    posiciones = [

        0,

        int(
            margen * 0.12
        ),

        int(
            margen * 0.25
        ),

        int(
            margen * 0.38
        ),

        int(
            margen * 0.50
        ),

        int(
            margen * 0.62
        ),

        int(
            margen * 0.75
        ),

        int(
            margen * 0.88
        ),

        margen
    ]

    mejor = None
    mejor_score = -999999

    for x in posiciones:

        x = int(
            max(
                0,
                min(
                    x,
                    margen
                )
            )
        )

        recorte = img.crop(
            (
                x,
                0,
                x + nuevo_ancho,
                alto
            )
        )

        # ====================================================
        # PUNTUACIÓN VISUAL
        # ====================================================

        bordes = calcular_bordes(
            recorte
        )

        negros = porcentaje_negro(
            recorte
        )

        score = (
            bordes
            -
            negros * 55
        )

        # Penalizamos recortes completamente vacíos.
        if bordes < 5:

            score -= 30

        if score > mejor_score:

            mejor_score = score

            mejor = recorte

    if mejor is None:

        mejor = img.crop(
            (
                margen // 2,
                0,
                margen // 2
                + nuevo_ancho,
                alto
            )
        )

    return mejor.resize(
        (
            objetivo_ancho,
            objetivo_alto
        ),
        Image.Resampling.LANCZOS
    )


# ============================================================
# PREPARAR IMAGEN
# ============================================================

def preparar_imagen(
    ruta
):

    try:

        img = Image.open(
            ruta
        ).convert(
            "RGB"
        )

        if img.width < 250:
            return False

        if img.height < 250:
            return False

        # ----------------------------------------------------
        # RECORTE REAL
        # ----------------------------------------------------

        final = recorte_inteligente(
            img,
            720,
            1280
        )

        final.save(
            ruta,
            "JPEG",
            quality=95
        )

        return True

    except Exception as e:

        print(
            f"   [!] Error preparando imagen: {e}"
        )

        return False


# ============================================================
# PUNTUAR IMAGEN
# ============================================================

def puntuacion_imagen(
    resultado,
    personaje,
    tema_visual,
    consulta,
    es_apertura=False
):

    texto = " ".join(

        str(
            resultado.get(
                campo,
                ""
            )
        )

        for campo in [
            "title",
            "url",
            "source",
            "image",
            "thumbnail"
        ]
    )

    texto = normalizar_texto(
        texto
    )

    personaje_norm = (
        normalizar_texto(
            personaje
        )
    )

    tema_norm = (
        normalizar_texto(
            tema_visual
        )
    )

    consulta_norm = (
        normalizar_texto(
            consulta
        )
    )

    score = 0

    # ========================================================
    # PERSONAJE
    # ========================================================

    if personaje_norm in texto:

        score += 65

    palabras_personaje = (
        palabras_importantes(
            personaje
        )
    )

    for palabra in palabras_personaje:

        if palabra in texto:

            score += 12

    # ========================================================
    # TEMA VISUAL
    # ========================================================

    palabras_tema = (
        palabras_importantes(
            tema_visual
        )
    )

    for palabra in palabras_tema:

        if palabra in texto:

            score += 8

    # ========================================================
    # CONSULTA
    # ========================================================

    palabras_consulta = (
        palabras_importantes(
            consulta
        )
    )

    for palabra in palabras_consulta:

        if palabra in texto:

            score += 3

    # ========================================================
    # TIPOS DE IMAGEN BUENOS
    # ========================================================

    buenos = [

        "official",
        "artwork",
        "illustration",
        "comic art",
        "comic",
        "poster",
        "promotional",
        "promo",
        "movie still",
        "film still",
        "scene",
        "concept art",
        "character art",
        "screencap"
    ]

    for palabra in buenos:

        if palabra in texto:

            score += 7

    # ========================================================
    # APERTURA
    # ========================================================

    if es_apertura:

        apertura_buena = [

            "portrait",
            "full body",
            "fullbody",
            "character",
            "official",
            "artwork",
            "illustration",
            "poster",
            "promotional",
            "iconic",
            "movie still",
            "film still"
        ]

        for palabra in apertura_buena:

            if palabra in texto:

                score += 8

        # No queremos grupos como primera imagen.
        if "group" in texto:

            score -= 30

        if "team" in texto:

            score -= 20

    # ========================================================
    # COSAS QUE QUEREMOS EVITAR
    # ========================================================

    malas = [

        "phone",
        "smartphone",
        "screenshot",
        "screen shot",
        "comic store",
        "comic shop",
        "shelf",
        "shelves",
        "person holding",
        "holding comic",
        "bookstore",
        "store",
        "shopping",

        "advertisement",
        "advertising",
        "banner",
        "tracking",

        "restaurant",
        "hotel",

        "football",
        "soccer",
        "basketball",
        "hockey",

        "calendar",
        "schedule",
        "weather"
    ]

    for palabra in malas:

        if palabra in texto:

            score -= 30

    # ========================================================
    # LIVE ACTION
    #
    # NO SE PENALIZA.
    #
    # El usuario ha pedido expresamente que puedan entrar
    # imágenes de cine cuando sean relevantes.
    # ========================================================

    # ========================================================
    # SI LA BÚSQUEDA HABLA DE UNA PELÍCULA,
    # PREMIAMOS EL STILL.
    # ========================================================

    if any(
        palabra in consulta_norm
        for palabra in [
            "movie",
            "film",
            "scene",
            "actor",
            "live action"
        ]
    ):

        if (
            "movie still" in texto
            or "film still" in texto
            or "scene" in texto
            or "screencap" in texto
        ):

            score += 20

    return score


# ============================================================
# CONSULTAS PARA LA APERTURA
# ============================================================

def crear_consultas_apertura(
    personaje
):

    personaje = limpiar_texto(
        personaje
    )

    return [

        f'"{personaje}" official character portrait',

        f'"{personaje}" official character art',

        f'"{personaje}" full body character',

        f'"{personaje}" full body artwork',

        f'"{personaje}" comic character art',

        f'"{personaje}" movie still character',

        f'"{personaje}" film still',

        f'"{personaje}" promotional image',

        f'"{personaje}" iconic pose',

        f'"{personaje}" official poster'
    ]


# ============================================================
# CONSULTAS PARA CURIOSIDADES
# ============================================================

def crear_consultas_curiosidad(
    personaje,
    tema_visual,
    escena
):

    personaje = limpiar_texto(
        personaje
    )

    tema_visual = limpiar_texto(
        tema_visual
    )

    busqueda = limpiar_texto(
        escena.get(
            "busqueda_internet",
            ""
        )
    )

    consultas = []

    # ========================================================
    # PRIORIDAD 1
    # PERSONAJE + TEMA VISUAL EXACTO
    # ========================================================

    if tema_visual:

        consultas.append(
            f'"{personaje}" "{tema_visual}"'
        )

        consultas.append(
            f'"{personaje}" {tema_visual} official'
        )

        consultas.append(
            f'"{personaje}" {tema_visual} artwork'
        )

        consultas.append(
            f'"{personaje}" {tema_visual} comic'
        )

        consultas.append(
            f'"{personaje}" {tema_visual} movie still'
        )

        consultas.append(
            f'"{personaje}" {tema_visual} illustration'
        )

    # ========================================================
    # PRIORIDAD 2
    # BÚSQUEDA GENERADA POR GROQ
    # ========================================================

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda}'
        )

        consultas.append(
            f'"{personaje}" {busqueda} artwork'
        )

        consultas.append(
            f'"{personaje}" {busqueda} comic art'
        )

        consultas.append(
            f'"{personaje}" {busqueda} movie still'
        )

    # ========================================================
    # PRIORIDAD 3
    # ÚLTIMO RECURSO
    # ========================================================

    consultas.append(
        f'"{personaje}" character artwork'
    )

    resultado = []

    vistas = set()

    for consulta in consultas:

        clave = normalizar_texto(
            consulta
        )

        if (
            clave
            and clave not in vistas
        ):

            vistas.add(
                clave
            )

            resultado.append(
                consulta
            )

    return resultado


# ============================================================
# BUSCAR IMAGEN
# ============================================================

async def buscar_imagen(
    personaje,
    escena,
    ruta_destino,
    hashes_usados,
    urls_usadas,
    es_apertura=False
):

    tema_visual = (
        escena.get(
            "tema_visual",
            ""
        )
    )

    if es_apertura:

        consultas = crear_consultas_apertura(
            personaje
        )

    else:

        consultas = crear_consultas_curiosidad(
            personaje,
            tema_visual,
            escena
        )

    print(
        "\n   🔎 BUSCANDO IMAGEN"
    )

    if tema_visual:

        print(
            "   🎯 Tema visual: "
            + tema_visual
        )

    candidatos = []

    # ========================================================
    # BÚSQUEDAS
    # ========================================================

    for numero, consulta in enumerate(
        consultas,
        start=1
    ):

        try:

            await asyncio.sleep(
                0.65
            )

            buscador = DDGS()

            try:

                resultados = list(
                    buscador.images(

                        consulta,

                        region="us-en",

                        safesearch="off",

                        max_results=30,

                        backend="bing"
                    )
                )

            except TypeError:

                resultados = list(
                    buscador.images(

                        consulta,

                        max_results=30
                    )
                )

            print(
                f"   [+] Búsqueda {numero}: "
                f"{len(resultados)} resultados"
            )

            for resultado in resultados:

                url = (
                    resultado.get(
                        "image"
                    )
                )

                if not url:
                    continue

                if url in urls_usadas:
                    continue

                score = (
                    puntuacion_imagen(

                        resultado,

                        personaje,

                        tema_visual,

                        consulta,

                        es_apertura
                    )
                )

                candidatos.append(
                    (
                        score,
                        resultado,
                        consulta
                    )
                )

        except Exception as e:

            print(
                f"   [!] Error búsqueda: {e}"
            )

    # ========================================================
    # ORDENAR
    # ========================================================

    candidatos.sort(
        key=lambda item: item[0],
        reverse=True
    )

    print(
        f"   [+] Candidatos totales: "
        f"{len(candidatos)}"
    )

    # ========================================================
    # UMBRAL
    # ========================================================

    if es_apertura:

        minimo_score = 45

    else:

        minimo_score = 18

    probados = 0

    # ========================================================
    # DESCARGAR CANDIDATOS
    # ========================================================

    for score, resultado, consulta in candidatos:

        if probados >= 80:

            break

        if score < minimo_score:

            continue

        probados += 1

        url = (
            resultado.get(
                "image"
            )
        )

        if not url:
            continue

        try:

            print(
                f"   [>] Probando score={score}: "
                f"{str(resultado.get('title', ''))[:100]}"
            )

            respuesta = requests.get(

                url,

                headers={

                    "User-Agent":
                    (
                        "Mozilla/5.0 "
                        "(X11; Linux x86_64) "
                        "AppleWebKit/537.36 "
                        "(KHTML, like Gecko) "
                        "Chrome/131.0 Safari/537.36"
                    ),

                    "Accept":
                    "image/avif,image/webp,"
                    "image/apng,image/*,*/*;q=0.8",

                    "Referer":
                    "https://www.bing.com/"
                },

                timeout=12,

                allow_redirects=True
            )

            if respuesta.status_code != 200:

                continue

            if len(
                respuesta.content
            ) < 7000:

                continue

            with open(
                ruta_destino,
                "wb"
            ) as f:

                f.write(
                    respuesta.content
                )

            if not imagen_valida(
                ruta_destino
            ):

                continue

            # =================================================
            # PREPARAR
            #
            # SIN CAJA BORROSA.
            # SIN LETTERBOX.
            # ZOOM / CROP INTELIGENTE.
            # =================================================

            if not preparar_imagen(
                ruta_destino
            ):

                continue

            hash_actual = hash_imagen(
                ruta_destino
            )

            if not hash_actual:

                continue

            if hash_actual in hashes_usados:

                print(
                    "      [-] Imagen repetida."
                )

                continue

            hashes_usados.add(
                hash_actual
            )

            urls_usadas.add(
                url
            )

            print(
                "   ✅ IMAGEN ACEPTADA"
            )

            print(
                f"      Score: {score}"
            )

            print(
                "      Tipo: "
                "web / cine / cómic / arte"
            )

            print(
                "      Consulta: "
                + consulta
            )

            return True

        except Exception as e:

            print(
                f"      [-] Error imagen: {e}"
            )

            continue

    print(
        "   ❌ No se encontró "
        "imagen web suficientemente relacionada."
    )

    return False


# ============================================================
# IA COMO ÚLTIMO RECURSO
# ============================================================

async def generar_imagen_ia(
    personaje,
    escena,
    ruta_destino,
    hashes_usados,
    es_apertura=False
):

    tema_visual = limpiar_texto(
        escena.get(
            "tema_visual",
            ""
        )
    )

    prompt = limpiar_texto(
        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    if es_apertura:

        prompt_final = (

            f"Vertical 9:16 professional "
            f"character artwork of "
            f"{personaje}. "

            f"{tema_visual}. "

            f"{prompt}. "

            f"The main subject is clearly "
            f"{personaje}. "

            "Large character. "

            "Centered or naturally composed. "

            "Face and costume clearly visible. "

            "Three-quarter body or full body. "

            "Professional Marvel or DC style "
            "promotional artwork. "

            "No huge empty black area. "

            "No character cut off at the edge. "

            "No screenshot. "

            "No smartphone photograph. "

            "No person holding a comic. "

            "No comic store. "

            "No random characters."
        )

    else:

        prompt_final = (

            f"Vertical 9:16 professional "
            f"superhero artwork. "

            f"The main character is "
            f"{personaje}. "

            f"Visual subject: "
            f"{tema_visual}. "

            f"{prompt}. "

            "The image must visually represent "
            "the specific fact being discussed. "

            "The character and important object "
            "or action must be clearly visible. "

            "Professional comic, promotional, "
            "cinematic or concept artwork. "

            "No generic landscape. "

            "No unrelated people. "
        )

    url = (
        "https://image.pollinations.ai/prompt/"
        + urllib.parse.quote(
            prompt_final
        )
        + "?width=720"
        + "&height=1280"
        + "&nologo=true"
        + "&model=flux"
    )

    for intento in range(2):

        try:

            print(
                f"   [IA] Intento "
                f"{intento + 1}/2"
            )

            respuesta = requests.get(

                url,

                headers={
                    "User-Agent":
                    "Mozilla/5.0"
                },

                timeout=45
            )

            if respuesta.status_code != 200:

                continue

            if len(
                respuesta.content
            ) < 10000:

                continue

            with open(
                ruta_destino,
                "wb"
            ) as f:

                f.write(
                    respuesta.content
                )

            if not imagen_valida(
                ruta_destino
            ):

                continue

            if not preparar_imagen(
                ruta_destino
            ):

                continue

            hash_actual = hash_imagen(
                ruta_destino
            )

            if (
                hash_actual
                and
                hash_actual
                not in hashes_usados
            ):

                hashes_usados.add(
                    hash_actual
                )

                print(
                    "   ✅ Imagen IA aceptada."
                )

                return True

        except Exception as e:

            print(
                f"   [!] Error IA: {e}"
            )

            await asyncio.sleep(
                2
            )

    return False


# ============================================================
# JSON
# ============================================================

def extraer_json(
    texto
):

    if not texto:
        return None

    try:

        return json.loads(
            texto
        )

    except Exception:

        pass

    limpio = (
        texto
        .replace(
            "```json",
            ""
        )
        .replace(
            "```",
            ""
        )
        .strip()
    )

    try:

        return json.loads(
            limpio
        )

    except Exception:

        pass

    match = re.search(
        r"\{.*\}",
        texto,
        re.DOTALL
    )

    if match:

        try:

            return json.loads(
                match.group(0)
            )

        except Exception:

            pass

    return None


# ============================================================
# VALIDAR GUION
# ============================================================

def validar_guion(
    datos
):

    if not isinstance(
        datos,
        dict
    ):

        return False

    personaje = datos.get(
        "personaje"
    )

    escenas = datos.get(
        "escenas"
    )

    if not personaje:
        return False

    if not isinstance(
        escenas,
        list
    ):
        return False

    if len(escenas) != 6:

        print(
            f"   [!] Se esperaban 6 escenas "
            f"y llegaron {len(escenas)}."
        )

        return False

    personaje_norm = (
        normalizar_texto(
            personaje
        )
    )

    # ========================================================
    # ESCENAS
    # ========================================================

    for i, escena in enumerate(
        escenas
    ):

        if not isinstance(
            escena,
            dict
        ):

            return False

        if not escena.get(
            "texto"
        ):

            return False

        if not escena.get(
            "busqueda_internet"
        ):

            return False

        if not escena.get(
            "prompt_emergencia"
        ):

            return False

        if not escena.get(
            "tema_visual"
        ):

            print(
                f"   [!] Falta tema_visual "
                f"en escena {i + 1}"
            )

            return False

        busqueda_norm = (
            normalizar_texto(
                escena[
                    "busqueda_internet"
                ]
            )
        )

        if personaje_norm not in busqueda_norm:

            print(
                f"   [!] Escena {i + 1} "
                "no menciona al personaje "
                "en la búsqueda."
            )

            return False

    # ========================================================
    # APERTURA
    # ========================================================

    apertura = (
        normalizar_texto(
            escenas[0]["texto"]
        )
    )

    primeras_palabras = " ".join(
        apertura.split()[:10]
    )

    if personaje_norm not in primeras_palabras:

        print(
            "   [!] El personaje "
            "no aparece al principio."
        )

        return False

    return True


# ============================================================
# GENERAR GUION
# ============================================================

async def generar_guion(
    historial,
    personajes_usados
):

    historial_limitado = (
        historial[-25000:]
        if historial
        else "Ninguno."
    )

    personajes = ", ".join(
        personajes_usados
    )

    if not personajes:

        personajes = "Ninguno."

    prompt = f"""

Crea un YouTube Short sobre UN SOLO
héroe o villano de Marvel, DC o cómics.

PERSONAJES YA UTILIZADOS:

{personajes}

NO repitas esos personajes.

HISTORIAL:

{historial_limitado}

==========================================================
ESTRUCTURA
==========================================================

EXACTAMENTE 6 ESCENAS.

ESCENA 1:
APERTURA.

ESCENAS 2, 3, 4, 5 y 6:
5 CURIOSIDADES.

Nunca generes 7 curiosidades.

Nunca generes 7 escenas.

==========================================================
APERTURA
==========================================================

El espectador debe saber inmediatamente
de quién trata el vídeo.

El nombre del personaje debe aparecer
en las primeras palabras.

Ejemplos:

"Batman tiene..."

"¿Sabías que Batman...?"

"5 cosas sobre Batman..."

"Black Panther esconde..."

"Thor tiene..."

"Wolverine guarda..."

No empieces diciendo:

"Hoy vamos a..."

sin decir el personaje.

No uses siempre el mismo inicio.

Puedes variar la fórmula.

==========================================================
TÍTULO
==========================================================

Puede ser:

"5 cosas sobre Batman que no sabías"

"¿Sabías esto de Batman?"

"5 curiosidades ocultas de Batman"

"Cosas que probablemente no sabías de Batman"

No pongas siempre exactamente
la misma fórmula.

==========================================================
CURIOSIDADES
==========================================================

Exactamente 5.

Deben ser:

- sorprendentes
- concretas
- diferentes
- interesantes
- fáciles de narrar
- relacionadas con el personaje

==========================================================
IMÁGENES
==========================================================

ESTO ES MUY IMPORTANTE.

Para cada escena tienes que pensar
primero qué debería verse.

Crea un campo:

"tema_visual"

Ese campo debe describir EXACTAMENTE
qué queremos encontrar visualmente.

Ejemplo:

Curiosidad:
"Wolverine apareció por primera vez
en Incredible Hulk 180."

tema_visual:
"Wolverine fighting the Hulk in
his first comic appearance"

NO pongas:

"Marvel character"

"comic art"

"superhero"

porque eso es demasiado genérico.

==========================================================
TIPOS DE IMAGEN PERMITIDOS
==========================================================

NO obligues a que todo sean cómics.

Se pueden utilizar:

- imágenes de películas
- escenas de películas
- imágenes promocionales
- arte oficial
- ilustraciones
- concept art
- cómics
- viñetas
- portadas
- diseños oficiales
- imágenes de series

Lo importante es que la imagen
tenga relación con la curiosidad.

Si la curiosidad habla de una película:
usa una imagen de esa película.

Si habla de un cómic:
usa cómic o arte relacionado.

Si habla de un poder:
muestra el poder.

Si habla de un traje:
muestra el traje.

Si habla de un arma:
muestra el arma.

Si habla de una transformación:
muestra la transformación.

Si habla de un enemigo:
muestra al personaje y al enemigo.

==========================================================
PRIMERA IMAGEN
==========================================================

La primera imagen solo sirve
para identificar al personaje.

Debe mostrar:

- el personaje
- grande
- claro
- reconocible

Puede ser:

- película
- cómic
- arte oficial
- ilustración
- promo
- poster

No hace falta que sea siempre cómic.

==========================================================
FORMATO JSON
==========================================================

Devuelve SOLO JSON.

{{
  "personaje": "...",

  "titulo_youtube":
  "...",

  "descripcion_youtube":
  "...",

  "resumen_curiosidades":
  "...",

  "escenas": [

    {{
      "tipo": "apertura",

      "texto":
      "Frase inicial nombrando al personaje.",

      "tema_visual":
      "Clear centered portrait of the exact character",

      "busqueda_internet":
      "Exact character name + official character portrait",

      "prompt_emergencia":
      "Exact character name + centered official character portrait"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "...",

      "tema_visual":
      "Exact visual subject of the fact",

      "busqueda_internet":
      "Exact character name + exact visual subject",

      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "...",

      "tema_visual":
      "Exact visual subject of the fact",

      "busqueda_internet":
      "Exact character name + exact visual subject",

      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "...",

      "tema_visual":
      "Exact visual subject of the fact",

      "busqueda_internet":
      "Exact character name + exact visual subject",

      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "...",

      "tema_visual":
      "Exact visual subject of the fact",

      "busqueda_internet":
      "Exact character name + exact visual subject",

      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "...",

      "tema_visual":
      "Exact visual subject of the fact",

      "busqueda_internet":
      "Exact character name + exact visual subject",

      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }}

  ]
}}
"""

    schema = {

        "type": "object",

        "properties": {

            "personaje": {
                "type": "string"
            },

            "titulo_youtube": {
                "type": "string"
            },

            "descripcion_youtube": {
                "type": "string"
            },

            "resumen_curiosidades": {
                "type": "string"
            },

            "escenas": {

                "type": "array",

                "minItems": 6,

                "maxItems": 6,

                "items": {

                    "type": "object",

                    "properties": {

                        "tipo": {
                            "type": "string"
                        },

                        "texto": {
                            "type": "string"
                        },

                        "tema_visual": {
                            "type": "string"
                        },

                        "busqueda_internet": {
                            "type": "string"
                        },

                        "prompt_emergencia": {
                            "type": "string"
                        }
                    },

                    "required": [

                        "tipo",
                        "texto",
                        "tema_visual",
                        "busqueda_internet",
                        "prompt_emergencia"

                    ],

                    "additionalProperties": False
                }
            }
        },

        "required": [

            "personaje",
            "titulo_youtube",
            "descripcion_youtube",
            "resumen_curiosidades",
            "escenas"

        ],

        "additionalProperties": False
    }

    # ========================================================
    # INTENTOS
    # ========================================================

    for intento in range(8):

        try:

            print(
                "\n🧠 GENERANDO GUION — "
                f"INTENTO {intento + 1}/8"
            )

            respuesta = (
                client.chat.completions.create(

                    model=MODELO_ELEGIDO,

                    messages=[

                        {
                            "role":
                            "user",

                            "content":
                            prompt
                        }

                    ],

                    temperature=0.85,

                    response_format={

                        "type":
                        "json_schema",

                        "json_schema": {

                            "name":
                            "guion_friki",

                            "strict":
                            True,

                            "schema":
                            schema
                        }
                    }
                )
            )

            contenido = (
                respuesta
                .choices[0]
                .message
                .content
            )

            datos = extraer_json(
                contenido
            )

            if not validar_guion(
                datos
            ):

                print(
                    "   ❌ Guion inválido."
                )

                await asyncio.sleep(
                    2
                )

                continue

            personaje = datos[
                "personaje"
            ]

            personaje_norm = (
                normalizar_texto(
                    personaje
                )
            )

            # =================================================
            # NO REPETIR PERSONAJE
            # =================================================

            repetido = False

            for usado in personajes_usados:

                if (
                    normalizar_texto(
                        usado
                    )
                    ==
                    personaje_norm
                ):

                    repetido = True

                    break

            if repetido:

                print(
                    f"   ❌ Personaje repetido: "
                    f"{personaje}"
                )

                await asyncio.sleep(
                    1
                )

                continue

            # =================================================
            # TIPOS
            # =================================================

            datos[
                "escenas"
            ][0][
                "tipo"
            ] = "apertura"

            for i in range(
                1,
                6
            ):

                datos[
                    "escenas"
                ][i][
                    "tipo"
                ] = "curiosidad"

            return datos

        except Exception as e:

            print(
                f"   ❌ Error Groq: {e}"
            )

            await asyncio.sleep(
                4
            )

    return None


# ============================================================
# CREAR SUBTÍTULO
# ============================================================

def obtener_fuentes():

    return [

        "impact.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",

        "C:/Windows/Fonts/impact.ttf",

        "C:/Windows/Fonts/arialbd.ttf"
    ]


def cargar_fuente(
    texto,
    max_width=660
):

    canvas = Image.new(
        "RGB",
        (720, 200)
    )

    draw = ImageDraw.Draw(
        canvas
    )

    for tamaño in range(
        76,
        40,
        -2
    ):

        for ruta in obtener_fuentes():

            try:

                font = ImageFont.truetype(
                    ruta,
                    tamaño
                )

                bbox = draw.textbbox(
                    (0, 0),
                    texto,
                    font=font
                )

                ancho = (
                    bbox[2]
                    - bbox[0]
                )

                if ancho <= max_width:

                    return font

            except Exception:

                continue

    return ImageFont.load_default()


def crear_subtitulo(
    texto,
    indice
):

    img = Image.new(
        "RGBA",
        (720, 400),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(
        img
    )

    lineas = textwrap.wrap(
        texto,
        width=18
    )

    if not lineas:

        lineas = [
            texto
        ]

    font = cargar_fuente(
        max(
            lineas,
            key=len
        )
    )

    alturas = []

    for linea in lineas:

        bbox = draw.textbbox(
            (0, 0),
            linea,
            font=font,
            stroke_width=4
        )

        alturas.append(
            bbox[3]
            - bbox[1]
        )

    alto_total = (
        sum(alturas)
        +
        (
            len(lineas) - 1
        )
        * 12
    )

    y = (
        400
        - alto_total
    ) // 2

    for linea in lineas:

        bbox = draw.textbbox(
            (0, 0),
            linea,
            font=font,
            stroke_width=4
        )

        ancho = (
            bbox[2]
            - bbox[0]
        )

        alto = (
            bbox[3]
            - bbox[1]
        )

        x = (
            720
            - ancho
        ) / 2

        draw.text(

            (x, y),

            linea,

            font=font,

            fill="#FFEA00",

            stroke_width=4,

            stroke_fill="black"
        )

        y += (
            alto
            + 12
        )

    ruta = (
        f"cache/subtitulo_{indice}.png"
    )

    img.save(
        ruta
    )

    return ruta


# ============================================================
# MAIN
# ============================================================

async def main():

    print(
        "========================================"
    )

    print(
        "🚀 INICIANDO BOT FRIKI"
    )

    print(
        "========================================"
    )

    # ========================================================
    # HISTORIAL
    # ========================================================

    print(
        "\n1. Revisando historial friki..."
    )

    ruta_historial = (
        "historial/historial_friki.txt"
    )

    historial = (
        cargar_historial()
    )

    personajes_usados = (
        extraer_personajes_historial(
            historial
        )
    )

    print(
        f"   Historial cargado: "
        f"{len(historial)} caracteres."
    )

    print(
        "2. Personajes ya utilizados: "
        + str(
            personajes_usados[-15:]
        )
    )

    # ========================================================
    # GUION
    # ========================================================

    datos = await generar_guion(

        historial,

        personajes_usados
    )

    if not datos:

        print(
            "❌ No se pudo generar "
            "un guion nuevo."
        )

        return

    personaje = datos[
        "personaje"
    ]

    titulo = datos[
        "titulo_youtube"
    ]

    descripcion = datos[
        "descripcion_youtube"
    ]

    escenas = datos[
        "escenas"
    ]

    print(
        "\n✅ GUION LISTO"
    )

    print(
        f"   Personaje: {personaje}"
    )

    print(
        f"   Título: {titulo}"
    )

    print(
        f"   Escenas: {len(escenas)}"
    )

    print(
        "\n   APERTURA:"
    )

    print(
        "   "
        + escenas[0]["texto"]
    )

    # ========================================================
    # PREPARAR
    # ========================================================

    clips = []

    hashes_usados = set()

    urls_usadas = set()

    # ========================================================
    # ESCENAS
    # ========================================================

    for i, escena in enumerate(
        escenas
    ):

        es_apertura = (
            i == 0
        )

        print(
            "\n----------------------------------------"
        )

        print(
            f"ESCENA {i + 1}/6"
        )

        print(
            "----------------------------------------"
        )

        texto = escena[
            "texto"
        ]

        ruta_audio = (
            f"cache/audio_{i}.mp3"
        )

        ruta_imagen = (
            f"cache/imagen_{i}.jpg"
        )

        # ====================================================
        # VOZ
        # ====================================================

        print(
            "🎙️ Generando voz..."
        )

        voz = edge_tts.Communicate(

            texto,

            "es-ES-AlvaroNeural",

            rate="+10%",

            pitch="+0Hz"
        )

        await voz.save(
            ruta_audio
        )

        # ====================================================
        # IMAGEN WEB
        # ====================================================

        encontrada = await buscar_imagen(

            personaje,

            escena,

            ruta_imagen,

            hashes_usados,

            urls_usadas,

            es_apertura
        )

        # ====================================================
        # IA SOLO COMO ÚLTIMO RECURSO
        # ========================================================

        if not encontrada:

            print(
                "\n   🧠 PLAN B: "
                "IMAGEN IA"
            )

            encontrada = (
                await generar_imagen_ia(

                    personaje,

                    escena,

                    ruta_imagen,

                    hashes_usados,

                    es_apertura
                )
            )

        # ====================================================
        # ABORTAR SI NO HAY IMAGEN
        # ====================================================

        if not encontrada:

            print(
                f"\n❌ No se consiguió "
                f"imagen para escena "
                f"{i + 1}."
            )

            print(
                "❌ NO SE PUBLICARÁ."
            )

            return

        # ====================================================
        # AUDIO
        # ====================================================

        audio = AudioFileClip(
            ruta_audio
        )

        duracion = (
            audio.duration
        )

        palabras = texto.split()

        # Apertura un poco más larga
        # para que se lea el personaje.
        if es_apertura:

            tamaño_chunk = 5

        else:

            tamaño_chunk = 4

        chunks = [

            " ".join(
                palabras[j:j + tamaño_chunk]
            )

            for j in range(
                0,
                len(palabras),
                tamaño_chunk
            )
        ]

        if not chunks:

            chunks = [
                texto
            ]

        total_palabras = max(
            len(palabras),
            1
        )

        elementos = [

            ImageClip(
                ruta_imagen
            ).with_duration(
                duracion
            )
        ]

        tiempo_actual = 0

        # ====================================================
        # SUBTÍTULOS
        # ====================================================

        for n, chunk in enumerate(
            chunks
        ):

            numero_palabras = len(
                chunk.split()
            )

            duracion_chunk = (

                duracion

                *

                (
                    numero_palabras
                    /
                    total_palabras
                )
            )

            ruta_subtitulo = (
                crear_subtitulo(

                    chunk,

                    f"{i}_{n}"
                )
            )

            subtitulo = (

                ImageClip(
                    ruta_subtitulo
                )

                .with_duration(
                    duracion_chunk
                )

                .with_start(
                    tiempo_actual
                )

                .with_position(
                    (
                        "center",
                        800
                    )
                )
            )

            elementos.append(
                subtitulo
            )

            tiempo_actual += (
                duracion_chunk
            )

        escena_video = (
            CompositeVideoClip(
                elementos
            )
            .with_audio(
                audio
            )
        )

        clips.append(
            escena_video
        )

    # ========================================================
    # COMPROBAR ESCENAS
    # ========================================================

    if len(clips) != 6:

        print(
            "❌ ERROR: "
            f"se generaron "
            f"{len(clips)} escenas."
        )

        return

    # ========================================================
    # ENSAMBLAR
    # ========================================================

    print(
        "\n🎬 ENSAMBLANDO VÍDEO..."
    )

    video = (
        concatenate_videoclips(

            clips,

            method="compose"
        )
    )

    # ========================================================
    # MÚSICA
    # ========================================================

    ruta_musica = (
        obtener_musica_libre()
    )

    if ruta_musica:

        try:

            musica = AudioFileClip(
                ruta_musica
            )

            # ------------------------------------------------
            # Si la canción es más larga:
            # recortamos.
            # ------------------------------------------------

            if (
                musica.duration
                >= video.duration
            ):

                musica = (
                    musica
                    .subclipped(
                        0,
                        video.duration
                    )
                )

            # ------------------------------------------------
            # Si es corta:
            # NO hacemos loop.
            #
            # Así no tenemos que modificar
            # la canción ni repetirla.
            # ------------------------------------------------

            musica = (
                musica
                .with_volume_scaled(
                    0.035
                )
            )

            if video.audio:

                video = (
                    video
                    .with_audio(

                        CompositeAudioClip(
                            [
                                video.audio,
                                musica
                            ]
                        )
                    )
                )

                print(
                    "   🎵 Música añadida "
                    "a volumen bajo."
                )

        except Exception as e:

            print(
                f"   [!] Error música: {e}"
            )

    else:

        print(
            "   🔇 Vídeo sin música."
        )

    # ========================================================
    # NOMBRE
    # ========================================================

    personaje_archivo = re.sub(
        r'[\\/*?:"<>|]',
        "",
        personaje
    )

    personaje_archivo = (
        personaje_archivo
        .replace(
            " ",
            "_"
        )
    )

    ruta_final = (

        "video/Secretos_"
        + personaje_archivo
        + "_"
        + str(
            random.randint(
                1000,
                9999
            )
        )
        + ".mp4"
    )

    # ========================================================
    # RENDER
    # ========================================================

    print(
        "\n🎬 RENDERIZANDO..."
    )

    video.write_videofile(

        ruta_final,

        fps=30,

        codec="libx264",

        audio_codec="aac",

        preset="medium",

        threads=2
    )

    # ========================================================
    # CERRAR
    # ========================================================

    try:

        video.close()

    except Exception:
        pass

    for clip in clips:

        try:

            clip.close()

        except Exception:
            pass

    # ========================================================
    # YOUTUBE
    # ========================================================

    publicado = (
        subir_a_youtube(

            ruta_final,

            titulo,

            descripcion
        )
    )

    # ========================================================
    # HISTORIAL
    # ========================================================

    if publicado:

        with open(
            ruta_historial,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(

                "\n"
                + personaje
                + " - "
                + titulo
                + "\n"
            )

        print(
            "✅ Historial actualizado."
        )

    else:

        print(
            "❌ No se actualiza "
            "el historial."
        )

    print(
        "\n========================================"
    )

    print(
        "✅ BOT TERMINADO"
    )

    print(
        "========================================"
    )


# ============================================================
# ARRANQUE
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )