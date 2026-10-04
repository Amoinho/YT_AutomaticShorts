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

# PON AQUÍ TU API KEY ACTUAL DE GROQ
GROQ_API_KEY = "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"

client = Groq(api_key=GROQ_API_KEY)

MODELO_ELEGIDO = "openai/gpt-oss-120b"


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
        "png"
    }

    return [
        p
        for p in palabras
        if len(p) >= 3
        and p not in ignorar
    ]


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

        if datos.get("resultCount", 0) > 0:

            resultados = datos["results"]

            random.shuffle(resultados)

            for pista in resultados:

                if "previewUrl" in pista:

                    return pista["previewUrl"]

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
# FUENTES PARA SUBTÍTULOS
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


    # Encontramos una fuente suficientemente grande.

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
# RELEVANCIA DE RESULTADO
# ============================================================

def puntuacion_resultado(
    resultado,
    personaje,
    consulta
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


    # ========================================================
    # PERSONAJE / TEMA
    # ========================================================

    if personaje_norm:

        if personaje_norm in texto_resultado:

            score += 50


    for palabra in palabras_personaje:

        if palabra in texto_resultado:

            score += 15


    # ========================================================
    # CONCEPTOS DE LA ESCENA
    # ========================================================

    for palabra in palabras_consulta:

        if palabra in texto_resultado:

            score += 5


    # ========================================================
    # PENALIZACIONES MUY IMPORTANTES
    # ========================================================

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
        "poster",
        "product",
        "shopping",
        "store"
    ]


    for palabra in palabras_malas:

        if palabra in texto_resultado:

            score -= 100


    # Resultados demasiado genéricos.

    genericos = [

        "nature",
        "forest",
        "landscape",
        "mountain",
        "ocean",
        "sea",
        "lake",
        "swamp",
        "background",
        "wallpaper",
        "abstract"
    ]


    for palabra in genericos:

        if palabra in texto_resultado:

            score -= 12


    return score


# ============================================================
# CREAR CONSULTAS ALTERNATIVAS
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


    consultas = []


    # --------------------------------------------------------
    # 1. LA BÚSQUEDA ORIGINAL
    # --------------------------------------------------------

    if busqueda_original:

        consultas.append(
            f"{personaje} {busqueda_original}"
        )


    # --------------------------------------------------------
    # 2. PERSONAJE + BÚSQUEDA + COMIC
    # --------------------------------------------------------

    if busqueda_original:

        consultas.append(
            f'"{personaje}" {busqueda_original} comic'
        )


    # --------------------------------------------------------
    # 3. PERSONAJE + PROMPT VISUAL
    # --------------------------------------------------------

    if prompt_emergencia:

        consultas.append(
            f'"{personaje}" {prompt_emergencia}'
        )


    # --------------------------------------------------------
    # 4. PERSONAJE + PALABRAS DEL TEXTO
    # --------------------------------------------------------

    palabras = palabras_importantes(
        texto
    )


    palabras = palabras[:6]


    if palabras:

        consultas.append(
            f'"{personaje}" '
            + " ".join(palabras)
            + " comic"
        )


    # --------------------------------------------------------
    # 5. BÚSQUEDA PURAMENTE DEL PERSONAJE
    # --------------------------------------------------------

    consultas.append(
        f'"{personaje}" comic character'
    )


    # Eliminar duplicados.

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
# BUSCAR IMAGEN RELEVANTE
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
    # HACEMOS VARIAS BÚSQUEDAS
    # ========================================================

    for numero_consulta, consulta in enumerate(
        consultas
    ):

        try:

            await asyncio.sleep(
                1.5
            )


            buscador = DDGS()


            # Intentamos usar los parámetros modernos.
            # Si una versión antigua no los soporta,
            # hacemos fallback.

            try:

                resultados = list(
                    buscador.images(

                        consulta,

                        region="us-en",

                        safesearch="off",

                        max_results=30,

                        page=1,

                        backend="duckduckgo",

                        type_image="photo"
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
                f"   [+] Búsqueda {numero_consulta + 1}: "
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

                    consulta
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


    # ========================================================
    # ORDENAR LOS RESULTADOS
    # ========================================================

    candidatos.sort(
        key=lambda x: x[0],
        reverse=True
    )


    print(
        f"   [+] Candidatos totales: "
        f"{len(candidatos)}"
    )


    # ========================================================
    # PROBAR LOS MEJORES
    # ========================================================

    probados = 0


    for score, resultado, consulta in candidatos:

        if probados >= 35:

            break


        probados += 1


        url_foto = resultado.get(
            "image"
        )


        if not url_foto:

            continue


        # Nunca aceptar resultados con score muy bajo.

        if score < 8:

            continue


        # Evitar dominios sospechosos.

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
                f"{resultado.get('title', '')[:80]}"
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
                    "image/avif,image/webp,image/apng,"
                    "image/svg+xml,image/*,*/*;q=0.8",

                    "Referer":
                    "https://www.google.com/"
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


            # ------------------------------------------------
            # Imagen aceptada
            # ------------------------------------------------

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
                f"      Título: "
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
# JSON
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


    escenas = datos.get(
        "escenas"
    )


    if not isinstance(
        escenas,
        list
    ):

        return False


    if len(escenas) != 7:

        print(
            f"   [!] La IA generó "
            f"{len(escenas)} escenas. "
            "Se necesitan exactamente 7."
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


    return True


# ============================================================
# PROGRAMA PRINCIPAL
# ============================================================

async def main():

    print(
        "1. Revisando historial friki..."
    )


    ruta_historial = (
        "historial/historial_friki.txt"
    )


    temas_usados = ""


    if os.path.exists(
        ruta_historial
    ):

        with open(
            ruta_historial,
            "r",
            encoding="utf-8"
        ) as f:

            temas_usados = f.read()


    if not temas_usados:

        temas_usados = (
            "Ninguno todavía."
        )


    # ========================================================
    # PROMPT
    # ========================================================

    prompt = f"""

Eres un experto absoluto en Marvel, DC, cómics,
superhéroes y cultura friki.

Tu trabajo es crear un vídeo vertical para YouTube Shorts
con una curiosidad muy interesante.

HISTORIAL:

{temas_usados}

No repitas temas ni curiosidades ya utilizados.

IMPORTANTE:

El vídeo tendrá EXACTAMENTE 7 escenas.

Cada escena tendrá:

1. texto
2. busqueda_internet
3. prompt_emergencia

La información debe ser interesante, sorprendente
y adecuada para un Short.

La primera escena debe enganchar inmediatamente.

No empieces con "Hola".

No empieces con "Hoy vamos a hablar de".

Empieza directamente con la curiosidad.

============================================================
REGLA MUY IMPORTANTE PARA LAS IMÁGENES
============================================================

Las búsquedas de imágenes son FUNDAMENTALES.

Cada imagen tiene que representar visualmente
lo que se está contando EN ESA ESCENA.

NO hagas búsquedas genéricas.

NO pongas simplemente:

"comic art"

"superhero wallpaper"

"marvel character"

"dark comic"

La búsqueda debe incluir SIEMPRE el nombre exacto
del personaje o tema.

Además debe incluir el elemento concreto
que se está explicando.

Ejemplo malo:

"dark comic art"

Ejemplo bueno:

"Abigail Arcane Swamp Thing transformation comic"

Ejemplo bueno:

"Batman Zur-En-Arrh alternate personality comic"

Ejemplo bueno:

"Spider-Man black suit symbiote comic panel"

Si una escena habla de una transformación,
busca la transformación.

Si habla de un traje,
busca el traje.

Si habla de una versión alternativa,
busca esa versión.

Si habla de una batalla,
busca esa batalla.

Si habla de una debilidad,
busca una representación visual relacionada
con esa debilidad.

La búsqueda debe estar EN INGLÉS.

Debe tener entre 5 y 10 palabras.

El nombre del personaje o tema debe aparecer
explícitamente dentro de busqueda_internet.

prompt_emergencia también debe contener
el nombre del personaje o tema.

Nunca generes una búsqueda que pueda devolver
deportes, calendarios, paisajes genéricos,
naturaleza, noticias, hoteles o productos.

============================================================
FORMATO OBLIGATORIO
============================================================

Devuelve SOLO JSON.

Exactamente:

{{
  "personaje": "Nombre exacto del personaje o tema",

  "titulo_youtube":
  "Título corto y atractivo",

  "descripcion_youtube":
  "Descripción breve",

  "resumen_curiosidades":
  "Resumen",

  "escenas": [

    {{
      "texto":
      "Texto de voz en off en español.",

      "busqueda_internet":
      "Exact character/topic name + specific visual subject in English",

      "prompt_emergencia":
      "Exact character/topic name + specific visual description in English, comic book style"
    }}

  ]
}}

RECUERDA:

EXACTAMENTE 7 ESCENAS.

NO 6.

NO 8.

NO 5.

EXACTAMENTE 7.

"""


    # ========================================================
    # GENERAR GUION
    # ========================================================

    datos = None


    for intento in range(5):

        try:

            print(
                f"-> Generando guion con "
                f"{MODELO_ELEGIDO} "
                f"(Intento {intento + 1}/5)..."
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

                    temperature=0.75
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

                break


            datos = None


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
            "válido de 7 escenas."
        )

        return


    personaje = datos.get(
        "personaje",
        "Superhéroe"
    )


    titulo_youtube = datos.get(
        "titulo_youtube",
        f"El secreto de {personaje}"
    )


    descripcion_youtube = datos.get(
        "descripcion_youtube",
        f"Una curiosidad sobre {personaje}."
    )


    titulo_limpio = re.sub(
        r'[\\/*?:"<>|]',
        "",
        personaje
    ).replace(
        " ",
        "_"
    )


    print(
        f"\n¡Guion listo!"
    )

    print(
        f"Personaje: {personaje}"
    )

    print(
        f"Título: {titulo_youtube}"
    )


    # ========================================================
    # CREAR 7 ESCENAS
    # ========================================================

    clips_de_video = []


    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()


    for i, escena in enumerate(
        datos["escenas"]
    ):

        print(
            f"\n--- Preparando escena "
            f"{i + 1}/7 ---"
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

                urls_imagenes_usadas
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


            prompt_emergencia = (
                escena[
                    "prompt_emergencia"
                ]
            )


            prompt_final = (

                f"{prompt_emergencia}. "

                f"The main subject MUST clearly be "
                f"{personaje}. "

                "Show the exact character or subject "
                "being discussed in this scene. "

                "Do not create a generic landscape. "

                "Do not create an empty environment. "

                "Do not create sports imagery. "

                "Do not create calendars. "

                "Do not create random people. "

                "Vertical 9:16 composition. "

                "Highly detailed comic book artwork."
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

                    r = requests.get(
                        url_img,
                        headers={
                            "User-Agent":
                            "Mozilla/5.0"
                        },
                        timeout=30
                    )


                    if r.status_code == 200:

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
                                archivo_imagen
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
                                    "   [+] "
                                    "Imagen IA válida."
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
        # SI NO TENEMOS IMAGEN, ABORTAMOS ESA EJECUCIÓN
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

    if len(clips_de_video) != 7:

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
        "\n¡Ensamblando el vídeo final..."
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
                    < video_final.duration
                ):

                    repeticiones = int(

                        video_final.duration
                        /
                        musica_audio.duration
                    ) + 1


                    musica_audio = (
                        concatenate_videoclips(
                            []
                        )
                        if False
                        else musica_audio
                    )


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
    # EXPORTAR
    # ========================================================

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
            "YouTube no confirmó la publicación."
        )


# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )