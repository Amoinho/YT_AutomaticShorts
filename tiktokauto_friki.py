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

from PIL import Image, ImageDraw, ImageFont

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

# PEGA AQUÍ TU API KEY ACTUAL DE GROQ
GROQ_API_KEY = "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"

client = Groq(
    api_key=GROQ_API_KEY
)

MODELO_ELEGIDO = "openai/gpt-oss-120b"

# Máximo de curiosidades:
# 5 curiosidades + 1 apertura = 6 escenas
MAX_CURIOSIDADES = 5
TOTAL_ESCENAS = MAX_CURIOSIDADES + 1


# ============================================================
# CARPETAS
# ============================================================

os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)


# ============================================================
# UTILIDADES
# ============================================================

def limpiar_texto_busqueda(texto):

    if not texto:
        return ""

    texto = str(texto)

    texto = re.sub(
        r"[^a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ '\-]",
        " ",
        texto
    )

    texto = re.sub(
        r"\s+",
        " ",
        texto
    ).strip()

    return texto


def normalizar_para_comparar(texto):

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
        r"[^a-z0-9 ]",
        " ",
        texto
    )

    texto = re.sub(
        r"\s+",
        " ",
        texto
    ).strip()

    return texto


def palabras_importantes(texto):

    texto = normalizar_para_comparar(texto)

    palabras = texto.split()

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
        "image",
        "images",
        "picture",
        "pictures",
        "character",
        "characters",
        "official",
        "hd",
        "4k",
        "wallpaper",
        "wallpapers",
        "background",
        "backgrounds",
        "portrait",
        "jpg",
        "jpeg",
        "png",
        "marvel",
        "dc",
        "superhero",
        "superheroes",
        "villain",
        "hero"
    }

    return [
        p
        for p in palabras
        if len(p) >= 3
        and p not in ignorar
    ]


# ============================================================
# HISTORIAL
# ============================================================

def cargar_historial():

    ruta_historial = (
        "historial/historial_friki.txt"
    )

    if not os.path.exists(
        ruta_historial
    ):
        return ""

    try:

        with open(
            ruta_historial,
            "r",
            encoding="utf-8"
        ) as f:

            return f.read()

    except Exception as e:

        print(
            f"[!] No se pudo leer el historial: {e}"
        )

        return ""


def extraer_personajes_historial(
    historial
):

    encontrados = []

    if not historial:
        return encontrados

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
                encontrados.append(
                    personaje
                )

    return encontrados


# ============================================================
# MÚSICA
# ============================================================

def obtener_musica_friki():

    busqueda = "epic superhero soundtrack"

    url_api = (
        "https://itunes.apple.com/search"
        f"?term={urllib.parse.quote(busqueda)}"
        "&media=music"
        "&entity=song"
        "&limit=30"
    )

    try:

        r = requests.get(
            url_api,
            timeout=10,
            headers={
                "User-Agent": "Mozilla/5.0"
            }
        )

        datos = r.json()

        if datos.get(
            "resultCount",
            0
        ) > 0:

            resultados = datos[
                "results"
            ]

            random.shuffle(
                resultados
            )

            for pista in resultados:

                if "previewUrl" in pista:

                    return pista[
                        "previewUrl"
                    ]

    except Exception as e:

        print(
            f"   [!] No se pudo obtener música: {e}"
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

        import googleapiclient.discovery
        from googleapiclient.http import MediaFileUpload
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        import pickle

    except ImportError:

        print(
            "[!] Faltan librerías de YouTube."
        )

        return False

    print(
        "   [+] Conectando con la API de YouTube..."
    )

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
        ) as token:

            credentials = pickle.load(
                token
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
                    "[!] ERROR: Falta client_secrets.json"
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
        ) as token:

            pickle.dump(
                credentials,
                token
            )

    youtube = (
        googleapiclient.discovery.build(
            "youtube",
            "v3",
            credentials=credentials
        )
    )

    print(
        "   [+] Subiendo vídeo a YouTube Shorts..."
    )

    try:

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

                    "privacyStatus": "public",

                    "selfDeclaredMadeForKids": False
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
            "🎉 ¡VÍDEO PUBLICADO EN YOUTUBE SHORTS!"
        )

        print(
            "https://youtube.com/shorts/"
            + response["id"]
        )

        return True

    except Exception as e:

        print(
            f"   [!] Error de la API de YouTube: {e}"
        )

        return False


# ============================================================
# IMAGEN VERTICAL
# ============================================================

def adaptar_imagen_vertical(
    ruta_imagen
):

    try:

        img = Image.open(
            ruta_imagen
        )

        img.load()

        if img.mode != "RGB":

            img = img.convert(
                "RGB"
            )

        target_ratio = 720 / 1280

        w, h = img.size

        if w <= 0 or h <= 0:
            return False

        img_ratio = w / h

        if img_ratio > target_ratio:

            new_w = int(
                target_ratio * h
            )

            offset = (
                w - new_w
            ) // 2

            img = img.crop(
                (
                    offset,
                    0,
                    offset + new_w,
                    h
                )
            )

        else:

            new_h = int(
                w / target_ratio
            )

            offset = (
                h - new_h
            ) // 2

            img = img.crop(
                (
                    0,
                    offset,
                    w,
                    offset + new_h
                )
            )

        img = img.resize(
            (720, 1280),
            Image.Resampling.LANCZOS
        )

        img.save(
            ruta_imagen,
            "JPEG",
            quality=95
        )

        return True

    except Exception:

        return False


# ============================================================
# VALIDAR IMAGEN
# ============================================================

def imagen_valida(
    ruta_imagen
):

    try:

        with Image.open(
            ruta_imagen
        ) as img:

            img.verify()

        return True

    except Exception:

        return False


# ============================================================
# HASH DE IMAGEN
# ============================================================

def hash_imagen(
    ruta_imagen
):

    try:

        img = Image.open(
            ruta_imagen
        ).convert("RGB")

        img = img.resize(
            (64, 64)
        )

        return hashlib.sha256(
            img.tobytes()
        ).hexdigest()

    except Exception:

        return None


# ============================================================
# FUENTES
# ============================================================

def obtener_fuentes_subtitulo():

    return [

        "impact.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",

        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",

        "C:/Windows/Fonts/impact.ttf",

        "C:/Windows/Fonts/arialbd.ttf"
    ]


def cargar_fuente_subtitulo(
    texto,
    max_width=660
):

    draw = ImageDraw.Draw(
        Image.new(
            "RGB",
            (720, 200)
        )
    )

    for size in range(
        76,
        42,
        -2
    ):

        for fuente in obtener_fuentes_subtitulo():

            try:

                font = ImageFont.truetype(
                    fuente,
                    size
                )

                bbox = draw.textbbox(
                    (0, 0),
                    texto,
                    font=font
                )

                width = (
                    bbox[2] - bbox[0]
                )

                if width <= max_width:

                    return font

            except Exception:

                continue

    return ImageFont.load_default()


# ============================================================
# SUBTÍTULOS
# ============================================================

def crear_imagen_subtitulo(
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

    texto_fuente = (
        max(
            lineas,
            key=len
        )
        if lineas
        else texto
    )

    font = cargar_fuente_subtitulo(
        texto_fuente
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
            bbox[3] - bbox[1]
        )

    alto_total = (
        sum(alturas)
        + max(
            0,
            len(lineas) - 1
        ) * 12
    )

    y = max(
        0,
        (400 - alto_total) // 2
    )

    for linea in lineas:

        bbox = draw.textbbox(
            (0, 0),
            linea,
            font=font,
            stroke_width=4
        )

        w = (
            bbox[2] - bbox[0]
        )

        h = (
            bbox[3] - bbox[1]
        )

        x = (
            720 - w
        ) / 2

        draw.text(
            (x, y),
            linea,
            font=font,
            fill="#FFEA00",
            stroke_width=4,
            stroke_fill="black"
        )

        y += h + 12

    ruta_sub = (
        f"cache/subtitulo_{indice}.png"
    )

    img.save(
        ruta_sub
    )

    return ruta_sub


# ============================================================
# RELEVANCIA DE IMAGEN
# ============================================================

def puntuacion_imagen(
    resultado,
    personaje,
    consulta,
    es_apertura=False
):

    texto_resultado = " ".join(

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

    texto_resultado = normalizar_para_comparar(
        texto_resultado
    )

    personaje_norm = normalizar_para_comparar(
        personaje
    )

    consulta_norm = normalizar_para_comparar(
        consulta
    )

    palabras_personaje = (
        palabras_importantes(
            personaje
        )
    )

    palabras_consulta = (
        palabras_importantes(
            consulta
        )
    )

    score = 0

    # --------------------------------------------------------
    # PERSONAJE
    # --------------------------------------------------------

    if personaje_norm:

        if personaje_norm in texto_resultado:

            score += 60

    for palabra in palabras_personaje:

        if palabra in texto_resultado:

            score += 15

    # --------------------------------------------------------
    # ELEMENTOS CONCRETOS DE LA ESCENA
    # --------------------------------------------------------

    for palabra in palabras_consulta:

        if palabra in texto_resultado:

            score += 5

    # --------------------------------------------------------
    # IMÁGENES ESPECIALES PARA LA APERTURA
    # --------------------------------------------------------

    if es_apertura:

        palabras_apertura = [

            "portrait",
            "full body",
            "fullbody",
            "character",
            "official",
            "artwork",
            "illustration",
            "promo",
            "promotional",
            "hero",
            "villain",
            "comic art"
        ]

        for palabra in palabras_apertura:

            if palabra in texto_resultado:

                score += 15

        # La apertura no debe acabar siendo
        # una foto de una persona con un cómic
        # ni una foto de una portada física.

        malas_apertura = [

            "person holding comic",
            "holding comic",
            "comic book store",
            "comic store",
            "comic shop",
            "comic book cover photo",
            "phone photo",
            "smartphone",
            "shelf",
            "shelves",
            "collection"
        ]

        for palabra in malas_apertura:

            if palabra in texto_resultado:

                score -= 100

    # --------------------------------------------------------
    # PENALIZACIONES GENERALES
    # --------------------------------------------------------

    palabras_malas = [

        "sharks",
        "hockey",
        "schedule",
        "calendar",
        "sports",
        "football",
        "soccer",
        "basketball",
        "baseball",
        "restaurant",
        "hotel",
        "travel",
        "vacation",
        "stock",
        "stocks",
        "finance",
        "news",
        "weather",
        "advertisement",
        "advertising",
        "banner",
        "tracking",
        "shopping",
        "store"
    ]

    for palabra in palabras_malas:

        if palabra in texto_resultado:

            score -= 100

    # --------------------------------------------------------
    # RESULTADOS GENERALES / IRRELEVANTES
    # --------------------------------------------------------

    genericos = [

        "nature",
        "forest",
        "landscape",
        "mountain",
        "ocean",
        "sea",
        "lake",
        "swamp",
        "abstract"
    ]

    for palabra in genericos:

        if palabra in texto_resultado:

            score -= 12

    # --------------------------------------------------------
    # PELÍCULAS: penalizar SOLO si no se habla de una película
    # --------------------------------------------------------

    if not any(
        palabra in consulta_norm
        for palabra in [
            "movie",
            "film",
            "actor",
            "cinematic",
            "live action"
        ]
    ):

        palabras_pelicula = [

            "movie",
            "film",
            "actor",
            "actress",
            "live action",
            "cinematic"
        ]

        for palabra in palabras_pelicula:

            if palabra in texto_resultado:

                score -= 18

    return score


# ============================================================
# CONSULTAS PARA APERTURA
# ============================================================

def crear_consultas_apertura(
    personaje
):

    personaje = limpiar_texto_busqueda(
        personaje
    )

    consultas = [

        f'"{personaje}" official character portrait',

        f'"{personaje}" full body character artwork',

        f'"{personaje}" official promotional art',

        f'"{personaje}" comic character portrait',

        f'"{personaje}" superhero villain artwork',

        f'"{personaje}" iconic character image'
    ]

    resultado = []

    vistas = set()

    for consulta in consultas:

        consulta = consulta.strip()

        clave = normalizar_para_comparar(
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
# CONSULTAS PARA CURIOSIDADES
# ============================================================

def crear_consultas_imagen(
    personaje,
    escena
):

    busqueda_original = (
        escena.get(
            "busqueda_internet",
            ""
        )
    )

    prompt_emergencia = (
        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    texto = (
        escena.get(
            "texto",
            ""
        )
    )

    personaje = limpiar_texto_busqueda(
        personaje
    )

    busqueda_original = limpiar_texto_busqueda(
        busqueda_original
    )

    prompt_emergencia = limpiar_texto_busqueda(
        prompt_emergencia
    )

    texto = limpiar_texto_busqueda(
        texto
    )

    consultas = []

    # 1. Búsqueda exacta
    if busqueda_original:

        consultas.append(
            f'"{personaje}" {busqueda_original}'
        )

    # 2. Variante artwork
    if busqueda_original:

        consultas.append(
            f'"{personaje}" {busqueda_original} artwork'
        )

    # 3. Variante ilustración
    if busqueda_original:

        consultas.append(
            f'"{personaje}" {busqueda_original} illustration'
        )

    # 4. Variante cómic
    if busqueda_original:

        consultas.append(
            f'"{personaje}" {busqueda_original} comic art'
        )

    # 5. Prompt de emergencia
    if prompt_emergencia:

        consultas.append(
            f'"{personaje}" {prompt_emergencia}'
        )

    # 6. Algunas palabras del texto
    palabras = palabras_importantes(
        texto
    )

    palabras = palabras[:7]

    if palabras:

        consultas.append(
            f'"{personaje}" '
            + " ".join(
                palabras
            )
            + " artwork"
        )

    # 7. Último recurso
    consultas.append(
        f'"{personaje}" character artwork'
    )

    resultado = []

    vistas = set()

    for consulta in consultas:

        consulta = consulta.strip()

        clave = normalizar_para_comparar(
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

async def buscar_imagen_relevante(
    personaje,
    escena,
    archivo_imagen,
    hashes_usados,
    urls_usadas,
    es_apertura=False
):

    if es_apertura:

        consultas = crear_consultas_apertura(
            personaje
        )

    else:

        consultas = crear_consultas_imagen(
            personaje,
            escena
        )

    print(
        "\n   🔎 Consultas de imágenes:"
    )

    for consulta in consultas:

        print(
            f"      - {consulta}"
        )

    candidatos = []

    # ========================================================
    # BÚSQUEDAS
    # ========================================================

    for numero_consulta, consulta in enumerate(
        consultas
    ):

        try:

            await asyncio.sleep(
                1.2
            )

            buscador = DDGS()

            try:

                resultados = list(
                    buscador.images(

                        consulta,

                        region="us-en",

                        safesearch="off",

                        max_results=35,

                        page=1,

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
                f"   [+] Búsqueda "
                f"{numero_consulta + 1}: "
                f"{len(resultados)} resultados"
            )

            for resultado in resultados:

                url_foto = (
                    resultado.get(
                        "image"
                    )
                )

                if not url_foto:
                    continue

                if (
                    url_foto
                    in urls_usadas
                ):
                    continue

                score = puntuacion_imagen(

                    resultado,

                    personaje,

                    consulta,

                    es_apertura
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
                f"   [!] Error en búsqueda: {e}"
            )

            continue

    candidatos.sort(
        key=lambda x: x[0],
        reverse=True
    )

    print(
        f"   [+] Candidatos totales: "
        f"{len(candidatos)}"
    )

    # ========================================================
    # UMBRAL
    # ========================================================

    minimo_score = (
        28
        if es_apertura
        else 18
    )

    probados = 0

    # ========================================================
    # PROBAR MEJORES RESULTADOS
    # ========================================================

    for score, resultado, consulta in candidatos:

        if probados >= 50:
            break

        probados += 1

        url_foto = resultado.get(
            "image"
        )

        if not url_foto:
            continue

        if score < minimo_score:
            continue

        texto_url = url_foto.lower()

        if any(
            palabra in texto_url
            for palabra in [
                "advert",
                "banner",
                "tracking",
                "doubleclick",
                "analytics"
            ]
        ):
            continue

        try:

            print(
                f"   [>] Probando imagen "
                f"(score {score}): "
                f"{resultado.get('title', '')[:100]}"
            )

            r = requests.get(

                url_foto,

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
                    (
                        "image/avif,image/webp,"
                        "image/apng,image/svg+xml,"
                        "image/*,*/*;q=0.8"
                    ),

                    "Referer":
                    "https://www.bing.com/"
                },

                timeout=10,

                allow_redirects=True
            )

            if r.status_code != 200:
                continue

            if len(r.content) < 8000:
                continue

            with open(
                archivo_imagen,
                "wb"
            ) as f:

                f.write(
                    r.content
                )

            if not imagen_valida(
                archivo_imagen
            ):
                continue

            if not adaptar_imagen_vertical(
                archivo_imagen
            ):
                continue

            hash_actual = hash_imagen(
                archivo_imagen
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
                url_foto
            )

            print(
                "   ✅ IMAGEN ACEPTADA"
            )

            print(
                f"      Score: {score}"
            )

            print(
                "      Título: "
                + str(
                    resultado.get(
                        "title",
                        ""
                    )
                )
            )

            print(
                f"      Consulta: {consulta}"
            )

            return True

        except Exception as e:

            print(
                f"      [-] No se pudo usar: {e}"
            )

            continue

    print(
        "   ❌ No se encontró una imagen "
        "suficientemente relevante."
    )

    return False


# ============================================================
# IMAGEN IA
# ============================================================

async def generar_imagen_ia(
    personaje,
    escena,
    archivo_imagen,
    hashes_usados,
    es_apertura=False
):

    prompt_emergencia = (
        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    if es_apertura:

        prompt_final = (

            f"Create a clear character portrait of "
            f"{personaje}. "

            f"{prompt_emergencia}. "

            f"The main subject MUST clearly and "
            f"immediately be {personaje}. "

            "Make the character large and clearly visible. "

            "Full body or strong character portrait. "

            "Recognizable face, costume and silhouette. "

            "No generic background. "

            "No landscape. "

            "No random people. "

            "No person holding a comic book. "

            "No photograph of a physical comic book. "

            "No store. "

            "No phone photographing a comic. "

            "No text labels. "

            "Vertical 9:16 composition. "

            "High quality superhero artwork."
        )

    else:

        prompt_final = (

            f"{prompt_emergencia}. "

            f"The main subject MUST clearly be "
            f"{personaje}. "

            "Show the exact character, action, "
            "object or situation being discussed. "

            "Do not create a generic portrait "
            "unless the scene is actually about the character. "

            "Do not create a generic landscape. "

            "Do not create an empty environment. "

            "Do not create sports imagery. "

            "Do not create calendars. "

            "Do not create random people. "

            "Do not create a photograph of a physical comic book. "

            "Do not create a person holding a comic book. "

            "Do not create a phone taking a picture of a comic. "

            "Prefer recognizable superhero artwork. "

            "Vertical 9:16 composition. "

            "Highly detailed comic or official-style artwork."
        )

    url_img = (

        "https://image.pollinations.ai/prompt/"

        f"{urllib.parse.quote(prompt_final)}"

        "?width=720"

        "&height=1280"

        "&nologo=true"

        "&model=flux"
    )

    for intento_img in range(3):

        try:

            print(
                f"   [IA] Intento "
                f"{intento_img + 1}/3"
            )

            r = requests.get(

                url_img,

                headers={
                    "User-Agent":
                    "Mozilla/5.0"
                },

                timeout=45
            )

            if r.status_code != 200:

                await asyncio.sleep(2)

                continue

            with open(
                archivo_imagen,
                "wb"
            ) as f:

                f.write(
                    r.content
                )

            if not imagen_valida(
                archivo_imagen
            ):
                continue

            adaptar_imagen_vertical(
                archivo_imagen
            )

            hash_actual = hash_imagen(
                archivo_imagen
            )

            if not hash_actual:
                continue

            if hash_actual in hashes_usados:

                print(
                    "   [IA] Imagen repetida."
                )

                continue

            hashes_usados.add(
                hash_actual
            )

            print(
                "   [+] Imagen IA válida."
            )

            return True

        except Exception as e:

            print(
                f"   [!] Error imagen IA: {e}"
            )

            await asyncio.sleep(2)

    return False


# ============================================================
# EXTRAER JSON
# ============================================================

def extraer_json(
    texto
):

    if not texto:
        return None

    try:

        return json.loads(
            texto.strip()
        )

    except Exception:
        pass

    texto_limpio = (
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
            texto_limpio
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

    if not personaje:
        return False

    escenas = datos.get(
        "escenas"
    )

    if not isinstance(
        escenas,
        list
    ):
        return False

    # EXACTAMENTE 6 ESCENAS:
    # 1 apertura
    # 5 curiosidades
    if len(escenas) != TOTAL_ESCENAS:

        print(
            f"   [!] La IA generó "
            f"{len(escenas)} escenas. "
            f"Se necesitan exactamente "
            f"{TOTAL_ESCENAS}."
        )

        return False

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

        if i == 0:

            # La primera escena debe mencionar
            # al personaje explícitamente.

            texto_apertura = (
                normalizar_para_comparar(
                    escena["texto"]
                )
            )

            personaje_norm = (
                normalizar_para_comparar(
                    personaje
                )
            )

            palabras_personaje = (
                personaje_norm.split()
            )

            if not all(
                palabra in texto_apertura
                for palabra
                in palabras_personaje
            ):

                print(
                    "   [!] La apertura "
                    "no menciona claramente "
                    "el personaje."
                )

                return False

    return True


# ============================================================
# GENERACIÓN DE GUION CON GROQ
# ============================================================

def generar_guion(
    historial,
    personajes_usados
):

    historial_limitado = (
        historial[-20000:]
        if historial
        else "Ninguno todavía."
    )

    personajes_texto = ", ".join(
        personajes_usados[-30:]
    )

    if not personajes_texto:

        personajes_texto = "Ninguno todavía."

    prompt = f"""

Eres un experto absoluto en Marvel, DC,
superhéroes, villanos, cómics y cultura geek.

Crea un vídeo vertical para YouTube Shorts.

El vídeo debe centrarse en UN SOLO personaje.

PERSONAJES YA UTILIZADOS:

{personajes_texto}

HISTORIAL:

{historial_limitado}

No repitas personajes recientes.
No repitas curiosidades ya utilizadas.
Busca un personaje diferente y curiosidades diferentes.

============================================================
ESTRUCTURA OBLIGATORIA
============================================================

El vídeo tendrá EXACTAMENTE 6 escenas.

ESCENA 1:
APERTURA.

ESCENAS 2, 3, 4, 5 y 6:
5 curiosidades.

Por tanto:

1 apertura + 5 curiosidades = 6 escenas.

NO generes 7 curiosidades.

NO generes 7 escenas.

NO generes 8 escenas.

NO generes más de 5 curiosidades.

============================================================
ESCENA 1 — APERTURA
============================================================

La primera frase debe dejar clarísimo
DE QUIÉN VA EL VÍDEO.

El personaje tiene que aparecer
explícitamente en la primera frase.

Puedes variar entre estilos como:

"¿Sabías que Batman...?"

"5 cosas sobre Batman que quizá no sabías."

"Esto es lo que no te contaron sobre Batman."

"Hay cosas de Batman que casi nadie conoce."

"Si creías conocer a Batman, espera a ver esto."

"No vas a creer estas curiosidades sobre Batman."

NO uses siempre la misma estructura.

No empieces siempre con "¿Sabías que?".

No empieces con "Hola".

No empieces con "Hoy vamos a hablar de".

La apertura debe ser muy corta,
directa y con gancho.

IMPORTANTE:

La imagen de la ESCENA 1 debe ser
CLARAMENTE el personaje.

Debe verse perfectamente quién es.

Preferimos:

- retrato claro
- cuerpo entero
- arte oficial
- ilustración
- arte de cómic
- imagen promocional
- pose icónica

NO queremos como primera imagen:

- una portada fotografiada con móvil
- una persona sujetando un cómic
- una estantería de cómics
- una tienda
- una foto del cómic físico
- una imagen donde el personaje apenas se vea

============================================================
CURIOSIDADES
============================================================

Genera exactamente 5 curiosidades.

Deben ser:

- sorprendentes
- interesantes
- concretas
- fáciles de entender
- apropiadas para YouTube Shorts
- diferentes entre sí

No repitas la misma idea con otras palabras.

Cada curiosidad debe explicar algo concreto.

============================================================
IMÁGENES
============================================================

Las imágenes son MUY IMPORTANTES.

Cada imagen debe estar relacionada
con lo que se cuenta exactamente
en ESA escena.

NO hagas búsquedas genéricas.

NO pongas:

"superhero wallpaper"

"comic art"

"marvel character"

"dc superhero"

La búsqueda debe incluir:

1. el nombre exacto del personaje
2. el elemento concreto de la curiosidad

Ejemplo:

"Batman Zur En Arrh alternate personality comic"

"Thor Odinforce transformation artwork"

"Spider-Man black suit symbiote comic"

"Wolverine adamantium skeleton x ray comic"

"Deadpool healing factor comic"

NO fuerces que todas las imágenes sean cómics.

Pueden ser:

- arte oficial
- ilustraciones
- cómics
- promociones
- imágenes del personaje
- arte conceptual
- versiones del personaje

Lo importante es que SE VEA LO QUE SE ESTÁ CONTANDO.

Si se habla de una transformación,
busca la transformación.

Si se habla de un objeto,
busca ese objeto.

Si se habla de una batalla,
busca esa batalla.

Si se habla de una versión alternativa,
busca esa versión.

Si se habla de un poder,
busca una representación del poder.

Si se habla de una debilidad,
busca algo visual relacionado con esa debilidad.

Las búsquedas deben estar EN INGLÉS.

Cada búsqueda debe mencionar el personaje.

============================================================
FORMATO
============================================================

Devuelve SOLO JSON.

Formato exacto:

{{
  "personaje": "Nombre exacto",

  "titulo_youtube":
  "Título corto y atractivo",

  "descripcion_youtube":
  "Descripción breve",

  "resumen_curiosidades":
  "Resumen corto",

  "escenas": [

    {{
      "tipo": "apertura",

      "texto":
      "Apertura en español donde aparece claramente el nombre del personaje.",

      "busqueda_internet":
      "Exact character name + clear character visual in English",

      "prompt_emergencia":
      "Exact character name + clear character portrait in English"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "Primera curiosidad en español.",

      "busqueda_internet":
      "Exact character name + specific visual subject in English",

      "prompt_emergencia":
      "Exact character name + specific visual description in English"
    }},

    {{
      "tipo": "curiosidad",
      "texto":
      "Segunda curiosidad.",

      "busqueda_internet":
      "Exact character name + specific visual subject in English",

      "prompt_emergencia":
      "Exact character name + specific visual description in English"
    }},

    {{
      "tipo": "curiosidad",
      "texto":
      "Tercera curiosidad.",

      "busqueda_internet":
      "Exact character name + specific visual subject in English",

      "prompt_emergencia":
      "Exact character name + specific visual description in English"
    }},

    {{
      "tipo": "curiosidad",
      "texto":
      "Cuarta curiosidad.",

      "busqueda_internet":
      "Exact character name + specific visual subject in English",

      "prompt_emergencia":
      "Exact character name + specific visual description in English"
    }},

    {{
      "tipo": "curiosidad",
      "texto":
      "Quinta curiosidad.",

      "busqueda_internet":
      "Exact character name + specific visual subject in English",

      "prompt_emergencia":
      "Exact character name + specific visual description in English"
    }}

  ]
}}

REGLAS FINALES:

EXACTAMENTE 6 ESCENAS.

1 APERTURA.

5 CURIOSIDADES.

NO MÁS DE 5 CURIOSIDADES.

La primera escena debe mencionar
el nombre del personaje.

La primera imagen será un retrato o imagen
muy clara del personaje.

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

                "minItems": TOTAL_ESCENAS,

                "maxItems": TOTAL_ESCENAS,

                "items": {

                    "type": "object",

                    "properties": {

                        "tipo": {
                            "type": "string",
                            "enum": [
                                "apertura",
                                "curiosidad"
                            ]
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
                            "role": "user",
                            "content": prompt
                        }

                    ],

                    temperature=0.85,

                    response_format={

                        "type": "json_schema",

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
                    "   ❌ Guion inválido. "
                    "Reintentando..."
                )

                continue

            personaje = (
                datos["personaje"]
            )

            personaje_norm = (
                normalizar_para_comparar(
                    personaje
                )
            )

            # No repetir un personaje ya usado.
            repetido = False

            for usado in personajes_usados:

                usado_norm = (
                    normalizar_para_comparar(
                        usado
                    )
                )

                if (
                    personaje_norm
                    == usado_norm
                ):

                    repetido = True
                    break

            if repetido:

                print(
                    f"   ❌ Personaje repetido: "
                    f"{personaje}"
                )

                continue

            # Validar la apertura de forma adicional.
            apertura = datos[
                "escenas"
            ][0]

            texto_apertura = (
                normalizar_para_comparar(
                    apertura["texto"]
                )
            )

            if (
                personaje_norm
                not in texto_apertura
            ):

                # Permitimos el personaje por palabras,
                # por si tiene un nombre compuesto.

                partes = (
                    personaje_norm.split()
                )

                if not all(
                    parte in texto_apertura
                    for parte in partes
                ):

                    print(
                        "   ❌ La apertura "
                        "no identifica al personaje."
                    )

                    continue

            # Asegurar que las escenas 2-6
            # sean curiosidades.
            for i in range(
                1,
                TOTAL_ESCENAS
            ):

                datos["escenas"][i][
                    "tipo"
                ] = "curiosidad"

            datos["escenas"][0][
                "tipo"
            ] = "apertura"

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
# PROGRAMA PRINCIPAL
# ============================================================

async def main():

    print(
        "🚀 INICIANDO BOT FRIKI"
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

    historial = cargar_historial()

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
            personajes_usados[-12:]
        )
    )

    # ========================================================
    # GENERAR GUION
    # ========================================================

    datos = generar_guion(
        historial,
        personajes_usados
    )

    if not datos:

        print(
            "\n❌ No se consiguió "
            "un guion nuevo."
        )

        return

    personaje = datos.get(
        "personaje",
        "Superhéroe"
    )

    titulo_youtube = datos.get(
        "titulo_youtube",
        f"5 cosas sobre {personaje}"
    )

    descripcion_youtube = datos.get(
        "descripcion_youtube",
        f"5 curiosidades sobre {personaje}."
    )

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
        f"   Título: {titulo_youtube}"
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

    print(
        "   Curiosidades: 5"
    )

    # ========================================================
    # PREPARACIÓN
    # ========================================================

    clips_de_video = []

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()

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
            "\n--- Preparando escena "
            f"{i + 1}/{TOTAL_ESCENAS} ---"
        )

        if es_apertura:

            print(
                "   ⭐ Esta es la "
                "APERTURA DEL PERSONAJE"
            )

        texto = escena[
            "texto"
        ]

        archivo_audio = (
            f"cache/audio_{i}.mp3"
        )

        archivo_imagen = (
            f"cache/imagen_{i}.jpg"
        )

        # ====================================================
        # VOZ
        # ====================================================

        print(
            "Grabando voz..."
        )

        comunicador = edge_tts.Communicate(

            texto,

            "es-ES-AlvaroNeural",

            rate="+10%",

            pitch="+0Hz"
        )

        await comunicador.save(
            archivo_audio
        )

        # ====================================================
        # IMAGEN
        # ====================================================

        imagen_descargada = (
            await buscar_imagen_relevante(

                personaje,

                escena,

                archivo_imagen,

                hashes_imagenes_usadas,

                urls_imagenes_usadas,

                es_apertura=es_apertura
            )
        )

        # ====================================================
        # PLAN B IA
        # ====================================================

        if not imagen_descargada:

            print(
                "   [+] Plan B: "
                "generando imagen con IA..."
            )

            imagen_descargada = (
                await generar_imagen_ia(

                    personaje,

                    escena,

                    archivo_imagen,

                    hashes_imagenes_usadas,

                    es_apertura=es_apertura
                )
            )

        # ====================================================
        # SI NO HAY IMAGEN
        # ====================================================

        if not imagen_descargada:

            print(
                f"\n❌ No se pudo conseguir "
                f"una imagen válida para "
                f"la escena {i + 1}."
            )

            print(
                "❌ NO se publicará "
                "el vídeo."
            )

            return

        # ====================================================
        # AUDIO
        # ====================================================

        clip_audio = AudioFileClip(
            archivo_audio
        )

        duracion_total = (
            clip_audio.duration
        )

        palabras = texto.split()

        chunks = [

            " ".join(
                palabras[j:j + 3]
            )

            for j in range(
                0,
                len(palabras),
                3
            )
        ]

        if not chunks:

            chunks = [
                texto
            ]

        palabras_totales = max(
            len(palabras),
            1
        )

        elementos_escena = [

            ImageClip(
                archivo_imagen
            ).with_duration(
                duracion_total
            )
        ]

        tiempo_actual = 0

        for idx_c, chunk in enumerate(
            chunks
        ):

            num_pal_chunk = len(
                chunk.split()
            )

            duracion_chunk = (

                duracion_total

                *

                (
                    num_pal_chunk
                    /
                    palabras_totales
                )
            )

            ruta_sub = (
                crear_imagen_subtitulo(
                    chunk,
                    f"{i}_{idx_c}"
                )
            )

            clip_sub = (

                ImageClip(
                    ruta_sub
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

            elementos_escena.append(
                clip_sub
            )

            tiempo_actual += (
                duracion_chunk
            )

        clip_escena = (

            CompositeVideoClip(
                elementos_escena
            )

            .with_audio(
                clip_audio
            )
        )

        clips_de_video.append(
            clip_escena
        )

    # ========================================================
    # COMPROBACIÓN FINAL
    # ========================================================

    if len(
        clips_de_video
    ) != TOTAL_ESCENAS:

        print(
            "❌ ERROR: "
            f"Solo se generaron "
            f"{len(clips_de_video)} escenas."
        )

        return

    # ========================================================
    # ENSAMBLAJE
    # ========================================================

    print(
        "\n🎬 Ensamblando el vídeo final..."
    )

    video_final = (
        concatenate_videoclips(
            clips_de_video,
            method="compose"
        )
    )

    # ========================================================
    # MÚSICA
    # ========================================================

    musica_url = (
        obtener_musica_friki()
    )

    if musica_url:

        try:

            print(
                "   [+] Descargando música..."
            )

            musica_path = (
                "cache/musica.mp3"
            )

            r = requests.get(

                musica_url,

                timeout=20,

                headers={
                    "User-Agent":
                    "Mozilla/5.0"
                }
            )

            if r.status_code == 200:

                with open(
                    musica_path,
                    "wb"
                ) as f:

                    f.write(
                        r.content
                    )

                musica_audio = (
                    AudioFileClip(
                        musica_path
                    )
                )

                musica_audio = (
                    musica_audio
                    .with_volume_scaled(
                        0.04
                    )
                )

                if (
                    musica_audio.duration
                    >= video_final.duration
                ):

                    musica_audio = (
                        musica_audio
                        .with_duration(
                            video_final.duration
                        )
                    )

                    audio_original = (
                        video_final.audio
                    )

                    video_final = (
                        video_final
                        .with_audio(

                            CompositeAudioClip(
                                [

                                    audio_original,

                                    musica_audio

                                ]
                            )
                        )
                    )

        except Exception as e:

            print(
                f"   [!] No se pudo añadir música: {e}"
            )

    # ========================================================
    # NOMBRE DEL ARCHIVO
    # ========================================================

    titulo_limpio = re.sub(
        r'[\\/*?:"<>|]',
        "",
        personaje
    ).replace(
        " ",
        "_"
    )

    archivo_final = (

        f"video/Secretos_"
        f"{titulo_limpio}_"
        f"{random.randint(1000,9999)}.mp4"
    )

    # ========================================================
    # EXPORTAR
    # ========================================================

    print(
        "\n🎬 Renderizando vídeo..."
    )

    video_final.write_videofile(

        archivo_final,

        fps=30,

        codec="libx264",

        audio_codec="aac",

        preset="medium",

        threads=2
    )

    # ========================================================
    # CERRAR RECURSOS
    # ========================================================

    try:

        video_final.close()

    except:

        pass

    for clip in clips_de_video:

        try:

            clip.close()

        except:

            pass

    # ========================================================
    # YOUTUBE
    # ========================================================

    publicado = subir_a_youtube(

        archivo_final,

        titulo_youtube,

        descripcion_youtube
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
                + titulo_youtube
                + "\n"
            )

        print(
            "✅ Historial actualizado."
        )

    else:

        print(
            "❌ El vídeo no se añadió "
            "al historial porque "
            "YouTube no confirmó "
            "la publicación."
        )


# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )