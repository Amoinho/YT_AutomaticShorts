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
from datetime import datetime

import edge_tts

from groq import Groq

from PIL import (
    Image,
    ImageDraw,
    ImageFont
)

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    CompositeVideoClip,
    CompositeAudioClip,
    concatenate_videoclips,
    concatenate_audioclips
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

# PEGA AQUÍ TU API KEY ACTUAL DE GROQ
GROQ_API_KEY = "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"

MODELO_ELEGIDO = "openai/gpt-oss-120b"

RUTA_HISTORIAL = (
    "historial/historial_friki.txt"
)

CARPETA_CACHE = "cache"
CARPETA_VIDEO = "video"
CARPETA_HISTORIAL = "historial"

MAX_INTENTOS_GUION = 8

# Número de personajes recientes que NO se pueden repetir.
PERSONAJES_RECIENTES_BLOQUEADOS = 8

# Máximo de caracteres del historial enviados a Groq.
MAX_HISTORIAL_CARACTERES = 20000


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
# NORMALIZAR TEXTO
# ============================================================

def normalizar_texto(
    texto
):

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
# HASH
# ============================================================

def crear_hash(
    texto
):

    texto_normalizado = normalizar_texto(
        texto
    )

    return hashlib.sha256(
        texto_normalizado.encode(
            "utf-8"
        )
    ).hexdigest()


# ============================================================
# HASH COMPLETO DEL GUION
# ============================================================

def crear_hash_guion(
    datos
):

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
        )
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

    return crear_hash(
        contenido
    )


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

            return archivo.read()

    except Exception as e:

        print(
            f"   [!] Error leyendo historial: {e}"
        )

        return ""


# ============================================================
# EXTRAER PUBLICACIONES DEL HISTORIAL
# ============================================================

def extraer_publicaciones(
    historial
):

    publicaciones = []

    if not historial:

        return publicaciones

    lineas = historial.splitlines()

    actual = None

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
                    []
            }

            continue

        if linea.startswith(
            "PERSONAJE:"
        ):

            if actual is None:

                actual = {

                    "hash":
                        "",

                    "personaje":
                        "",

                    "titulo":
                        "",

                    "escenas":
                        []
                }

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

            if actual is None:

                actual = {

                    "hash":
                        "",

                    "personaje":
                        "",

                    "titulo":
                        "",

                    "escenas":
                        []
                }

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

            if actual is None:

                actual = {

                    "hash":
                        "",

                    "personaje":
                        "",

                    "titulo":
                        "",

                    "escenas":
                        []
                }

            actual[
                "escenas"
            ].append(

                linea.split(
                    "ESCENA:",
                    1
                )[1].strip()
            )

            continue

        # ----------------------------------------------------
        # Compatibilidad con tu historial antiguo
        # ----------------------------------------------------

        if (
            " - " in linea
            and
            not linea.startswith(
                "FECHA:"
            )
        ):

            partes = linea.split(
                " - ",
                1
            )

            if len(partes) == 2:

                publicaciones.append({

                    "hash":
                        "",

                    "personaje":
                        partes[0].strip(),

                    "titulo":
                        partes[1].strip(),

                    "escenas":
                        []
                })

    if actual:

        publicaciones.append(
            actual
        )

    return publicaciones


# ============================================================
# PERSONAJES RECIENTES
# ============================================================

def obtener_personajes_recientes(
    historial
):

    publicaciones = (
        extraer_publicaciones(
            historial
        )
    )

    resultado = []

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

        if personaje not in resultado:

            resultado.append(
                personaje
            )

        if (
            len(resultado)
            >=
            PERSONAJES_RECIENTES_BLOQUEADOS
        ):

            break

    return resultado


# ============================================================
# HASHES DEL HISTORIAL
# ============================================================

def obtener_hashes_historial(
    historial
):

    hashes = set()

    publicaciones = (
        extraer_publicaciones(
            historial
        )
    )

    for publicacion in publicaciones:

        valor = (
            publicacion.get(
                "hash",
                ""
            )
        )

        if valor:

            hashes.add(
                valor.strip()
            )

    return hashes


# ============================================================
# TÍTULOS DEL HISTORIAL
# ============================================================

def obtener_titulos_historial(
    historial
):

    titulos = set()

    publicaciones = (
        extraer_publicaciones(
            historial
        )
    )

    for publicacion in publicaciones:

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


# ============================================================
# DIÁLOGOS DEL HISTORIAL
# ============================================================

def obtener_dialogos_historial(
    historial
):

    dialogos = []

    publicaciones = (
        extraer_publicaciones(
            historial
        )
    )

    for publicacion in publicaciones:

        escenas = publicacion.get(
            "escenas",
            []
        )

        if escenas:

            dialogos.append(
                " ".join(
                    escenas
                )
            )

    return dialogos


# ============================================================
# SIMILITUD
# ============================================================

def similitud_textos(
    texto_a,
    texto_b
):

    palabras_a = set(
        normalizar_texto(
            texto_a
        ).split()
    )

    palabras_b = set(
        normalizar_texto(
            texto_b
        ).split()
    )

    if not palabras_a or not palabras_b:

        return 0.0

    interseccion = len(
        palabras_a
        &
        palabras_b
    )

    union = len(
        palabras_a
        |
        palabras_b
    )

    if union == 0:

        return 0.0

    return (
        interseccion
        /
        union
    )


# ============================================================
# COMPROBAR DUPLICADO
# ============================================================

def es_duplicado(
    datos,
    historial,
    hashes_generados
):

    personaje = normalizar_texto(

        datos.get(
            "personaje",
            ""
        )
    )

    titulo = normalizar_texto(

        datos.get(
            "titulo_youtube",
            ""
        )
    )

    hash_actual = crear_hash_guion(
        datos
    )

    if not hash_actual:

        return True

    # --------------------------------------------------------
    # HASH
    # --------------------------------------------------------

    hashes_historial = (
        obtener_hashes_historial(
            historial
        )
    )

    if hash_actual in hashes_historial:

        print(
            "   ❌ DUPLICADO: "
            "el hash del guion ya existe."
        )

        return True

    if hash_actual in hashes_generados:

        print(
            "   ❌ DUPLICADO: "
            "ya generado durante esta ejecución."
        )

        return True

    # --------------------------------------------------------
    # PERSONAJE RECIENTE
    # --------------------------------------------------------

    recientes = (
        obtener_personajes_recientes(
            historial
        )
    )

    if personaje in recientes:

        print(
            "   ❌ PERSONAJE REPETIDO: "
            f"{datos.get('personaje', '')}"
        )

        return True

    # --------------------------------------------------------
    # TÍTULO
    # --------------------------------------------------------

    titulos = (
        obtener_titulos_historial(
            historial
        )
    )

    if titulo in titulos:

        print(
            "   ❌ TÍTULO REPETIDO."
        )

        return True

    # --------------------------------------------------------
    # DIÁLOGO
    # --------------------------------------------------------

    escenas = datos.get(
        "escenas",
        []
    )

    dialogo_actual = " ".join(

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

    dialogos = (
        obtener_dialogos_historial(
            historial
        )
    )

    for dialogo_anterior in dialogos:

        similitud = similitud_textos(

            dialogo_actual,

            dialogo_anterior
        )

        if similitud >= 0.85:

            print(
                "   ❌ DIÁLOGO DEMASIADO PARECIDO: "
                f"{similitud:.2f}"
            )

            return True

    return False


# ============================================================
# GUARDAR HISTORIAL
# ============================================================

def guardar_historial(
    datos,
    video_id
):

    hash_guion = crear_hash_guion(
        datos
    )

    fecha = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    personaje = datos.get(
        "personaje",
        ""
    )

    titulo = datos.get(
        "titulo_youtube",
        ""
    )

    try:

        with open(
            RUTA_HISTORIAL,
            "a",
            encoding="utf-8"
        ) as archivo:

            archivo.write(
                "\n"
            )

            archivo.write(
                "==================================================\n"
            )

            archivo.write(
                f"FECHA: {fecha}\n"
            )

            archivo.write(
                f"ID_GUION: {hash_guion}\n"
            )

            archivo.write(
                f"VIDEO_ID: {video_id}\n"
            )

            archivo.write(
                f"PERSONAJE: {personaje}\n"
            )

            archivo.write(
                f"TITULO: {titulo}\n"
            )

            for escena in datos.get(
                "escenas",
                []
            ):

                archivo.write(

                    "ESCENA: "
                    +
                    escena.get(
                        "texto",
                        ""
                    )
                    +
                    "\n"
                )

            archivo.write(
                "==================================================\n"
            )

        print(
            "✅ HISTORIAL ACTUALIZADO"
        )

        return True

    except Exception as e:

        print(
            f"❌ Error guardando historial: {e}"
        )

        return False


# ============================================================
# PROMPT
# ============================================================

def construir_prompt(
    historial,
    personajes_recientes
):

    if historial:

        historial_recortado = (
            historial[
                -MAX_HISTORIAL_CARACTERES:
            ]
        )

    else:

        historial_recortado = (
            "Ningún vídeo publicado todavía."
        )

    if personajes_recientes:

        recientes = ", ".join(
            personajes_recientes
        )

    else:

        recientes = (
            "Ninguno."
        )

    return f"""
Eres un experto en Marvel, DC, cómics,
superhéroes y cultura friki.

Debes crear UN NUEVO YouTube Short.

==================================================
HISTORIAL
==================================================

{historial_recortado}

==================================================
PERSONAJES RECIENTES BLOQUEADOS
==================================================

{recientes}

==================================================
REGLA PRINCIPAL
==================================================

LEE EL HISTORIAL ANTES DE ELEGIR EL TEMA.

NO REPITAS ningún personaje que aparezca
en PERSONAJES RECIENTES BLOQUEADOS.

NO REPITAS ninguna curiosidad del historial.

NO REPITAS ningún diálogo.

NO hagas una versión ligeramente diferente
de un Short anterior.

Si Silver Surfer aparece en los personajes
recientes, NO uses Silver Surfer.

Elige otro personaje.

Busca una curiosidad real, interesante,
sorprendente y poco conocida.

==================================================
NARRACIÓN
==================================================

Exactamente 7 escenas.

La primera escena debe empezar directamente
con el dato sorprendente.

No digas:

"Hola"

"Hoy vamos a hablar de"

"En este vídeo"

El texto debe estar en español.

No inventes información.

==================================================
IMÁGENES
==================================================

Cada escena debe tener una búsqueda de imagen
específica en inglés.

La búsqueda debe incluir el nombre exacto
del personaje o tema.

También debe incluir el elemento visual
concreto que se está explicando.

NO uses búsquedas genéricas.

Mal:

comic art

superhero wallpaper

marvel character

Bien:

Batman Zur En Arrh alternate personality comic

Spider Man black suit symbiote comic panel

Galactus origin Silver Surfer comic panel

==================================================
FORMATO
==================================================

Devuelve exactamente este JSON:

{{
  "personaje": "Nombre exacto",
  "titulo_youtube": "Título corto",
  "descripcion_youtube": "Descripción breve",
  "resumen_curiosidades": "Resumen",
  "escenas": [
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "specific character visual search in English",
      "prompt_emergencia": "specific character visual prompt in English"
    }}
  ]
}}

NO escribas nada fuera del JSON.
"""


# ============================================================
# SCHEMA DE GROQ
# ============================================================

SCHEMA_GUION = {

    "type": "object",

    "additionalProperties": False,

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

            "minItems": 7,

            "maxItems": 7,

            "items": {

                "type": "object",

                "additionalProperties": False,

                "properties": {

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

                    "texto",

                    "busqueda_internet",

                    "prompt_emergencia"
                ]
            }
        }
    },

    "required": [

        "personaje",

        "titulo_youtube",

        "descripcion_youtube",

        "resumen_curiosidades",

        "escenas"
    ]
}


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

    campos = [

        "personaje",

        "titulo_youtube",

        "descripcion_youtube",

        "resumen_curiosidades",

        "escenas"
    ]

    for campo in campos:

        if campo not in datos:

            print(
                f"   ❌ Falta campo: {campo}"
            )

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
            f"   ❌ Tiene {len(escenas)} escenas. "
            "Deben ser 7."
        )

        return False

    for numero, escena in enumerate(
        escenas,
        1
    ):

        if not isinstance(
            escena,
            dict
        ):

            print(
                f"   ❌ Escena {numero} inválida."
            )

            return False

        for campo in [

            "texto",

            "busqueda_internet",

            "prompt_emergencia"

        ]:

            valor = escena.get(
                campo
            )

            if not isinstance(
                valor,
                str
            ):

                print(
                    f"   ❌ Escena {numero}: "
                    f"falta {campo}."
                )

                return False

            if not valor.strip():

                print(
                    f"   ❌ Escena {numero}: "
                    f"{campo} vacío."
                )

                return False

    return True


# ============================================================
# GENERAR GUION CON GROQ
# ============================================================

async def generar_guion(
    historial,
    hashes_generados
):

    personajes_recientes = (
        obtener_personajes_recientes(
            historial
        )
    )

    print(
        ""
    )

    print(
        "Personajes recientes bloqueados:"
    )

    print(
        personajes_recientes
        or
        "ninguno"
    )

    for intento in range(
        1,
        MAX_INTENTOS_GUION + 1
    ):

        print(
            ""
        )

        print(
            "=================================================="
        )

        print(
            f"🧠 GENERANDO GUION "
            f"{intento}/{MAX_INTENTOS_GUION}"
        )

        print(
            "=================================================="
        )

        prompt = construir_prompt(

            historial,

            personajes_recientes
        )

        try:

            # ------------------------------------------------
            # JSON MODE ESTRICTO
            # ------------------------------------------------

            respuesta = (
                client
                .chat
                .completions
                .create(

                    model=
                        MODELO_ELEGIDO,

                    messages=[

                        {
                            "role":
                                "system",

                            "content":
                                (
                                    "Devuelve únicamente "
                                    "JSON válido. "
                                    "Nunca escribas texto "
                                    "fuera del JSON."
                                )
                        },

                        {
                            "role":
                                "user",

                            "content":
                                prompt
                        }
                    ],

                    temperature=
                        0.85,

                    response_format={

                        "type":
                            "json_schema",

                        "json_schema": {

                            "name":
                                "guion_friki",

                            "strict":
                                True,

                            "schema":
                                SCHEMA_GUION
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

            print(
                "   [+] Respuesta recibida de Groq."
            )

            if not contenido:

                print(
                    "   ❌ Groq devolvió contenido vacío."
                )

                continue

            try:

                datos = json.loads(
                    contenido
                )

            except Exception as e:

                print(
                    f"   ❌ JSON inválido: {e}"
                )

                print(
                    f"   Respuesta: "
                    f"{contenido[:1000]}"
                )

                continue

            if not validar_guion(
                datos
            ):

                print(
                    "   ❌ Guion inválido."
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
                f"   Personaje generado: {personaje}"
            )

            print(
                f"   Título generado: {titulo}"
            )

            # ------------------------------------------------
            # COMPROBAR DUPLICADO
            # ------------------------------------------------

            if es_duplicado(

                datos,

                historial,

                hashes_generados

            ):

                print(
                    "   🔄 DESCARTADO."
                )

                print(
                    "   Groq debe elegir otro tema."
                )

                # Añadimos temporalmente el personaje
                # al prompt de la siguiente vuelta.

                personajes_recientes.append(
                    normalizar_texto(
                        personaje
                    )
                )

                personajes_recientes = list(
                    dict.fromkeys(
                        personajes_recientes
                    )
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
                ""
            )

            print(
                "✅ GUION NUEVO ACEPTADO"
            )

            print(
                f"   Personaje: {personaje}"
            )

            print(
                f"   Hash: {hash_actual}"
            )

            return datos

        except Exception as e:

            print(
                f"   ❌ ERROR GROQ: {e}"
            )

            await asyncio.sleep(
                3
            )

    return None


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
                (
                    64,
                    64
                )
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

            ratio_actual = (
                ancho /
                alto
            )

            if (
                ratio_actual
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

                (
                    720,
                    1280
                ),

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
# BÚSQUEDAS DE IMÁGENES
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

    pagina = str(
        resultado.get(
            "url",
            ""
        )
    )

    texto = normalizar_texto(

        titulo
        +
        " "
        +
        url
        +
        " "
        +
        pagina
    )

    score = 0

    personaje_normalizado = (
        normalizar_texto(
            personaje
        )
    )

    for palabra in (
        personaje_normalizado.split()
    ):

        if (
            len(palabra)
            >=
            3
        ):

            if palabra in texto:

                score += 8

    busqueda = normalizar_texto(

        escena.get(
            "busqueda_internet",
            ""
        )
    )

    for palabra in (
        busqueda.split()
    ):

        if (
            len(palabra)
            >=
            4
            and
            palabra in texto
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
        "mountain",
        "beach",
        "landscape",
        "car",
        "motorcycle",
        "shirt",
        "shoe",
        "product",
        "stock",
        "finance"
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
                    "https://www.bing.com/"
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

    except Exception:

        return False


async def buscar_imagen_relevante(

    personaje,

    escena,

    archivo_imagen,

    hashes_usados,

    urls_usadas

):

    consultas = (
        construir_consultas_imagen(

            personaje,

            escena
        )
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

                if not url:

                    continue

                if url in urls_usadas:

                    continue

                score = (
                    puntuacion_imagen(

                        personaje,

                        escena,

                        resultado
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
                f"   [!] Error Bing: {e}"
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

        if score < 8:

            continue

        url = resultado.get(
            "image"
        )

        if not url:

            continue

        if not descargar_imagen(

            url,

            archivo_imagen
        ):

            continue

        hash_actual = (
            hash_imagen(
                archivo_imagen
            )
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
            f"      Consulta: {consulta}"
        )

        return True

    return False


# ============================================================
# IMAGEN IA DE EMERGENCIA
# ============================================================

def generar_imagen_ia(

    personaje,

    prompt_emergencia,

    ruta

):

    prompt = (

        f"{prompt_emergencia}. "

        f"The exact main subject is {personaje}. "

        "Show the exact character or subject "
        "being discussed. "

        "Highly detailed comic book artwork. "

        "Vertical 9:16 composition. "

        "No generic landscape. "

        "No sports. "

        "No calendar. "
    )

    url = (

        "https://image.pollinations.ai/prompt/"

        +
        urllib.parse.quote(
            prompt
        )

        +
        "?width=720"

        +
        "&height=1280"

        +
        "&nologo=true"

        +
        "&model=flux"
    )

    for intento in range(
        1,
        4
    ):

        try:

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
            ) as archivo:

                archivo.write(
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
                f"   [!] Error IA imagen: {e}"
            )

    return False


# ============================================================
# SUBTÍTULOS
# ============================================================

def obtener_fuente():

    rutas = [

        "/usr/share/fonts/truetype/dejavu/"
        "DejaVuSans-Bold.ttf",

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

        lineas = []

        actual = ""

        for palabra in texto.split():

            prueba = (

                actual
                +
                " "
                +
                palabra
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

        +
        "?term="
        +
        urllib.parse.quote(
            busqueda
        )

        +
        "&media=music"

        +
        "&entity=song"

        +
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

            if pista.get(
                "previewUrl"
            ):

                return pista[
                    "previewUrl"
                ]

    except Exception as e:

        print(
            f"   [!] Error música: {e}"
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

        piezas = []

        duracion = 0

        while duracion < duracion_objetivo:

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

            duracion += (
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

    except Exception as e:

        print(
            f"   [!] Error preparando música: {e}"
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
            f"❌ Error importando YouTube: {e}"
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

            ) as archivo:

                credenciales = (
                    pickle.load(
                        archivo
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

            ) as archivo:

                pickle.dump(

                    credenciales,

                    archivo
                )

        except Exception as e:

            print(
                f"❌ Error autenticando YouTube: {e}"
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
                    "Shorts"
                ]
            },

            "status": {

                "privacyStatus":
                    "public",

                "selfDeclaredMadeForKids":
                    False
            }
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

        video_id = respuesta.get(
            "id"
        )

        if not video_id:

            print(
                "❌ YouTube no devolvió ID."
            )

            return None

        print(
            "✅ VÍDEO PUBLICADO"
        )

        print(
            f"   ID: {video_id}"
        )

        return video_id

    except Exception as e:

        print(
            f"❌ Error YouTube: {e}"
        )

        return None


# ============================================================
# CREAR UNA ESCENA
# ============================================================

async def crear_escena(

    indice,

    personaje,

    escena,

    hashes_imagenes,

    urls_imagenes

):

    texto = escena.get(
        "texto",
        ""
    )

    archivo_audio = (

        f"{CARPETA_CACHE}/"
        f"audio_{indice}.mp3"
    )

    archivo_imagen = (

        f"{CARPETA_CACHE}/"
        f"imagen_{indice}.jpg"
    )

    print(
        ""
    )

    print(
        f"--- ESCENA {indice + 1}/7 ---"
    )

    # --------------------------------------------------------
    # VOZ
    # --------------------------------------------------------

    comunicador = edge_tts.Communicate(

        texto,

        "es-ES-AlvaroNeural",

        rate="+10%",

        pitch="+0Hz"
    )

    await comunicador.save(
        archivo_audio
    )

    # --------------------------------------------------------
    # IMAGEN WEB
    # --------------------------------------------------------

    imagen_ok = await (
        buscar_imagen_relevante(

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

    if not imagen_ok:

        print(
            "   [+] Plan B: imagen IA..."
        )

        imagen_ok = generar_imagen_ia(

            personaje,

            escena.get(
                "prompt_emergencia",
                personaje
            ),

            archivo_imagen
        )

        if imagen_ok:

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
                    "   ❌ Imagen IA repetida."
                )

                return None

            hashes_imagenes.add(
                hash_actual
            )

    if not imagen_ok:

        print(
            "❌ No se consiguió imagen."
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

    duracion = (
        clip_audio.duration
    )

    palabras = texto.split()

    if not palabras:

        palabras = [
            texto
        ]

    chunks = [

        " ".join(
            palabras[i:i + 3]
        )

        for i in range(

            0,

            len(palabras),

            3
        )
    ]

    elementos = [

        ImageClip(

            archivo_imagen

        ).with_duration(

            duracion
        )
    ]

    tiempo = 0

    total_palabras = max(
        len(palabras),
        1
    )

    for indice_chunk, chunk in enumerate(
        chunks
    ):

        numero_palabras = len(
            chunk.split()
        )

        duracion_chunk = (

            duracion
            *
            numero_palabras
            /
            total_palabras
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
            clip_sub
        )

        tiempo += (
            duracion_chunk
        )

    clip = (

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

    return clip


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

    # --------------------------------------------------------
    # HISTORIAL
    # --------------------------------------------------------

    historial = leer_historial()

    print(
        "1. Revisando historial friki..."
    )

    print(
        f"   Historial cargado: "
        f"{len(historial)} caracteres."
    )

    personajes = (
        obtener_personajes_recientes(
            historial
        )
    )

    print(
        f"2. Personajes recientes bloqueados: "
        f"{personajes}"
    )

    # --------------------------------------------------------
    # GENERAR GUION
    # --------------------------------------------------------

    hashes_generados = set()

    datos = await generar_guion(

        historial,

        hashes_generados
    )

    if not datos:

        print(
            ""
        )

        print(
            "❌ NO SE PUDO GENERAR "
            "UN GUION NUEVO."
        )

        print(
            "❌ NO SE PUBLICARÁ NADA."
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
        f"Curiosidad sobre {personaje}."
    )

    # --------------------------------------------------------
    # CREAR 7 ESCENAS
    # --------------------------------------------------------

    clips = []

    hashes_imagenes = set()

    urls_imagenes = set()

    for indice, escena in enumerate(
        datos[
            "escenas"
        ]
    ):

        clip = await crear_escena(

            indice,

            personaje,

            escena,

            hashes_imagenes,

            urls_imagenes
        )

        if clip is None:

            print(
                "❌ ERROR CREANDO ESCENA."
            )

            print(
                "❌ NO SE PUBLICARÁ."
            )

            return False

        clips.append(
            clip
        )

    if len(clips) != 7:

        print(
            "❌ ERROR: no hay exactamente "
            "7 escenas."
        )

        return False

    # --------------------------------------------------------
    # ENSAMBLAJE
    # --------------------------------------------------------

    print(
        ""
    )

    print(
        "🎬 ENSAMBLANDO VÍDEO..."
    )

    video_final = (
        concatenate_videoclips(

            clips,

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
                ) as archivo:

                    archivo.write(
                        respuesta.content
                    )

                musica = preparar_musica(

                    musica_path,

                    video_final.duration,

                    volumen=0.04
                )

                if musica:

                    video_final = (

                        video_final.with_audio(

                            CompositeAudioClip([

                                video_final.audio,

                                musica
                            ])
                        )
                    )

                    print(
                        "✅ Música añadida."
                    )

        except Exception as e:

            print(
                f"   [!] Música no disponible: {e}"
            )

    # --------------------------------------------------------
    # NOMBRE DEL ARCHIVO
    # --------------------------------------------------------

    nombre_seguro = re.sub(

        r'[\\/*?:"<>|]',

        "",

        personaje
    )

    nombre_seguro = (
        nombre_seguro
        .replace(
            " ",
            "_"
        )
    )

    archivo_final = (

        f"{CARPETA_VIDEO}/"
        f"Secretos_{nombre_seguro}_"
        f"{random.randint(1000,9999)}.mp4"
    )

    # --------------------------------------------------------
    # RENDER
    # --------------------------------------------------------

    print(
        ""
    )

    print(
        "🎬 RENDERIZANDO..."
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
            f"❌ ERROR RENDERIZANDO: {e}"
        )

        return False

    # --------------------------------------------------------
    # YOUTUBE
    # --------------------------------------------------------

    print(
        ""
    )

    print(
        "📤 SUBIENDO A YOUTUBE..."
    )

    video_id = subir_a_youtube(

        archivo_final,

        titulo,

        descripcion
    )

    if not video_id:

        print(
            "❌ YOUTUBE NO CONFIRMÓ "
            "LA PUBLICACIÓN."
        )

        print(
            "❌ NO SE ACTUALIZA HISTORIAL."
        )

        return False

    # --------------------------------------------------------
    # GUARDAR HISTORIAL
    # --------------------------------------------------------

    guardar_historial(

        datos,

        video_id
    )

    # --------------------------------------------------------
    # CERRAR
    # --------------------------------------------------------

    try:

        video_final.close()

    except Exception:

        pass

    for clip in clips:

        try:

            clip.close()

        except Exception:

            pass

    print(
        ""
    )

    print(
        "========================================"
    )

    print(
        "✅ BOT FRIKI TERMINADO"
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

            sys.exit(
                1
            )

        sys.exit(
            0
        )

    except KeyboardInterrupt:

        print(
            "❌ Ejecución cancelada."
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