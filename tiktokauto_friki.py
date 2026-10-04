import os
import sys
import json
import asyncio
import urllib.parse
import requests
import random
import hashlib
import re
import textwrap

import edge_tts
from groq import Groq
from PIL import Image, ImageDraw, ImageFont
from ddgs import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    CompositeVideoClip,
    CompositeAudioClip,
    concatenate_videoclips
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

# PEGA AQUÍ TU NUEVA API KEY DE GROQ
GROQ_API_KEY = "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"

MODELO_ELEGIDO = "openai/gpt-oss-120b"

client = Groq(
    api_key=GROQ_API_KEY
)


# ============================================================
# CARPETAS
# ============================================================

os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)


# ============================================================
# UTILIDADES DE TEXTO
# ============================================================

def normalizar_texto(texto):
    if not texto:
        return ""

    texto = str(texto).lower()

    cambios = {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ü": "u",
        "ñ": "n"
    }

    for viejo, nuevo in cambios.items():
        texto = texto.replace(viejo, nuevo)

    texto = re.sub(
        r"[^a-z0-9]+",
        " ",
        texto
    )

    return re.sub(
        r"\s+",
        " ",
        texto
    ).strip()


def limpiar_busqueda(texto):
    if not texto:
        return ""

    texto = str(texto)

    texto = re.sub(
        r"[^\w\s'\-]",
        " ",
        texto,
        flags=re.UNICODE
    )

    return re.sub(
        r"\s+",
        " ",
        texto
    ).strip()


def palabras_clave(texto):
    texto = normalizar_texto(texto)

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
        "cover",
        "covers",
        "wallpaper",
        "hd",
        "4k",
        "marvel",
        "dc"
    }

    return [
        palabra
        for palabra in texto.split()
        if len(palabra) >= 3
        and palabra not in ignorar
    ]


# ============================================================
# MÚSICA
# ============================================================

def obtener_musica_friki():

    busqueda = "epic superhero soundtrack"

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
                "User-Agent": "Mozilla/5.0"
            }
        )

        datos = respuesta.json()

        resultados = datos.get(
            "results",
            []
        )

        random.shuffle(resultados)

        for pista in resultados:
            if pista.get("previewUrl"):
                return pista["previewUrl"]

    except Exception as e:
        print(
            f"   [!] Música no disponible: {e}"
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

    except ImportError:
        print(
            "[!] Faltan dependencias de YouTube."
        )
        return False

    print(
        "   [+] Conectando con la API de YouTube..."
    )

    scopes = [
        "https://www.googleapis.com/auth/youtube.upload"
    ]

    credentials = None

    if os.path.exists(
        "token_youtube.pickle"
    ):
        with open(
            "token_youtube.pickle",
            "rb"
        ) as archivo:
            credentials = pickle.load(
                archivo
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
                    scopes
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
        ) as archivo:
            pickle.dump(
                credentials,
                archivo
            )

    youtube = (
        googleapiclient.discovery.build(
            "youtube",
            "v3",
            credentials=credentials
        )
    )

    print(
        "   [+] Subiendo vídeo a YouTube..."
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

        video_id = response["id"]

        print(
            "🎉 ¡VÍDEO PUBLICADO EN YOUTUBE!"
        )

        print(
            f"https://youtube.com/shorts/{video_id}"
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

def adaptar_imagen_vertical(
    ruta_imagen
):

    try:

        imagen = Image.open(
            ruta_imagen
        )

        imagen.load()

        if imagen.mode != "RGB":
            imagen = imagen.convert(
                "RGB"
            )

        objetivo = 720 / 1280

        ancho, alto = imagen.size

        if ancho <= 0 or alto <= 0:
            return False

        proporcion = ancho / alto

        if proporcion > objetivo:

            nuevo_ancho = int(
                objetivo * alto
            )

            izquierda = (
                ancho - nuevo_ancho
            ) // 2

            imagen = imagen.crop(
                (
                    izquierda,
                    0,
                    izquierda + nuevo_ancho,
                    alto
                )
            )

        else:

            nuevo_alto = int(
                ancho / objetivo
            )

            arriba = (
                alto - nuevo_alto
            ) // 2

            imagen = imagen.crop(
                (
                    0,
                    arriba,
                    ancho,
                    arriba + nuevo_alto
                )
            )

        imagen = imagen.resize(
            (720, 1280),
            Image.Resampling.LANCZOS
        )

        imagen.save(
            ruta_imagen,
            "JPEG",
            quality=95
        )

        return True

    except Exception:
        return False


def imagen_valida(
    ruta_imagen
):

    try:
        with Image.open(
            ruta_imagen
        ) as imagen:
            imagen.verify()

        return True

    except Exception:
        return False


def hash_imagen(
    ruta_imagen
):

    try:

        imagen = Image.open(
            ruta_imagen
        ).convert(
            "RGB"
        )

        imagen = imagen.resize(
            (64, 64)
        )

        return hashlib.sha256(
            imagen.tobytes()
        ).hexdigest()

    except Exception:
        return None


# ============================================================
# CONSULTAS DE IMAGEN
# ============================================================

def construir_consultas_imagen(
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

    emergencia = limpiar_busqueda(
        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    consultas = []

    if busqueda:

        consultas.append(
            f'"{personaje}" {busqueda}'
        )

        consultas.append(
            f'"{personaje}" {busqueda} Marvel comic'
        )

    if emergencia:

        consultas.append(
            f'"{personaje}" {emergencia}'
        )

    consultas.append(
        f'"{personaje}" Marvel comic character'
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


def puntuacion_imagen(
    resultado,
    personaje,
    consulta
):

    texto = " ".join(
        str(
            resultado.get(
                campo,
                ""
            )
        )
        for campo in (
            "title",
            "url",
            "source",
            "image",
            "thumbnail"
        )
    )

    texto = normalizar_texto(
        texto
    )

    personaje_normalizado = (
        normalizar_texto(
            personaje
        )
    )

    tokens_personaje = palabras_clave(
        personaje
    )

    tokens_consulta = palabras_clave(
        consulta
    )

    score = 0

    # --------------------------------------------------------
    # PERSONAJE
    # --------------------------------------------------------

    personaje_encontrado = False

    if (
        personaje_normalizado
        and personaje_normalizado in texto
    ):
        score += 60
        personaje_encontrado = True

    elif tokens_personaje:

        coincidencias = sum(
            1
            for token in tokens_personaje
            if token in texto
        )

        if (
            len(tokens_personaje) == 1
            and coincidencias >= 1
        ):
            score += 45
            personaje_encontrado = True

        elif (
            len(tokens_personaje) > 1
            and coincidencias >= 2
        ):
            score += 45
            personaje_encontrado = True

    if not personaje_encontrado:
        score -= 80

    # --------------------------------------------------------
    # TEMA DE LA ESCENA
    # --------------------------------------------------------

    for token in tokens_consulta:

        if token in texto:
            score += 6

    # --------------------------------------------------------
    # COSAS QUE NO QUEREMOS
    # --------------------------------------------------------

    basura = {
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
        "finance",
        "stocks",
        "stock",
        "weather",
        "news",
        "advertisement",
        "advertising",
        "banner",
        "product",
        "shopping",
        "store",
        "coupon",
        "sale"
    }

    for palabra in basura:

        if palabra in texto:
            score -= 120

    # --------------------------------------------------------
    # RESULTADOS DEMASIADO GENÉRICOS
    # --------------------------------------------------------

    generico = {
        "nature",
        "forest",
        "landscape",
        "mountain",
        "ocean",
        "sea",
        "lake",
        "swamp",
        "abstract",
        "background"
    }

    for palabra in generico:

        if palabra in texto:
            score -= 15

    return score


def descargar_imagen(
    url,
    ruta
):

    try:

        respuesta = requests.get(
            url,
            timeout=12,
            allow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 "
                    "(X11; Linux x86_64) "
                    "AppleWebKit/537.36 "
                    "(KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"
                ),
                "Accept": (
                    "image/avif,image/webp,"
                    "image/apng,image/*,*/*;q=0.8"
                ),
                "Referer": "https://www.bing.com/"
            }
        )

        if respuesta.status_code != 200:
            return False

        if len(respuesta.content) < 7000:
            return False

        with open(
            ruta,
            "wb"
        ) as archivo:
            archivo.write(
                respuesta.content
            )

        if not imagen_valida(
            ruta
        ):
            return False

        return adaptar_imagen_vertical(
            ruta
        )

    except Exception:
        return False


def buscar_imagen_relevante(
    personaje,
    escena,
    ruta_imagen,
    hashes_usados,
    urls_usadas
):

    consultas = construir_consultas_imagen(
        personaje,
        escena
    )

    print(
        "\n   🔎 Búsquedas de imágenes:"
    )

    for consulta in consultas:
        print(
            f"      - {consulta}"
        )

    candidatos = []

    # ========================================================
    # BÚSQUEDA PRINCIPAL: BING
    # ========================================================

    for indice, consulta in enumerate(
        consultas
    ):

        try:

            print(
                f"   🔍 Buscando con Bing "
                f"({indice + 1}/{len(consultas)})..."
            )

            buscador = DDGS(
                timeout=15
            )

            resultados = buscador.images(
                query=consulta,
                region="us-en",
                safesearch="off",
                max_results=30,
                page=1,
                backend="bing"
            )

            for resultado in resultados:

                url_imagen = resultado.get(
                    "image"
                )

                url_thumbnail = resultado.get(
                    "thumbnail"
                )

                if not url_imagen and not url_thumbnail:
                    continue

                score = puntuacion_imagen(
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
                f"   [!] Error Bing: {e}"
            )

            continue

    # ========================================================
    # ORDENAR
    # ========================================================

    candidatos.sort(
        key=lambda item: item[0],
        reverse=True
    )

    print(
        f"   [+] Candidatos encontrados: "
        f"{len(candidatos)}"
    )

    # ========================================================
    # DESCARGAR LOS MEJORES
    # ========================================================

    probados = 0

    for score, resultado, consulta in candidatos:

        if probados >= 40:
            break

        probados += 1

        # Necesitamos una puntuación razonable.
        if score < 20:
            continue

        titulo = resultado.get(
            "title",
            ""
        )

        print(
            f"   [>] Probando "
            f"score={score}: {titulo[:90]}"
        )

        urls = []

        if resultado.get("image"):
            urls.append(
                resultado["image"]
            )

        if resultado.get("thumbnail"):
            urls.append(
                resultado["thumbnail"]
            )

        vistas_urls = set()

        for url in urls:

            if not url:
                continue

            if url in vistas_urls:
                continue

            vistas_urls.add(
                url
            )

            if url in urls_usadas:
                continue

            if any(
                basura in url.lower()
                for basura in (
                    "doubleclick",
                    "tracking",
                    "analytics",
                    "advert"
                )
            ):
                continue

            if descargar_imagen(
                url,
                ruta_imagen
            ):

                hash_actual = hash_imagen(
                    ruta_imagen
                )

                if not hash_actual:
                    continue

                if hash_actual in hashes_usados:
                    continue

                hashes_usados.add(
                    hash_actual
                )

                urls_usadas.add(
                    url
                )

                print(
                    "   ✅ IMAGEN WEB ACEPTADA"
                )

                print(
                    f"      Score: {score}"
                )

                print(
                    f"      Título: {titulo}"
                )

                print(
                    f"      Consulta: {consulta}"
                )

                return True

    print(
        "   ❌ Bing no devolvió "
        "una imagen suficientemente relevante."
    )

    return False


# ============================================================
# SUBTÍTULOS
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


def obtener_fuente(
    texto,
    ancho_maximo=660
):

    lienzo = ImageDraw.Draw(
        Image.new(
            "RGB",
            (720, 200)
        )
    )

    for tamano in range(
        76,
        42,
        -2
    ):

        for ruta in fuentes_subtitulo():

            try:

                fuente = ImageFont.truetype(
                    ruta,
                    tamano
                )

                bbox = lienzo.textbbox(
                    (0, 0),
                    texto,
                    font=fuente
                )

                ancho = (
                    bbox[2]
                    - bbox[0]
                )

                if ancho <= ancho_maximo:
                    return fuente

            except Exception:
                continue

    return ImageFont.load_default()


def crear_imagen_subtitulo(
    texto,
    identificador
):

    imagen = Image.new(
        "RGBA",
        (720, 400),
        (0, 0, 0, 0)
    )

    dibujo = ImageDraw.Draw(
        imagen
    )

    lineas = textwrap.wrap(
        texto,
        width=18
    )

    referencia = (
        max(
            lineas,
            key=len
        )
        if lineas
        else texto
    )

    fuente = obtener_fuente(
        referencia
    )

    alturas = []

    for linea in lineas:

        bbox = dibujo.textbbox(
            (0, 0),
            linea,
            font=fuente,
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

        bbox = dibujo.textbbox(
            (0, 0),
            linea,
            font=fuente,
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
            720 - ancho
        ) / 2

        dibujo.text(
            (x, y),
            linea,
            font=fuente,
            fill="#FFEA00",
            stroke_width=4,
            stroke_fill="black"
        )

        y += alto + 12

    ruta = (
        f"cache/subtitulo_{identificador}.png"
    )

    imagen.save(
        ruta
    )

    return ruta


# ============================================================
# JSON DE GROQ
# ============================================================

def extraer_json(
    texto
):

    try:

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

        return json.loads(
            limpio
        )

    except Exception:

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
            f"   [!] Groq devolvió "
            f"{len(escenas)} escenas."
        )

        return False

    for escena in escenas:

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
# GENERAR GUIÓN
# ============================================================

def construir_prompt(
    historial
):

    return f"""
Eres un experto absoluto en Marvel, DC,
superhéroes, villanos, cómics y cultura friki.

Crea un YouTube Short muy adictivo.

HISTORIAL YA UTILIZADO:
{historial}

No repitas temas ni curiosidades.

==================================================
REGLA PRINCIPAL
==================================================

El vídeo debe tener EXACTAMENTE 7 escenas.

==================================================
IMÁGENES
==================================================

Cada escena tendrá una búsqueda de imagen específica.

La búsqueda debe estar en INGLÉS.

Debe mencionar siempre el personaje o tema exacto.

Debe describir EXACTAMENTE lo que se está narrando.

NO hagas búsquedas genéricas.

MAL:
"dark comic art"

BIEN:
"Deadpool New Mutants 98 first appearance comic cover"

BIEN:
"Batman Zur En Arrh alternate personality comic"

BIEN:
"Spider-Man black suit symbiote first appearance comic"

La búsqueda debe representar visualmente la escena.

No inventes búsquedas de:
- deportes
- calendarios
- hockey
- fútbol
- paisajes
- naturaleza
- hoteles
- noticias
- productos

El campo prompt_emergencia también debe estar
en inglés y describir visualmente el contenido exacto.

==================================================
FORMATO
==================================================

Devuelve SOLO JSON.

{{
  "personaje": "Nombre exacto",
  "titulo_youtube": "Título corto",
  "descripcion_youtube": "Descripción breve",
  "resumen_curiosidades": "Resumen",
  "escenas": [
    {{
      "texto": "Narración en español",
      "busqueda_internet": "Specific English image search",
      "prompt_emergencia": "Specific English visual description"
    }}
  ]
}}

EXACTAMENTE 7 ESCENAS.
NO 6.
NO 8.
NO 5.
"""


# ============================================================
# CREAR VÍDEO
# ============================================================

async def crear_video():

    print(
        "1. Revisando historial friki..."
    )

    ruta_historial = (
        "historial/historial_friki.txt"
    )

    historial = ""

    if os.path.exists(
        ruta_historial
    ):

        with open(
            ruta_historial,
            "r",
            encoding="utf-8"
        ) as archivo:

            historial = archivo.read()

    if not historial:

        historial = "Ninguno todavía."


    prompt = construir_prompt(
        historial
    )

    datos = None

    # ========================================================
    # GROQ
    # ========================================================

    for intento in range(5):

        try:

            print(
                f"-> Generando guion con "
                f"{MODELO_ELEGIDO} "
                f"(Intento {intento + 1}/5)..."
            )

            respuesta = (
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
                respuesta
                .choices[0]
                .message
                .content
            )

            posible = extraer_json(
                contenido
            )

            if validar_guion(
                posible
            ):

                datos = posible
                break

        except Exception as e:

            print(
                f"   [!] Error Groq: {e}"
            )

            await asyncio.sleep(
                5
            )

    if not datos:

        print(
            "❌ No se pudo generar "
            "un guion válido."
        )

        return False


    personaje = datos.get(
        "personaje",
        "Superhéroe"
    )

    titulo = datos.get(
        "titulo_youtube",
        f"El secreto de {personaje}"
    )

    descripcion = datos.get(
        "descripcion_youtube",
        f"Una curiosidad sobre {personaje}."
    )


    print(
        "¡Guion listo!"
    )

    print(
        f"Personaje: {personaje}"
    )

    print(
        f"Título: {titulo}"
    )


    clips = []

    hashes_usados = set()

    urls_usadas = set()


    # ========================================================
    # 7 ESCENAS
    # ========================================================

    for indice, escena in enumerate(
        datos["escenas"]
    ):

        numero = indice + 1

        print(
            f"\n--- Preparando escena "
            f"{numero}/7 ---"
        )

        texto = escena["texto"]

        ruta_audio = (
            f"cache/audio_{indice}.mp3"
        )

        ruta_imagen = (
            f"cache/imagen_{indice}.jpg"
        )


        # ----------------------------------------------------
        # VOZ
        # ----------------------------------------------------

        print(
            "Grabando voz..."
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


        # ----------------------------------------------------
        # IMAGEN WEB
        # ----------------------------------------------------

        imagen_ok = buscar_imagen_relevante(

            personaje,

            escena,

            ruta_imagen,

            hashes_usados,

            urls_usadas
        )


        # ----------------------------------------------------
        # PLAN B: IA
        # ----------------------------------------------------

        if not imagen_ok:

            print(
                "   [+] Plan B: "
                "generando imagen con IA..."
            )

            prompt_ia = (
                escena[
                    "prompt_emergencia"
                ]
            )

            for intento_ia in range(3):

                seed = random.randint(
                    1,
                    999999999
                )

                prompt_final = (
                    f"{prompt_ia}. "
                    f"The exact main subject is "
                    f"{personaje}. "
                    "Show the character or exact "
                    "subject being discussed. "
                    "Do not create a generic landscape. "
                    "Do not create sports imagery. "
                    "Do not create a calendar. "
                    "Do not create random people. "
                    "Detailed comic book artwork. "
                    "Vertical 9:16."
                )

                url = (
                    "https://image.pollinations.ai/prompt/"
                    + urllib.parse.quote(
                        prompt_final
                    )
                    + f"?width=720"
                      f"&height=1280"
                      f"&nologo=true"
                      f"&model=flux"
                      f"&seed={seed}"
                )

                try:

                    respuesta = requests.get(
                        url,
                        timeout=35,
                        headers={
                            "User-Agent":
                            "Mozilla/5.0"
                        }
                    )

                    if respuesta.status_code != 200:
                        continue

                    with open(
                        ruta_imagen,
                        "wb"
                    ) as archivo:

                        archivo.write(
                            respuesta.content
                        )

                    if not imagen_valida(
                        ruta_imagen
                    ):
                        continue

                    if not adaptar_imagen_vertical(
                        ruta_imagen
                    ):
                        continue

                    hash_actual = hash_imagen(
                        ruta_imagen
                    )

                    if (
                        hash_actual
                        and hash_actual
                        not in hashes_usados
                    ):

                        hashes_usados.add(
                            hash_actual
                        )

                        imagen_ok = True

                        print(
                            "   ✅ Imagen IA válida."
                        )

                        break

                except Exception as e:

                    print(
                        f"   [!] Error IA: {e}"
                    )

                    await asyncio.sleep(
                        2
                    )


        # ----------------------------------------------------
        # SI NO TENEMOS IMAGEN
        # ----------------------------------------------------

        if not imagen_ok:

            print(
                f"❌ No se pudo conseguir "
                f"una imagen válida para "
                f"la escena {numero}."
            )

            print(
                "❌ Se cancela la ejecución."
            )

            return False


        # ----------------------------------------------------
        # AUDIO
        # ----------------------------------------------------

        audio = AudioFileClip(
            ruta_audio
        )

        duracion = audio.duration


        # ----------------------------------------------------
        # IMAGEN BASE
        # ----------------------------------------------------

        elementos = [

            ImageClip(
                ruta_imagen
            ).with_duration(
                duracion
            )

        ]


        # ----------------------------------------------------
        # SUBTÍTULOS
        # ----------------------------------------------------

        palabras = texto.split()

        bloques = [

            " ".join(
                palabras[i:i + 3]
            )

            for i in range(
                0,
                len(palabras),
                3
            )
        ]

        if not bloques:
            bloques = [texto]

        total_palabras = max(
            len(palabras),
            1
        )

        tiempo = 0

        for numero_bloque, bloque in enumerate(
            bloques
        ):

            cantidad = len(
                bloque.split()
            )

            duracion_bloque = (
                duracion
                * cantidad
                / total_palabras
            )

            ruta_subtitulo = (
                crear_imagen_subtitulo(
                    bloque,
                    f"{indice}_{numero_bloque}"
                )
            )

            clip_subtitulo = (

                ImageClip(
                    ruta_subtitulo
                )

                .with_duration(
                    duracion_bloque
                )

                .with_start(
                    tiempo
                )

                .with_position(
                    ("center", 800)
                )
            )

            elementos.append(
                clip_subtitulo
            )

            tiempo += (
                duracion_bloque
            )


        # ----------------------------------------------------
        # ESCENA
        # ----------------------------------------------------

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
    # COMPROBAR 7 ESCENAS
    # ========================================================

    if len(clips) != 7:

        print(
            f"❌ ERROR: se generaron "
            f"{len(clips)} escenas."
        )

        return False


    # ========================================================
    # UNIR
    # ========================================================

    print(
        "\n¡Ensamblando el vídeo final..."
    )

    video_final = concatenate_videoclips(
        clips,
        method="compose"
    )


    # ========================================================
    # MÚSICA
    # ========================================================

    musica_url = obtener_musica_friki()

    if musica_url:

        try:

            ruta_musica = (
                "cache/musica_fondo.mp3"
            )

            respuesta = requests.get(
                musica_url,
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
                ) as archivo:

                    archivo.write(
                        respuesta.content
                    )

                musica = AudioFileClip(
                    ruta_musica
                ).with_volume_scaled(
                    0.04
                )

                if (
                    musica.duration
                    > video_final.duration
                ):

                    musica = musica.subclipped(
                        0,
                        video_final.duration
                    )

                if video_final.audio:

                    video_final = (
                        video_final
                        .with_audio(
                            CompositeAudioClip(
                                [
                                    video_final.audio,
                                    musica
                                ]
                            )
                        )
                    )

        except Exception as e:

            print(
                f"   [!] Música no añadida: {e}"
            )


    # ========================================================
    # NOMBRE DEL ARCHIVO
    # ========================================================

    personaje_limpio = re.sub(
        r'[\\/*?:"<>|]',
        "",
        personaje
    ).replace(
        " ",
        "_"
    )

    ruta_final = (
        f"video/Secretos_"
        f"{personaje_limpio}_"
        f"{random.randint(1000, 9999)}.mp4"
    )


    # ========================================================
    # RENDER
    # ========================================================

    print(
        "\n🎬 Renderizando vídeo..."
    )

    video_final.write_videofile(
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
        video_final.close()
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

    publicado = subir_a_youtube(
        ruta_final,
        titulo,
        descripcion
    )


    if not publicado:

        print(
            "❌ YouTube no confirmó "
            "la publicación."
        )

        return False


    # ========================================================
    # HISTORIAL
    # ========================================================

    with open(
        ruta_historial,
        "a",
        encoding="utf-8"
    ) as archivo:

        archivo.write(
            f"\n{personaje} - {titulo}\n"
        )

    print(
        "✅ Historial actualizado."
    )

    return True


# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    resultado = asyncio.run(
        crear_video()
    )

    if resultado:

        print(
            "========================================"
        )

        print(
            "✅ BOT TERMINADO CORRECTAMENTE"
        )

        print(
            "========================================"
        )

        sys.exit(0)

    else:

        print(
            "========================================"
        )

        print(
            "❌ BOT FINALIZADO CON ERROR"
        )

        print(
            "========================================"
        )

        sys.exit(1)