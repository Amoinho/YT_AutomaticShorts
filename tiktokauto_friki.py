import os
import sys
import json
import asyncio
import urllib.parse
import requests
import random
import hashlib
import re
import unicodedata
import time
from datetime import datetime

import edge_tts
from groq import Groq
from PIL import Image, ImageDraw, ImageFont
from ddgs import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    concatenate_videoclips,
    concatenate_audioclips,
)


GROQ_API_KEY = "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"

MODELO_ELEGIDO = "openai/gpt-oss-120b"

CARPETA_CACHE = "cache"
CARPETA_VIDEO = "video"
CARPETA_HISTORIAL = "historial"

RUTA_HISTORIAL = "historial/historial_friki.txt"

MAX_INTENTOS_GUION = 8
BLOQUEO_PERSONAJE_RECIENTE = 8
MAX_HISTORIAL_CARACTERES = 20000
SCORE_MINIMO_IMAGEN = 8


os.makedirs(
    CARPETA_CACHE,
    exist_ok=True
)

os.makedirs(
    CARPETA_VIDEO,
    exist_ok=True
)

os.makedirs(
    CARPETA_HISTORIAL,
    exist_ok=True
)


client = Groq(
    api_key=GROQ_API_KEY
)


# ============================================================
# TEXTO
# ============================================================

def normalizar_texto(texto):

    if texto is None:
        return ""

    texto = str(
        texto
    ).strip().lower()

    texto = unicodedata.normalize(
        "NFKD",
        texto
    )

    texto = "".join(
        c
        for c in texto
        if not unicodedata.combining(c)
    )

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    texto = re.sub(
        r"[^\w\s]",
        "",
        texto
    )

    return texto.strip()


def hash_texto(texto):

    return hashlib.sha256(
        normalizar_texto(
            texto
        ).encode(
            "utf-8"
        )
    ).hexdigest()


# ============================================================
# HASH COMPLETO DEL SHORT
# ============================================================

def crear_hash_guion(datos):

    if not isinstance(
        datos,
        dict
    ):
        return None

    partes = [

        datos.get(
            "personaje",
            ""
        ),

        datos.get(
            "titulo_youtube",
            ""
        ),

        datos.get(
            "descripcion_youtube",
            ""
        ),

        datos.get(
            "resumen_curiosidades",
            ""
        ),
    ]

    escenas = datos.get(
        "escenas",
        []
    )

    for escena in escenas:

        if not isinstance(
            escena,
            dict
        ):
            continue

        partes.extend([

            escena.get(
                "texto",
                ""
            ),

            escena.get(
                "busqueda_internet",
                ""
            ),

            escena.get(
                "prompt_emergencia",
                ""
            ),
        ])

    contenido = "\n".join(

        normalizar_texto(
            parte
        )

        for parte in partes
    )

    return hash_texto(
        contenido
    )


# ============================================================
# HISTORIAL
# ============================================================

def leer_historial():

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

            return f.read()

    except Exception as e:

        print(
            f"   [!] No se pudo leer historial: {e}"
        )

        return ""


def extraer_publicaciones_historial(
    historial
):

    publicaciones = []

    if not historial:
        return publicaciones

    lineas = historial.splitlines()

    actual = {}

    for linea in lineas:

        linea = linea.strip()

        if not linea:
            continue

        if linea.startswith(
            "ID_GUION:"
        ):

            if actual:
                publicaciones.append(
                    actual
                )

            actual = {

                "hash":
                    linea.split(
                        "ID_GUION:",
                        1
                    )[1].strip(),

                "personaje":
                    "",

                "titulo":
                    "",

                "escenas":
                    [],
            }

            continue

        if linea.startswith(
            "PERSONAJE:"
        ):

            actual[
                "personaje"
            ] = linea.split(
                "PERSONAJE:",
                1
            )[1].strip()

            continue

        if linea.startswith(
            "TITULO:"
        ):

            actual[
                "titulo"
            ] = linea.split(
                "TITULO:",
                1
            )[1].strip()

            continue

        if linea.startswith(
            "ESCENA:"
        ):

            actual.setdefault(
                "escenas",
                []
            ).append(

                linea.split(
                    "ESCENA:",
                    1
                )[1].strip()
            )

            continue

    if actual:
        publicaciones.append(
            actual
        )

    # --------------------------------------------------------
    # Compatibilidad con el historial antiguo
    # --------------------------------------------------------

    for linea in lineas:

        linea = linea.strip()

        if not linea:
            continue

        if (

            linea.startswith(
                "ID_GUION:"
            )

            or

            linea.startswith(
                "PERSONAJE:"
            )

            or

            linea.startswith(
                "TITULO:"
            )

            or

            linea.startswith(
                "ESCENA:"
            )

            or

            linea.startswith(
                "FECHA:"
            )

            or

            linea.startswith(
                "VIDEO_ID:"
            )

            or

            linea.startswith(
                "==="
            )
        ):

            continue

        if " - " in linea:

            partes = linea.split(
                " - ",
                1
            )

            personaje = partes[0].strip()

            titulo = partes[1].strip()

            if personaje:

                publicaciones.append({

                    "hash":
                        "",

                    "personaje":
                        personaje,

                    "titulo":
                        titulo,

                    "escenas":
                        [],
                })

    return publicaciones


def obtener_hashes_historial(
    historial
):

    hashes = set()

    for publicacion in (
        extraer_publicaciones_historial(
            historial
        )
    ):

        valor = (
            publicacion.get(
                "hash",
                ""
            ).strip()
        )

        if valor:

            hashes.add(
                valor
            )

    return hashes


def obtener_personajes_recientes(
    historial
):

    publicaciones = (
        extraer_publicaciones_historial(
            historial
        )
    )

    recientes = []

    for publicacion in reversed(
        publicaciones
    ):

        personaje = normalizar_texto(

            publicacion.get(
                "personaje",
                ""
            )
        )

        if not personaje:
            continue

        if personaje not in recientes:

            recientes.append(
                personaje
            )

        if (
            len(recientes)
            >=
            BLOQUEO_PERSONAJE_RECIENTE
        ):
            break

    return recientes


def obtener_titulos_historial(
    historial
):

    titulos = set()

    for publicacion in (
        extraer_publicaciones_historial(
            historial
        )
    ):

        titulo = normalizar_texto(

            publicacion.get(
                "titulo",
                ""
            )
        )

        if titulo:

            titulos.add(
                titulo
            )

    return titulos


def obtener_textos_historial(
    historial
):

    textos = []

    for publicacion in (
        extraer_publicaciones_historial(
            historial
        )
    ):

        escenas = publicacion.get(
            "escenas",
            []
        )

        if escenas:

            textos.append(
                " ".join(
                    escenas
                )
            )

    return textos


# ============================================================
# COMPARACIÓN DE DIÁLOGOS
# ============================================================

def similitud_jaccard(
    texto_a,
    texto_b
):

    a = set(
        normalizar_texto(
            texto_a
        ).split()
    )

    b = set(
        normalizar_texto(
            texto_b
        ).split()
    )

    if not a or not b:
        return 0.0

    interseccion = len(
        a & b
    )

    union = len(
        a | b
    )

    if union == 0:
        return 0.0

    return (
        interseccion
        /
        union
    )


# ============================================================
# DETECTAR DUPLICADO
# ============================================================

def guion_duplicado(
    datos,
    historial,
    hashes_generados
):

    hash_actual = crear_hash_guion(
        datos
    )

    if not hash_actual:

        print(
            "   ❌ No se pudo crear el hash del guion."
        )

        return True

    # --------------------------------------------------------
    # HASH EXACTO
    # --------------------------------------------------------

    hashes_historial = (
        obtener_hashes_historial(
            historial
        )
    )

    if (
        hash_actual
        in
        hashes_historial
    ):

        print(
            "   ❌ DUPLICADO: "
            "hash del guion ya publicado."
        )

        print(
            f"      Hash: {hash_actual}"
        )

        return True

    if (
        hash_actual
        in
        hashes_generados
    ):

        print(
            "   ❌ DUPLICADO: "
            "mismo guion generado "
            "durante esta ejecución."
        )

        return True

    # --------------------------------------------------------
    # TÍTULO REPETIDO
    # --------------------------------------------------------

    titulo_actual = normalizar_texto(

        datos.get(
            "titulo_youtube",
            ""
        )
    )

    titulos_historial = (
        obtener_titulos_historial(
            historial
        )
    )

    if (
        titulo_actual
        and
        titulo_actual
        in
        titulos_historial
    ):

        print(
            "   ❌ DUPLICADO: "
            "el título ya fue utilizado."
        )

        return True

    # --------------------------------------------------------
    # PERSONAJE RECIENTE
    # --------------------------------------------------------

    personaje_actual = normalizar_texto(

        datos.get(
            "personaje",
            ""
        )
    )

    personajes_recientes = (
        obtener_personajes_recientes(
            historial
        )
    )

    if (
        personaje_actual
        and
        personaje_actual
        in
        personajes_recientes
    ):

        print(
            "   ❌ REPETIDO: "
            "personaje demasiado reciente: "
            f"{datos.get('personaje', '')}"
        )

        return True

    # --------------------------------------------------------
    # DIÁLOGO MUY PARECIDO
    # --------------------------------------------------------

    escenas = datos.get(
        "escenas",
        []
    )

    texto_actual = " ".join(

        escena.get(
            "texto",
            ""
        )

        for escena in escenas

        if isinstance(
            escena,
            dict
        )
    )

    for texto_anterior in (
        obtener_textos_historial(
            historial
        )
    ):

        similitud = (
            similitud_jaccard(
                texto_actual,
                texto_anterior
            )
        )

        if similitud >= 0.88:

            print(
                "   ❌ DUPLICADO: "
                "diálogo demasiado parecido "
                f"({similitud:.2f})."
            )

            return True

    return False


# ============================================================
# GUARDAR HISTORIAL
# ============================================================

def guardar_en_historial(
    datos,
    video_id=""
):

    hash_guion = crear_hash_guion(
        datos
    )

    personaje = datos.get(
        "personaje",
        "Superhéroe"
    )

    titulo = datos.get(
        "titulo_youtube",
        "Curiosidad friki"
    )

    fecha = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    try:

        with open(
            RUTA_HISTORIAL,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(
                "\n"
            )

            f.write(
                "==================================================\n"
            )

            f.write(
                f"FECHA: {fecha}\n"
            )

            f.write(
                f"ID_GUION: {hash_guion}\n"
            )

            f.write(
                f"PERSONAJE: {personaje}\n"
            )

            f.write(
                f"TITULO: {titulo}\n"
            )

            if video_id:

                f.write(
                    f"VIDEO_ID: {video_id}\n"
                )

            for escena in datos.get(
                "escenas",
                []
            ):

                texto = escena.get(
                    "texto",
                    ""
                )

                if texto:

                    f.write(
                        f"ESCENA: {texto}\n"
                    )

            f.write(
                "==================================================\n"
            )

        print(
            "✅ Historial actualizado correctamente."
        )

        print(
            f"   ID del guion: {hash_guion}"
        )

        return True

    except Exception as e:

        print(
            f"❌ Error guardando historial: {e}"
        )

        return False


# ============================================================
# IMÁGENES
# ============================================================

def imagen_valida(
    ruta
):

    try:

        if not os.path.exists(
            ruta
        ):

            return False

        if (
            os.path.getsize(
                ruta
            )
            <
            8000
        ):

            return False

        with Image.open(
            ruta
        ) as imagen:

            imagen.verify()

        return True

    except Exception:

        return False


def hash_imagen(
    ruta
):

    try:

        with Image.open(
            ruta
        ) as imagen:

            imagen = imagen.convert(
                "RGB"
            )

            imagen.thumbnail(
                (64, 64)
            )

            datos = imagen.tobytes()

        return hashlib.sha256(
            datos
        ).hexdigest()

    except Exception:

        return None


def adaptar_imagen_vertical(
    ruta
):

    try:

        with Image.open(
            ruta
        ) as imagen:

            imagen = imagen.convert(
                "RGB"
            )

            ancho, alto = (
                imagen.size
            )

            ratio_objetivo = (
                720 / 1280
            )

            ratio_original = (
                ancho /
                alto
            )

            if (
                ratio_original
                >
                ratio_objetivo
            ):

                nuevo_ancho = int(
                    alto
                    *
                    ratio_objetivo
                )

                izquierda = (
                    ancho
                    -
                    nuevo_ancho
                ) // 2

                imagen = imagen.crop(
                    (
                        izquierda,
                        0,
                        izquierda
                        +
                        nuevo_ancho,
                        alto
                    )
                )

            else:

                nuevo_alto = int(
                    ancho
                    /
                    ratio_objetivo
                )

                arriba = (
                    alto
                    -
                    nuevo_alto
                ) // 2

                imagen = imagen.crop(
                    (
                        0,
                        arriba,
                        ancho,
                        arriba
                        +
                        nuevo_alto
                    )
                )

            imagen = imagen.resize(
                (720, 1280),
                Image.Resampling.LANCZOS
            )

            imagen.save(
                ruta,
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
# CONSULTAS DE IMÁGENES
# ============================================================

def construir_consultas_imagen(
    personaje,
    escena
):

    consultas = []

    busqueda = escena.get(
        "busqueda_internet",
        ""
    ).strip()

    emergencia = escena.get(
        "prompt_emergencia",
        ""
    ).strip()

    if busqueda:

        consultas.append(
            busqueda
        )

    if emergencia:

        consultas.append(
            emergencia
        )

    consultas.append(
        f"{personaje} comic panel"
    )

    consultas.append(
        f"{personaje} comic art"
    )

    resultado = []

    vistas = set()

    for consulta in consultas:

        clave = normalizar_texto(
            consulta
        )

        if (
            clave
            and
            clave not in vistas
        ):

            vistas.add(
                clave
            )

            resultado.append(
                consulta
            )

    return resultado


def puntuacion_imagen(
    personaje,
    escena,
    resultado
):

    titulo = str(
        resultado.get(
            "title",
            ""
        )
    )

    url = str(
        resultado.get(
            "image",
            ""
        )
    )

    fuente = str(
        resultado.get(
            "url",
            ""
        )
    )

    texto = normalizar_texto(
        f"{titulo} {url} {fuente}"
    )

    score = 0

    personaje_tokens = [

        token

        for token
        in
        normalizar_texto(
            personaje
        ).split()

        if len(token) >= 3
    ]

    for token in personaje_tokens:

        if token in texto:

            score += 8

    busqueda = normalizar_texto(

        escena.get(
            "busqueda_internet",
            ""
        )
    )

    for token in busqueda.split():

        if (
            len(token) >= 4
            and
            token in texto
        ):

            score += 2

    palabras_malas = [

        "football",
        "soccer",
        "basketball",
        "baseball",
        "tennis",
        "calendar",
        "weather",
        "hotel",
        "recipe",
        "landscape",
        "mountain",
        "beach",
        "stock",
        "finance",
        "car",
        "motorcycle",
        "product",
        "shirt",
        "shoe",
        "amazon",
    ]

    for palabra in palabras_malas:

        if palabra in texto:

            score -= 20

    return score


def descargar_imagen(
    url,
    ruta
):

    try:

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
                    "https://www.bing.com/",
            },

            timeout=15,

            allow_redirects=True
        )

        if (
            respuesta.status_code
            !=
            200
        ):

            return False

        if (
            len(
                respuesta.content
            )
            <
            8000
        ):

            return False

        with open(
            ruta,
            "wb"
        ) as f:

            f.write(
                respuesta.content
            )

        if not imagen_valida(
            ruta
        ):

            return False

        if not adaptar_imagen_vertical(
            ruta
        ):

            return False

        return True

    except Exception as e:

        print(
            f"      [-] Error descargando imagen: {e}"
        )

        return False


async def buscar_imagen_relevante(

    personaje,
    escena,
    archivo_imagen,
    hashes_usados,
    urls_usadas
):

    consultas = construir_consultas_imagen(

        personaje,
        escena
    )

    candidatos = []

    for consulta in consultas:

        try:

            print(
                f"   [>] Buscando: {consulta}"
            )

            with DDGS() as buscador:

                resultados = list(
                    buscador.images(

                        consulta,

                        backend="bing",

                        safesearch="moderate",

                        max_results=30
                    )
                )

            for resultado in resultados:

                url = resultado.get(
                    "image"
                )

                if (
                    not url
                    or
                    url in urls_usadas
                ):

                    continue

                score = puntuacion_imagen(

                    personaje,

                    escena,

                    resultado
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
                f"   [!] Error búsqueda Bing: {e}"
            )

    candidatos.sort(

        key=lambda x: x[0],

        reverse=True
    )

    for (
        score,
        resultado,
        consulta
    ) in candidatos[:50]:

        if score < SCORE_MINIMO_IMAGEN:

            continue

        url_foto = resultado.get(
            "image"
        )

        if not url_foto:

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
                "analytics",
            ]
        ):

            continue

        print(

            f"   [>] Probando imagen "
            f"(score {score}): "
            f"{resultado.get('title', '')[:80]}"
        )

        if not descargar_imagen(

            url_foto,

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

            f"      Título: "
            f"{resultado.get('title', '')}"
        )

        print(
            f"      Consulta: {consulta}"
        )

        return True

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

    if not datos.get(
        "personaje"
    ):

        return False

    if not datos.get(
        "titulo_youtube"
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

            f"   [!] Groq generó "
            f"{len(escenas)} escenas. "
            "Se necesitan exactamente 7."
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
# PROMPT
# ============================================================

def construir_prompt(
    historial,
    personajes_recientes
):

    historial_recortado = (

        historial[
            -MAX_HISTORIAL_CARACTERES:
        ]

        if historial

        else

        "Ninguno todavía."
    )

    if personajes_recientes:

        recientes_texto = ", ".join(
            personajes_recientes
        )

    else:

        recientes_texto = (
            "Ninguno todavía."
        )

    return f"""

Eres un experto absoluto en Marvel, DC, cómics,
superhéroes y cultura friki.

Tu trabajo es crear un vídeo vertical
para YouTube Shorts con una curiosidad
MUY interesante, sorprendente y REAL.

==================================================
HISTORIAL DE VÍDEOS PUBLICADOS
==================================================

{historial_recortado}

==================================================
PERSONAJES / TEMAS RECIENTES QUE NO DEBES REPETIR
==================================================

{recientes_texto}

==================================================
REGLA ANTIDUPLICADOS — MUY IMPORTANTE
==================================================

NO repitas ningún vídeo del historial.

NO repitas el mismo diálogo.

NO repitas la misma curiosidad.

NO hagas una versión ligeramente modificada
para intentar repetir la misma idea.

NO utilices ninguno de los personajes/temas recientes
indicados arriba.

Si aparece Silver Surfer entre los temas recientes,
NO hagas un Short de Silver Surfer.

Elige OTRO personaje o tema.

Prioriza personajes secundarios, villanos,
versiones alternativas y curiosidades poco conocidas.

==================================================
CONTENIDO
==================================================

Puedes hablar de:

Marvel

DC

cómics

superhéroes

villanos

orígenes

poderes

debilidades

trajes

transformaciones

versiones alternativas

batallas

retcons

historias extrañas

momentos absurdos

curiosidades poco conocidas

personajes secundarios

No inventes datos.

==================================================
NARRACIÓN
==================================================

El Short tendrá EXACTAMENTE 7 escenas.

La primera escena debe enganchar inmediatamente.

No empieces con "Hola".

No empieces con "Hoy vamos a hablar de".

No empieces con "En este vídeo".

Empieza directamente con la curiosidad.

El texto debe ser natural para una narración española.

==================================================
BÚSQUEDAS DE IMÁGENES
==================================================

Cada escena necesita una búsqueda específica EN INGLÉS.

La búsqueda debe tener entre 5 y 10 palabras.

Debe incluir SIEMPRE el nombre exacto del personaje o tema.

Además debe incluir el elemento visual concreto de esa escena.

Ejemplo malo:

comic art

Ejemplo bueno:

Batman Zur-En-Arrh alternate personality comic

Ejemplo bueno:

Spider-Man black suit symbiote comic panel

Ejemplo bueno:

Galactus Silver Surfer origin comic panel

No hagas búsquedas genéricas.

No busques deportes, calendarios, paisajes,
hoteles, productos, coches o noticias genéricas.

==================================================
FORMATO
==================================================

Devuelve SOLO JSON.

Formato obligatorio:

{{
  "personaje": "Nombre exacto del personaje o tema",
  "titulo_youtube": "Título corto y atractivo",
  "descripcion_youtube": "Descripción breve",
  "resumen_curiosidades": "Resumen de la curiosidad",
  "escenas": [
    {{
      "texto": "Texto de voz en off en español.",
      "busqueda_internet": "Exact character/topic name + specific visual subject in English",
      "prompt_emergencia": "Exact character/topic name + specific visual description in English, comic book style"
    }}
  ]
}}

RECUERDA:

EXACTAMENTE 7 ESCENAS.

Y NO REPITAS NINGÚN TEMA RECIENTE.
"""


# ============================================================
# GENERAR GUION
# ============================================================

async def generar_guion_nuevo(

    historial,
    personajes_recientes,
    hashes_generados

):

    for intento in range(

        1,

        MAX_INTENTOS_GUION + 1
    ):

        print(
            "\n" + "=" * 50
        )

        print(

            f"🧠 GENERANDO GUION — "
            f"INTENTO {intento}/"
            f"{MAX_INTENTOS_GUION}"
        )

        print(
            "=" * 50
        )

        prompt = construir_prompt(

            historial,

            personajes_recientes
        )

        try:

            respuesta = (
                client
                .chat
                .completions
                .create(

                    messages=[

                        {
                            "role":
                                "user",

                            "content":
                                prompt,
                        }
                    ],

                    model=
                        MODELO_ELEGIDO,

                    temperature=
                        0.85,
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

            personaje = datos.get(
                "personaje",
                ""
            )

            titulo = datos.get(
                "titulo_youtube",
                ""
            )

            print(
                f"   Personaje: {personaje}"
            )

            print(
                f"   Título: {titulo}"
            )

            if guion_duplicado(

                datos,

                historial,

                hashes_generados

            ):

                print(
                    "   🔄 El guion se descarta. "
                    "Pidiendo otro tema a Groq..."
                )

                historial = (

                    historial

                    + "\nDESCARTADO EN ESTA EJECUCIÓN: "

                    + personaje
                )

                continue

            hash_actual = (
                crear_hash_guion(
                    datos
                )
            )

            hashes_generados.add(
                hash_actual
            )

            print(
                "   ✅ GUION NUEVO Y ACEPTADO"
            )

            print(
                f"   Hash: {hash_actual}"
            )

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
# FUENTE
# ============================================================

def obtener_fuente():

    rutas = [

        "/usr/share/fonts/truetype/dejavu/"
        "DejaVuSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation2/"
        "LiberationSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation/"
        "LiberationSans-Bold.ttf",

        "impact.ttf",
    ]

    for ruta in rutas:

        if os.path.exists(
            ruta
        ):

            return ruta

    return None


# ============================================================
# SUBTÍTULOS
# ============================================================

def crear_imagen_subtitulo(
    texto,
    identificador
):

    ancho = 680
    alto = 210

    imagen = Image.new(

        "RGBA",

        (
            ancho,
            alto
        ),

        (
            0,
            0,
            0,
            0
        )
    )

    dibujo = ImageDraw.Draw(
        imagen
    )

    fuente_path = (
        obtener_fuente()
    )

    tamaño = 76
    fuente = None
    lineas = []

    while tamaño >= 42:

        if fuente_path:

            fuente = (
                ImageFont.truetype(

                    fuente_path,

                    tamaño
                )
            )

        else:

            fuente = (
                ImageFont.load_default()
            )

        palabras = texto.split()

        lineas = []

        actual = ""

        for palabra in palabras:

            prueba = (
                f"{actual} {palabra}"
            ).strip()

            bbox = dibujo.textbbox(

                (
                    0,
                    0
                ),

                prueba,

                font=
                    fuente,

                stroke_width=
                    4
            )

            ancho_texto = (
                bbox[2]
                -
                bbox[0]
            )

            if ancho_texto <= 650:

                actual = prueba

            else:

                if actual:

                    lineas.append(
                        actual
                    )

                actual = palabra

        if actual:

            lineas.append(
                actual
            )

        if len(lineas) <= 3:

            break

        tamaño -= 4

    altura_linea = (
        tamaño + 12
    )

    altura_total = (
        len(lineas)
        *
        altura_linea
    )

    y = (
        alto
        -
        altura_total
    ) // 2

    for linea in lineas:

        bbox = dibujo.textbbox(

            (
                0,
                0
            ),

            linea,

            font=
                fuente,

            stroke_width=
                4
        )

        ancho_texto = (
            bbox[2]
            -
            bbox[0]
        )

        x = (
            ancho
            -
            ancho_texto
        ) // 2

        dibujo.text(

            (
                x,
                y
            ),

            linea,

            font=
                fuente,

            fill=
                "#FFEA00",

            stroke_width=
                4,

            stroke_fill=
                "black"
        )

        y += altura_linea

    ruta = (

        f"{CARPETA_CACHE}/"
        f"sub_{identificador}.png"
    )

    imagen.save(
        ruta
    )

    return ruta


# ============================================================
# MÚSICA
# ============================================================

def obtener_musica_friki():

    busqueda = (
        "epic superhero soundtrack"
    )

    url = (

        "https://itunes.apple.com/search"

        f"?term="
        f"{urllib.parse.quote(busqueda)}"

        "&media=music"

        "&entity=song"

        "&limit=30"
    )

    try:

        respuesta = requests.get(

            url,

            timeout=15
        )

        if (
            respuesta.status_code
            !=
            200
        ):

            return None

        resultados = (

            respuesta
            .json()
            .get(
                "results",
                []
            )
        )

        random.shuffle(
            resultados
        )

        for pista in resultados:

            preview = pista.get(
                "previewUrl"
            )

            if preview:

                return preview

    except Exception as e:

        print(
            f"   [!] Error buscando música: {e}"
        )

    return None


def preparar_musica(

    ruta,
    duracion_objetivo,
    volumen=0.04

):

    try:

        base = (

            AudioFileClip(
                ruta
            )

            .with_volume_scaled(
                volumen
            )
        )

        if (
            base.duration
            >=
            duracion_objetivo
        ):

            return base.subclipped(

                0,

                duracion_objetivo
            )

        piezas = [
            base
        ]

        duracion_total = (
            base.duration
        )

        while (
            duracion_total
            <
            duracion_objetivo
        ):

            pieza = (

                AudioFileClip(
                    ruta
                )

                .with_volume_scaled(
                    volumen
                )
            )

            piezas.append(
                pieza
            )

            duracion_total += (
                pieza.duration
            )

        musica = (
            concatenate_audioclips(
                piezas
            )
        )

        return musica.subclipped(

            0,

            duracion_objetivo
        )

    except Exception:

        return None


# ============================================================
# YOUTUBE
# ============================================================

def subir_a_youtube(

    archivo_video,

    titulo,

    descripcion
):

    try:

        from google_auth_oauthlib.flow import (
            InstalledAppFlow
        )

        from google.auth.transport.requests import (
            Request
        )

        from googleapiclient.discovery import (
            build
        )

        from googleapiclient.http import (
            MediaFileUpload
        )

        import pickle

    except Exception as e:

        print(
            f"❌ Error importando YouTube API: {e}"
        )

        return None

    scopes = [

        "https://www.googleapis.com/auth/"
        "youtube.upload"
    ]

    credenciales = None

    if os.path.exists(
        "token_youtube.pickle"
    ):

        try:

            with open(

                "token_youtube.pickle",

                "rb"
            ) as f:

                credenciales = (
                    pickle.load(
                        f
                    )
                )

        except Exception as e:

            print(
                f"   [!] Error leyendo token: {e}"
            )

    if (

        credenciales

        and

        credenciales.expired

        and

        credenciales.refresh_token

    ):

        try:

            credenciales.refresh(
                Request()
            )

        except Exception as e:

            print(
                f"   [!] Error renovando token: {e}"
            )

            credenciales = None

    if (
        not credenciales
        or
        not credenciales.valid
    ):

        try:

            flujo = (
                InstalledAppFlow
                .from_client_secrets_file(

                    "client_secrets.json",

                    scopes
                )
            )

            credenciales = (
                flujo
                .run_local_server(
                    port=0
                )
            )

            with open(

                "token_youtube.pickle",

                "wb"

            ) as f:

                pickle.dump(

                    credenciales,

                    f
                )

        except Exception as e:

            print(
                f"❌ No se pudo autenticar YouTube: {e}"
            )

            return None

    try:

        youtube = build(

            "youtube",

            "v3",

            credentials=
                credenciales
        )

        cuerpo = {

            "snippet": {

                "title":
                    titulo,

                "description":
                    descripcion,

                "categoryId":
                    "24",

                "tags": [

                    "Marvel",
                    "DC",
                    "superheroes",
                    "comics",
                    "geek",
                    "friki",
                    "Shorts",
                ],
            },

            "status": {

                "privacyStatus":
                    "public",

                "selfDeclaredMadeForKids":
                    False,
            },
        }

        media = MediaFileUpload(

            archivo_video,

            mimetype=
                "video/mp4",

            resumable=
                True
        )

        solicitud = (
            youtube
            .videos()
            .insert(

                part=
                    "snippet,status",

                body=
                    cuerpo,

                media_body=
                    media
            )
        )

        respuesta = (
            solicitud.execute()
        )

        video_id = (
            respuesta.get(
                "id"
            )
        )

        if not video_id:

            print(
                "❌ YouTube no devolvió ID."
            )

            return None

        print(
            "✅ VÍDEO PUBLICADO EN YOUTUBE"
        )

        print(
            f"   ID: {video_id}"
        )

        return video_id

    except Exception as e:

        print(
            f"❌ Error subiendo a YouTube: {e}"
        )

        return None


# ============================================================
# IMAGEN IA DE EMERGENCIA
# ============================================================

def generar_imagen_ia(

    prompt_emergencia,

    personaje,

    ruta

):

    prompt_final = (

        f"{prompt_emergencia}. "

        f"The main subject MUST clearly be "
        f"{personaje}. "

        "Show the exact character or subject "
        "being discussed. "

        "Do not create a generic landscape. "

        "Do not create an empty environment. "

        "Do not create sports imagery. "

        "Do not create calendars. "

        "Do not create random people. "

        "Vertical 9:16 composition. "

        "Highly detailed comic book artwork."
    )

    url = (

        "https://image.pollinations.ai/prompt/"

        f"{urllib.parse.quote(prompt_final)}"

        "?width=720"

        "&height=1280"

        "&nologo=true"

        "&model=flux"
    )

    for intento in range(
        1,
        4
    ):

        try:

            print(
                f"      [>] Imagen IA "
                f"intento {intento}/3"
            )

            respuesta = requests.get(

                url,

                headers={

                    "User-Agent":
                        "Mozilla/5.0"
                },

                timeout=45
            )

            if (
                respuesta.status_code
                !=
                200
            ):

                continue

            if (
                len(
                    respuesta.content
                )
                <
                8000
            ):

                continue

            with open(
                ruta,
                "wb"
            ) as f:

                f.write(
                    respuesta.content
                )

            if not imagen_valida(
                ruta
            ):

                continue

            adaptar_imagen_vertical(
                ruta
            )

            return True

        except Exception as e:

            print(
                f"      [!] Error imagen IA: {e}"
            )

            time.sleep(
                2
            )

    return False


# ============================================================
# CREAR ESCENA
# ============================================================

async def crear_escena(

    indice,

    personaje,

    escena,

    hashes_imagenes,

    urls_imagenes

):

    texto = escena[
        "texto"
    ]

    archivo_audio = (

        f"{CARPETA_CACHE}/"
        f"audio_{indice}.mp3"
    )

    archivo_imagen = (

        f"{CARPETA_CACHE}/"
        f"imagen_{indice}.jpg"
    )

    print(
        f"\n--- PREPARANDO ESCENA "
        f"{indice + 1}/7 ---"
    )

    print(
        f"Texto: {texto}"
    )

    # --------------------------------------------------------
    # VOZ
    # --------------------------------------------------------

    print(
        "Grabando voz..."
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

    # --------------------------------------------------------
    # IMAGEN WEB
    # --------------------------------------------------------

    imagen_descargada = (
        await buscar_imagen_relevante(

            personaje,

            escena,

            archivo_imagen,

            hashes_imagenes,

            urls_imagenes
        )
    )

    # --------------------------------------------------------
    # PLAN B IA
    # --------------------------------------------------------

    if not imagen_descargada:

        print(
            "   [+] PLAN B: "
            "generando imagen con IA..."
        )

        imagen_descargada = (
            generar_imagen_ia(

                escena[
                    "prompt_emergencia"
                ],

                personaje,

                archivo_imagen
            )
        )

        if imagen_descargada:

            hash_actual = (
                hash_imagen(
                    archivo_imagen
                )
            )

            if (

                not hash_actual

                or

                hash_actual
                in
                hashes_imagenes

            ):

                print(
                    "   ❌ La imagen IA está repetida."
                )

                return None

            hashes_imagenes.add(
                hash_actual
            )

            print(
                "   ✅ Imagen IA válida."
            )

    if not imagen_descargada:

        print(
            f"❌ No se pudo conseguir "
            f"imagen para escena "
            f"{indice + 1}."
        )

        return None

    # --------------------------------------------------------
    # AUDIO
    # --------------------------------------------------------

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

    palabras_totales = max(

        len(
            palabras
        ),

        1
    )

    chunks = [

        " ".join(
            palabras[i:i + 3]
        )

        for i
        in
        range(
            0,
            len(palabras),
            3
        )
    ]

    if not chunks:

        chunks = [
            texto
        ]

    elementos = [

        ImageClip(

            archivo_imagen

        ).with_duration(

            duracion_total
        )
    ]

    tiempo_actual = 0

    for indice_chunk, chunk in enumerate(
        chunks
    ):

        num_palabras = len(
            chunk.split()
        )

        duracion_chunk = (

            duracion_total

            *

            num_palabras

            /

            palabras_totales
        )

        ruta_sub = (
            crear_imagen_subtitulo(

                chunk,

                f"{indice}_{indice_chunk}"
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

        elementos.append(
            clip_sub
        )

        tiempo_actual += (
            duracion_chunk
        )

    clip_escena = (

        CompositeVideoClip(

            elementos,

            size=(
                720,
                1280
            )
        )

        .with_audio(
            clip_audio
        )
    )

    return clip_escena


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

    historial = leer_historial()

    print(
        "1. Revisando historial friki..."
    )

    if historial:

        print(

            f"   Historial cargado: "
            f"{len(historial)} caracteres."
        )

    else:

        print(
            "   No hay historial anterior."
        )

    personajes_recientes = (
        obtener_personajes_recientes(
            historial
        )
    )

    print(

        "2. Personajes recientes bloqueados: "
        f"{personajes_recientes or 'ninguno'}"
    )

    hashes_generados = set()

    # --------------------------------------------------------
    # GENERAR GUION NUEVO
    # --------------------------------------------------------

    datos = await generar_guion_nuevo(

        historial,

        personajes_recientes,

        hashes_generados
    )

    if not datos:

        print(

            "❌ No se consiguió un guion nuevo "
            "después de todos los intentos."
        )

        print(
            "❌ No se publica nada."
        )

        return False

    # --------------------------------------------------------
    # DATOS
    # --------------------------------------------------------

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
        "\n========================================"
    )

    print(
        "✅ GUION ACEPTADO"
    )

    print(
        "========================================"
    )

    print(
        f"Personaje: {personaje}"
    )

    print(
        f"Título: {titulo_youtube}"
    )

    # --------------------------------------------------------
    # CREAR LAS 7 ESCENAS
    # --------------------------------------------------------

    clips_de_video = []

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()

    for indice, escena in enumerate(

        datos[
            "escenas"
        ]
    ):

        clip = await crear_escena(

            indice,

            personaje,

            escena,

            hashes_imagenes_usadas,

            urls_imagenes_usadas
        )

        if clip is None:

            print(

                "❌ No se pudo crear una escena."
            )

            print(

                "❌ NO se publicará el vídeo."
            )

            return False

        clips_de_video.append(
            clip
        )

    if len(
        clips_de_video
    ) != 7:

        print(

            f"❌ Solo se generaron "
            f"{len(clips_de_video)} escenas."
        )

        return False

    # --------------------------------------------------------
    # ENSAMBLAJE
    # --------------------------------------------------------

    print(
        "\n🎬 Ensamblando el vídeo final..."
    )

    video_final = (
        concatenate_videoclips(

            clips_de_video,

            method="compose"
        )
    )

    # --------------------------------------------------------
    # MÚSICA
    # --------------------------------------------------------

    musica_url = (
        obtener_musica_friki()
    )

    if musica_url:

        try:

            print(
                "   [+] Descargando música..."
            )

            musica_path = (

                f"{CARPETA_CACHE}/"
                "musica.mp3"
            )

            respuesta = requests.get(

                musica_url,

                headers={

                    "User-Agent":
                        "Mozilla/5.0"
                },

                timeout=20
            )

            if (
                respuesta.status_code
                ==
                200
            ):

                with open(

                    musica_path,

                    "wb"

                ) as f:

                    f.write(
                        respuesta.content
                    )

                musica_audio = preparar_musica(

                    musica_path,

                    video_final.duration,

                    volumen=0.04
                )

                if musica_audio is not None:

                    audio_original = (
                        video_final.audio
                    )

                    video_final = (
                        video_final
                        .with_audio(

                            CompositeAudioClip([

                                audio_original,

                                musica_audio
                            ])
                        )
                    )

                    print(
                        "   ✅ Música añadida."
                    )

        except Exception as e:

            print(

                f"   [!] No se pudo añadir música: {e}"
            )

    # --------------------------------------------------------
    # EXPORTAR
    # --------------------------------------------------------

    archivo_final = (

        f"{CARPETA_VIDEO}/"

        f"Secretos_{titulo_limpio}_"

        f"{random.randint(1000,9999)}.mp4"
    )

    print(
        "\n🎬 Renderizando vídeo..."
    )

    print(
        f"   Archivo: {archivo_final}"
    )

    try:

        video_final.write_videofile(

            archivo_final,

            fps=30,

            codec="libx264",

            audio_codec="aac",

            preset="medium",

            threads=2
        )

    except Exception as e:

        print(

            f"❌ Error renderizando vídeo: {e}"
        )

        return False

    # --------------------------------------------------------
    # YOUTUBE
    # --------------------------------------------------------

    print(
        "\n📤 Subiendo a YouTube..."
    )

    video_id = subir_a_youtube(

        archivo_final,

        titulo_youtube,

        descripcion_youtube
    )

    if not video_id:

        print(
            "❌ YouTube no confirmó la publicación."
        )

        print(
            "❌ NO se añadirá el Short al historial."
        )

        return False

    # --------------------------------------------------------
    # HISTORIAL DESPUÉS DE PUBLICAR
    # --------------------------------------------------------

    if not guardar_en_historial(

        datos,

        video_id=video_id

    ):

        print(

            "⚠️ El vídeo se publicó, "
            "pero hubo un problema guardando "
            "el historial."
        )

        print(
            "⚠️ Revisa el commit del workflow."
        )

    # --------------------------------------------------------
    # CERRAR RECURSOS
    # --------------------------------------------------------

    try:

        video_final.close()

    except Exception:

        pass

    for clip in clips_de_video:

        try:

            clip.close()

        except Exception:

            pass

    print(
        "\n========================================"
    )

    print(
        "✅ BOT FRIKI TERMINADO CORRECTAMENTE"
    )

    print(
        "========================================"
    )

    return True


# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    try:

        resultado = asyncio.run(
            main()
        )

        if resultado is False:

            print(
                "❌ La ejecución terminó con errores."
            )

            sys.exit(
                1
            )

        sys.exit(
            0
        )

    except KeyboardInterrupt:

        print(
            "\n❌ Ejecución cancelada."
        )

        sys.exit(
            1
        )

    except Exception as e:

        print(
            f"❌ ERROR FATAL: {e}"
        )

        sys.exit(
            1
        )