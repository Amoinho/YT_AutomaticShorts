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
# 1. CONFIGURACIÓN
# ============================================================

# Puedes usar una variable de entorno de GitHub:
# GROQ_API_KEY
#
# O poner tu clave localmente aquí.
GROQ_API_KEY = os.getenv(
    "GROQ_API_KEY",
    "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"
)

client = Groq(
    api_key=GROQ_API_KEY
)

MODELO_ELEGIDO = "openai/gpt-oss-120b"

# 1 apertura + 5 curiosidades
MAX_CURIOSIDADES = 5
TOTAL_ESCENAS = 6


# ============================================================
# 2. CARPETAS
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
# 3. TEXTO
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
    )

    return texto.strip()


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
    )

    return texto.strip()


def palabras_importantes(texto):

    texto = normalizar_para_comparar(
        texto
    )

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
        "hero",
        "villain"
    }

    return [
        palabra
        for palabra in palabras
        if len(palabra) >= 3
        and palabra not in ignorar
    ]


# ============================================================
# 4. HISTORIAL
# ============================================================

def cargar_historial():

    ruta = (
        "historial/historial_friki.txt"
    )

    if not os.path.exists(ruta):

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
# 5. MÚSICA
# ============================================================

def obtener_musica_friki():

    busqueda = (
        "epic superhero soundtrack"
    )

    url_api = (
        "https://itunes.apple.com/search"
        f"?term={urllib.parse.quote(busqueda)}"
        "&media=music"
        "&entity=song"
        "&limit=30"
    )

    try:

        respuesta = requests.get(
            url_api,
            timeout=10,
            headers={
                "User-Agent":
                "Mozilla/5.0"
            }
        )

        datos = respuesta.json()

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
# 6. YOUTUBE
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
            f"   [!] Error de YouTube: {e}"
        )

        return False


# ============================================================
# 7. VALIDAR IMAGEN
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
# 8. HASH DE IMAGEN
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
# 9. ANÁLISIS VISUAL REAL DE LA IMAGEN
#
# Esta parte es NUEVA y es la importante.
#
# No nos limitamos al título de Bing.
# Descargamos la imagen y analizamos:
#
# - cuánto negro tiene
# - dónde está el contenido
# - si está centrado
# - si ocupa suficiente espacio
# - si parece una imagen demasiado vacía
#
# Especialmente para la primera imagen.
# ============================================================

def evaluar_calidad_visual(
    ruta_imagen,
    es_apertura=False
):

    try:

        img = Image.open(
            ruta_imagen
        ).convert("RGB")

        ancho, alto = img.size

        if ancho < 350 or alto < 350:

            return False, 0

        # Reducimos para analizarla rápidamente.
        muestra = img.resize(
            (200, 200)
        )

        pixeles = list(
            muestra.getdata()
        )

        total = len(
            pixeles
        )

        if total == 0:

            return False, 0

        # ----------------------------------------------------
        # MEDIDAS
        # ----------------------------------------------------

        oscuros = 0
        claros = 0
        no_negros = []

        for y in range(200):

            for x in range(200):

                r, g, b = (
                    muestra.getpixel(
                        (x, y)
                    )
                )

                brillo = (
                    0.299 * r
                    + 0.587 * g
                    + 0.114 * b
                )

                if brillo < 25:

                    oscuros += 1

                else:

                    no_negros.append(
                        (x, y)
                    )

                if brillo > 245:

                    claros += 1

        porcentaje_negro = (
            oscuros / total
        )

        porcentaje_blanco = (
            claros / total
        )

        # ----------------------------------------------------
        # SIN CONTENIDO
        # ----------------------------------------------------

        if not no_negros:

            return False, 0

        xs = [
            punto[0]
            for punto in no_negros
        ]

        ys = [
            punto[1]
            for punto in no_negros
        ]

        min_x = min(xs)
        max_x = max(xs)
        min_y = min(ys)
        max_y = max(ys)

        ancho_contenido = (
            max_x - min_x + 1
        )

        alto_contenido = (
            max_y - min_y + 1
        )

        porcentaje_ancho = (
            ancho_contenido / 200
        )

        porcentaje_alto = (
            alto_contenido / 200
        )

        centro_x = (
            (min_x + max_x) / 2
        ) / 200

        centro_y = (
            (min_y + max_y) / 2
        ) / 200

        desplazamiento_centro = abs(
            centro_x - 0.5
        )

        score = 0

        # ====================================================
        # APERTURA
        # ====================================================

        if es_apertura:

            # Muchísimo negro = probablemente
            # captura, recorte o composición mala.
            if porcentaje_negro > 0.42:

                return False, 0

            # No queremos personaje pequeño.
            if porcentaje_ancho < 0.38:

                return False, 0

            if porcentaje_alto < 0.45:

                return False, 0

            # Queremos el personaje razonablemente centrado.
            if desplazamiento_centro > 0.20:

                return False, 0

            # Si un lateral es casi todo negro,
            # probablemente sea la imagen de la captura.
            mitad_izquierda = []
            mitad_derecha = []

            for y in range(200):

                for x in range(200):

                    r, g, b = (
                        muestra.getpixel(
                            (x, y)
                        )
                    )

                    brillo = (
                        0.299 * r
                        + 0.587 * g
                        + 0.114 * b
                    )

                    if x < 100:

                        mitad_izquierda.append(
                            brillo
                        )

                    else:

                        mitad_derecha.append(
                            brillo
                        )

            negro_izquierda = (
                sum(
                    1
                    for brillo
                    in mitad_izquierda
                    if brillo < 25
                )
                /
                len(
                    mitad_izquierda
                )
            )

            negro_derecha = (
                sum(
                    1
                    for brillo
                    in mitad_derecha
                    if brillo < 25
                )
                /
                len(
                    mitad_derecha
                )
            )

            if (
                negro_izquierda > 0.78
                or negro_derecha > 0.78
            ):

                return False, 0

            # ------------------------------------------------
            # PREMIOS
            # ------------------------------------------------

            score += 25

            if porcentaje_negro < 0.25:

                score += 20

            elif porcentaje_negro < 0.33:

                score += 10

            if porcentaje_ancho > 0.55:

                score += 15

            if porcentaje_alto > 0.70:

                score += 15

            if desplazamiento_centro < 0.08:

                score += 20

            elif desplazamiento_centro < 0.14:

                score += 10

        # ====================================================
        # CURIOSIDADES NORMALES
        # ====================================================

        else:

            # No queremos imágenes prácticamente vacías.
            if porcentaje_negro > 0.70:

                return False, 0

            if porcentaje_ancho < 0.18:

                return False, 0

            if porcentaje_alto < 0.20:

                return False, 0

            score += 15

            if porcentaje_negro < 0.50:

                score += 15

            if porcentaje_ancho > 0.35:

                score += 10

            if porcentaje_alto > 0.45:

                score += 10

        # Una imagen completamente blanca también suele ser
        # una captura o recurso extraño.
        if porcentaje_blanco > 0.80:

            return False, 0

        return True, score

    except Exception:

        return False, 0


# ============================================================
# 10. ADAPTAR IMAGEN A VERTICAL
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

        target_ratio = (
            720 / 1280
        )

        ancho, alto = img.size

        if (
            ancho <= 0
            or alto <= 0
        ):

            return False

        ratio = (
            ancho / alto
        )

        # ----------------------------------------------------
        # Imagen demasiado ancha
        # ----------------------------------------------------

        if ratio > target_ratio:

            nuevo_ancho = int(
                target_ratio * alto
            )

            centro = (
                ancho // 2
            )

            izquierda = (
                centro
                - nuevo_ancho // 2
            )

            derecha = (
                izquierda
                + nuevo_ancho
            )

            # No salirnos de la imagen.
            if izquierda < 0:

                izquierda = 0

                derecha = nuevo_ancho

            if derecha > ancho:

                derecha = ancho

                izquierda = (
                    ancho
                    - nuevo_ancho
                )

            img = img.crop(
                (
                    izquierda,
                    0,
                    derecha,
                    alto
                )
            )

        # ----------------------------------------------------
        # Imagen demasiado alta
        # ----------------------------------------------------

        else:

            nuevo_alto = int(
                ancho / target_ratio
            )

            centro = (
                alto // 2
            )

            arriba = (
                centro
                - nuevo_alto // 2
            )

            abajo = (
                arriba
                + nuevo_alto
            )

            if arriba < 0:

                arriba = 0

                abajo = nuevo_alto

            if abajo > alto:

                abajo = alto

                arriba = (
                    alto
                    - nuevo_alto
                )

            img = img.crop(
                (
                    0,
                    arriba,
                    ancho,
                    abajo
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
# 11. FUENTES PARA SUBTÍTULOS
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
                    bbox[2]
                    - bbox[0]
                )

                if width <= max_width:

                    return font

            except Exception:

                continue

    return ImageFont.load_default()


# ============================================================
# 12. CREAR SUBTÍTULOS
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

    if not lineas:

        lineas = [
            texto
        ]

    texto_fuente = max(
        lineas,
        key=len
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
            bbox[3]
            - bbox[1]
        )

    alto_total = (
        sum(alturas)
        +
        (
            max(
                0,
                len(lineas) - 1
            )
            * 12
        )
    )

    y = max(
        0,
        (
            400
            - alto_total
        ) // 2
    )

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
# 13. PUNTUACIÓN DE RESULTADO DE BÚSQUEDA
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

    texto_resultado = (
        normalizar_para_comparar(
            texto_resultado
        )
    )

    personaje_norm = (
        normalizar_para_comparar(
            personaje
        )
    )

    consulta_norm = (
        normalizar_para_comparar(
            consulta
        )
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

    if personaje_norm in texto_resultado:

        score += 70

    for palabra in palabras_personaje:

        if palabra in texto_resultado:

            score += 15

    # --------------------------------------------------------
    # ESCENA
    # --------------------------------------------------------

    for palabra in palabras_consulta:

        if palabra in texto_resultado:

            score += 5

    # --------------------------------------------------------
    # APERTURA
    # --------------------------------------------------------

    if es_apertura:

        palabras_buenas = [

            "portrait",
            "full body",
            "fullbody",
            "character",
            "official",
            "artwork",
            "illustration",
            "promotional",
            "promo",
            "character poster",
            "standing",
            "iconic",
            "comic art"
        ]

        for palabra in palabras_buenas:

            if palabra in texto_resultado:

                score += 18

        # Preferimos que aparezca el personaje
        # de forma individual.
        if (
            "group" in texto_resultado
            or "team" in texto_resultado
        ):

            score -= 25

        # Evitar resultados típicos de capturas
        # o fotografías de cómics físicos.
        malas_apertura = [

            "phone",
            "smartphone",
            "screenshot",
            "screen shot",
            "shelf",
            "shelves",
            "collection",
            "comic store",
            "comic shop",
            "comic book store",
            "holding comic",
            "holding a comic",
            "comic book cover photo",
            "book photo"
        ]

        for palabra in malas_apertura:

            if palabra in texto_resultado:

                score -= 100

    # --------------------------------------------------------
    # PALABRAS MALAS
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
    # GENÉRICOS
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
    # PELÍCULAS
    # --------------------------------------------------------

    se_habla_de_pelicula = any(

        palabra in consulta_norm

        for palabra in [
            "movie",
            "film",
            "actor",
            "cinematic",
            "live action"
        ]
    )

    if not se_habla_de_pelicula:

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

                score -= 15

    return score


# ============================================================
# 14. CONSULTAS DE APERTURA
# ============================================================

def crear_consultas_apertura(
    personaje
):

    personaje = (
        limpiar_texto_busqueda(
            personaje
        )
    )

    consultas = [

        f'"{personaje}" official character portrait',

        f'"{personaje}" full body character',

        f'"{personaje}" official promotional character art',

        f'"{personaje}" standing full body artwork',

        f'"{personaje}" iconic character artwork',

        f'"{personaje}" character poster full body',

        f'"{personaje}" comic character portrait',

        f'"{personaje}" official Marvel DC character art'
    ]

    resultado = []

    vistas = set()

    for consulta in consultas:

        clave = (
            normalizar_para_comparar(
                consulta
            )
        )

        if clave not in vistas:

            vistas.add(
                clave
            )

            resultado.append(
                consulta
            )

    return resultado


# ============================================================
# 15. CONSULTAS DE CURIOSIDADES
# ============================================================

def crear_consultas_imagen(
    personaje,
    escena
):

    personaje = (
        limpiar_texto_busqueda(
            personaje
        )
    )

    busqueda = (
        limpiar_texto_busqueda(
            escena.get(
                "busqueda_internet",
                ""
            )
        )
    )

    prompt = (
        limpiar_texto_busqueda(
            escena.get(
                "prompt_emergencia",
                ""
            )
        )
    )

    texto = (
        limpiar_texto_busqueda(
            escena.get(
                "texto",
                ""
            )
        )
    )

    consultas = []

    # --------------------------------------------------------
    # 1. Exacta
    # --------------------------------------------------------

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda}'
        )

    # --------------------------------------------------------
    # 2. Artwork
    # --------------------------------------------------------

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda} artwork'
        )

    # --------------------------------------------------------
    # 3. Illustration
    # --------------------------------------------------------

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda} illustration'
        )

    # --------------------------------------------------------
    # 4. Comic
    # --------------------------------------------------------

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda} comic art'
        )

    # --------------------------------------------------------
    # 5. Prompt
    # --------------------------------------------------------

    if prompt:

        consultas.append(
            f'"{personaje}" {prompt}'
        )

    # --------------------------------------------------------
    # 6. Texto
    # --------------------------------------------------------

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

    # --------------------------------------------------------
    # 7. Último recurso
    # --------------------------------------------------------

    consultas.append(
        f'"{personaje}" character artwork'
    )

    resultado = []

    vistas = set()

    for consulta in consultas:

        clave = (
            normalizar_para_comparar(
                consulta
            )
        )

        if clave not in vistas:

            vistas.add(
                clave
            )

            resultado.append(
                consulta
            )

    return resultado


# ============================================================
# 16. BUSCADOR DE IMÁGENES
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

        consultas = (
            crear_consultas_apertura(
                personaje
            )
        )

    else:

        consultas = (
            crear_consultas_imagen(
                personaje,
                escena
            )
        )

    print(
        "\n   🔎 BUSCANDO IMAGEN"
    )

    for consulta in consultas:

        print(
            f"      - {consulta}"
        )

    candidatos = []

    # ========================================================
    # RECOPILAR RESULTADOS
    # ========================================================

    for numero, consulta in enumerate(
        consultas,
        start=1
    ):

        try:

            await asyncio.sleep(
                1.1
            )

            buscador = DDGS()

            try:

                resultados = list(
                    buscador.images(

                        consulta,

                        region="us-en",

                        safesearch="off",

                        max_results=40,

                        page=1,

                        backend="bing"
                    )
                )

            except TypeError:

                resultados = list(
                    buscador.images(

                        consulta,

                        max_results=40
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
                "   [!] Error en búsqueda: "
                f"{e}"
            )

            continue

    # ========================================================
    # ORDENAR
    # ========================================================

    candidatos.sort(
        key=lambda x: x[0],
        reverse=True
    )

    print(
        f"   [+] Candidatos: "
        f"{len(candidatos)}"
    )

    # Apertura MUCHO más exigente.
    if es_apertura:

        minimo_score = 70

    else:

        minimo_score = 18

    # ========================================================
    # DESCARGAR Y ANALIZAR IMÁGENES
    # ========================================================

    probados = 0

    for score, resultado, consulta in candidatos:

        if probados >= 70:

            break

        probados += 1

        if score < minimo_score:

            continue

        url = (
            resultado.get(
                "image"
            )
        )

        if not url:

            continue

        url_lower = url.lower()

        if any(
            palabra in url_lower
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
                f"   [>] Probando "
                f"score={score}: "
                f"{resultado.get('title', '')[:100]}"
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
                    (
                        "image/avif,image/webp,"
                        "image/apng,image/svg+xml,"
                        "image/*,*/*;q=0.8"
                    ),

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
            ) < 10000:

                continue

            with open(
                archivo_imagen,
                "wb"
            ) as f:

                f.write(
                    respuesta.content
                )

            if not imagen_valida(
                archivo_imagen
            ):

                continue

            # ------------------------------------------------
            # ANALIZAR LA IMAGEN ORIGINAL
            # ANTES DE RECORTARLA
            # ------------------------------------------------

            calidad_ok, calidad_score = (
                evaluar_calidad_visual(

                    archivo_imagen,

                    es_apertura
                )
            )

            if not calidad_ok:

                print(
                    "      [-] Imagen descartada "
                    "por calidad visual."
                )

                continue

            score_final = (
                score
                + calidad_score
            )

            # ------------------------------------------------
            # UMBRAL FINAL
            # ------------------------------------------------

            if es_apertura:

                if score_final < 90:

                    print(
                        "      [-] Apertura no "
                        "suficientemente buena."
                    )

                    continue

            else:

                if score_final < 25:

                    continue

            # ------------------------------------------------
            # ADAPTAR
            # ------------------------------------------------

            if not adaptar_imagen_vertical(
                archivo_imagen
            ):

                continue

            # ------------------------------------------------
            # HASH
            # ------------------------------------------------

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

            # ------------------------------------------------
            # ACEPTADA
            # ------------------------------------------------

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
                f"      Score búsqueda: "
                f"{score}"
            )

            print(
                f"      Score visual: "
                f"{calidad_score}"
            )

            print(
                f"      Score final: "
                f"{score_final}"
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
                "      Consulta: "
                + consulta
            )

            return True

        except Exception as e:

            print(
                f"      [-] Error usando imagen: {e}"
            )

            continue

    print(
        "   ❌ No se encontró una "
        "imagen suficientemente buena."
    )

    return False


# ============================================================
# 17. GENERAR IMAGEN CON IA
# ============================================================

async def generar_imagen_ia(
    personaje,
    escena,
    archivo_imagen,
    hashes_usados,
    es_apertura=False
):

    prompt_emergencia = (
        limpiar_texto_busqueda(
            escena.get(
                "prompt_emergencia",
                ""
            )
        )
    )

    if es_apertura:

        prompt_final = (

            f"Create a clean vertical character image "
            f"of {personaje}. "

            f"{prompt_emergencia}. "

            f"The main subject MUST unmistakably be "
            f"{personaje}. "

            "The character must be centered. "

            "The character must be large and clearly visible. "

            "Show the face, costume and silhouette clearly. "

            "Prefer full body or three-quarter body portrait. "

            "Professional superhero promotional artwork. "

            "Strong clean composition. "

            "Do not put the character on the far left "
            "or far right. "

            "Do not leave half of the image empty. "

            "Do not create a huge black empty background. "

            "Do not create a screenshot. "

            "Do not create a phone photo. "

            "Do not create a social media screenshot. "

            "Do not create a photo of a physical comic book. "

            "Do not create someone holding a comic book. "

            "Do not create a comic store. "

            "No random people. "

            "No unrelated characters. "

            "Vertical 9:16."
        )

    else:

        prompt_final = (

            f"{prompt_emergencia}. "

            f"The main subject MUST clearly be "
            f"{personaje}. "

            "Show the exact subject, action, object "
            "or event being discussed. "

            "Do not create a generic landscape. "

            "Do not create an unrelated portrait. "

            "Do not create random people. "

            "Do not create a photo of a physical comic book. "

            "Do not create someone holding a comic book. "

            "Do not create a smartphone photograph "
            "of a comic. "

            "Prefer clear superhero artwork. "

            "Vertical 9:16."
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

    for intento in range(3):

        try:

            print(
                f"   [IA] Intento "
                f"{intento + 1}/3"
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

                await asyncio.sleep(
                    2
                )

                continue

            with open(
                archivo_imagen,
                "wb"
            ) as f:

                f.write(
                    respuesta.content
                )

            if not imagen_valida(
                archivo_imagen
            ):

                continue

            # La IA también pasa por control visual.
            calidad_ok, calidad_score = (
                evaluar_calidad_visual(

                    archivo_imagen,

                    es_apertura
                )
            )

            if not calidad_ok:

                print(
                    "   [IA] Imagen descartada "
                    "por calidad visual."
                )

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
                    "   [IA] Imagen repetida."
                )

                continue

            hashes_usados.add(
                hash_actual
            )

            print(
                "   ✅ Imagen IA aceptada."
            )

            print(
                f"      Calidad visual: "
                f"{calidad_score}"
            )

            return True

        except Exception as e:

            print(
                f"   [!] Error imagen IA: {e}"
            )

            await asyncio.sleep(
                2
            )

    return False


# ============================================================
# 18. EXTRAER JSON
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

    coincidencia = re.search(
        r"\{.*\}",
        texto,
        re.DOTALL
    )

    if coincidencia:

        try:

            return json.loads(
                coincidencia.group(0)
            )

        except Exception:

            pass

    return None


# ============================================================
# 19. VALIDAR GUION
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

    if len(escenas) != TOTAL_ESCENAS:

        print(
            f"   [!] La IA generó "
            f"{len(escenas)} escenas."
        )

        return False

    # ========================================================
    # VALIDAR ESCENAS
    # ========================================================

    for indice, escena in enumerate(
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

        # ----------------------------------------------------
        # TODAS LAS BÚSQUEDAS DEBEN MENCIONAR EL PERSONAJE
        # ----------------------------------------------------

        personaje_norm = (
            normalizar_para_comparar(
                personaje
            )
        )

        busqueda_norm = (
            normalizar_para_comparar(
                escena[
                    "busqueda_internet"
                ]
            )
        )

        if personaje_norm not in busqueda_norm:

            print(
                f"   [!] Escena {indice + 1} "
                "no contiene el personaje "
                "en la búsqueda."
            )

            return False

    # ========================================================
    # APERTURA
    # ========================================================

    texto_apertura = (
        normalizar_para_comparar(
            escenas[0]["texto"]
        )
    )

    personaje_norm = (
        normalizar_para_comparar(
            personaje
        )
    )

    # El personaje tiene que aparecer al principio,
    # no después de varias frases.
    primeras_palabras = " ".join(
        texto_apertura.split()[:8]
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
# 20. GENERAR GUION CON GROQ
# ============================================================

async def generar_guion(
    historial,
    personajes_usados
):

    historial_limitado = (
        historial[-20000:]
        if historial
        else "Ninguno todavía."
    )

    # Mandamos bastante historial.
    personajes_texto = ", ".join(
        personajes_usados
    )

    if not personajes_texto:

        personajes_texto = (
            "Ninguno todavía."
        )

    prompt = f"""

Eres un experto absoluto en Marvel, DC,
superhéroes, villanos, cómics y cultura geek.

Crea un vídeo vertical para YouTube Shorts.

El vídeo debe centrarse en UN SOLO personaje.

PERSONAJES YA UTILIZADOS:

{personajes_texto}

HISTORIAL:

{historial_limitado}

NO repitas personajes ya utilizados.
NO repitas curiosidades ya utilizadas.

============================================================
ESTRUCTURA
============================================================

Exactamente 6 escenas.

1 APERTURA
+
5 CURIOSIDADES

Nunca generes 7 curiosidades.

Nunca generes 7 escenas.

Nunca generes 8 escenas.

============================================================
ESCENA 1 — APERTURA
============================================================

La primera frase debe identificar claramente
de quién trata el vídeo.

MUY IMPORTANTE:

El nombre del personaje debe aparecer
en las primeras palabras.

Mejor aún:

empieza directamente con el personaje.

Ejemplos:

"Batman tiene una de las historias más extrañas..."

"Black Panther esconde cinco detalles..."

"¿Sabías que Spider-Man..."

"Thor tiene un poder que..."

"Deadpool..."

NO hagas:

"Hay cinco curiosidades que..."

y mencionar al personaje mucho después.

El espectador tiene que saber
en los primeros segundos
de quién se está hablando.

NO empieces con:

"Hola."

"Hoy vamos a hablar de..."

============================================================
TÍTULOS Y APERTURAS
============================================================

No todos deben empezar igual.

Puedes variar:

"¿Sabías que Batman...?"

"5 cosas sobre Batman que quizá no sabías."

"Esto es lo que no te contaron sobre Batman."

"Batman tiene secretos que..."

"Si creías conocer a Batman..."

"Hay cinco detalles de Batman..."

============================================================
5 CURIOSIDADES
============================================================

Genera exactamente 5.

Tienen que ser:

- diferentes
- sorprendentes
- concretas
- fáciles de narrar
- interesantes
- verificables dentro del universo del personaje

No repitas la misma idea.

============================================================
IMÁGENES
============================================================

Esto es MUY IMPORTANTE.

Cada escena necesita una imagen
relacionada con lo que se está diciendo.

NO uses búsquedas genéricas.

NO:

"superhero wallpaper"

"comic art"

"marvel character"

"dc hero"

La búsqueda debe incluir:

1. nombre exacto del personaje
2. elemento visual exacto de la escena

Ejemplos:

"Batman Zur En Arrh alternate personality comic"

"Thor Odinforce transformation artwork"

"Spider-Man black suit symbiote comic"

"Wolverine adamantium skeleton x ray comic"

"Black Panther vibranium suit abilities artwork"

============================================================
PRIMERA IMAGEN
============================================================

La imagen de la escena 1 NO debe intentar
representar todavía una curiosidad.

Su función es presentar al personaje.

Debe ser:

- retrato claro
- cuerpo entero
- tres cuartos
- arte oficial
- ilustración
- imagen promocional
- arte de cómic limpio

El personaje debe estar:

- centrado
- grande
- claramente visible

NO:

- personaje cortado a la izquierda
- personaje cortado a la derecha
- mitad de imagen negra
- captura de pantalla
- foto de móvil
- interfaz de una app
- persona sujetando un cómic
- tienda de cómics
- portada fotografiada
- estantería
- imagen prácticamente vacía

============================================================
OTRAS IMÁGENES
============================================================

No hace falta que todas sean cómics.

Pueden ser:

- arte oficial
- ilustraciones
- cómics
- imágenes promocionales
- conceptos
- versiones del personaje

Lo importante es que sean relevantes para la curiosidad.

Si se habla de una transformación,
muestra la transformación.

Si se habla de un objeto,
muestra el objeto.

Si se habla de un traje,
muestra el traje.

Si se habla de un poder,
muestra el poder.

Si se habla de una batalla,
muestra la batalla.

Si se habla de una versión alternativa,
muestra esa versión.

============================================================
FORMATO
============================================================

Devuelve SOLO JSON.

{{
  "personaje": "Nombre exacto del personaje",

  "titulo_youtube":
  "Título corto y atractivo",

  "descripcion_youtube":
  "Descripción breve",

  "resumen_curiosidades":
  "Resumen breve",

  "escenas": [

    {{
      "tipo": "apertura",

      "texto":
      "Primera frase identificando claramente al personaje.",

      "busqueda_internet":
      "Exact character name + clear centered character portrait in English",

      "prompt_emergencia":
      "Exact character name + centered full body portrait in English"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "Primera curiosidad.",

      "busqueda_internet":
      "Exact character name + exact visual subject in English",

      "prompt_emergencia":
      "Exact character name + exact visual subject in English"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "Segunda curiosidad.",

      "busqueda_internet":
      "Exact character name + exact visual subject in English",

      "prompt_emergencia":
      "Exact character name + exact visual subject in English"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "Tercera curiosidad.",

      "busqueda_internet":
      "Exact character name + exact visual subject in English",

      "prompt_emergencia":
      "Exact character name + exact visual subject in English"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "Cuarta curiosidad.",

      "busqueda_internet":
      "Exact character name + exact visual subject in English",

      "prompt_emergencia":
      "Exact character name + exact visual subject in English"
    }},

    {{
      "tipo": "curiosidad",

      "texto":
      "Quinta curiosidad.",

      "busqueda_internet":
      "Exact character name + exact visual subject in English",

      "prompt_emergencia":
      "Exact character name + exact visual subject in English"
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

            personaje = (
                datos[
                    "personaje"
                ]
            )

            personaje_norm = (
                normalizar_para_comparar(
                    personaje
                )
            )

            # ------------------------------------------------
            # NO REPETIR PERSONAJE
            # ------------------------------------------------

            repetido = False

            for usado in personajes_usados:

                usado_norm = (
                    normalizar_para_comparar(
                        usado
                    )
                )

                if (
                    usado_norm
                    == personaje_norm
                ):

                    repetido = True

                    break

            if repetido:

                print(
                    f"   ❌ Personaje ya usado: "
                    f"{personaje}"
                )

                await asyncio.sleep(
                    1
                )

                continue

            # ------------------------------------------------
            # NORMALIZAR TIPOS
            # ------------------------------------------------

            datos["escenas"][0][
                "tipo"
            ] = "apertura"

            for i in range(
                1,
                TOTAL_ESCENAS
            ):

                datos["escenas"][i][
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
# 21. PROGRAMA PRINCIPAL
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
        f"   Personaje: "
        f"{personaje}"
    )

    print(
        f"   Título: "
        f"{titulo_youtube}"
    )

    print(
        f"   Escenas: "
        f"{len(escenas)}"
    )

    print(
        "   Apertura:"
    )

    print(
        "   "
        + escenas[0]["texto"]
    )

    # ========================================================
    # PREPARAR ESCENAS
    # ========================================================

    clips_de_video = []

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()

    # ========================================================
    # GENERACIÓN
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
            f"ESCENA {i + 1}/{TOTAL_ESCENAS}"
        )

        print(
            "----------------------------------------"
        )

        if es_apertura:

            print(
                "⭐ APERTURA DEL PERSONAJE"
            )

        else:

            print(
                "🔎 CURIOSIDAD"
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
            "🎙️ Grabando voz..."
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
        # IMAGEN WEB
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
                "\n   🧠 PLAN B: "
                "GENERANDO IMAGEN CON IA"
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
        # SIN IMAGEN = ABORTAR
        # ====================================================

        if not imagen_descargada:

            print(
                f"\n❌ No se pudo conseguir "
                f"una imagen buena para "
                f"la escena {i + 1}."
            )

            print(
                "❌ NO SE PUBLICARÁ "
                "EL VÍDEO."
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

        # Apertura:
        # bloques de 5 palabras para que
        # el personaje aparezca visible
        # desde el primer subtítulo.
        #
        # Curiosidades:
        # bloques de 3 palabras.
        if es_apertura:

            tamano_chunk = 5

        else:

            tamano_chunk = 3

        chunks = [

            " ".join(
                palabras[j:j + tamano_chunk]
            )

            for j in range(
                0,
                len(palabras),
                tamano_chunk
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

            numero_palabras = len(
                chunk.split()
            )

            duracion_chunk = (

                duracion_total

                *

                (
                    numero_palabras
                    /
                    palabras_totales
                )
            )

            ruta_subtitulo = (
                crear_imagen_subtitulo(

                    chunk,

                    f"{i}_{idx_c}"
                )
            )

            clip_subtitulo = (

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

            elementos_escena.append(
                clip_subtitulo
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
    # COMPROBACIÓN
    # ========================================================

    if len(
        clips_de_video
    ) != TOTAL_ESCENAS:

        print(
            "❌ ERROR: "
            f"Se generaron "
            f"{len(clips_de_video)} escenas."
        )

        return

    # ========================================================
    # ENSAMBLAJE
    # ========================================================

    print(
        "\n🎬 ENSAMBLANDO VÍDEO..."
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
                "   🎵 Descargando música..."
            )

            musica_path = (
                "cache/musica.mp3"
            )

            respuesta_musica = (
                requests.get(

                    musica_url,

                    timeout=20,

                    headers={
                        "User-Agent":
                        "Mozilla/5.0"
                    }
                )
            )

            if (
                respuesta_musica.status_code
                == 200
            ):

                with open(
                    musica_path,
                    "wb"
                ) as f:

                    f.write(
                        respuesta_musica.content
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

                    if video_final.audio:

                        video_final = (
                            video_final
                            .with_audio(

                                CompositeAudioClip(
                                    [

                                        video_final.audio,

                                        musica_audio

                                    ]
                                )
                            )
                        )

        except Exception as e:

            print(
                f"   [!] Error con música: {e}"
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
        f"{random.randint(1000, 9999)}"
        f".mp4"
    )

    # ========================================================
    # RENDER
    # ========================================================

    print(
        "\n🎬 RENDERIZANDO VÍDEO..."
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

    except Exception:

        pass

    for clip in clips_de_video:

        try:

            clip.close()

        except Exception:

            pass

    # ========================================================
    # YOUTUBE
    # ========================================================

    publicado = (
        subir_a_youtube(

            archivo_final,

            titulo_youtube,

            descripcion_youtube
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
                + titulo_youtube
                + "\n"
            )

        print(
            "\n✅ HISTORIAL ACTUALIZADO"
        )

    else:

        print(
            "\n❌ YouTube no confirmó "
            "la publicación."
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
# 22. EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )