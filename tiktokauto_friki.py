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
import textwrap

import edge_tts

from groq import Groq

from PIL import (
    Image,
    ImageDraw,
    ImageFont
)

from ddgs import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    concatenate_videoclips,
    concatenate_audioclips
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

GROQ_API_KEY = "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"

MODELO_ELEGIDO = "openai/gpt-oss-120b"

CARPETA_CACHE = "cache"
CARPETA_VIDEO = "video"
CARPETA_HISTORIAL = "historial"

RUTA_HISTORIAL = (
    "historial/historial_friki.txt"
)

MAX_INTENTOS_GUION = 8

# Cuántas publicaciones recientes se tienen en cuenta
# para evitar que vuelva a salir inmediatamente el mismo personaje.
BLOQUEO_PERSONAJE_RECIENTE = 8

# Número máximo de palabras del historial que se mandan
# al modelo para no hacer el prompt gigantesco.
MAX_HISTORIAL_CARACTERES = 18000


# ============================================================
# CARPETAS
# ============================================================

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


# ============================================================
# GROQ
# ============================================================

client = Groq(
    api_key=GROQ_API_KEY
)


# ============================================================
# UTILIDADES DE TEXTO
# ============================================================

def normalizar_texto(
    texto
):
    """
    Normaliza un texto para poder comparar títulos,
    personajes y guiones aunque cambien mayúsculas,
    acentos o espacios.
    """

    if not texto:
        return ""

    texto = str(
        texto
    ).strip().lower()

    texto = unicodedata.normalize(
        "NFKD",
        texto
    )

    texto = "".join(
        caracter
        for caracter in texto
        if not unicodedata.combining(
            caracter
        )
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


# ============================================================
# HASH DEL GUION
# ============================================================

def crear_hash_guion(
    datos
):
    """
    Crea una huella única usando:
    personaje
    título
    descripción
    resumen
    y las 7 escenas completas.

    Si vuelve a aparecer exactamente el mismo Short,
    el hash será exactamente el mismo.
    """

    if not isinstance(
        datos,
        dict
    ):
        return None

    personaje = datos.get(
        "personaje",
        ""
    )

    titulo = datos.get(
        "titulo_youtube",
        ""
    )

    descripcion = datos.get(
        "descripcion_youtube",
        ""
    )

    resumen = datos.get(
        "resumen_curiosidades",
        ""
    )

    escenas = datos.get(
        "escenas",
        []
    )

    partes = [
        personaje,
        titulo,
        descripcion,
        resumen
    ]

    for escena in escenas:

        if not isinstance(
            escena,
            dict
        ):
            continue

        partes.append(
            escena.get(
                "texto",
                ""
            )
        )

        partes.append(
            escena.get(
                "busqueda_internet",
                ""
            )
        )

        partes.append(
            escena.get(
                "prompt_emergencia",
                ""
            )
        )

    contenido = "\n".join(
        normalizar_texto(
            parte
        )
        for parte in partes
    )

    return hashlib.sha256(
        contenido.encode(
            "utf-8"
        )
    ).hexdigest()


# ============================================================
# HASH DE TEXTO
# ============================================================

def crear_hash_texto(
    texto
):
    if not texto:
        return ""

    return hashlib.sha256(
        normalizar_texto(
            texto
        ).encode(
            "utf-8"
        )
    ).hexdigest()


# ============================================================
# LEER HISTORIAL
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
        ) as archivo:

            contenido = archivo.read()

        return contenido

    except Exception as e:

        print(
            f"   [!] No se pudo leer el historial: {e}"
        )

        return ""


# ============================================================
# OBTENER PUBLICACIONES ESTRUCTURADAS DEL HISTORIAL
# ============================================================

def extraer_publicaciones_historial(
    historial
):
    """
    Extrae las publicaciones nuevas que guardamos con:

    ID_GUION:
    PERSONAJE:
    TITULO:

    También intenta reconocer el formato antiguo:
    Personaje - Título
    """

    publicaciones = []

    if not historial:
        return publicaciones

    lineas = historial.splitlines()

    publicacion_actual = {}

    for linea in lineas:

        linea_limpia = linea.strip()

        if not linea_limpia:
            continue

        if linea_limpia.startswith(
            "ID_GUION:"
        ):

            if publicacion_actual:
                publicaciones.append(
                    publicacion_actual
                )

            publicacion_actual = {
                "hash": linea_limpia.split(
                    "ID_GUION:",
                    1
                )[1].strip()
            }

            continue

        if linea_limpia.startswith(
            "PERSONAJE:"
        ):

            publicacion_actual[
                "personaje"
            ] = linea_limpia.split(
                "PERSONAJE:",
                1
            )[1].strip()

            continue

        if linea_limpia.startswith(
            "TITULO:"
        ):

            publicacion_actual[
                "titulo"
            ] = linea_limpia.split(
                "TITULO:",
                1
            )[1].strip()

            continue

    if publicacion_actual:
        publicaciones.append(
            publicacion_actual
        )

    # --------------------------------------------------------
    # Compatibilidad con el historial antiguo
    # --------------------------------------------------------

    for linea in lineas:

        linea_limpia = linea.strip()

        if (
            not linea_limpia
            or linea_limpia.startswith(
                "ID_GUION:"
            )
            or linea_limpia.startswith(
                "PERSONAJE:"
            )
            or linea_limpia.startswith(
                "TITULO:"
            )
        ):
            continue

        if " - " in linea_limpia:

            partes = linea_limpia.split(
                " - ",
                1
            )

            personaje = partes[0].strip()
            titulo = partes[1].strip()

            if personaje:

                publicaciones.append(
                    {
                        "hash": "",
                        "personaje": personaje,
                        "titulo": titulo
                    }
                )

    return publicaciones


# ============================================================
# PERSONAJES RECIENTES
# ============================================================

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

        personaje = publicacion.get(
            "personaje",
            ""
        ).strip()

        if not personaje:
            continue

        personaje_normalizado = (
            normalizar_texto(
                personaje
            )
        )

        if (
            personaje_normalizado
            and personaje_normalizado
            not in recientes
        ):

            recientes.append(
                personaje_normalizado
            )

        if len(recientes) >= (
            BLOQUEO_PERSONAJE_RECIENTE
        ):
            break

    return recientes


# ============================================================
# HASHES DEL HISTORIAL
# ============================================================

def obtener_hashes_historial(
    historial
):

    publicaciones = (
        extraer_publicaciones_historial(
            historial
        )
    )

    hashes = set()

    for publicacion in publicaciones:

        hash_guion = (
            publicacion.get(
                "hash",
                ""
            )
        )

        if hash_guion:

            hashes.add(
                hash_guion.strip()
            )

    return hashes


# ============================================================
# COMPROBAR SI UN GUION YA EXISTE
# ============================================================

def guion_ya_publicado(
    datos,
    historial,
    hashes_generados_esta_ejecucion
):

    hash_guion = crear_hash_guion(
        datos
    )

    if not hash_guion:

        return True

    # --------------------------------------------------------
    # Comprobar contra historial
    # --------------------------------------------------------

    hashes_historial = (
        obtener_hashes_historial(
            historial
        )
    )

    if hash_guion in hashes_historial:

        print(
            "   ❌ DUPLICADO: "
            "el guion completo ya fue publicado."
        )

        print(
            f"   Hash: {hash_guion}"
        )

        return True

    # --------------------------------------------------------
    # Comprobar contra esta misma ejecución
    # --------------------------------------------------------

    if (
        hash_guion
        in hashes_generados_esta_ejecucion
    ):

        print(
            "   ❌ DUPLICADO: "
            "el mismo guion ya fue generado "
            "durante esta ejecución."
        )

        return True

    # --------------------------------------------------------
    # Comprobar título
    # --------------------------------------------------------

    titulo_actual = normalizar_texto(
        datos.get(
            "titulo_youtube",
            ""
        )
    )

    personaje_actual = normalizar_texto(
        datos.get(
            "personaje",
            ""
        )
    )

    publicaciones = (
        extraer_publicaciones_historial(
            historial
        )
    )

    for publicacion in publicaciones:

        titulo_anterior = normalizar_texto(
            publicacion.get(
                "titulo",
                ""
            )
        )

        personaje_anterior = normalizar_texto(
            publicacion.get(
                "personaje",
                ""
            )
        )

        if (
            titulo_actual
            and titulo_actual == titulo_anterior
        ):

            print(
                "   ❌ DUPLICADO: "
                "el título ya fue utilizado."
            )

            return True

        # ----------------------------------------------------
        # Bloqueo del mismo personaje recientemente
        # ----------------------------------------------------

        if (
            personaje_actual
            and personaje_actual
            == personaje_anterior
        ):

            recientes = (
                obtener_personajes_recientes(
                    historial
                )
            )

            if (
                personaje_actual
                in recientes
            ):

                print(
                    "   ❌ REPETIDO: "
                    f"{datos.get('personaje', '')} "
                    "aparece entre los personajes "
                    "recientes."
                )

                return True

    return False


# ============================================================
# GUARDAR HISTORIAL
# ============================================================

def guardar_en_historial(
    datos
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

    fecha = __import__(
        "datetime"
    ).datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    try:

        with open(
            RUTA_HISTORIAL,
            "a",
            encoding="utf-8"
        ) as archivo:

            archivo.write(
                "\n"
                "==================================================\n"
            )

            archivo.write(
                f"FECHA: {fecha}\n"
            )

            archivo.write(
                f"ID_GUION: {hash_guion}\n"
            )

            archivo.write(
                f"PERSONAJE: {personaje}\n"
            )

            archivo.write(
                f"TITULO: {titulo}\n"
            )

            archivo.write(
                "==================================================\n"
            )

        print(
            "✅ Historial actualizado."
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


# ============================================================
# VALIDAR IMAGEN
# ============================================================

def imagen_valida(
    ruta
):

    try:

        if not os.path.exists(
            ruta
        ):
            return False

        if os.path.getsize(
            ruta
        ) < 8000:
            return False

        with Image.open(
            ruta
        ) as imagen:

            imagen.verify()

        return True

    except Exception:

        return False


# ============================================================
# ADAPTAR IMAGEN A 720x1280
# ============================================================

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

            ancho_original, alto_original = (
                imagen.size
            )

            ratio_objetivo = (
                720 / 1280
            )

            ratio_original = (
                ancho_original
                /
                alto_original
            )

            if ratio_original > ratio_objetivo:

                nuevo_ancho = int(
                    alto_original
                    * ratio_objetivo
                )

                izquierda = (
                    ancho_original
                    - nuevo_ancho
                ) // 2

                imagen = imagen.crop(
                    (
                        izquierda,
                        0,
                        izquierda
                        + nuevo_ancho,
                        alto_original
                    )
                )

            else:

                nuevo_alto = int(
                    ancho_original
                    / ratio_objetivo
                )

                arriba = (
                    alto_original
                    - nuevo_alto
                ) // 2

                imagen = imagen.crop(
                    (
                        0,
                        arriba,
                        ancho_original,
                        arriba
                        + nuevo_alto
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

    busqueda = escena.get(
        "busqueda_internet",
        ""
    ).strip()

    emergencia = escena.get(
        "prompt_emergencia",
        ""
    ).strip()

    consultas = []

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

    # Eliminar duplicados conservando orden

    resultado = []

    vistas = set()

    for consulta in consultas:

        normalizada = normalizar_texto(
            consulta
        )

        if (
            normalizada
            and normalizada not in vistas
        ):

            vistas.add(
                normalizada
            )

            resultado.append(
                consulta
            )

    return resultado


# ============================================================
# PUNTUACIÓN DE IMAGEN
# ============================================================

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

    texto = (
        titulo
        + " "
        + url
        + " "
        + fuente
    ).lower()

    score = 0

    personaje_normalizado = normalizar_texto(
        personaje
    )

    personaje_tokens = [
        token
        for token in personaje_normalizado.split()
        if len(token) >= 3
    ]

    for token in personaje_tokens:

        if token in normalizar_texto(
            texto
        ):

            score += 8

    busqueda = normalizar_texto(
        escena.get(
            "busqueda_internet",
            ""
        )
    )

    tokens_busqueda = [
        token
        for token in busqueda.split()
        if len(token) >= 4
    ]

    texto_normalizado = normalizar_texto(
        texto
    )

    for token in tokens_busqueda:

        if token in texto_normalizado:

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
        "amazon"
    ]

    for palabra in palabras_malas:

        if palabra in texto_normalizado:

            score -= 20

    return score


# ============================================================
# DESCARGAR IMAGEN
# ============================================================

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
                    "https://www.bing.com/"
            },

            timeout=15,

            allow_redirects=True
        )

        if respuesta.status_code != 200:
            return False

        if len(
            respuesta.content
        ) < 8000:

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

    consultas = construir_consultas_imagen(
        personaje,
        escena
    )

    candidatos = []

    # --------------------------------------------------------
    # Buscar con Bing
    # --------------------------------------------------------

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

                if not url:
                    continue

                if url in urls_usadas:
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

            continue

    # --------------------------------------------------------
    # Ordenar mejores primero
    # --------------------------------------------------------

    candidatos.sort(
        key=lambda elemento: elemento[0],
        reverse=True
    )

    # --------------------------------------------------------
    # Probar candidatos
    # --------------------------------------------------------

    for score, resultado, consulta in candidatos[:50]:

        if score < 8:
            continue

        url_foto = resultado.get(
            "image"
        )

        if not url_foto:
            continue

        texto_url = (
            url_foto
            .lower()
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
# EXTRAER JSON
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

    if not datos.get(
        "personaje"
    ):

        return False

    if not datos.get(
        "titulo_youtube"
    ):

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
# SUBTÍTULOS
# ============================================================

def obtener_fuente():

    rutas = [

        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation2/"
        "LiberationSans-Bold.ttf",

        "/usr/share/fonts/truetype/liberation/"
        "LiberationSans-Bold.ttf",

        "impact.ttf"
    ]

    for ruta in rutas:

        if os.path.exists(
            ruta
        ):

            return ruta

    return None


# ============================================================
# CREAR IMAGEN DE SUBTÍTULO
# ============================================================

def crear_imagen_subtitulo(
    texto,
    identificador
):

    ancho = 680
    alto = 210

    imagen = Image.new(
        "RGBA",
        (ancho, alto),
        (0, 0, 0, 0)
    )

    dibujo = ImageDraw.Draw(
        imagen
    )

    fuente_path = obtener_fuente()

    tamaño = 76

    fuente = None

    while tamaño >= 42:

        if fuente_path:

            fuente = ImageFont.truetype(
                fuente_path,
                tamaño
            )

        else:

            fuente = ImageFont.load_default()

        palabras = texto.split()

        lineas = []
        linea_actual = ""

        for palabra in palabras:

            prueba = (
                linea_actual
                + " "
                + palabra
            ).strip()

            bbox = dibujo.textbbox(
                (0, 0),
                prueba,
                font=fuente,
                stroke_width=4
            )

            ancho_texto = (
                bbox[2] - bbox[0]
            )

            if ancho_texto <= 650:

                linea_actual = prueba

            else:

                if linea_actual:

                    lineas.append(
                        linea_actual
                    )

                linea_actual = palabra

        if linea_actual:

            lineas.append(
                linea_actual
            )

        if len(lineas) <= 3:

            break

        tamaño -= 4

    altura_linea = (
        tamaño + 12
    )

    altura_total = (
        len(lineas)
        * altura_linea
    )

    y = (
        alto
        - altura_total
    ) // 2

    for linea in lineas:

        bbox = dibujo.textbbox(
            (0, 0),
            linea,
            font=fuente,
            stroke_width=4
        )

        ancho_texto = (
            bbox[2] - bbox[0]
        )

        x = (
            ancho
            - ancho_texto
        ) // 2

        dibujo.text(

            (x, y),

            linea,

            font=fuente,

            fill="#FFEA00",

            stroke_width=4,

            stroke_fill="black"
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
        f"?term={urllib.parse.quote(busqueda)}"
        "&media=music"
        "&entity=song"
        "&limit=30"
    )

    try:

        respuesta = requests.get(
            url,
            timeout=15
        )

        if respuesta.status_code != 200:
            return None

        datos = respuesta.json()

        resultados = datos.get(
            "results",
            []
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

        return False

    SCOPES = [
        "https://www.googleapis.com/auth/youtube.upload"
    ]

    credenciales = None

    if os.path.exists(
        "token_youtube.pickle"
    ):

        try:

            with open(
                "token_youtube.pickle",
                "rb"
            ) as archivo:

                credenciales = pickle.load(
                    archivo
                )

        except Exception as e:

            print(
                f"   [!] Error leyendo token: {e}"
            )

    if (
        credenciales
        and credenciales.expired
        and credenciales.refresh_token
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

    if not credenciales or not credenciales.valid:

        try:

            flujo = InstalledAppFlow.from_client_secrets_file(

                "client_secrets.json",

                SCOPES
            )

            credenciales = (
                flujo.run_local_server(
                    port=0
                )
            )

            with open(
                "token_youtube.pickle",
                "wb"
            ) as archivo:

                pickle.dump(
                    credenciales,
                    archivo
                )

        except Exception as e:

            print(
                f"❌ No se pudo autenticar YouTube: {e}"
            )

            return False

    try:

        youtube = build(
            "youtube",
            "v3",
            credentials=credenciales
        )

        cuerpo = {

            "snippet": {

                "title": titulo,

                "description": descripcion,

                "categoryId": "24",

                "tags": [
                    "Marvel",
                    "DC",
                    "superheroes",
                    "comics",
                    "geek",
                    "friki",
                    "Shorts"
                ]
            },

            "status": {

                "privacyStatus": "public",

                "selfDeclaredMadeForKids": False
            }
        }

        media = MediaFileUpload(

            archivo_video,

            mimetype="video/mp4",

            resumable=True
        )

        solicitud = youtube.videos().insert(

            part="snippet,status",

            body=cuerpo,

            media_body=media
        )

        respuesta = solicitud.execute()

        video_id = respuesta.get(
            "id"
        )

        if not video_id:

            print(
                "❌ YouTube no devolvió ID."
            )

            return False

        print(
            "✅ VÍDEO PUBLICADO EN YOUTUBE"
        )

        print(
            f"   ID: {video_id}"
        )

        return True

    except Exception as e:

        print(
            f"❌ Error subiendo a YouTube: {e}"
        )

        return False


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

    recientes_texto = ", ".join(
        personajes_recientes
    )

    if not recientes_texto:

        recientes_texto = (
            "Ninguno todavía."
        )

    prompt = f"""

Eres un experto absoluto en Marvel, DC,
cómics, superhéroes y cultura friki.

Tu trabajo es crear un vídeo vertical
para YouTube Shorts con una curiosidad
MUY interesante y sorprendente.

==================================================
HISTORIAL DE VÍDEOS PUBLICADOS
==================================================

{historial_recortado}

==================================================
PERSONAJES/TEMAS USADOS RECIENTEMENTE
==================================================

{recientes_texto}

==================================================
REGLA ABSOLUTA ANTI-DUPLICADOS
==================================================

NO repitas un vídeo que ya aparezca
en el historial.

NO reutilices el mismo personaje/tema
que aparezca entre los personajes recientes.

NO hagas una versión ligeramente modificada
de una curiosidad