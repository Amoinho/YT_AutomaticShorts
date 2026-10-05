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
import time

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

# NO pongas aquí una clave real si el código va a GitHub.
# Lo recomendable es crear un secreto de GitHub llamado:
# GROQ_API_KEY
#
# Si ejecutas el bot localmente también puedes poner
# temporalmente tu clave en esta variable.
GROQ_API_KEY = os.getenv(
    "GROQ_API_KEY",
    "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"
)

if not GROQ_API_KEY or GROQ_API_KEY == "PEGA_AQUI_TU_API_KEY_ACTUAL":
    raise RuntimeError(
        "Falta GROQ_API_KEY. "
        "Añádela como secreto de GitHub o en la variable de entorno."
    )

client = Groq(
    api_key=GROQ_API_KEY
)

MODELO_ELEGIDO = "openai/gpt-oss-120b"

TOTAL_ESCENAS = 6
TOTAL_CURIOSIDADES = 5


# ============================================================
# 2. CARPETAS
# ============================================================

os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)
os.makedirs("musica_libre", exist_ok=True)


# ============================================================
# 3. RUTAS DE HISTORIAL
# ============================================================

RUTA_HISTORIAL = "historial/historial_friki.txt"

# Este archivo guarda información adicional para que una futura
# Parte 2 sepa qué curiosidades concretas ya se utilizaron.
RUTA_HISTORIAL_DETALLADO = (
    "historial/historial_friki_detallado.json"
)


# ============================================================
# 4. UTILIDADES DE TEXTO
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
        "png",
        "marvel",
        "dc",
        "xmen",
        "x",
        "men"
    }

    return [
        p
        for p in palabras
        if len(p) >= 3
        and p not in ignorar
    ]


# ============================================================
# 5. IDENTIDAD DE PERSONAJES
# ============================================================

def identidad_personaje(personaje):

    p = normalizar_para_comparar(
        personaje
    )

    marvel = {
        "wolverine",
        "logan",
        "spider man",
        "spiderman",
        "iron man",
        "thor",
        "hulk",
        "captain america",
        "deadpool",
        "venom",
        "carnage",
        "thanos",
        "doctor strange",
        "black panther",
        "scarlet witch",
        "wanda maximoff",
        "daredevil",
        "punisher",
        "moon knight",
        "ghost rider",
        "silver surfer",
        "magneto",
        "professor x",
        "jean grey",
        "cyclops",
        "storm",
        "mystique",
        "gambit"
    }

    dc = {
        "batman",
        "superman",
        "wonder woman",
        "flash",
        "the flash",
        "green lantern",
        "green arrow",
        "aquaman",
        "cyborg",
        "joker",
        "harley quinn",
        "poison ivy",
        "bane",
        "darkseid",
        "lex luthor",
        "nightwing",
        "robin",
        "catwoman",
        "raven",
        "starfire",
        "constantine",
        "swamp thing"
    }

    if p in marvel:
        return "Marvel X-Men superhero character"

    if p in dc:
        return "DC Comics superhero character"

    if "wolverine" in p or "logan" in p:
        return "Marvel X-Men superhero Wolverine"

    return (
        f"{personaje} fictional superhero character"
    )


def contexto_franchise(personaje):

    p = normalizar_para_comparar(
        personaje
    )

    if (
        "wolverine" in p
        or "logan" in p
        or "x men" in p
        or "spider man" in p
        or "spiderman" in p
        or "iron man" in p
        or "thor" in p
        or "hulk" in p
        or "deadpool" in p
        or "venom" in p
        or "magneto" in p
    ):
        return "Marvel"

    if (
        "batman" in p
        or "superman" in p
        or "wonder woman" in p
        or "joker" in p
        or "flash" in p
        or "aquaman" in p
        or "darkseid" in p
        or "harley quinn" in p
    ):
        return "DC"

    return "Marvel DC comics"


# ============================================================
# 6. HISTORIAL PRINCIPAL
# ============================================================

def cargar_historial():

    if not os.path.exists(
        RUTA_HISTORIAL
    ):
        return ""

    try:

        with open(
            RUTA_HISTORIAL,
            "r",
            encoding="utf-8"
        ) as f:

            return f.read().strip()

    except Exception as e:

        print(
            f"[!] Error leyendo historial: {e}"
        )

        return ""


# ============================================================
# 7. HISTORIAL DETALLADO
# ============================================================

def cargar_historial_detallado():

    if not os.path.exists(
        RUTA_HISTORIAL_DETALLADO
    ):
        return []

    try:

        with open(
            RUTA_HISTORIAL_DETALLADO,
            "r",
            encoding="utf-8"
        ) as f:

            datos = json.load(f)

        if isinstance(datos, list):
            return datos

    except Exception as e:

        print(
            f"[!] No se pudo leer historial detallado: {e}"
        )

    return []


def guardar_historial_detallado(
    personaje,
    titulo,
    resumen_curiosidades,
    escenas
):

    historial = cargar_historial_detallado()

    curiosidades = []

    for escena in escenas:

        curiosidades.append({
            "texto": escena.get(
                "texto",
                ""
            ),
            "tema_visual": escena.get(
                "tema_visual",
                ""
            ),
            "busqueda_internet": escena.get(
                "busqueda_internet",
                ""
            )
        })

    registro = {
        "personaje": personaje,
        "titulo": titulo,
        "resumen_curiosidades": (
            resumen_curiosidades
            or ""
        ),
        "curiosidades": curiosidades
    }

    historial.append(
        registro
    )

    try:

        with open(
            RUTA_HISTORIAL_DETALLADO,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                historial,
                f,
                ensure_ascii=False,
                indent=2
            )

        print(
            "   [+] Historial detallado actualizado."
        )

    except Exception as e:

        print(
            f"   [!] No se pudo guardar "
            f"el historial detallado: {e}"
        )


def obtener_resumen_historial_detallado():

    historial = cargar_historial_detallado()

    if not historial:
        return "No hay historial detallado todavía."

    bloques = []

    for registro in historial:

        personaje = registro.get(
            "personaje",
            ""
        )

        titulo = registro.get(
            "titulo",
            ""
        )

        resumen = registro.get(
            "resumen_curiosidades",
            ""
        )

        curiosidades = registro.get(
            "curiosidades",
            []
        )

        bloque = (
            f"PERSONAJE: {personaje}\n"
            f"TÍTULO: {titulo}\n"
            f"RESUMEN: {resumen}\n"
        )

        for numero, curiosidad in enumerate(
            curiosidades,
            1
        ):

            texto = curiosidad.get(
                "texto",
                ""
            )

            bloque += (
                f"  Curiosidad {numero}: "
                f"{texto}\n"
            )

        bloques.append(
            bloque
        )

    return "\n\n".join(
        bloques
    )


# ============================================================
# 8. MÚSICA
# ============================================================

def obtener_musica_friki():

    """
    IMPORTANTE:

    Esta función NO descarga música de Internet.

    Solo busca archivos que tú hayas colocado previamente
    en:

        musica_libre/

    Recomendación:
    usar música de YouTube Audio Library con licencia adecuada.

    Si la carpeta está vacía:
    -> vídeo sin música.
    """

    extensiones = {
        ".mp3",
        ".wav",
        ".m4a",
        ".aac",
        ".ogg"
    }

    canciones = []

    try:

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

            extension = os.path.splitext(
                nombre
            )[1].lower()

            if extension in extensiones:

                canciones.append(
                    ruta
                )

    except Exception as e:

        print(
            f"   [!] Error leyendo "
            f"musica_libre/: {e}"
        )

        return None

    if not canciones:

        print(
            "   [i] No hay música en "
            "musica_libre/. "
            "El vídeo se creará sin música."
        )

        return None

    seleccionada = random.choice(
        canciones
    )

    print(
        f"   [+] Música local seleccionada: "
        f"{os.path.basename(seleccionada)}"
    )

    return seleccionada


# ============================================================
# 9. YOUTUBE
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
                    "[!] ERROR: "
                    "Falta client_secrets.json"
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
# 10. IMAGEN VERTICAL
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

        # Imagen horizontal:
        # recortamos por los lados y hacemos zoom.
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

        # Imagen vertical demasiado larga:
        # recortamos arriba/abajo.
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

    except Exception as e:

        print(
            f"   [!] Error adaptando imagen: {e}"
        )

        return False


# ============================================================
# 11. VALIDAR IMAGEN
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
# 12. HASH DE IMAGEN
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
# 13. FUENTES PARA SUBTÍTULOS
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
# 14. SUBTÍTULOS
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
# 15. PUNTUACIÓN DE IMÁGENES
# ============================================================

def puntuacion_resultado(
    resultado,
    personaje,
    consulta,
    escena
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

    tema_visual = normalizar_para_comparar(
        escena.get(
            "tema_visual",
            ""
        )
    )

    franquicia = contexto_franchise(
        personaje
    )

    franquicia_norm = normalizar_para_comparar(
        franquicia
    )

    score = 0

    # --------------------------------------------------------
    # PERSONAJE
    # --------------------------------------------------------

    if personaje_norm:

        if personaje_norm in texto_resultado:
            score += 70

    for palabra in palabras_importantes(
        personaje
    ):

        if palabra in texto_resultado:
            score += 20

    # --------------------------------------------------------
    # MARCA / UNIVERSO
    # --------------------------------------------------------

    if franquicia_norm:

        palabras_franchise = (
            palabras_importantes(
                franquicia
            )
        )

        for palabra in palabras_franchise:

            if palabra in texto_resultado:
                score += 15

    # --------------------------------------------------------
    # TEMA VISUAL
    # --------------------------------------------------------

    for palabra in palabras_importantes(
        tema_visual
    )[:12]:

        if palabra in texto_resultado:
            score += 12

    # --------------------------------------------------------
    # CONSULTA
    # --------------------------------------------------------

    for palabra in palabras_importantes(
        consulta_norm
    ):

        if palabra in texto_resultado:
            score += 5

    # --------------------------------------------------------
    # TÉRMINOS VISUALES BUENOS
    # --------------------------------------------------------

    buenos = [
        "movie",
        "film",
        "cinematic",
        "marvel",
        "dc",
        "x men",
        "xmen",
        "comic",
        "comics",
        "comic book",
        "official",
        "concept art",
        "promo",
        "still",
        "panel",
        "cover",
        "illustration",
        "artwork"
    ]

    for palabra in buenos:

        if palabra in texto_resultado:
            score += 8

    # --------------------------------------------------------
    # PENALIZACIONES
    # --------------------------------------------------------

    malas = [

        # El problema de Wolverine animal
        "animal",
        "mammal",
        "mustelid",
        "wildlife",
        "zoology",
        "zoo",
        "nature photography",
        "wolverine animal",

        # Contenido irrelevante
        "sharks",
        "hockey",
        "schedule",
        "calendar",
        "sports",
        "football",
        "soccer",
        "basketball",
        "baseball",
        "supernatural",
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
        "product",
        "shopping",
        "store",

        # Paisajes genéricos
        "landscape",
        "mountain",
        "ocean",
        "sea",
        "lake",
        "swamp",
        "forest background",
        "nature background"
    ]

    for palabra in malas:

        if palabra in texto_resultado:
            score -= 120

    # Si es Wolverine, exigimos universo Marvel/X-Men.
    p = normalizar_para_comparar(
        personaje
    )

    if (
        "wolverine" in p
        or "logan" in p
    ):

        if (
            "marvel" not in texto_resultado
            and "x men" not in texto_resultado
            and "xmen" not in texto_resultado
            and "logan" not in texto_resultado
        ):

            score -= 80

    return score


# ============================================================
# 16. CONSULTAS DE IMAGEN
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

    tema_visual = (
        escena.get(
            "tema_visual",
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

    tema_visual = limpiar_texto_busqueda(
        tema_visual
    )

    prompt_emergencia = limpiar_texto_busqueda(
        prompt_emergencia
    )

    franquicia = contexto_franchise(
        personaje
    )

    consultas = []

    # --------------------------------------------------------
    # CONSULTA PRINCIPAL
    # --------------------------------------------------------

    if busqueda_original:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{busqueda_original}'
        )

    # --------------------------------------------------------
    # PERSONAJE + TEMA VISUAL
    # --------------------------------------------------------

    if tema_visual:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{tema_visual}'
        )

    # --------------------------------------------------------
    # CINE
    # --------------------------------------------------------

    if tema_visual:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{tema_visual} movie still'
        )

    # --------------------------------------------------------
    # COMIC
    # --------------------------------------------------------

    if tema_visual:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{tema_visual} comic panel'
        )

    # --------------------------------------------------------
    # ARTE OFICIAL
    # --------------------------------------------------------

    if tema_visual:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{tema_visual} official artwork'
        )

    # --------------------------------------------------------
    # ILUSTRACIÓN / CONCEPT ART
    # --------------------------------------------------------

    if tema_visual:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{tema_visual} concept art'
        )

    # --------------------------------------------------------
    # PROMPT DE EMERGENCIA
    # --------------------------------------------------------

    if prompt_emergencia:

        consultas.append(
            f'"{personaje}" {franquicia} '
            f'{prompt_emergencia}'
        )

    # --------------------------------------------------------
    # PALABRAS DEL TEXTO
    # --------------------------------------------------------

    palabras = palabras_importantes(
        texto
    )[:6]

    if palabras:

        consultas.append(
            f'"{personaje}" {franquicia} '
            + " ".join(palabras)
            + " comic"
        )

    # --------------------------------------------------------
    # SOLO PERSONAJE
    # --------------------------------------------------------

    consultas.append(
        f'"{personaje}" {franquicia} '
        "character official"
    )

    # --------------------------------------------------------
    # FILTRADO
    # --------------------------------------------------------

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
# 17. BUSCAR IMAGEN RELEVANTE
# ============================================================

async def buscar_imagen_relevante(
    personaje,
    escena,
    archivo_imagen,
    hashes_usados,
    urls_usadas
):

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
    # BUSCAR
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

                        max_results=40,

                        page=1,

                        backend="bing",

                        type_image="photo"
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
                f"   [+] Búsqueda "
                f"{numero_consulta + 1}: "
                f"{len(resultados)} resultados"
            )

            for resultado in resultados:

                url_foto = resultado.get(
                    "image"
                )

                if not url_foto:
                    continue

                if url_foto in urls_usadas:
                    continue

                score = puntuacion_resultado(
                    resultado,
                    personaje,
                    consulta,
                    escena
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
                "   [!] Error en búsqueda:"
                f" {e}"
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
    # PROBAR CANDIDATOS
    # ========================================================

    probados = 0

    for score, resultado, consulta in candidatos:

        if probados >= 60:
            break

        probados += 1

        url_foto = resultado.get(
            "image"
        )

        if not url_foto:
            continue

        # Umbral moderado para no bloquear imágenes buenas.
        if score < 20:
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
                    "image/avif,image/webp,"
                    "image/apng,image/svg+xml,"
                    "image/*,*/*;q=0.8",

                    "Referer":
                    "https://www.bing.com/"
                },

                timeout=12,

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

            # Convertimos SIEMPRE a vertical.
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
                f"{resultado.get('title', '')}"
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
# 18. JSON
# ============================================================

def extraer_json(
    texto
):

    try:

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

        return json.loads(
            texto_limpio
        )

    except Exception:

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
            f"{len(escenas)} escenas. "
            f"Se necesitan exactamente "
            f"{TOTAL_ESCENAS}."
        )

        return False

    personaje = datos.get(
        "personaje"
    )

    if not personaje:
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

        if not escena.get(
            "tema_visual"
        ):
            return False

    return True


# ============================================================
# 20. PROMPT PRINCIPAL
# ============================================================

def construir_prompt(
    historial_principal,
    historial_detallado
):

    if not historial_principal:

        historial_principal = (
            "No hay vídeos publicados todavía."
        )

    return f"""

Eres un experto absoluto en Marvel, DC,
cómics, superhéroes y cultura friki.

Debes crear un vídeo vertical para YouTube Shorts.

El vídeo tratará SOBRE UN SOLO PERSONAJE.

============================================================
HISTORIAL PRINCIPAL
============================================================

Este archivo se guarda con este formato:

PERSONAJE - TÍTULO

Ejemplo:

Wolverine - 5 curiosidades ocultas de Wolverine

Batman - 5 curiosidades ocultas de Batman

Debes leerlo cuidadosamente.

HISTORIAL ACTUAL:

{historial_principal}

============================================================
HISTORIAL DETALLADO
============================================================

Además existe información sobre las curiosidades
utilizadas anteriormente:

{historial_detallado}

============================================================
REGLA FUNDAMENTAL DEL HISTORIAL
============================================================

NO repitas un personaje si todavía hay muchos
personajes interesantes disponibles.

Si un personaje ya apareció:

- puedes volver a usarlo únicamente si existe
  información suficiente para hacer una SEGUNDA PARTE.
- si vuelves a usarlo, NO repitas las curiosidades
  de la primera parte.
- busca cinco curiosidades NUEVAS.
- utiliza el historial detallado para comprobar
  qué se contó anteriormente.

Si haces una segunda parte:

El contenido debe ser realmente diferente.

Ejemplo:

Primera parte:
Wolverine - 5 curiosidades ocultas de Wolverine

Segunda parte:
Wolverine - 5 curiosidades ocultas de Wolverine

Pero las cinco curiosidades deben ser distintas.

No reutilices exactamente los mismos datos.

============================================================
TÍTULO
============================================================

El título debe seguir preferentemente este formato:

5 curiosidades ocultas de NOMBRE

Ejemplo:

5 curiosidades ocultas de Wolverine

NO pongas títulos genéricos como:

"El secreto de Wolverine"

"Lo que no sabías"

"Curiosidades Marvel"

El nombre del personaje debe aparecer en el título.

============================================================
ESTRUCTURA
============================================================

El vídeo tendrá EXACTAMENTE 6 escenas.

NO 5.

NO 7.

NO 8.

EXACTAMENTE 6.

Estructura:

ESCENA 1:
APERTURA.

ESCENAS 2-6:
5 curiosidades diferentes.

Por tanto:

1 apertura
+
5 curiosidades
=
6 escenas.

============================================================
ESCENA 1
============================================================

La primera escena debe decir inmediatamente
de qué personaje trata.

Ejemplos:

"¿Sabías que Wolverine tiene un detalle en su historia
que casi nadie recuerda?"

"5 cosas que probablemente no sabías sobre Wolverine."

"Wolverine es mucho más extraño de lo que parece,
y estas cinco curiosidades lo demuestran."

No empieces con:

"Hola."

"Hoy vamos a hablar de..."

La persona debe saber inmediatamente
qué personaje está viendo.

============================================================
CURIOSIDADES
============================================================

Las cinco curiosidades deben ser:

- reales
- interesantes
- diferentes entre sí
- sorprendentes
- relacionadas directamente con el personaje
- aptas para YouTube Shorts

Evita repetir datos demasiado conocidos
si existen datos más interesantes.

No inventes información.

============================================================
IMÁGENES
============================================================

ESTO ES MUY IMPORTANTE.

Cada escena necesita una imagen que represente
EXACTAMENTE lo que se está contando.

La imagen puede ser:

- una escena de película
- una escena de serie
- arte oficial
- portada de cómic
- panel de cómic
- ilustración oficial
- concept art
- promo art
- artwork relacionado

NO obligues a que todas sean cómics.

Las imágenes de cine son perfectamente válidas.

============================================================
WOLVERINE
============================================================

Si el personaje es Wolverine:

NUNCA hagas una búsqueda simplemente:

"Wolverine"

porque puede aparecer EL ANIMAL.

Debes utilizar:

Marvel Wolverine

X-Men Wolverine

Wolverine Logan Marvel

Marvel Comics Wolverine

X-Men Wolverine movie still

etc.

La imagen DEBE representar al personaje de Marvel,
no al animal.

============================================================
BÚSQUEDA DE IMAGEN
============================================================

"busqueda_internet" debe estar EN INGLÉS.

Debe contener:

1. nombre exacto del personaje
2. universo/franquicia
3. elemento concreto de la curiosidad

Ejemplo:

"Wolverine Marvel X-Men adamantium skeleton comic"

Ejemplo:

"Wolverine Marvel Weapon X experiment movie still"

Ejemplo:

"Batman DC Zur-En-Arrh alternate personality comic"

Ejemplo:

"Spider-Man Marvel black suit symbiote movie still"

NO hagas búsquedas genéricas.

NO uses:

"comic art"

"superhero wallpaper"

"Marvel character"

"cool superhero"

============================================================
TEMA VISUAL
============================================================

"tema_visual" debe explicar EXACTAMENTE
qué debe aparecer en la imagen.

Ejemplo:

"Weapon X experiment and Wolverine restrained"

Ejemplo:

"Wolverine with adamantium claws"

Ejemplo:

"Batman alternate personality Zur-En-Arrh"

Esto se utilizará para encontrar una imagen
que corresponda a la curiosidad.

============================================================
PROMPT EMERGENCIA
============================================================

Si no encontramos una imagen en Internet,
se generará una imagen con IA.

Por eso "prompt_emergencia" debe describir
exactamente la escena.

Debe incluir siempre el personaje.

============================================================
FORMATO JSON
============================================================

Devuelve SOLO JSON.

Exactamente:

{{
  "personaje": "Nombre exacto",

  "titulo_youtube": "5 curiosidades ocultas de Nombre",

  "descripcion_youtube": "Descripción breve",

  "resumen_curiosidades": "Resumen de las cinco curiosidades",

  "escenas": [

    {{
      "texto": "Texto de apertura o curiosidad en español",

      "tema_visual":
      "Descripción exacta de lo que debe aparecer visualmente",

      "busqueda_internet":
      "Exact character + franchise + specific subject in English",

      "prompt_emergencia":
      "Exact character + exact visual scene in English"
    }}

  ]
}}

RECUERDA:

EXACTAMENTE 6 ESCENAS.

ESCENA 1 = APERTURA.

ESCENAS 2-6 = CINCO CURIOSIDADES.

El personaje debe aparecer inmediatamente
en la apertura.

No repitas curiosidades que ya estén
en el historial detallado.

"""


# ============================================================
# 21. PROGRAMA PRINCIPAL
# ============================================================

async def main():

    print(
        "1. Revisando historial friki..."
    )

    historial_principal = cargar_historial()

    if historial_principal:

        print(
            "Historial cargado:"
        )

        print(
            historial_principal[-5000:]
        )

    else:

        print(
            "Historial vacío."
        )

    historial_detallado = (
        obtener_resumen_historial_detallado()
    )

    # ========================================================
    # GENERAR PROMPT
    # ========================================================

    prompt = construir_prompt(
        historial_principal,
        historial_detallado
    )

    # ========================================================
    # GENERAR GUION
    # ========================================================

    datos = None

    for intento in range(8):

        try:

            print(
                f"\n🧠 GENERANDO GUION — "
                f"INTENTO {intento + 1}/8"
            )

            chat_completion = (
                client.chat.completions.create(

                    messages=[

                        {
                            "role": "user",
                            "content": prompt
                        }

                    ],

                    model=MODELO_ELEGIDO,

                    temperature=0.70
                )
            )

            contenido = (
                chat_completion
                .choices[0]
                .message
                .content
            )

            datos = extraer_json(
                contenido
            )

            if validar_guion(
                datos
            ):

                print(
                    "✅ GUION LISTO"
                )

                break

            print(
                "   [!] Guion inválido. "
                "Se volverá a intentar."
            )

            datos = None

            await asyncio.sleep(
                2
            )

        except Exception as e:

            print(
                f"   [!] Error Groq: {e}"
            )

            await asyncio.sleep(
                5
            )

    if not datos:

        print(
            "❌ Error crítico: "
            "no se pudo generar un guion "
            "válido."
        )

        return

    personaje = datos.get(
        "personaje",
        "Superhéroe"
    )

    titulo_youtube = datos.get(
        "titulo_youtube",
        f"5 curiosidades ocultas de {personaje}"
    )

    descripcion_youtube = datos.get(
        "descripcion_youtube",
        f"Cinco curiosidades sobre {personaje}."
    )

    resumen_curiosidades = datos.get(
        "resumen_curiosidades",
        ""
    )

    # ========================================================
    # NORMALIZAR TÍTULO
    # ========================================================

    titulo_youtube = titulo_youtube.strip()

    # Si la IA se desvía demasiado del formato,
    # lo corregimos.
    if (
        "5 curiosidades" not in
        normalizar_para_comparar(
            titulo_youtube
        )
    ):

        titulo_youtube = (
            f"5 curiosidades ocultas de "
            f"{personaje}"
        )

    print(
        f"\n🎬 Personaje: {personaje}"
    )

    print(
        f"📝 Título: {titulo_youtube}"
    )

    print(
        f"🎯 Escenas: {len(datos['escenas'])}"
    )

    # ========================================================
    # IDENTIDAD DEL PERSONAJE
    # ========================================================

    print(
        f"🔎 Identidad visual: "
        f"{identidad_personaje(personaje)}"
    )

    # ========================================================
    # PREPARAR VÍDEO
    # ========================================================

    clips_de_video = []

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()

    for i, escena in enumerate(
        datos["escenas"]
    ):

        print(
            f"\n=================================================="
        )

        print(
            f"ESCENA {i + 1}/{TOTAL_ESCENAS}"
        )

        print(
            "=================================================="
        )

        texto = escena[
            "texto"
        ]

        print(
            f"🗣️ {texto}"
        )

        print(
            f"🎨 Tema visual: "
            f"{escena.get('tema_visual', '')}"
        )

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
            "   [+] Generando voz..."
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
        # IMAGEN INTERNET
        # ====================================================

        imagen_descargada = (
            await buscar_imagen_relevante(

                personaje,

                escena,

                archivo_imagen,

                hashes_imagenes_usadas,

                urls_imagenes_usadas
            )
        )

        # ====================================================
        # PLAN B IA
        # ====================================================

        if not imagen_descargada:

            print(
                "   🧠 PLAN B: "
                "GENERANDO IMAGEN CON IA"
            )

            prompt_emergencia = (
                escena[
                    "prompt_emergencia"
                ]
            )

            franquicia = (
                contexto_franchise(
                    personaje
                )
            )

            prompt_final = (

                f"{prompt_emergencia}. "

                f"The main subject MUST clearly be "
                f"{personaje}, the {franquicia}. "

                f"This is NOT an animal version of "
                f"{personaje}. "

                "Show the exact fictional character "
                "being discussed. "

                "The image must visually represent "
                "the specific curiosity described. "

                "Do not create a generic landscape. "

                "Do not create an empty environment. "

                "Do not create sports imagery. "

                "Do not create calendars. "

                "Do not create random people. "

                "Do not create wildlife. "

                "Do not create a generic superhero. "

                "Vertical 9:16 composition. "

                "Character clearly visible. "

                "Highly detailed cinematic comic-book "
                "artwork."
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
                        f"   [+] Intento IA "
                        f"{intento_img + 1}/3"
                    )

                    r = requests.get(

                        url_img,

                        headers={
                            "User-Agent":
                            "Mozilla/5.0"
                        },

                        timeout=40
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

                    hash_actual = (
                        hash_imagen(
                            archivo_imagen
                        )
                    )

                    if (
                        hash_actual
                        and
                        hash_actual
                        not in
                        hashes_imagenes_usadas
                    ):

                        hashes_imagenes_usadas.add(
                            hash_actual
                        )

                        imagen_descargada = True

                        print(
                            "   ✅ Imagen IA válida."
                        )

                        break

                except Exception as e:

                    print(
                        f"   [!] Error imagen IA: {e}"
                    )

                    await asyncio.sleep(
                        2
                    )

        # ====================================================
        # ABORTAR SI NO HAY IMAGEN
        # ====================================================

        if not imagen_descargada:

            print(
                f"\n❌ No se pudo conseguir "
                f"una imagen válida para "
                f"la escena {i + 1}."
            )

            print(
                "❌ NO se publicará un vídeo "
                "con imágenes incorrectas."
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
                    ("center", 800)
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

    if len(clips_de_video) != TOTAL_ESCENAS:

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

    musica_path = (
        obtener_musica_friki()
    )

    if musica_path:

        try:

            print(
                "   [+] Añadiendo "
                "música local..."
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

            # Si la música es demasiado corta,
            # no hacemos descargas externas.
            # Simplemente la usamos durante lo posible.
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

                if audio_original:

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
                f"   [!] No se pudo añadir "
                f"la música: {e}"
            )

    else:

        print(
            "   [i] Vídeo sin música. "
            "Esto evita descargar música "
            "de fuentes que puedan provocar Content ID."
        )

    # ========================================================
    # EXPORTAR
    # ========================================================

    titulo_limpio = re.sub(
        r'[\\/*?:"<>|]',
        "",
        titulo_youtube
    ).replace(
        " ",
        "_"
    )

    archivo_final = (

        f"video/Secretos_"
        f"{titulo_limpio}_"
        f"{random.randint(1000,9999)}.mp4"
    )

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

    publicado = subir_a_youtube(

        archivo_final,

        titulo_youtube,

        descripcion_youtube
    )

    # ========================================================
    # HISTORIAL
    # ========================================================

    if publicado:

        # ----------------------------------------------------
        # HISTORIAL PRINCIPAL
        #
        # ESTE ES EL FORMATO QUE HAS PEDIDO:
        #
        # Wolverine - 5 curiosidades ocultas de Wolverine
        #
        # ----------------------------------------------------

        linea_historial = (
            f"{personaje} - "
            f"{titulo_youtube}"
        )

        with open(
            RUTA_HISTORIAL,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(
                linea_historial
                + "\n"
            )

        print(
            "\n✅ Historial actualizado:"
        )

        print(
            linea_historial
        )

        # ----------------------------------------------------
        # HISTORIAL DETALLADO
        # ----------------------------------------------------

        guardar_historial_detallado(

            personaje,

            titulo_youtube,

            resumen_curiosidades,

            datos["escenas"]
        )

        print(
            "✅ Publicación registrada "
            "para evitar repetir las curiosidades "
            "en futuras partes."
        )

    else:

        print(
            "❌ El vídeo NO se añadió "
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