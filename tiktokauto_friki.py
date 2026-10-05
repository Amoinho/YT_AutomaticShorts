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

PERSONAJES_RECIENTES_BLOQUEADOS = 8

MAX_HISTORIAL_CARACTERES = 20000

# Score mínimo.
MIN_SCORE_IMAGEN = 18

MAX_RESULTADOS_IMAGEN = 40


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
# EXTRAER PUBLICACIONES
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
        # COMPATIBILIDAD HISTORIAL ANTIGUO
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
# TÍTULOS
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
# DIÁLOGOS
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

ESTA PARTE ES MUY IMPORTANTE.

Cada escena necesita una imagen que muestre
AL PERSONAJE O ELEMENTO DEL QUE SE ESTÁ HABLANDO.

La imagen NO tiene que ser obligatoriamente
un cómic.

Puede ser:

- arte oficial del personaje
- ilustración
- arte promocional
- imagen de cómic
- panel de cómic
- portada de cómic
- concept art
- imagen oficial relacionada
- imagen de una escena concreta
- artwork relacionado con el elemento explicado

LO MÁS IMPORTANTE ES QUE LA IMAGEN TENGA
RELACIÓN DIRECTA CON LA NARRACIÓN.

NO uses una imagen genérica del personaje
si la escena está hablando de algo específico.

Ejemplo:

Si la narración habla de Mjolnir,
la imagen debe mostrar Thor con Mjolnir,
Mjolnir o una escena relacionada con Mjolnir.

Si habla de una transformación de Thor,
la imagen debe mostrar esa transformación.

Si habla de una batalla concreta,
la imagen debe mostrar esa batalla
o a los personajes implicados.

Si habla de un traje concreto,
la imagen debe mostrar ese traje.

Si habla de una versión concreta del personaje,
la imagen debe mostrar esa versión.

==================================================
TIPO DE IMÁGENES
==================================================

PRIORIZA:

1. imágenes oficiales
2. artwork
3. ilustraciones
4. cómics
5. portadas
6. paneles
7. concept art

NO fuerces que todo sea cómic.

Pero tampoco quiero:

- fotos de personas sujetando cómics
- fotos de cómics sobre una mesa
- móviles fotografiando cómics
- tiendas de cómics
- personas leyendo cómics
- estanterías de cómics
- páginas de cómic fotografiadas desde lejos

Si aparece una portada o panel de cómic,
debe ser una imagen limpia del propio material,
no una fotografía de alguien sosteniéndolo.

==================================================
PELÍCULAS
==================================================

NO busques películas automáticamente.

Evita:

movie still

film still

actor

actress

cosplay

red carpet

screencap

screenshot

live action

salvo que la narración esté hablando
explícitamente de una película o adaptación.

Si el tema es un personaje de Marvel o DC
y la curiosidad es sobre los cómics,
prioriza artwork, ilustraciones y cómics.

==================================================
BÚSQUEDA
==================================================

Cada búsqueda debe estar en inglés.

Debe incluir:

1. el personaje exacto
2. el elemento concreto de la escena
3. un término visual apropiado

Ejemplos:

"Thor Mjolnir comic artwork"

"Thor Odinforce comic art"

"Thor Jane Foster transformation artwork"

"Deadpool breaking fourth wall comic artwork"

"Batman Zur En Arrh alternate personality artwork"

"Spider-Man black suit symbiote artwork"

"Doctor Strange Eye of Agamotto comic artwork"

NO hagas búsquedas como:

"Thor"

"Thor Marvel"

"Thor superhero"

"Deadpool"

"Batman"

porque son demasiado genéricas.

==================================================
PROMPT DE EMERGENCIA
==================================================

prompt_emergencia debe describir exactamente
qué debería aparecer en la imagen.

Debe incluir:

- personaje
- elemento concreto
- acción, objeto, traje, poder o escena
- comic artwork / superhero artwork /
  official illustration cuando sea apropiado

NO debe generar una imagen genérica.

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
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
    }},
    {{
      "texto": "Narración en español",
      "busqueda_internet": "exact character + exact visual subject + artwork/comic/etc in English",
      "prompt_emergencia": "exact character + exact visual subject + detailed artwork prompt in English"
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
# ALIAS DE PERSONAJES
# ============================================================

ALIAS_PERSONAJES = {

    "doctor strange": [
        "doctor strange",
        "dr strange",
        "stephen strange"
    ],

    "spider man": [
        "spider man",
        "spiderman",
        "peter parker"
    ],

    "iron man": [
        "iron man",
        "ironman",
        "tony stark"
    ],

    "captain america": [
        "captain america",
        "steve rogers"
    ],

    "black panther": [
        "black panther",
        "tchalla"
    ],

    "winter soldier": [
        "winter soldier",
        "bucky barnes"
    ],

    "scarlet witch": [
        "scarlet witch",
        "wanda maximoff"
    ],

    "ant man": [
        "ant man",
        "ant-man",
        "scott lang"
    ],

    "deadpool": [
        "deadpool",
        "wade wilson"
    ],

    "wolverine": [
        "wolverine",
        "logan"
    ],

    "superman": [
        "superman",
        "clark kent"
    ],

    "batman": [
        "batman",
        "bruce wayne"
    ],

    "wonder woman": [
        "wonder woman",
        "diana prince"
    ],

    "green lantern": [
        "green lantern",
        "hal jordan"
    ],

    "flash": [
        "the flash",
        "flash",
        "barry allen"
    ],

    "aquaman": [
        "aquaman",
        "arthur curry"
    ],

    "green arrow": [
        "green arrow",
        "oliver queen"
    ],

    "thor": [
        "thor",
        "thor odinson"
    ],

    "hulk": [
        "hulk",
        "bruce banner"
    ],

    "loki": [
        "loki",
        "loki laufeyson"
    ],

    "venom": [
        "venom",
        "eddie brock"
    ],

    "punisher": [
        "punisher",
        "frank castle"
    ],

    "moon knight": [
        "moon knight",
        "marc spector",
        "steven grant"
    ],

    "daredevil": [
        "daredevil",
        "matt murdock"
    ],

    "ms marvel": [
        "ms marvel",
        "kamala khan"
    ]
}


# ============================================================
# OBTENER IDENTIDADES
# ============================================================

def obtener_identidades_personaje(
    personaje
):

    personaje_normalizado = normalizar_texto(
        personaje
    )

    identidades = []

    if personaje_normalizado in ALIAS_PERSONAJES:

        identidades.extend(
            ALIAS_PERSONAJES[
                personaje_normalizado
            ]
        )

    else:

        identidades.append(
            personaje_normalizado
        )

        if personaje_normalizado.startswith(
            "doctor "
        ):

            resto = (
                personaje_normalizado[
                    len("doctor "):
                ]
            )

            identidades.append(
                f"dr {resto}"
            )

        compacto = re.sub(
            r"\s+",
            "",
            personaje_normalizado
        )

        if compacto != personaje_normalizado:

            identidades.append(
                compacto
            )

    resultado = []

    for identidad in identidades:

        identidad_normalizada = (
            normalizar_texto(
                identidad
            )
        )

        if (
            identidad_normalizada
            and
            identidad_normalizada
            not in resultado
        ):

            resultado.append(
                identidad_normalizada
            )

    return resultado


# ============================================================
# COMPROBAR PERSONAJE
# ============================================================

def contiene_identidad_personaje(
    personaje,
    texto
):

    texto_normalizado = normalizar_texto(
        texto
    )

    if not texto_normalizado:

        return False, None

    identidades = (
        obtener_identidades_personaje(
            personaje
        )
    )

    tokens_texto = set(
        texto_normalizado.split()
    )

    for identidad in identidades:

        if not identidad:

            continue

        palabras = identidad.split()

        if len(palabras) >= 2:

            if identidad in texto_normalizado:

                return True, identidad

        else:

            if palabras[0] in tokens_texto:

                return True, identidad

    return False, None


# ============================================================
# PALABRAS IRRELEVANTES
# ============================================================

STOPWORDS_INGLES = {

    "the",
    "and",
    "with",
    "from",
    "into",
    "that",
    "this",
    "their",
    "there",
    "about",
    "show",
    "showing",
    "character",
    "exact",
    "main",
    "subject",
    "highly",
    "detailed",
    "comic",
    "comics",
    "panel",
    "art",
    "artwork",
    "book",
    "bookart",
    "image",
    "images",
    "picture",
    "pictures",
    "visual",
    "scene",
    "style",
    "vertical",
    "composition",
    "cinematic",
    "realistic",
    "specific",
    "exactly",
    "being",
    "discussed",
    "depict",
    "depicted",
    "illustration",
    "illustrated",
    "official",
    "marvel",
    "dc"
}


# ============================================================
# OBTENER TÉRMINOS IMPORTANTES
# ============================================================

def obtener_terminos_clave_escena(
    personaje,
    escena
):

    busqueda = normalizar_texto(

        escena.get(
            "busqueda_internet",
            ""
        )
    )

    prompt = normalizar_texto(

        escena.get(
            "prompt_emergencia",
            ""
        )
    )

    identidades = (
        obtener_identidades_personaje(
            personaje
        )
    )

    palabras_personaje = set()

    for identidad in identidades:

        for palabra in identidad.split():

            palabras_personaje.add(
                palabra
            )

    texto = (
        busqueda
        +
        " "
        +
        prompt
    )

    resultado = []

    for palabra in texto.split():

        if len(palabra) < 4:

            continue

        if palabra in STOPWORDS_INGLES:

            continue

        if palabra in palabras_personaje:

            continue

        if palabra not in resultado:

            resultado.append(
                palabra
            )

    return resultado[:12]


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

    personaje = datos.get(
        "personaje",
        ""
    )

    identidades = (
        obtener_identidades_personaje(
            personaje
        )
    )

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

        # ----------------------------------------------------
        # EL PERSONAJE TIENE QUE APARECER
        # ----------------------------------------------------

        busqueda = normalizar_texto(

            escena.get(
                "busqueda_internet",
                ""
            )
        )

        tiene_personaje = False

        for identidad in identidades:

            if identidad in busqueda:

                tiene_personaje = True

                break

        if not tiene_personaje:

            print(
                f"   ❌ Escena {numero}: "
                "la búsqueda no contiene "
                "el personaje exacto."
            )

            return False

        # ----------------------------------------------------
        # NO PERMITIR BÚSQUEDAS DE PELÍCULA
        # salvo que la propia narración lo necesite.
        # ----------------------------------------------------

        texto_escena = normalizar_texto(

            escena.get(
                "texto",
                ""
            )
        )

        palabras_pelicula = [

            "movie",
            "film",
            "actor",
            "actress",
            "live action",
            "cosplay",
            "red carpet"
        ]

        for palabra in palabras_pelicula:

            if palabra in busqueda:

                # Si la narración tampoco habla
                # de película, no tiene sentido.
                if not any(

                    x in texto_escena

                    for x in [

                        "película",
                        "pelicula",
                        "cine",
                        "actor",
                        "actriz",
                        "adaptación",
                        "adaptacion"
                    ]
                ):

                    print(
                        f"   ❌ Escena {numero}: "
                        f"búsqueda cinematográfica "
                        f"innecesaria: {palabra}"
                    )

                    return False

    return True


# ============================================================
# GENERAR GUION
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

            if es_duplicado(

                datos,

                historial,

                hashes_generados

            ):

                print(
                    "   🔄 DESCARTADO."
                )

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
# IMAGEN VÁLIDA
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

            ancho, alto = imagen.size

            if (
                ancho < 250
                or
                alto < 250
            ):

                return False

            imagen.verify()

        return True

    except Exception:

        return False


# ============================================================
# HASH DE IMAGEN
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


# ============================================================
# ADAPTAR IMAGEN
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
# CONSTRUIR CONSULTAS
# ============================================================

def construir_consultas_imagen(
    personaje,
    escena
):

    consultas = []

    identidades = (
        obtener_identidades_personaje(
            personaje
        )
    )

    principal = (

        identidades[0]

        if identidades

        else personaje
    )

    busqueda = escena.get(
        "busqueda_internet",
        ""
    ).strip()

    prompt = escena.get(
        "prompt_emergencia",
        ""
    ).strip()

    terminos = (
        obtener_terminos_clave_escena(

            personaje,

            escena
        )
    )

    detalle = " ".join(
        terminos[:8]
    )

    # ========================================================
    # 1. BÚSQUEDA EXACTA GENERADA POR GROQ
    # ========================================================

    if busqueda:

        consultas.append(
            f'"{busqueda}"'
        )

    # ========================================================
    # 2. PERSONAJE + DETALLE + ARTWORK
    # ========================================================

    if detalle:

        consultas.append(

            f'"{principal}" '
            f'{detalle} '
            f'artwork'
        )

        consultas.append(

            f'"{principal}" '
            f'{detalle} '
            f'illustration'
        )

        consultas.append(

            f'"{principal}" '
            f'{detalle} '
            f'Marvel'
        )

    # ========================================================
    # 3. PERSONAJE + DETALLE + COMIC
    # ========================================================

    if detalle:

        consultas.append(

            f'"{principal}" '
            f'{detalle} '
            f'comic art'
        )

        consultas.append(

            f'"{principal}" '
            f'{detalle} '
            f'comic panel'
        )

    # ========================================================
    # 4. PERSONAJE + DETALLE + OFFICIAL ART
    # ========================================================

    if detalle:

        consultas.append(

            f'"{principal}" '
            f'{detalle} '
            f'official artwork'
        )

    # ========================================================
    # 5. PROMPT DE EMERGENCIA
    # ========================================================

    if prompt:

        consultas.append(
            f'"{prompt}" artwork'
        )

    # ========================================================
    # 6. ALIASES
    # ========================================================

    for identidad in identidades[1:4]:

        if detalle:

            consultas.append(

                f'"{identidad}" '
                f'{detalle} '
                f'artwork'
            )

            consultas.append(

                f'"{identidad}" '
                f'{detalle} '
                f'comic art'
            )

    # ========================================================
    # ELIMINAR DUPLICADOS
    # ========================================================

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

    pagina = str(
        resultado.get(
            "url",
            ""
        )
    )

    fuente = str(
        resultado.get(
            "source",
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
        +
        " "
        +
        fuente
    )

    # ========================================================
    # PERSONAJE
    # ========================================================

    personaje_detectado = (
        contiene_identidad_personaje(

            personaje,

            texto
        )
    )

    if not personaje_detectado[0]:

        return -999

    identidad = (
        personaje_detectado[1]
    )

    score = 0

    # ========================================================
    # IDENTIDAD EXACTA
    # ========================================================

    if identidad:

        if len(
            identidad.split()
        ) >= 2:

            score += 40

        else:

            score += 32

    # ========================================================
    # DETALLE DE ESCENA
    # ========================================================

    terminos = (
        obtener_terminos_clave_escena(

            personaje,

            escena
        )
    )

    coincidencias = 0

    for termino in terminos:

        if termino in texto:

            coincidencias += 1

            score += 4

    # ========================================================
    # FRASES IMPORTANTES DE LA BÚSQUEDA
    # ========================================================

    busqueda = normalizar_texto(

        escena.get(
            "busqueda_internet",
            ""
        )
    )

    identidades = (
        obtener_identidades_personaje(
            personaje
        )
    )

    busqueda_sin_personaje = busqueda

    for identidad_temp in identidades:

        busqueda_sin_personaje = (
            busqueda_sin_personaje.replace(
                identidad_temp,
                " "
            )
        )

    palabras_busqueda = [

        p

        for p in busqueda_sin_personaje.split()

        if (
            len(p) >= 4
            and
            p not in STOPWORDS_INGLES
        )
    ]

    for palabra in palabras_busqueda:

        if palabra in texto:

            score += 3

    # ========================================================
    # TIPOS DE IMAGEN BUENOS
    # ========================================================

    marcadores_buenos = [

        "artwork",
        "illustration",
        "official art",
        "concept art",
        "comic art",
        "comic panel",
        "comic book",
        "comic",
        "cover",
        "variant cover",
        "character art",
        "promotional art",
        "promo art",
        "digital art"
    ]

    for marcador in marcadores_buenos:

        if marcador in texto:

            score += 6

    # ========================================================
    # PENALIZAR FOTOS DE CÓMICS FÍSICOS
    # ========================================================

    fotos_comic_fisico = [

        "holding comic",
        "holding a comic",
        "person holding",
        "hand holding",
        "hands holding",
        "comic in hand",
        "comic in hands",
        "comic on table",
        "comic on desk",
        "comic book store",
        "comic shop",
        "comic store",
        "shelf",
        "bookshelf",
        "reading comic",
        "reading comics",
        "phone",
        "smartphone",
        "mobile phone",
        "camera",
        "photograph of comic",
        "photo of comic",
        "comic collection"
    ]

    for palabra in fotos_comic_fisico:

        if palabra in texto:

            score -= 60

    # ========================================================
    # PENALIZAR PELÍCULAS CUANDO NO TOCA
    # ========================================================

    palabras_pelicula = [

        "movie",
        "film",
        "actor",
        "actress",
        "live action",
        "cosplay",
        "red carpet",
        "movie still",
        "film still",
        "screencap",
        "screenshot",
        "trailer",
        "tv series",
        "television series"
    ]

    texto_narracion = normalizar_texto(

        escena.get(
            "texto",
            ""
        )
    )

    habla_de_pelicula = any(

        palabra in texto_narracion

        for palabra in [

            "película",
            "pelicula",
            "cine",
            "actor",
            "actriz",
            "adaptación",
            "adaptacion",
            "mcu",
            "serie"
        ]
    )

    for palabra in palabras_pelicula:

        if palabra in texto:

            if habla_de_pelicula:

                score += 2

            else:

                score -= 35

    # ========================================================
    # ACTORES CONOCIDOS
    # ========================================================

    actores = [

        "ryan reynolds",
        "hugh jackman",
        "robert downey",
        "chris evans",
        "chris hemsworth",
        "tom holland",
        "zendaya",
        "ben affleck",
        "gal gadot",
        "henry cavill",
        "jeremy renner",
        "scarlett johansson",
        "brie larson",
        "oscar isaac",
        "charlie cox"
    ]

    for actor in actores:

        if actor in texto:

            if not habla_de_pelicula:

                score -= 50

    # ========================================================
    # CONTEXTOS TOTALMENTE ERRÓNEOS
    # ========================================================

    contextos_malos = [

        "football",
        "soccer",
        "basketball",
        "baseball",
        "tennis",
        "golf",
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
        "finance",
        "restaurant",
        "food",
        "real estate",
        "linkedin"
    ]

    for palabra in contextos_malos:

        if palabra in texto:

            score -= 35

    # ========================================================
    # MÉDICO
    # ========================================================

    contextos_medicos = [

        "hospital",
        "clinic",
        "medical center",
        "physician",
        "surgeon",
        "surgery",
        "patient",
        "medicine",
        "medical office",
        "nurse",
        "dentist"
    ]

    for palabra in contextos_medicos:

        if palabra in texto:

            # Solo es válido si la escena
            # realmente habla de eso.
            if palabra not in (
                normalizar_texto(
                    escena.get(
                        "texto",
                        ""
                    )
                )
            ):

                score -= 50

    # ========================================================
    # TÍTULO MUY IMPORTANTE
    # ========================================================

    titulo_normalizado = normalizar_texto(
        titulo
    )

    if identidad in titulo_normalizado:

        score += 10

    # ========================================================
    # DOMINIOS ÚTILES
    # ========================================================

    dominios_buenos = [

        "marvel.com",
        "marvel.fandom.com",
        "marvel.fandom",
        "dc.com",
        "dc.fandom.com",
        "comicbook.com",
        "leagueofcomicgeeks",
        "midtowncomics"
    ]

    for dominio in dominios_buenos:

        if dominio in texto:

            score += 6

    # ========================================================
    # SI NO COINCIDE NINGÚN DETALLE
    # ========================================================

    # No queremos una foto genérica del personaje.
    if (
        len(terminos) >= 2
        and
        coincidencias == 0
    ):

        score -= 25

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


# ============================================================
# BUSCAR IMAGEN
# ============================================================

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

    urls_candidatos = set()

    print(
        "   [!] Buscando imagen relacionada con:"
        f" {personaje}"
    )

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

                        max_results=
                            MAX_RESULTADOS_IMAGEN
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

                if url in urls_candidatos:

                    continue

                urls_candidatos.add(
                    url
                )

                score = (
                    puntuacion_imagen(

                        personaje,

                        escena,

                        resultado
                    )
                )

                if score < MIN_SCORE_IMAGEN:

                    continue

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

    print(
        f"   [+] Candidatos relevantes: "
        f"{len(candidatos)}"
    )

    # ========================================================
    # PROBAR CANDIDATOS
    # ========================================================

    for (
        score,
        resultado,
        consulta
    ) in candidatos[:100]:

        if score < MIN_SCORE_IMAGEN:

            continue

        url = resultado.get(
            "image"
        )

        if not url:

            continue

        titulo = resultado.get(
            "title",
            ""
        )

        pagina = resultado.get(
            "url",
            ""
        )

        fuente = resultado.get(
            "source",
            ""
        )

        metadata = (

            str(titulo)
            +
            " "
            +
            str(pagina)
            +
            " "
            +
            str(fuente)
        )

        personaje_ok = (
            contiene_identidad_personaje(

                personaje,

                metadata
            )
        )

        if not personaje_ok[0]:

            continue

        print(
            ""
        )

        print(
            "   [>] Probando imagen:"
        )

        print(
            f"      Score: {score}"
        )

        print(
            f"      Personaje: "
            f"{personaje_ok[1]}"
        )

        print(
            f"      Título: {titulo}"
        )

        print(
            f"      Fuente: {fuente}"
        )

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
            f"      Score final: {score}"
        )

        print(
            f"      Consulta: {consulta}"
        )

        return True

    print(
        "   ❌ No se encontró imagen web "
        "suficientemente relevante."
    )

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

        f"The character must be visibly recognizable "
        f"as {personaje}. "

        "Create a high quality superhero illustration "
        "or comic-inspired artwork showing the exact "
        "visual subject described. "

        "The image must match the specific event, "
        "object, power, costume or action being discussed. "

        "Do not create a generic portrait unless the "
        "prompt explicitly describes a portrait. "

        "Do not create a hospital, clinic, doctor, "
        "medical office, patient or unrelated professional "
        "unless explicitly requested. "

        "Do not create a real actor. "

        "Do not create a photograph of a comic book. "

        "Do not create someone holding a comic book. "

        "Do not create a phone photographing a comic. "

        "Vertical 9:16 composition. "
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

            print(
                f"   [>] Generando imagen IA "
                f"({intento}/3)..."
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
            ) as archivo:

                archivo.write(
                    respuesta.content
                )

            if not imagen_valida(
                ruta
            ):

                continue

            if not adaptar_imagen_vertical(
                ruta
            ):

                continue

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

    print(
        f"   Personaje: {personaje}"
    )

    print(
        f"   Narración: {texto}"
    )

    print(
        f"   Búsqueda: "
        f"{escena.get('busqueda_internet', '')}"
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