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
import wave
import math
import struct

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageOps
)

from groq import Groq


# ============================================================
# DDGS / DUCKDUCKGO
# ============================================================

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS


# ============================================================
# MOVIEPY
# ============================================================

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

# ============================================================
# IMPORTANTE:
# NO PEGUES AQUÍ LA CLAVE QUE EXPUSISTE ANTERIORMENTE.
# CREA UNA NUEVA CLAVE DE GROQ Y PONLA AQUÍ.
# ============================================================

GROQ_API_KEY = os.getenv(
    "GROQ_API_KEY",
    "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"
)


if (
    not GROQ_API_KEY
    or GROQ_API_KEY == "PEGA_AQUI_TU_NUEVA_API_KEY_DE_GROQ"
):
    print(
        "\n[!] ERROR: No has configurado GROQ_API_KEY."
    )
    print(
        "[!] Pon tu nueva clave de Groq en el código "
        "o como variable de entorno."
    )
    raise SystemExit(1)


client = Groq(
    api_key=GROQ_API_KEY
)


MODELO_ELEGIDO = (
    "openai/gpt-oss-120b"
)


# ============================================================
# CONFIGURACIÓN DEL VÍDEO
# ============================================================

ANCHO_VIDEO = 720
ALTO_VIDEO = 1280

TOTAL_ESCENAS = 6

# 1 apertura + 5 curiosidades

FPS = 30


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

os.makedirs(
    "musica_libre",
    exist_ok=True
)


# ============================================================
# UTILIDADES DE TEXTO
# ============================================================

def limpiar_texto_busqueda(
    texto
):

    if not texto:
        return ""

    texto = str(
        texto
    )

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


def normalizar_para_comparar(
    texto
):

    if not texto:
        return ""

    texto = str(
        texto
    ).lower()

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

        texto = texto.replace(
            a,
            b
        )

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


def palabras_importantes(
    texto
):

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
        "this",
        "that",
        "into",
        "about",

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
        "dc"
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

RUTA_HISTORIAL = (
    "historial/historial_friki.txt"
)


def leer_historial():

    if not os.path.exists(
        RUTA_HISTORIAL
    ):

        return (
            "Todavía no se ha publicado "
            "ningún vídeo."
        )

    try:

        with open(
            RUTA_HISTORIAL,
            "r",
            encoding="utf-8"
        ) as f:

            contenido = f.read()

        if not contenido.strip():

            return (
                "Todavía no se ha publicado "
                "ningún vídeo."
            )

        # No dejamos crecer el prompt
        # indefinidamente.

        if len(contenido) > 18000:

            contenido = contenido[
                -18000:
            ]

        return contenido

    except Exception as e:

        print(
            f"   [!] Error leyendo historial: {e}"
        )

        return (
            "No se pudo leer el historial."
        )


def guardar_historial(
    personaje,
    franquicia,
    titulo,
    escenas
):

    try:

        with open(
            RUTA_HISTORIAL,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(
                "\n"
                + "============================================================\n"
            )

            f.write(
                f"PERSONAJE: {personaje}\n"
            )

            f.write(
                f"FRANQUICIA: {franquicia}\n"
            )

            f.write(
                f"TÍTULO: {titulo}\n"
            )

            f.write(
                "CURIOSIDADES CONTADAS:\n"
            )

            numero = 1

            # La escena 0 es la apertura.
            # Las escenas 1-5 son las curiosidades.

            for escena in escenas[1:]:

                texto = (
                    escena.get(
                        "texto",
                        ""
                    )
                    .strip()
                )

                if texto:

                    f.write(
                        f"{numero}. {texto}\n"
                    )

                    numero += 1

            f.write(
                "------------------------------------------------------------\n"
            )

        print(
            "   ✅ Historial detallado actualizado."
        )

        return True

    except Exception as e:

        print(
            f"   [!] No se pudo guardar historial: {e}"
        )

        return False


# ============================================================
# MÚSICA
# ============================================================
#
# PRIORIDAD:
#
# 1. Si hay MP3/WAV/M4A/OGG dentro de musica_libre/,
#    utiliza una de esas pistas.
#
# 2. Si la carpeta está vacía,
#    CREA automáticamente una pista instrumental original.
#
# No descarga música de iTunes.
# No descarga música de webs externas.
# No utiliza previews de canciones comerciales.
#
# ============================================================

def encontrar_musica_local():

    extensiones = (
        ".mp3",
        ".wav",
        ".m4a",
        ".ogg"
    )

    candidatos = []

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

            if nombre.lower().endswith(
                extensiones
            ):

                candidatos.append(
                    ruta
                )

    except Exception as e:

        print(
            f"   [!] Error revisando música: {e}"
        )

    if not candidatos:

        return None

    return random.choice(
        candidatos
    )


def generar_musica_original(
    ruta_salida,
    duracion=90
):

    print(
        "   [+] No hay música local."
    )

    print(
        "   [+] Generando música instrumental original..."
    )

    sample_rate = 22050

    total_samples = (
        sample_rate * duracion
    )

    rng = random.Random()

    rng.seed(
        random.randint(
            1,
            999999999
        )
    )

    # Progresión sencilla tipo
    # cinematográfica.
    #
    # No utiliza ninguna grabación
    # ni melodía comercial.

    acordes = [
        (110.00, 164.81, 220.00),
        (98.00, 146.83, 196.00),
        (87.31, 130.81, 174.61),
        (103.83, 155.56, 207.65)
    ]

    wav = wave.open(
        ruta_salida,
        "wb"
    )

    wav.setnchannels(
        1
    )

    wav.setsampwidth(
        2
    )

    wav.setframerate(
        sample_rate
    )

    bloque = 4096

    try:

        for inicio in range(
            0,
            total_samples,
            bloque
        ):

            fin = min(
                inicio + bloque,
                total_samples
            )

            datos = []

            for n in range(
                inicio,
                fin
            ):

                t = (
                    n
                    / sample_rate
                )

                # Cambio de acorde
                # cada 4 segundos.

                indice_acorde = int(
                    t / 4
                ) % len(acordes)

                f1, f2, f3 = (
                    acordes[
                        indice_acorde
                    ]
                )

                # Pad suave.

                pad = (

                    math.sin(
                        2
                        * math.pi
                        * f1
                        * t
                    )
                    * 0.18

                    +

                    math.sin(
                        2
                        * math.pi
                        * f2
                        * t
                    )
                    * 0.10

                    +

                    math.sin(
                        2
                        * math.pi
                        * f3
                        * t
                    )
                    * 0.07
                )

                # Bajo pulsante.

                pulso = (

                    math.sin(
                        2
                        * math.pi
                        * (
                            f1 / 2
                        )
                        * t
                    )
                    * 0.09
                )

                # Pulso rítmico muy suave.

                beat_pos = (
                    t % 1.0
                )

                perc = 0.0

                if beat_pos < 0.045:

                    perc = (
                        rng.uniform(
                            -1,
                            1
                        )
                        * 0.045
                        * (
                            1
                            -
                            beat_pos / 0.045
                        )
                    )

                # Pequeño brillo agudo.

                brillo = (

                    math.sin(
                        2
                        * math.pi
                        * (
                            f3 * 2
                        )
                        * t
                    )
                    * 0.018
                )

                valor = (
                    pad
                    + pulso
                    + perc
                    + brillo
                )

                # Fade in.

                if t < 2:

                    valor *= (
                        t / 2
                    )

                # Fade out.

                if t > duracion - 3:

                    valor *= (
                        (duracion - t)
                        / 3
                    )

                # Volumen final.

                valor *= 0.65

                valor = max(
                    -1.0,
                    min(
                        1.0,
                        valor
                    )
                )

                entero = int(
                    valor
                    * 32767
                )

                datos.append(
                    struct.pack(
                        "<h",
                        entero
                    )
                )

            wav.writeframes(
                b"".join(
                    datos
                )
            )

    finally:

        wav.close()

    print(
        "   ✅ Música original creada."
    )

    return ruta_salida


def obtener_musica():

    musica_local = (
        encontrar_musica_local()
    )

    if musica_local:

        print(
            "   🎵 Música local encontrada:"
        )

        print(
            f"      {musica_local}"
        )

        return musica_local

    ruta_generada = (
        "cache/musica_original.wav"
    )

    if os.path.exists(
        ruta_generada
    ):

        try:

            os.remove(
                ruta_generada
            )

        except:

            pass

    try:

        return generar_musica_original(
            ruta_generada,
            90
        )

    except Exception as e:

        print(
            f"   [!] No se pudo generar música: {e}"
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

        from googleapiclient.http import (
            MediaFileUpload
        )

        from google_auth_oauthlib.flow import (
            InstalledAppFlow
        )

        from google.auth.transport.requests import (
            Request
        )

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

        try:

            with open(
                "token_youtube.pickle",
                "rb"
            ) as token:

                credentials = pickle.load(
                    token
                )

        except Exception as e:

            print(
                f"   [!] Error leyendo token: {e}"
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

            try:

                credentials.refresh(
                    Request()
                )

            except Exception as e:

                print(
                    f"   [!] Error renovando token: {e}"
                )

                credentials = None

        if not credentials:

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

        try:

            with open(
                "token_youtube.pickle",
                "wb"
            ) as token:

                pickle.dump(
                    credentials,
                    token
                )

        except:

            pass

    try:

        youtube = (
            googleapiclient.discovery.build(
                "youtube",
                "v3",
                credentials=credentials
            )
        )

    except Exception as e:

        print(
            f"   [!] Error conectando con YouTube: {e}"
        )

        return False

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

        response = (
            request.execute()
        )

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
# IMÁGENES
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


def hash_imagen(
    ruta_imagen
):

    try:

        img = (
            Image.open(
                ruta_imagen
            )
            .convert("RGB")
        )

        img.thumbnail(
            (80, 80)
        )

        return hashlib.sha256(
            img.tobytes()
        ).hexdigest()

    except Exception:

        return None


def adaptar_imagen_vertical(
    ruta_imagen,
    foco_y=0.45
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

        w, h = img.size

        if (
            w < 200
            or h < 200
        ):

            return False

        # No ponemos fondos borrosos.
        #
        # La imagen ocupa TODO el 9:16.
        #
        # ImageOps.fit hace zoom/crop.

        img = ImageOps.fit(

            img,

            (
                ANCHO_VIDEO,
                ALTO_VIDEO
            ),

            method=Image.Resampling.LANCZOS,

            centering=(
                0.50,
                foco_y
            )
        )

        img.save(
            ruta_imagen,
            "JPEG",
            quality=95
        )

        return True

    except Exception as e:

        print(
            f"      [!] Error adaptando imagen: {e}"
        )

        return False


# ============================================================
# FUENTES
# ============================================================

def obtener_fuentes_subtitulo():

    return [

        "impact.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",

        "C:/Windows/Fonts/impact.ttf",

        "C:/Windows/Fonts/arialbd.ttf"
    ]


def cargar_fuente_subtitulo(
    texto,
    max_width=660
):

    imagen = Image.new(
        "RGB",
        (720, 200)
    )

    draw = ImageDraw.Draw(
        imagen
    )

    for size in range(
        76,
        40,
        -2
    ):

        for fuente in (
            obtener_fuentes_subtitulo()
        ):

            try:

                font = (
                    ImageFont.truetype(
                        fuente,
                        size
                    )
                )

                bbox = (
                    draw.textbbox(
                        (0, 0),
                        texto,
                        font=font,
                        stroke_width=4
                    )
                )

                width = (
                    bbox[2]
                    - bbox[0]
                )

                if width <= max_width:

                    return font

            except:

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

    if not lineas:

        lineas = [
            texto
        ]

    texto_fuente = max(
        lineas,
        key=len
    )

    font = (
        cargar_fuente_subtitulo(
            texto_fuente
        )
    )

    alturas = []

    for linea in lineas:

        bbox = (
            draw.textbbox(
                (0, 0),
                linea,
                font=font,
                stroke_width=4
            )
        )

        alturas.append(
            bbox[3] - bbox[1]
        )

    alto_total = (
        sum(alturas)
        +
        max(
            0,
            len(lineas) - 1
        )
        * 12
    )

    y = max(
        0,
        (
            400
            - alto_total
        )
        // 2
    )

    for linea in lineas:

        bbox = (
            draw.textbbox(
                (0, 0),
                linea,
                font=font,
                stroke_width=4
            )
        )

        w = (
            bbox[2]
            - bbox[0]
        )

        h = (
            bbox[3]
            - bbox[1]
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

        y += (
            h + 12
        )

    ruta_sub = (
        f"cache/subtitulo_{indice}.png"
    )

    img.save(
        ruta_sub
    )

    return ruta_sub


# ============================================================
# PUNTUACIÓN DE IMÁGENES
# ============================================================

def puntuacion_resultado(
    resultado,
    personaje,
    franquicia,
    identidad_visual,
    consulta
):

    campos = [

        "title",
        "url",
        "source",
        "image",
        "thumbnail"
    ]

    texto_resultado = " ".join(

        str(
            resultado.get(
                campo,
                ""
            )
        )

        for campo in campos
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

    franquicia_norm = (
        normalizar_para_comparar(
            franquicia
        )
    )

    identidad_norm = (
        normalizar_para_comparar(
            identidad_visual
        )
    )

    consulta_norm = (
        normalizar_para_comparar(
            consulta
        )
    )

    score = 0

    # ========================================================
    # PERSONAJE
    # ========================================================

    if personaje_norm:

        if personaje_norm in texto_resultado:

            score += 60

    for palabra in (
        palabras_importantes(
            personaje
        )
    ):

        if palabra in texto_resultado:

            score += 18

    # ========================================================
    # FRANQUICIA
    # ========================================================

    if franquicia_norm:

        if franquicia_norm in texto_resultado:

            score += 45

    # ========================================================
    # IDENTIDAD VISUAL
    # ========================================================

    identidad_palabras = (
        palabras_importantes(
            identidad_visual
        )
    )

    for palabra in identidad_palabras:

        if palabra in texto_resultado:

            score += 7

    # ========================================================
    # PALABRAS DE LA CONSULTA
    # ========================================================

    for palabra in (
        palabras_importantes(
            consulta_norm
        )[:12]
    ):

        if palabra in texto_resultado:

            score += 5

    # ========================================================
    # PENALIZACIONES
    # ========================================================

    malas = [

        # Animal / Wolverine animal
        "animal",
        "wildlife",
        "zoology",
        "zoological",
        "mammal",
        "mustelid",
        "badger",
        "weasel",
        "otter",
        "predator",
        "nature",

        # Deportes
        "sports",
        "football",
        "soccer",
        "basketball",
        "baseball",
        "hockey",
        "nfl",
        "nba",

        # Otros resultados
        "calendar",
        "schedule",
        "hotel",
        "restaurant",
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
        "forest",
        "landscape",
        "mountain",
        "ocean",
        "sea",
        "lake",
        "swamp"
    ]

    for palabra in malas:

        if palabra in texto_resultado:

            score -= 90

    # ========================================================
    # REGLA ESPECIAL:
    # SI ES MARVEL/DC, EXIGIMOS ALGUNA SEÑAL DE QUE ES
    # EL PERSONAJE Y NO OTRA COSA.
    # ========================================================

    if franquicia_norm in {
        "marvel",
        "dc"
    }:

        indicadores = [

            "marvel",
            "dc comics",
            "dc",
            "x men",
            "xmen",
            "superhero",
            "super hero",
            "comic",
            "comics",
            "logan",
            "hugh jackman"
        ]

        tiene_indicador = any(

            indicador in texto_resultado

            for indicador in indicadores
        )

        if tiene_indicador:

            score += 30

        else:

            score -= 70

    return score


# ============================================================
# CREAR CONSULTAS DE IMAGEN
# ============================================================

def crear_consultas_imagen(
    personaje,
    franquicia,
    identidad_visual,
    escena,
    es_apertura=False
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

    personaje = (
        limpiar_texto_busqueda(
            personaje
        )
    )

    franquicia = (
        limpiar_texto_busqueda(
            franquicia
        )
    )

    identidad_visual = (
        limpiar_texto_busqueda(
            identidad_visual
        )
    )

    busqueda_original = (
        limpiar_texto_busqueda(
            busqueda_original
        )
    )

    tema_visual = (
        limpiar_texto_busqueda(
            tema_visual
        )
    )

    prompt_emergencia = (
        limpiar_texto_busqueda(
            prompt_emergencia
        )
    )

    consultas = []

    # ========================================================
    # BLOQUE DE IDENTIDAD
    # ========================================================
    #
    # Esto evita el problema:
    #
    # Wolverine -> animal
    #
    # y fuerza:
    #
    # Marvel Wolverine X-Men superhero
    #
    # ========================================================

    identidad = (
        f"{franquicia} "
        f"{personaje} "
        f"{identidad_visual}"
    )

    # ========================================================
    # APERTURA
    # ========================================================

    if es_apertura:

        consultas.extend([

            f"{identidad} official character portrait",

            f"{identidad} Marvel Comics official art",

            f"{identidad} superhero full body art",

            f"{identidad} movie still",

            f"{identidad} X-Men movie character",

            f"{identidad} comic book character"
        ])

    else:

        # ====================================================
        # BÚSQUEDA EXACTA
        # ====================================================

        if busqueda_original:

            consultas.append(
                f"{identidad} "
                f"{busqueda_original}"
            )

            consultas.append(
                f"{identidad} "
                f"{busqueda_original} "
                f"comic"
            )

            consultas.append(
                f"{identidad} "
                f"{busqueda_original} "
                f"movie still"
            )

        # ====================================================
        # TEMA VISUAL
        # ====================================================

        if tema_visual:

            consultas.append(
                f"{identidad} "
                f"{tema_visual}"
            )

            consultas.append(
                f"{identidad} "
                f"{tema_visual} "
                f"official art"
            )

            consultas.append(
                f"{identidad} "
                f"{tema_visual} "
                f"comic"
            )

            consultas.append(
                f"{identidad} "
                f"{tema_visual} "
                f"movie"
            )

        # ====================================================
        # PROMPT DE EMERGENCIA
        # ====================================================

        if prompt_emergencia:

            consultas.append(
                f"{identidad} "
                f"{prompt_emergencia}"
            )

        # ====================================================
        # PALABRAS DE LA ESCENA
        # ====================================================

        palabras = (
            palabras_importantes(
                texto
            )
        )

        palabras = palabras[:6]

        if palabras:

            consultas.append(
                f"{identidad} "
                + " ".join(
                    palabras
                )
                + " comic"
            )

        # ====================================================
        # ÚLTIMO RECURSO
        # ====================================================

        consultas.extend([

            f"{identidad} official art",

            f"{identidad} comic art",

            f"{identidad} movie still"
        ])

    # ========================================================
    # ELIMINAR DUPLICADOS
    # ========================================================

    resultado = []

    vistas = set()

    for consulta in consultas:

        consulta = consulta.strip()

        clave = (
            normalizar_para_comparar(
                consulta
            )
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
# BUSCAR IMAGEN RELEVANTE
# ============================================================

async def buscar_imagen_relevante(
    personaje,
    franquicia,
    identidad_visual,
    escena,
    archivo_imagen,
    hashes_usados,
    urls_usadas,
    es_apertura=False
):

    consultas = (
        crear_consultas_imagen(
            personaje,
            franquicia,
            identidad_visual,
            escena,
            es_apertura
        )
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
    # HACER BÚSQUEDAS
    # ========================================================

    for numero_consulta, consulta in enumerate(
        consultas
    ):

        try:

            await asyncio.sleep(
                1.0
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

                score = (
                    puntuacion_resultado(

                        resultado,

                        personaje,

                        franquicia,

                        identidad_visual,

                        consulta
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
        "   [+] Candidatos totales: "
        f"{len(candidatos)}"
    )

    # ========================================================
    # PROBAR CANDIDATOS
    # ========================================================

    probados = 0

    for score, resultado, consulta in candidatos:

        if probados >= 50:

            break

        probados += 1

        url_foto = (
            resultado.get(
                "image"
            )
        )

        if not url_foto:

            continue

        # Umbral razonable.
        #
        # Ya no somos tan estrictos como antes.

        if score < 10:

            continue

        texto_url = (
            url_foto.lower()
        )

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

                timeout=12,

                allow_redirects=True
            )

            if r.status_code != 200:

                continue

            if len(r.content) < 7000:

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

            # =================================================
            # Intentamos detectar imágenes extremadamente
            # pequeñas antes del crop.
            # =================================================

            try:

                with Image.open(
                    archivo_imagen
                ) as temp_img:

                    w, h = (
                        temp_img.size
                    )

                    if (
                        w < 300
                        or h < 300
                    ):

                        continue

            except:

                continue

            # =================================================
            # CROP VERTICAL
            # =================================================

            # Para personajes intentamos dejar
            # un poco más de espacio arriba.

            if es_apertura:

                foco_y = 0.43

            else:

                foco_y = 0.45

            if not adaptar_imagen_vertical(
                archivo_imagen,
                foco_y
            ):

                continue

            hash_actual = (
                hash_imagen(
                    archivo_imagen
                )
            )

            if not hash_actual:

                continue

            if (
                hash_actual
                in hashes_usados
            ):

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
                "      Consulta: "
                f"{consulta}"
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
# JSON
# ============================================================

def extraer_json(
    texto
):

    if not texto:

        return None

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

        pass

    # Buscar el primer objeto JSON.

    inicio = texto.find(
        "{"
    )

    final = texto.rfind(
        "}"
    )

    if (
        inicio >= 0
        and final > inicio
    ):

        try:

            return json.loads(
                texto[
                    inicio:final + 1
                ]
            )

        except:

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

    personaje = (
        datos.get(
            "personaje"
        )
    )

    franquicia = (
        datos.get(
            "franquicia"
        )
    )

    identidad_visual = (
        datos.get(
            "identidad_visual"
        )
    )

    escenas = (
        datos.get(
            "escenas"
        )
    )

    if not personaje:

        print(
            "   [!] Falta personaje."
        )

        return False

    if not franquicia:

        print(
            "   [!] Falta franquicia."
        )

        return False

    if not identidad_visual:

        print(
            "   [!] Falta identidad_visual."
        )

        return False

    if not isinstance(
        escenas,
        list
    ):

        print(
            "   [!] Escenas no válidas."
        )

        return False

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

        campos = [

            "texto",
            "busqueda_internet",
            "tema_visual",
            "prompt_emergencia"
        ]

        for campo in campos:

            if not escena.get(
                campo
            ):

                print(
                    f"   [!] Escena "
                    f"{i + 1}: falta "
                    f"{campo}."
                )

                return False

    return True


# ============================================================
# NORMALIZAR DATOS DEL GUION
# ============================================================

def normalizar_guion(
    datos
):

    personaje = str(
        datos.get(
            "personaje",
            "Superhéroe"
        )
    ).strip()

    franquicia = str(
        datos.get(
            "franquicia",
            "Marvel"
        )
    ).strip()

    identidad_visual = str(
        datos.get(
            "identidad_visual",
            f"{franquicia} "
            f"{personaje} superhero"
        )
    ).strip()

    titulo = str(
        datos.get(
            "titulo_youtube",
            f"5 curiosidades de {personaje}"
        )
    ).strip()

    descripcion = str(
        datos.get(
            "descripcion_youtube",
            f"Cinco curiosidades sobre {personaje}."
        )
    ).strip()

    escenas = datos.get(
        "escenas",
        []
    )

    return {

        "personaje":
        personaje,

        "franquicia":
        franquicia,

        "identidad_visual":
        identidad_visual,

        "titulo_youtube":
        titulo,

        "descripcion_youtube":
        descripcion,

        "escenas":
        escenas
    }


# ============================================================
# PROGRAMA PRINCIPAL
# ============================================================

async def main():

    print(
        "============================================================"
    )

    print(
        "🤓 BOT FRiki — YOUTUBE SHORTS"
    )

    print(
        "============================================================"
    )

    # ========================================================
    # HISTORIAL
    # ========================================================

    print(
        "\n1. Revisando historial friki..."
    )

    historial = (
        leer_historial()
    )

    print(
        f"   Historial cargado: "
        f"{len(historial)} caracteres."
    )

    # ========================================================
    # PROMPT
    # ========================================================

    prompt = f"""

Eres un experto absoluto en Marvel, DC, cómics,
superhéroes, villanos y cultura friki.

Tu trabajo es crear un YouTube Short vertical
con EXACTAMENTE 6 escenas:

ESCENA 1 = APERTURA
ESCENAS 2-6 = CINCO CURIOSIDADES.

============================================================
HISTORIAL DE VÍDEOS YA PUBLICADOS
============================================================

{historial}

============================================================
REGLA FUNDAMENTAL DEL HISTORIAL
============================================================

Debes estudiar el historial antes de elegir
las curiosidades.

Si un personaje YA aparece en el historial,
puedes hacer una SEGUNDA PARTE sobre ese personaje.

Pero NO debes repetir ninguna de las curiosidades
que aparecen anteriormente para ese personaje.

Si haces una segunda parte:

- utiliza curiosidades diferentes
- utiliza otros cómics, versiones, poderes,
  historias, decisiones editoriales o detalles
- no repitas el mismo enfoque
- no reformules simplemente el mismo dato
- no hagas "la misma curiosidad con otras palabras"

El historial contiene las curiosidades exactas
que ya hemos contado.

Por ejemplo:

Si anteriormente Wolverine tuvo una curiosidad
sobre su esqueleto de adamantium,

NO vuelvas a hacer otra curiosidad que simplemente
explique otra vez que tiene adamantium.

Busca otra historia de Wolverine.

============================================================
ELECCIÓN DEL PERSONAJE
============================================================

Puedes utilizar:

- Marvel
- DC
- superhéroes
- villanos
- personajes secundarios
- versiones alternativas
- universos alternativos
- historias extrañas
- momentos oscuros
- poderes
- debilidades
- orígenes
- retcons
- decisiones editoriales
- rivalidades
- relaciones
- crossover
- personajes olvidados

No hagas vídeos aburridos con datos demasiado básicos.

Elige un personaje que permita contar cinco curiosidades
interesantes y diferentes.

============================================================
ESCENA 1 — APERTURA
============================================================

La primera escena debe decir INMEDIATAMENTE
de qué personaje estamos hablando.

Puede comenzar, por ejemplo, con:

"¿Sabías que Batman...?"

"Batman tiene una historia que casi nadie recuerda."

"5 cosas que probablemente no sabías sobre Wolverine."

"Wolverine esconde varios detalles que los fans
casuales probablemente desconocen."

NO copies literalmente estos ejemplos.

La apertura debe variar.

IMPORTANTE:

El espectador debe saber desde los primeros segundos
QUÉ PERSONAJE está viendo.

============================================================
CINCO CURIOSIDADES
============================================================

Después de la apertura deben existir EXACTAMENTE
cinco curiosidades.

Cada una debe aportar un dato diferente.

No repitas el mismo concepto.

============================================================
IMÁGENES
============================================================

Esto es MUY IMPORTANTE.

Las imágenes NO tienen que ser todas cómics.

Puedes utilizar:

- escenas de películas
- fotogramas de películas
- arte oficial
- ilustraciones oficiales
- portadas de cómics
- paneles de cómic
- concept art
- promo art
- imágenes oficiales
- dibujos relacionados con el personaje

La imagen debe estar relacionada con la escena.

NO utilices una imagen genérica del personaje
si la curiosidad habla de algo concreto.

Ejemplo:

Si hablas del traje negro de Spider-Man,
busca Spider-Man con el traje negro.

Si hablas de una transformación,
busca esa transformación.

Si hablas de una película,
puedes utilizar un fotograma de esa película.

Si hablas de una versión alternativa,
busca esa versión.

============================================================
MUY IMPORTANTE PARA MARVEL Y DC
============================================================

El campo identidad_visual debe identificar
inequívocamente al personaje.

Por ejemplo:

Wolverine:

"Marvel Comics X-Men Wolverine Logan superhero"

Spider-Man:

"Marvel Comics Spider-Man Peter Parker superhero"

Batman:

"DC Comics Batman Bruce Wayne superhero"

Joker:

"DC Comics Joker Batman villain"

Esto es FUNDAMENTAL.

NO escribas simplemente:

"Wolverine"

porque puede devolver el ANIMAL wolverine.

Siempre debe quedar claro que estamos hablando
del personaje de Marvel/DC.

============================================================
BÚSQUEDAS
============================================================

busqueda_internet debe estar EN INGLÉS.

Debe incluir:

1. identidad del personaje
2. franquicia
3. elemento visual exacto de la curiosidad

Ejemplo malo:

"comic art"

Ejemplo malo:

"Wolverine"

Ejemplo bueno:

"Marvel Wolverine X-Men Weapon X adamantium procedure"

Ejemplo bueno:

"Batman Zur En Arrh alternate personality comic"

Ejemplo bueno:

"Spider-Man black suit symbiote movie still"

============================================================
tema_visual
============================================================

tema_visual debe describir exactamente qué debería aparecer
en la imagen.

Ejemplo:

"Weapon X adamantium procedure"

"black symbiote suit"

"Batman Zur-En-Arrh alternate costume"

No escribas descripciones genéricas.

============================================================
prompt_emergencia
============================================================

Debe describir la imagen que debería generar una IA
si no encontramos una imagen adecuada en internet.

Debe incluir SIEMPRE al personaje.

============================================================
REGLAS CONTRA IMÁGENES INCORRECTAS
============================================================

No utilices:

- animales
- naturaleza
- paisajes
- deportes
- calendarios
- hoteles
- restaurantes
- noticias
- productos
- fotografías aleatorias
- personas aleatorias

Si el personaje se llama Wolverine,
NO debes devolver un animal.

Debe ser Wolverine de Marvel/X-Men.

============================================================
FORMATO OBLIGATORIO
============================================================

Devuelve SOLO JSON.

No añadas explicaciones.

El JSON debe tener exactamente esta estructura:

{{
  "personaje": "Nombre del personaje",

  "franquicia": "Marvel o DC",

  "identidad_visual":
  "Marvel Comics X-Men Wolverine Logan superhero",

  "titulo_youtube":
  "Título atractivo",

  "descripcion_youtube":
  "Descripción breve",

  "escenas": [

    {{
      "texto":
      "Texto de la apertura",

      "busqueda_internet":
      "Exact character identity + specific visual subject",

      "tema_visual":
      "Specific thing that must appear",

      "prompt_emergencia":
      "Exact character + exact visual situation"
    }},

    {{
      "texto":
      "Primera curiosidad",

      "busqueda_internet":
      "Exact character identity + specific visual subject",

      "tema_visual":
      "Specific thing that must appear",

      "prompt_emergencia":
      "Exact character + exact visual situation"
    }}

  ]
}}

IMPORTANTE:

Debe haber EXACTAMENTE 6 escenas.

1 apertura
+
5 curiosidades.

NO 7.

NO 8.

NO 5.

EXACTAMENTE 6.
"""


    # ========================================================
    # GENERAR GUION
    # ========================================================

    datos = None

    for intento in range(
        8
    ):

        try:

            print(
                "\n🧠 GENERANDO GUION — "
                f"INTENTO {intento + 1}/8"
            )

            chat_completion = (
                client
                .chat
                .completions
                .create(

                    messages=[

                        {
                            "role": "user",
                            "content": prompt
                        }

                    ],

                    model=MODELO_ELEGIDO,

                    temperature=0.75
                )
            )

            contenido = (
                chat_completion
                .choices[0]
                .message
                .content
            )

            datos = (
                extraer_json(
                    contenido
                )
            )

            if validar_guion(
                datos
            ):

                break

            datos = None

            print(
                "   [!] JSON inválido. "
                "Reintentando..."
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
            "\n❌ ERROR CRÍTICO:"
        )

        print(
            "No se pudo generar un guion válido."
        )

        return

    datos = (
        normalizar_guion(
            datos
        )
    )

    personaje = (
        datos[
            "personaje"
        ]
    )

    franquicia = (
        datos[
            "franquicia"
        ]
    )

    identidad_visual = (
        datos[
            "identidad_visual"
        ]
    )

    titulo_youtube = (
        datos[
            "titulo_youtube"
        ]
    )

    descripcion_youtube = (
        datos[
            "descripcion_youtube"
        ]
    )

    escenas = (
        datos[
            "escenas"
        ]
    )

    print(
        "\n✅ GUION LISTO"
    )

    print(
        f"   Personaje: {personaje}"
    )

    print(
        f"   Franquicia: {franquicia}"
    )

    print(
        f"   Identidad visual: "
        f"{identidad_visual}"
    )

    print(
        f"   Título: {titulo_youtube}"
    )

    print(
        f"   Escenas: {len(escenas)}"
    )

    # ========================================================
    # HASHES / URLS
    # ========================================================

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()

    clips_de_video = []

    # ========================================================
    # CREAR ESCENAS
    # ========================================================

    for i, escena in enumerate(
        escenas
    ):

        print(
            "\n============================================================"
        )

        print(
            f"ESCENA {i + 1}/{TOTAL_ESCENAS}"
        )

        print(
            "============================================================"
        )

        texto = (
            escena[
                "texto"
            ]
        )

        tema_visual = (
            escena[
                "tema_visual"
            ]
        )

        busqueda = (
            escena[
                "busqueda_internet"
            ]
        )

        print(
            f"Texto: {texto}"
        )

        print(
            f"Tema visual: {tema_visual}"
        )

        print(
            f"Búsqueda: {busqueda}"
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
            "\n🎙️ Generando voz..."
        )

        comunicador = (
            edge_tts.Communicate(

                texto,

                "es-ES-AlvaroNeural",

                rate="+10%",

                pitch="+0Hz"
            )
        )

        await comunicador.save(
            archivo_audio
        )

        # ====================================================
        # IMAGEN INTERNET
        # ====================================================

        es_apertura = (
            i == 0
        )

        imagen_descargada = (
            await buscar_imagen_relevante(

                personaje,

                franquicia,

                identidad_visual,

                escena,

                archivo_imagen,

                hashes_imagenes_usadas,

                urls_imagenes_usadas,

                es_apertura
            )
        )

        # ====================================================
        # PLAN B — IA
        # ====================================================

        if not imagen_descargada:

            print(
                "\n   🧠 PLAN B: "
                "GENERANDO IMAGEN CON IA..."
            )

            prompt_emergencia = (
                escena[
                    "prompt_emergencia"
                ]
            )

            prompt_final = (

                f"{prompt_emergencia}. "

                f"The main subject MUST clearly be "
                f"{identidad_visual}. "

                f"The image must visually represent: "
                f"{tema_visual}. "

                "The character must be clearly visible. "

                "Do not create an animal. "

                "Do not create wildlife. "

                "Do not create a generic landscape. "

                "Do not create sports imagery. "

                "Do not create random people. "

                "Do not create an unrelated scene. "

                "Use cinematic superhero composition. "

                "The subject should fill most of the frame. "

                "Vertical 9:16 composition. "

                "High quality official-style superhero artwork."
            )

            url_img = (

                "https://image.pollinations.ai/prompt/"

                f"{urllib.parse.quote(prompt_final)}"

                "?width=720"

                "&height=1280"

                "&nologo=true"

                "&model=flux"
            )

            for intento_img in range(
                3
            ):

                try:

                    print(
                        f"   [>] Intento IA "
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

                    if (
                        r.status_code
                        == 200
                    ):

                        with open(
                            archivo_imagen,
                            "wb"
                        ) as f:

                            f.write(
                                r.content
                            )

                        if imagen_valida(
                            archivo_imagen
                        ):

                            adaptar_imagen_vertical(
                                archivo_imagen,
                                0.45
                            )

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
                        "   [!] Error imagen IA: "
                        f"{e}"
                    )

                    await asyncio.sleep(
                        2
                    )

        # ====================================================
        # SI NO HAY IMAGEN
        # ====================================================

        if not imagen_descargada:

            print(
                "\n❌ No se pudo conseguir "
                f"una imagen válida para "
                f"la escena {i + 1}."
            )

            print(
                "❌ NO se publicará un vídeo "
                "con imágenes incorrectas."
            )

            return

        # ====================================================
        # AUDIO DE LA VOZ
        # ====================================================

        clip_audio = (
            AudioFileClip(
                archivo_audio
            )
        )

        duracion_total = (
            clip_audio.duration
        )

        palabras = (
            texto.split()
        )

        # Subtítulos de 3 palabras
        # aproximadamente.

        chunks = [

            " ".join(
                palabras[
                    j:j + 3
                ]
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
            )
            .with_duration(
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

    if (
        len(clips_de_video)
        != TOTAL_ESCENAS
    ):

        print(
            "❌ ERROR: Solo se generaron "
            f"{len(clips_de_video)} escenas."
        )

        return

    # ========================================================
    # ENSAMBLAJE
    # ========================================================

    print(
        "\n🎬 Ensamblando vídeo final..."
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

    print(
        "\n🎵 Preparando música..."
    )

    musica_path = (
        obtener_musica()
    )

    if musica_path:

        try:

            musica_audio = (
                AudioFileClip(
                    musica_path
                )
            )

            # Música bastante baja para
            # que la voz siga mandando.

            musica_audio = (
                musica_audio
                .with_volume_scaled(
                    0.055
                )
            )

            # La música generada dura 90 segundos,
            # suficiente para un Short.
            #
            # Si una pista local es más corta,
            # la dejamos hasta donde llegue
            # para evitar errores.

            if (
                musica_audio.duration
                > video_final.duration
            ):

                musica_audio = (
                    musica_audio
                    .with_duration(
                        video_final.duration
                    )
                )

            print(
                "   🎵 Música añadida."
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

            else:

                video_final = (
                    video_final
                    .with_audio(
                        musica_audio
                    )
                )

        except Exception as e:

            print(
                f"   [!] No se pudo añadir música: {e}"
            )

    else:

        print(
            "   ⚠️ No se pudo generar música."
        )

        print(
            "   🔇 Vídeo sin música."
        )

    # ========================================================
    # NOMBRE DEL ARCHIVO
    # ========================================================

    titulo_limpio = re.sub(

        r'[\\/*?:"<>|]',

        "",

        titulo_youtube
    )

    titulo_limpio = re.sub(
        r"\s+",
        "_",
        titulo_limpio
    )

    titulo_limpio = (
        titulo_limpio[
            :100
        ]
    )

    archivo_final = (

        f"video/"

        f"{titulo_limpio}_"

        f"{random.randint(1000,9999)}"

        ".mp4"
    )

    # ========================================================
    # RENDER
    # ========================================================

    print(
        "\n============================================================"
    )

    print(
        "🎬 RENDERIZANDO VÍDEO"
    )

    print(
        "============================================================"
    )

    try:

        video_final.write_videofile(

            archivo_final,

            fps=FPS,

            codec="libx264",

            audio_codec="aac",

            preset="medium",

            threads=2
        )

    except Exception as e:

        print(
            f"\n❌ Error renderizando vídeo: {e}"
        )

        try:

            video_final.close()

        except:

            pass

        return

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

        guardar_historial(

            personaje,

            franquicia,

            titulo_youtube,

            escenas
        )

    else:

        print(
            "\n❌ El vídeo no se añadió "
            "al historial porque "
            "YouTube no confirmó "
            "la publicación."
        )

    print(
        "\n============================================================"
    )

    print(
        "🏁 PROCESO TERMINADO"
    )

      

# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )