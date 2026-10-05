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

from PIL import Image, ImageDraw, ImageFont, ImageFilter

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

# SIEMPRE:
# 1 apertura + 5 curiosidades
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


def limpiar_busqueda(texto):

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

        "comic",
        "comics",
        "comicbook",
        "book",
        "books",

        "art",
        "artwork",
        "illustration",
        "illustration",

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
        "villain",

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
# ============================================================

def obtener_musica_friki():

    busqueda = (
        "epic superhero soundtrack"
    )

    url = (
        "https://itunes.apple.com/search"
        f"?term={urllib.parse.quote(busqueda)}"
        "&media=music"
        "&entity=song"
        "&limit=30"
    )

    try:

        respuesta = requests.get(
            url,
            timeout=10,
            headers={
                "User-Agent":
                "Mozilla/5.0"
            }
        )

        datos = respuesta.json()

        resultados = datos.get(
            "results",
            []
        )

        random.shuffle(
            resultados
        )

        for resultado in resultados:

            if resultado.get(
                "previewUrl"
            ):

                return resultado[
                    "previewUrl"
                ]

    except Exception as e:

        print(
            f"   [!] Error música: {e}"
        )

    return None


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
                    "[!] Falta client_secrets.json"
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
            "🎉 ¡PUBLICADO!"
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
# IMAGEN
# ============================================================

def imagen_valida(
    ruta
):

    try:

        with Image.open(
            ruta
        ) as img:

            img.load()

            if img.width < 200:
                return False

            if img.height < 200:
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
# ADAPTAR IMAGEN A 9:16
#
# IMPORTANTE:
#
# NO hacemos un crop central agresivo.
#
# La imagen original se conserva completa.
# Detrás ponemos una versión ampliada y desenfocada
# de la misma imagen.
#
# Así evitamos:
#
# personaje cortado a la izquierda
# personaje cortado a la derecha
# enormes barras negras
# pérdida de la cara
# ============================================================

def adaptar_imagen_vertical(
    ruta
):

    try:

        original = Image.open(
            ruta
        ).convert(
            "RGB"
        )

        original.thumbnail(
            (700, 1180),
            Image.Resampling.LANCZOS
        )

        ancho_original, alto_original = (
            original.size
        )

        lienzo = Image.new(
            "RGB",
            (720, 1280)
        )

        # ====================================================
        # FONDO
        # ====================================================

        fondo = Image.open(
            ruta
        ).convert(
            "RGB"
        )

        fondo = fondo.resize(
            (720, 1280),
            Image.Resampling.LANCZOS
        )

        fondo = fondo.filter(
            ImageFilter.GaussianBlur(
                radius=18
            )
        )

        # Oscurecemos ligeramente el fondo.
        capa_oscura = Image.new(
            "RGBA",
            (720, 1280),
            (0, 0, 0, 80)
        )

        fondo = fondo.convert(
            "RGBA"
        )

        fondo.alpha_composite(
            capa_oscura
        )

        lienzo.paste(
            fondo.convert(
                "RGB"
            ),
            (0, 0)
        )

        # ====================================================
        # IMAGEN PRINCIPAL
        # ====================================================

        x = (
            720
            - ancho_original
        ) // 2

        y = (
            1280
            - alto_original
        ) // 2

        lienzo.paste(
            original,
            (x, y)
        )

        lienzo.save(
            ruta,
            "JPEG",
            quality=95
        )

        return True

    except Exception as e:

        print(
            f"   [!] Error adaptando imagen: {e}"
        )

        return False


# ============================================================
# FUENTES
# ============================================================

def fuentes_subtitulo():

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

        for ruta in fuentes_subtitulo():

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


# ============================================================
# SUBTÍTULOS
# ============================================================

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
# PUNTUAR RESULTADOS
#
# ANTES:
# demasiado estricto.
#
# AHORA:
# personaje + relación = suficiente.
# ============================================================

def puntuacion_imagen(
    resultado,
    personaje,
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
            "image"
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

        score += 55

    palabras_personaje = (
        palabras_importantes(
            personaje
        )
    )

    for palabra in palabras_personaje:

        if palabra in texto:

            score += 12

    # ========================================================
    # PALABRAS DE LA ESCENA
    # ========================================================

    palabras_escena = (
        palabras_importantes(
            consulta
        )
    )

    for palabra in palabras_escena:

        if palabra in texto:

            score += 4

    # ========================================================
    # APERTURA
    # ========================================================

    if es_apertura:

        buenas = [

            "portrait",
            "full body",
            "fullbody",
            "character",
            "official",
            "artwork",
            "illustration",
            "poster",
            "promotional",
            "standing",
            "iconic",
            "comic art"
        ]

        for palabra in buenas:

            if palabra in texto:

                score += 10

        malas = [

            "phone",
            "smartphone",
            "screenshot",
            "screen shot",
            "comic store",
            "comic shop",
            "shelf",
            "shelves",
            "holding comic"
        ]

        for palabra in malas:

            if palabra in texto:

                score -= 35

    # ========================================================
    # MALAS MUY EVIDENTES
    # ========================================================

    malas = [

        "advertisement",
        "advertising",
        "banner",
        "tracking",
        "doubleclick",
        "shopping",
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

            score -= 50

    # ========================================================
    # PELÍCULA
    # ========================================================

    habla_de_pelicula = any(

        palabra in consulta_norm

        for palabra in [
            "movie",
            "film",
            "actor",
            "actress",
            "live action"
        ]
    )

    if not habla_de_pelicula:

        for palabra in [
            "actor",
            "actress",
            "movie",
            "film",
            "live action"
        ]:

            if palabra in texto:

                score -= 8

    return score


# ============================================================
# CONSULTAS APERTURA
# ============================================================

def consultas_apertura(
    personaje
):

    personaje = limpiar_busqueda(
        personaje
    )

    return [

        f'"{personaje}" official portrait',

        f'"{personaje}" character portrait',

        f'"{personaje}" full body artwork',

        f'"{personaje}" standing character artwork',

        f'"{personaje}" official character art',

        f'"{personaje}" comic character artwork',

        f'"{personaje}" promotional character image',

        f'"{personaje}" iconic pose artwork',

        f'"{personaje}" full body comic art'
    ]


# ============================================================
# CONSULTAS CURIOSIDAD
# ============================================================

def consultas_curiosidad(
    personaje,
    escena
):

    personaje = limpiar_busqueda(
        personaje
    )

    busqueda = limpiar_busqueda(
        escena.get(
            "busqueda_internet",
            ""
        )
    )

    prompt = limpiar_busqueda(
        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    texto = limpiar_busqueda(
        escena.get(
            "texto",
            ""
        )
    )

    consultas = []

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda}'
        )

        consultas.append(
            f'"{personaje}" {busqueda} artwork'
        )

        consultas.append(
            f'"{personaje}" {busqueda} illustration'
        )

        consultas.append(
            f'"{personaje}" {busqueda} comic art'
        )

    if prompt:

        consultas.append(
            f'"{personaje}" {prompt}'
        )

    palabras = palabras_importantes(
        texto
    )

    if palabras:

        consultas.append(
            f'"{personaje}" '
            + " ".join(
                palabras[:6]
            )
            + " artwork"
        )

    # Último recurso.
    consultas.append(
        f'"{personaje}" character artwork'
    )

    resultado = []

    vistas = set()

    for consulta in consultas:

        consulta = consulta.strip()

        clave = normalizar_texto(
            consulta
        )

        if (
            consulta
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

    if es_apertura:

        consultas = consultas_apertura(
            personaje
        )

    else:

        consultas = consultas_curiosidad(
            personaje,
            escena
        )

    print(
        "\n   🔎 BUSCANDO IMAGEN"
    )

    candidatos = []

    # ========================================================
    # BUSCAR
    # ========================================================

    for numero, consulta in enumerate(
        consultas,
        start=1
    ):

        try:

            await asyncio.sleep(
                0.8
            )

            buscador = DDGS()

            try:

                resultados = list(
                    buscador.images(

                        consulta,

                        region="us-en",

                        safesearch="off",

                        max_results=35,

                        backend="bing"
                    )
                )

            except TypeError:

                resultados = list(
                    buscador.images(

                        consulta,

                        max_results=35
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

    candidatos.sort(
        key=lambda item: item[0],
        reverse=True
    )

    print(
        f"   [+] Candidatos: "
        f"{len(candidatos)}"
    )

    # ========================================================
    # UMBRAL MUCHO MÁS RAZONABLE
    # ========================================================

    if es_apertura:

        minimo = 45

    else:

        minimo = 12

    probados = 0

    # ========================================================
    # DESCARGAR
    # ========================================================

    for score, resultado, consulta in candidatos:

        if probados >= 80:

            break

        if score < minimo:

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
                f"   [>] Probando "
                f"score={score}: "
                f"{str(resultado.get('title', ''))[:90]}"
            )

            respuesta = requests.get(

                url,

                headers={

                    "User-Agent":
                    "Mozilla/5.0",

                    "Accept":
                    "image/*,*/*;q=0.8",

                    "Referer":
                    "https://www.bing.com/"
                },

                timeout=10,

                allow_redirects=True
            )

            if respuesta.status_code != 200:

                continue

            if len(
                respuesta.content
            ) < 6000:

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
            # NO HACEMOS YA EL FILTRO VISUAL AGRESIVO.
            #
            # Solo comprobamos que sea una imagen válida.
            # =================================================

            if not adaptar_imagen_vertical(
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
                    "      [-] Repetida."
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
                f"      Título: "
                f"{resultado.get('title', '')}"
            )

            return True

        except Exception as e:

            print(
                f"      [-] Error imagen: {e}"
            )

            continue

    print(
        "   ❌ No se encontró imagen web."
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

    prompt = limpiar_busqueda(
        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    if es_apertura:

        prompt_final = (

            f"Vertical 9:16 professional "
            f"superhero character artwork of "
            f"{personaje}. "

            f"{prompt}. "

            f"{personaje} must be the clear main subject. "

            "Centered composition. "

            "Large character. "

            "Face and costume clearly visible. "

            "Three-quarter or full body. "

            "No huge empty black area. "

            "No character cut off at the edge. "

            "No screenshot. "

            "No smartphone photo. "

            "No comic book being photographed. "

            "No comic store. "

            "No random people. "
        )

    else:

        prompt_final = (

            f"Vertical 9:16 superhero artwork. "

            f"The main character is {personaje}. "

            f"{prompt}. "

            "Clearly show the exact subject "
            "being discussed. "

            "Relevant character action or object. "

            "No unrelated scene. "

            "No generic landscape. "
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
                f"   [IA] Intento {intento + 1}/2"
            )

            respuesta = requests.get(
                url,
                headers={
                    "User-Agent":
                    "Mozilla/5.0"
                },
                timeout=40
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

            if not adaptar_imagen_vertical(
                ruta_destino
            ):

                continue

            hash_actual = hash_imagen(
                ruta_destino
            )

            if (
                hash_actual
                and hash_actual
                not in hashes_usados
            ):

                hashes_usados.add(
                    hash_actual
                )

                print(
                    "   ✅ IMAGEN IA ACEPTADA"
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
            f"   [!] Escenas incorrectas: "
            f"{len(escenas)}"
        )

        return False

    personaje_norm = (
        normalizar_texto(
            personaje
        )
    )

    # ========================================================
    # TODAS LAS ESCENAS
    # ========================================================

    for i, escena in enumerate(
        escenas
    ):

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

        busqueda_norm = (
            normalizar_texto(
                escena[
                    "busqueda_internet"
                ]
            )
        )

        if personaje_norm not in busqueda_norm:

            print(
                f"   [!] La búsqueda "
                f"de escena {i + 1} "
                "no menciona al personaje."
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
            "   [!] El personaje no "
            "aparece al principio "
            "de la apertura."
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
        historial[-20000:]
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

NO repitas ninguno.

HISTORIAL:

{historial_limitado}

====================================================
ESTRUCTURA OBLIGATORIA
====================================================

EXACTAMENTE 6 ESCENAS:

ESCENA 1:
APERTURA.

ESCENAS 2-6:
5 CURIOSIDADES.

Nunca 7 curiosidades.

Nunca 7 escenas.

====================================================
APERTURA
====================================================

El espectador debe saber inmediatamente
de quién habla el vídeo.

El nombre del personaje debe aparecer
en las primeras palabras.

Ejemplos:

"Batman tiene..."

"¿Sabías que Batman...?"

"5 cosas sobre Batman..."

"Black Panther esconde..."

"Thor tiene..."

No empieces con una frase genérica
y reveles el personaje más tarde.

No uses siempre el mismo comienzo.

====================================================
PRIMERA IMAGEN
====================================================

La primera imagen es SOLO para presentar
al personaje.

La búsqueda debe pedir:

- portrait
- full body
- character art
- official art
- promotional art
- iconic pose

El personaje debe verse claramente.

====================================================
CURIOSIDADES
====================================================

Exactamente 5.

Deben ser sorprendentes y diferentes.

====================================================
IMÁGENES
====================================================

Cada imagen debe representar
la curiosidad concreta.

NO hagas búsquedas genéricas.

Si hablas de:

un poder -> muestra el poder.

un traje -> muestra el traje.

un arma -> muestra el arma.

una transformación -> muestra la transformación.

una primera aparición -> muestra esa versión,
portada o escena relacionada.

un enemigo -> muestra al personaje y ese enemigo.

No hace falta que todas sean cómics.

Pueden ser:

- cómic
- ilustración
- artwork
- arte oficial
- promocional
- concepto
- imagen del personaje

====================================================
JSON
====================================================

Devuelve SOLO:

{{
  "personaje": "...",

  "titulo_youtube":
  "5 curiosidades ocultas de ...",

  "descripcion_youtube":
  "...",

  "resumen_curiosidades":
  "...",

  "escenas": [

    {{
      "tipo": "apertura",
      "texto": "...",
      "busqueda_internet":
      "Exact character name + clear portrait",
      "prompt_emergencia":
      "Exact character name + centered character portrait"
    }},

    {{
      "tipo": "curiosidad",
      "texto": "...",
      "busqueda_internet":
      "Exact character name + exact visual subject",
      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",
      "texto": "...",
      "busqueda_internet":
      "Exact character name + exact visual subject",
      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",
      "texto": "...",
      "busqueda_internet":
      "Exact character name + exact visual subject",
      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",
      "texto": "...",
      "busqueda_internet":
      "Exact character name + exact visual subject",
      "prompt_emergencia":
      "Exact character name + exact visual subject"
    }},

    {{
      "tipo": "curiosidad",
      "texto": "...",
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

            repetido = False

            for usado in personajes_usados:

                if (
                    normalizar_texto(
                        usado
                    )
                    == personaje_norm
                ):

                    repetido = True

                    break

            if repetido:

                print(
                    f"   ❌ Repetido: "
                    f"{personaje}"
                )

                await asyncio.sleep(
                    1
                )

                continue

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
        "   Apertura:"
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

        apertura = (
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
            "🎙️ Grabando voz..."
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

            es_apertura=apertura
        )

        # ====================================================
        # PLAN B
        # ====================================================

        if not encontrada:

            print(
                "   🧠 PLAN B: IA..."
            )

            encontrada = (
                await generar_imagen_ia(

                    personaje,

                    escena,

                    ruta_imagen,

                    hashes_usados,

                    es_apertura=apertura
                )
            )

        # ====================================================
        # SI NO HAY NADA
        # ====================================================

        if not encontrada:

            print(
                f"\n❌ No hay imagen "
                f"para escena {i + 1}."
            )

            print(
                "❌ NO SE PUBLICA."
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

        if apertura:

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

        tiempo = 0

        for n, chunk in enumerate(
            chunks
        ):

            palabras_chunk = len(
                chunk.split()
            )

            duracion_chunk = (

                duracion
                *
                (
                    palabras_chunk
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
                    tiempo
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

            tiempo += (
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
    # COMPROBAR
    # ========================================================

    if len(clips) != 6:

        print(
            "❌ No se generaron "
            "las 6 escenas."
        )

        return

    # ========================================================
    # ENSAMBLAR
    # ========================================================

    print(
        "\n🎬 ENSAMBLANDO..."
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

    musica = (
        obtener_musica_friki()
    )

    if musica:

        try:

            ruta_musica = (
                "cache/musica.mp3"
            )

            respuesta = requests.get(
                musica,
                timeout=20,
                headers={
                    "User-Agent":
                    "Mozilla/5.0"
                }
            )

            if respuesta.status_code == 200:

                with open(
                    ruta_musica,
                    "wb"
                ) as f:

                    f.write(
                        respuesta.content
                    )

                pista = AudioFileClip(
                    ruta_musica
                )

                if (
                    pista.duration
                    >= video.duration
                ):

                    pista = (
                        pista
                        .with_duration(
                            video.duration
                        )
                        .with_volume_scaled(
                            0.04
                        )
                    )

                    if video.audio:

                        video = (
                            video
                            .with_audio(

                                CompositeAudioClip(
                                    [
                                        video.audio,
                                        pista
                                    ]
                                )
                            )
                        )

        except Exception as e:

            print(
                f"   [!] Música no añadida: {e}"
            )

    # ========================================================
    # ARCHIVO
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

    try:

        video.close()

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
            "❌ No se actualiza historial."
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